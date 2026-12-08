"""Auto-find a person's data (rights requests). When a request is verified, each agent that found
email addresses gets a job: the requester's email plus the locations where it saw emails. The agent
searches only those locations and returns counts per location (no values, same location guard as
findings). The email is wiped from the job when it finishes; jobs not claimed in 7 days expire.

Agent side: sos_agent jobs (agent/sos_agent/find.py).
"""
import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, ValidationError, field_validator
from starlette.concurrency import run_in_threadpool

from . import crypto
from .agents import CATEGORIES, VALUE_SHAPED, Strict, _verify
from .auth import DPO, OWNER, User, require
from .db import tenant_tx

router = APIRouter(tags=["rights"])
CLAIM_TIMEOUT = "1 hour"   # a claimed job not answered by then can be claimed again


def enqueue_jobs(c, tenant_id: str, case_id, email: str) -> int:
    """Inside the verifying transaction. One job per live agent that has seen email addresses."""
    rows = c.execute(
        "select s.agent_id, jsonb_agg(jsonb_build_object('source', s.source, 'location', f.location)"
        " order by s.source, f.location) as locations"
        " from findings f join systems s on s.id = f.system_id join data_categories d on d.id = f.data_category_id"
        " join agents a on a.id = s.agent_id"
        " where (d.code = 'EMAIL_ADDRESS' or (d.code is null and d.name = %s))"  # ingest reuses a manual category
        " and a.revoked_at is null group by s.agent_id", (CATEGORIES["EMAIL_ADDRESS"][0],)).fetchall()
    for r in rows:
        c.execute("insert into find_jobs (case_id, agent_id, identifier_enc, locations) values (%s, %s, %s, %s)",
                  (case_id, r["agent_id"], crypto.encrypt(tenant_id, email.strip().lower()), json.dumps(r["locations"])))
    return len(rows)


def case_find(c, case_id) -> dict:
    jobs = c.execute("select j.id, a.name as agent, j.status, j.error, j.created_at, j.done_at from find_jobs j"
                     " join agents a on a.id = j.agent_id where j.case_id = %s order by j.created_at", (case_id,)).fetchall()
    matches = c.execute("select m.system_id, s.name as system, m.location, m.matches, m.found_at from case_matches m"
                        " join systems s on s.id = m.system_id where m.case_id = %s order by s.name, m.location",
                        (case_id,)).fetchall()
    return {"jobs": jobs, "matches": matches}


@router.post("/cases/{case_id}/find")
def find_again(case_id: UUID, user: User = Depends(require(OWNER, DPO))):
    """Search again (e.g. after connecting a new system). Earlier unfinished jobs expire."""
    with tenant_tx(user) as c:
        case = c.execute("select id, requester_enc from cases where id = %s and status = 'open'", (case_id,)).fetchone()
        if not case:
            raise HTTPException(404, "no such open case")
        c.execute("update find_jobs set status = 'expired', identifier_enc = null"
                  " where case_id = %s and status in ('pending', 'claimed')", (case_id,))
        n = enqueue_jobs(c, user.tenant_id, case_id, crypto.decrypt(user.tenant_id, case["requester_enc"]))
    return {"jobs": n}


# ---- agent endpoints (signed) -----------------------------------------------------------

@router.post("/agent/v1/jobs/claim")
async def claim(request: Request):
    body = await request.body()
    agent = await run_in_threadpool(_verify, request, body)
    return await run_in_threadpool(_claim, agent)


def _claim(agent: User) -> list[dict]:
    agent_id = agent.sub.removeprefix("agent:")
    with tenant_tx(agent) as c:
        c.execute("update find_jobs set status = 'expired', identifier_enc = null"
                  " where agent_id = %s and status in ('pending', 'claimed') and expires_at < now()", (agent_id,))
        rows = c.execute(
            "update find_jobs set status = 'claimed', claimed_at = now() where agent_id = %s and ("
            f" status = 'pending' or (status = 'claimed' and claimed_at < now() - interval '{CLAIM_TIMEOUT}'))"
            " returning id, identifier_enc, locations", (agent_id,)).fetchall()
    return [{"id": r["id"], "email": crypto.decrypt(agent.tenant_id, r["identifier_enc"]), "locations": r["locations"]}
            for r in rows]


class MatchIn(Strict):
    source: Annotated[str, Field(min_length=1, max_length=200)]
    location: Annotated[str, Field(min_length=1, max_length=500)]
    count: Annotated[int, Field(ge=0, le=100_000_000)]

    @field_validator("location")
    @classmethod
    def no_values(cls, v):
        if VALUE_SHAPED.search(v):
            raise ValueError("location looks like it contains a personal data value")
        return v


class ResultIn(Strict):
    matches: Annotated[list[MatchIn], Field(max_length=5000)]
    error: Annotated[str, Field(max_length=200)] | None = None


@router.post("/agent/v1/jobs/{job_id}/result")
async def result(job_id: UUID, request: Request):
    body = await request.body()
    agent = await run_in_threadpool(_verify, request, body)
    try:
        res = ResultIn.model_validate_json(body)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_input=False, include_context=False))
    return await run_in_threadpool(_result, agent, job_id, res)


def _result(agent: User, job_id: UUID, res: ResultIn) -> dict:
    agent_id = agent.sub.removeprefix("agent:")
    with tenant_tx(agent) as c:
        job = c.execute("select id, case_id, locations from find_jobs where id = %s and agent_id = %s and status = 'claimed'"
                        " for update", (job_id, agent_id)).fetchone()
        if not job:
            raise HTTPException(409, "no claimed job with that id for this agent")
        asked = {(loc["source"], loc["location"]) for loc in job["locations"]}
        systems = {r["source"]: r["id"] for r in c.execute(
            "select id, source from systems where agent_id = %s", (agent_id,)).fetchall()}
        for m in res.matches:
            if (m.source, m.location) not in asked:   # answers only what was asked
                raise HTTPException(422, "match for a location that was not in the job")
            c.execute("insert into case_matches (case_id, job_id, system_id, location, matches) values (%s, %s, %s, %s, %s)",
                      (job["case_id"], job_id, systems[m.source], m.location, m.count))
        c.execute("update find_jobs set status = 'done', done_at = now(), identifier_enc = null, error = %s"
                  " where id = %s", (res.error, job_id))
    return {"matches": len(res.matches)}
