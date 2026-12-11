"""Auto-find a person's data (rights requests). When a request is verified, each agent that found
email addresses gets a job: the requester's email plus the locations where it saw emails. The agent
searches only those locations and returns counts per location (no values, same location guard as
findings). The email is wiped from the job when it finishes; jobs not claimed in 7 days expire.

Results close tasks on their own: a system where the person was not found is closed as "not found";
where they were found, the task says where. For an erasure request a DPO then approves, and each agent
whose source has erasure switched on gets an 'erase' job listing exactly the matched locations and how
many records each should have. The agent re-counts, deletes, and reports what it deleted (D72).
For an access request a DPO asks for a copy instead: the agent writes the records to a file in the
client's own export folder and reports the counts plus the file's SHA-256 and size (D73).

Matching by mobile number: an Owner or DPO can add the requester's phone to a case after checking
their identity (the email code doesn't prove the phone). Searches then also cover the places where
the agent found mobile numbers; each location in a job says which identifier it matches ('kind').

Corrections (D78): the person says on the request form which detail is wrong (name, email address or
mobile number) and the right value. When a DPO approves, each agent whose database has correction switched
on gets a 'correct' job: for each table where the search found the person, the one column the scan found
holding that kind of data ('set'), plus the new values (encrypted, wiped when the job ends). A table where
the scan found two or more such columns (first and last name, say) is ambiguous, so that whole system is
left for a person. The agent writes a receipt with the old values to its export folder; only the
receipt's fingerprint comes here.

Agent side: sos_agent jobs (agent/sos_agent/find.py).
"""
import json
import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from starlette.concurrency import run_in_threadpool

from . import crypto, outbox, reminders
from .agents import CATEGORIES, VALUE_SHAPED, Category, Strict, _verify
from .auth import DPO, OWNER, User, require
from .db import tenant_tx

router = APIRouter(tags=["rights"])
CLAIM_TIMEOUT = "1 hour"   # a claimed job not answered by then can be claimed again


def enqueue_jobs(c, tenant_id: str, case_id, email: str, phone: str | None = None) -> int:
    """One job per live agent that has seen email addresses (or, when the case has a phone, mobile numbers)."""
    rows = c.execute(
        "select s.agent_id, jsonb_agg(jsonb_build_object('source', s.source, 'location', f.location, 'kind', k.kind)"
        " order by s.source, f.location, k.kind) as locations"
        " from findings f join systems s on s.id = f.system_id join data_categories d on d.id = f.data_category_id"
        " join agents a on a.id = s.agent_id"
        " join (values ('EMAIL_ADDRESS', %s, 'email'), ('IN_MOBILE', %s, 'phone')) k(code, label, kind)"
        "   on d.code = k.code or (d.code is null and d.name = k.label)"  # ingest reuses a manual category
        " where a.revoked_at is null and (k.kind = 'email' or %s) group by s.agent_id",
        (CATEGORIES["EMAIL_ADDRESS"][0], CATEGORIES["IN_MOBILE"][0], phone is not None)).fetchall()
    for r in rows:
        c.execute("insert into find_jobs (case_id, agent_id, identifier_enc, phone_enc, locations) values (%s, %s, %s, %s, %s)",
                  (case_id, r["agent_id"], crypto.encrypt(tenant_id, email.strip().lower()),
                   phone and crypto.encrypt(tenant_id, phone), json.dumps(r["locations"])))
    return len(rows)


def normalise_phone(raw: str) -> str:
    """An Indian mobile number as its 10 digits, or ValueError."""
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("not an Indian mobile number")
    return digits


def case_find(c, case_id) -> dict:
    jobs = c.execute("select j.id, j.action, a.name as agent, j.status, j.error, j.created_at, j.done_at,"
                     " j.file_sha256, j.file_bytes from find_jobs j"
                     " join agents a on a.id = j.agent_id where j.case_id = %s order by j.created_at", (case_id,)).fetchall()
    matches = c.execute("select m.system_id, s.name as system, s.erase_enabled, s.correct_enabled, j.action, m.location, m.id_kind,"
                        " m.matches, m.categories, m.how, m.found_at"
                        " from case_matches m join systems s on s.id = m.system_id join find_jobs j on j.id = m.job_id"
                        " where m.case_id = %s order by j.action, s.name, m.location", (case_id,)).fetchall()
    for m in matches:
        m["categories"] = [CATEGORIES[code][0] for code in m["categories"]]   # labels for the screen
    return {"jobs": jobs, "matches": matches}


def mark_ready(c, tenant_id: str, case_id) -> None:
    """When no task on an open case is left, mark it ready for the DPO and tell them once; reopening a
    task clears it again."""
    open_tasks = c.execute("select 1 from case_tasks where case_id = %s and status = 'open'", (case_id,)).fetchone()
    if open_tasks:
        c.execute("update cases set ready_at = null where id = %s", (case_id,))
        return
    case = c.execute("update cases set ready_at = now() where id = %s and status = 'open' and ready_at is null"
                     " returning kind", (case_id,)).fetchone()
    if not case:
        return
    text = (f"A {case['kind']} request is ready for review: every system has been dealt with.\n"  # no identity
            f"Check the drafted reply and send it: {reminders.WEB_URL}/requests/view/?id={case_id}")
    to = c.execute("select coalesce((select owner_email from duty_owners where duty = 'rights'),"
                   " (select dpo_email from org_settings)) as email").fetchone()["email"]
    if to:
        outbox.enqueue_email(c, tenant_id, to, f"Ready for review: {case['kind']} request", text)
    outbox.enqueue_chat(c, tenant_id, text)


MAX_ERASE = 100   # per location; the agent refuses more, in case the match is wider than one person
MAX_EXPORT = 1000  # per location for access copies; the agent leaves wider matches to a person
FOLLOW_UP = {"erase": ("erasure", MAX_ERASE, "an erasure"), "export": ("access", MAX_EXPORT, "a copy"),
             "correct": ("correction", MAX_ERASE, "a correction")}
SWITCH = {"erase": "s.erase_enabled", "export": "true", "correct": "s.correct_enabled"}   # constants, not input
CORRECTABLE = ("PERSON", "EMAIL_ADDRESS", "IN_MOBILE")
NAME = re.compile(r"[^\d\x00-\x1f\x7f<>{}\[\]\\/;=@\"`|$%^*_~#&+?!:]{1,100}")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def clean_correction(code: str, value: str) -> str:
    """The new value in a safe, normal form, or ValueError. It will be written into the client's database."""
    value = " ".join(value.split())
    if code == "PERSON" and NAME.fullmatch(value) and any(ch.isalpha() for ch in value):
        return value
    if code == "EMAIL_ADDRESS" and len(value) <= 254 and EMAIL.fullmatch(value):
        return value.lower()
    if code == "IN_MOBILE":
        return normalise_phone(value)
    raise ValueError(f"That doesn't look like a valid {CATEGORIES[code][0].lower()}.")


@router.post("/cases/{case_id}/correct")
def approve_correction(case_id: UUID, user: User = Depends(require(OWNER, DPO))):
    """The DPO's approval of the corrections the person asked for (see correction_plan)."""
    return _follow_up(case_id, user, "correct")


@router.post("/cases/{case_id}/erase")
def approve_erasure(case_id: UUID, user: User = Depends(require(OWNER, DPO))):
    """The DPO's approval. Issues erase jobs only for locations where the latest search found the person,
    on systems whose agent has erasure switched on and whose task is still open."""
    return _follow_up(case_id, user, "erase")


@router.post("/cases/{case_id}/export")
def prepare_copy(case_id: UUID, user: User = Depends(require(OWNER, DPO))):
    """Access request: ask each agent for a copy of the records the latest search found, written to the
    client's own export folder. Only counts and the file's fingerprint come back."""
    return _follow_up(case_id, user, "export")


def _follow_up(case_id: UUID, user: User, action: str) -> dict:
    kind, limit, what = FOLLOW_UP[action]
    with tenant_tx(user) as c:
        case = c.execute("select id, kind, requester_enc, phone_enc, corrections_enc from cases"
                         " where id = %s and status = 'open' for update",
                         (case_id,)).fetchone()
        if not case:
            raise HTTPException(404, "no such open case")
        if case["kind"] != kind:
            raise HTTPException(409, f"only {kind} requests can do this")
        if c.execute("select 1 from find_jobs where case_id = %s and action = %s and status in ('pending', 'claimed')",
                     (case_id, action)).fetchone():
            raise HTTPException(409, f"{what} is already waiting for the agent")
        rows, by_hand, changes = _targets(c, case_id, action, limit), [], None
        if action == "erase":
            _add_blank_columns(c, rows)
        if action == "correct":
            if not case["corrections_enc"]:
                raise HTTPException(409, "the person didn't say which details to correct: correct them by hand")
            changes = crypto.decrypt(user.tenant_id, case["corrections_enc"])
            rows, by_hand = _add_set_columns(c, rows, list(json.loads(changes)))
        if not rows:
            raise HTTPException(409, {
                "erase": "nothing the agent can erase: no matches on systems with erasure switched on",
                "export": "nothing to copy: the search found no records on open tasks",
                "correct": "nothing the agent can correct: no matches on databases with correction switched on"
                           + (f" (fix by hand: {', '.join(by_hand)})" if by_hand else "")}[action])
        email = crypto.decrypt(user.tenant_id, case["requester_enc"])
        for r in rows:
            c.execute("insert into find_jobs (case_id, agent_id, action, identifier_enc, phone_enc, changes_enc, locations)"
                      " values (%s, %s, %s, %s, %s, %s, %s)",
                      (case_id, r["agent_id"], action, crypto.encrypt(user.tenant_id, email.strip().lower()),
                       case["phone_enc"], changes and crypto.encrypt(user.tenant_id, changes), json.dumps(r["locations"])))
    return {"jobs": len(rows), "locations": sum(len(r["locations"]) for r in rows)} \
        | ({"by_hand": by_hand} if action == "correct" else {})


def _targets(c, case_id, action: str, limit: int) -> list[dict]:
    """Per agent, the locations where its latest search found the person, on open tasks of systems
    where this action is switched on."""
    return c.execute(
        "select j.agent_id, jsonb_agg(jsonb_build_object('source', s.source, 'location', m.location,"
        " 'kind', m.id_kind, 'expected', m.matches) order by s.source, m.location, m.id_kind) as locations"
        " from case_matches m join find_jobs j on j.id = m.job_id join systems s on s.id = m.system_id"
        " join agents a on a.id = j.agent_id"
        " join case_tasks t on t.case_id = m.case_id and t.system_id = s.id and t.status = 'open'"
        f" where m.case_id = %s and m.matches between 1 and %s and {SWITCH[action]}"
        " and a.revoked_at is null"
        " and j.id = (select id from find_jobs l where l.case_id = m.case_id and l.agent_id = j.agent_id"
        "             and l.action = 'find' and l.status = 'done' order by l.done_at desc limit 1)"
        " group by j.agent_id", (case_id, limit)).fetchall()


def _personal_columns(c, agent_ids) -> dict[tuple, dict[str, set]]:
    """(source, table) -> {column: detector codes the scan found there}, databases only."""
    out: dict[tuple, dict[str, set]] = {}
    for f in c.execute("select s.source, f.location, d.code from findings f join systems s on s.id = f.system_id"
                       " join data_categories d on d.id = f.data_category_id"
                       " where s.agent_id = any(%s) and s.connector in ('postgres', 'mysql')", (agent_ids,)).fetchall():
        tbl, _, col = f["location"].rpartition(".")
        out.setdefault((f["source"], tbl), {}).setdefault(col, set()).add(f["code"])
    return out


def _add_set_columns(c, rows, codes: list[str]) -> tuple[list[dict], list[str]]:
    """Give each matched table the column to change for each kind of detail asked ('set'). One location
    per table (the first). A system with a table holding two columns of one kind is left for a person."""
    personal, by_hand, kept = _personal_columns(c, [r["agent_id"] for r in rows]), [], []
    for r in rows:
        locs, seen, unclear = [], set(), set()
        for loc in r["locations"]:
            table = loc["location"].rpartition(".")[0]
            if (loc["source"], table) in seen:
                continue
            seen.add((loc["source"], table))
            cols = personal.get((loc["source"], table), {})
            sets = []
            for code in codes:
                hits = sorted(col for col, found in cols.items() if code in found)
                if len(hits) > 1:
                    unclear.add(loc["source"])
                elif hits:
                    sets.append({"column": hits[0], "category": code})
            if sets:
                locs.append(loc | {"set": sets})
        by_hand += sorted(unclear)
        if locs := [x for x in locs if x["source"] not in unclear]:
            kept.append(r | {"locations": locs})
    return kept, by_hand


def correction_plan(c, tenant_id: str, case_id) -> dict:
    """What the agent would change if the DPO approved now: table and column per detail. No values."""
    case = c.execute("select corrections_enc from cases where id = %s and status = 'open'", (case_id,)).fetchone()
    if not case or not case["corrections_enc"]:
        return {"changes": [], "by_hand": []}
    codes = list(json.loads(crypto.decrypt(tenant_id, case["corrections_enc"])))
    rows, by_hand = _add_set_columns(c, _targets(c, case_id, "correct", MAX_ERASE), codes)
    return {"changes": [{"source": x["source"], "table": x["location"].rpartition(".")[0], "column": s["column"],
                         "what": CATEGORIES[s["category"]][0]} for r in rows for x in r["locations"] for s in x["set"]],
            "by_hand": by_hand}


def _add_blank_columns(c, rows) -> None:
    """For each database location, the columns of the same table where the agent found personal data.
    If the rows can't be deleted (other rows depend on them), the agent blanks these instead (D75)."""
    personal: dict[tuple, set] = {}
    for f in c.execute("select s.source, f.location from findings f join systems s on s.id = f.system_id"
                       " where s.agent_id = any(%s) and s.connector in ('postgres', 'mysql')",
                       ([r["agent_id"] for r in rows],)).fetchall():
        tbl, _, col = f["location"].rpartition(".")
        personal.setdefault((f["source"], tbl), set()).add(col)
    for r in rows:
        for loc in r["locations"]:
            if cols := personal.get((loc["source"], loc["location"].rpartition(".")[0])):
                loc["blank"] = sorted(cols)


@router.post("/cases/{case_id}/find")
def find_again(case_id: UUID, user: User = Depends(require(OWNER, DPO))):
    """Search again (e.g. after connecting a new system). Earlier unfinished jobs expire."""
    with tenant_tx(user) as c:
        return {"jobs": _search_again(c, user, case_id)}


class PhoneIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: Annotated[str, Field(max_length=20)]


@router.post("/cases/{case_id}/phone")
def add_phone(case_id: UUID, body: PhoneIn, user: User = Depends(require(OWNER, DPO))):
    """Also match the requester by mobile number. The person adding it vouches for it: the email code
    proves only the email, so check the person's identity before adding their phone."""
    try:
        phone = normalise_phone(body.phone)
    except ValueError as e:
        raise HTTPException(422, str(e))
    with tenant_tx(user) as c:
        if not c.execute("update cases set phone_enc = %s where id = %s and status = 'open'"
                         " and kind in ('access', 'correction', 'erasure') returning id",
                         (crypto.encrypt(user.tenant_id, phone), case_id)).fetchone():
            raise HTTPException(404, "no such open access, correction or erasure case")
        return {"jobs": _search_again(c, user, case_id)}


def _search_again(c, user: User, case_id) -> int:
    case = c.execute("select id, requester_enc, phone_enc from cases where id = %s and status = 'open'", (case_id,)).fetchone()
    if not case:
        raise HTTPException(404, "no such open case")
    c.execute("update find_jobs set status = 'expired', identifier_enc = null, phone_enc = null"
              " where case_id = %s and action = 'find' and status in ('pending', 'claimed')", (case_id,))
    phone = crypto.decrypt(user.tenant_id, case["phone_enc"]) if case["phone_enc"] else None
    return enqueue_jobs(c, user.tenant_id, case_id, crypto.decrypt(user.tenant_id, case["requester_enc"]), phone)


# ---- agent endpoints (signed) -----------------------------------------------------------

@router.post("/agent/v1/jobs/claim")
async def claim(request: Request):
    body = await request.body()
    agent = await run_in_threadpool(_verify, request, body)
    return await run_in_threadpool(_claim, agent)


def _claim(agent: User) -> list[dict]:
    agent_id = agent.sub.removeprefix("agent:")
    with tenant_tx(agent) as c:
        c.execute("update find_jobs set status = 'expired', identifier_enc = null, phone_enc = null, changes_enc = null"
                  " where agent_id = %s and status in ('pending', 'claimed') and expires_at < now()", (agent_id,))
        rows = c.execute(
            "update find_jobs set status = 'claimed', claimed_at = now() where agent_id = %s and ("
            f" status = 'pending' or (status = 'claimed' and claimed_at < now() - interval '{CLAIM_TIMEOUT}'))"
            " returning id, action, identifier_enc, phone_enc, changes_enc, locations", (agent_id,)).fetchall()
    return [{"id": r["id"], "action": r["action"], "email": crypto.decrypt(agent.tenant_id, r["identifier_enc"]),
             **({"phone": crypto.decrypt(agent.tenant_id, r["phone_enc"])} if r["phone_enc"] else {}),
             **({"changes": json.loads(crypto.decrypt(agent.tenant_id, r["changes_enc"]))} if r["changes_enc"] else {}),
             "locations": r["locations"]} for r in rows]


class MatchIn(Strict):
    source: Annotated[str, Field(min_length=1, max_length=200)]
    location: Annotated[str, Field(min_length=1, max_length=500)]
    kind: Literal["email", "phone"] = "email"   # which identifier matched here
    how: Literal["deleted", "anonymised"] | None = None   # erase jobs only
    count: Annotated[int, Field(ge=0, le=100_000_000)]
    categories: Annotated[list[Category], Field(max_length=len(CATEGORIES))] = []   # kinds of data with the person

    @field_validator("location")
    @classmethod
    def no_values(cls, v):
        if VALUE_SHAPED.search(v):
            raise ValueError("location looks like it contains a personal data value")
        return v


class FileIn(Strict):   # an access copy or correction receipt stays on the client's server; only its fingerprint comes here
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    bytes: Annotated[int, Field(ge=1, le=10_000_000_000)]


class ResultIn(Strict):
    matches: Annotated[list[MatchIn], Field(max_length=5000)]
    error: Annotated[str, Field(max_length=200)] | None = None
    file: FileIn | None = None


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
        job = c.execute("select id, case_id, action, locations from find_jobs where id = %s and agent_id = %s"
                        " and status = 'claimed' for update", (job_id, agent_id)).fetchone()
        if not job:
            raise HTTPException(409, "no claimed job with that id for this agent")
        if res.file and job["action"] not in ("export", "correct"):
            raise HTTPException(422, "only an access copy or a correction receipt is a file")
        asked = {_key(loc["source"], loc) for loc in job["locations"]}
        systems = {r["source"]: r["id"] for r in c.execute(
            "select id, source from systems where agent_id = %s", (agent_id,)).fetchall()}
        for m in res.matches:
            if (m.source, m.location, m.kind) not in asked:   # answers only what was asked
                raise HTTPException(422, "match for a location that was not in the job")
            if m.how and job["action"] != "erase":
                raise HTTPException(422, "only an erasure says how it erased")
            c.execute("insert into case_matches (case_id, job_id, system_id, location, id_kind, matches, categories, how)"
                      " values (%s, %s, %s, %s, %s, %s, %s, %s)",
                      (job["case_id"], job_id, systems[m.source], m.location, m.kind, m.count, sorted(set(m.categories)),
                       m.how))
        c.execute("update find_jobs set status = 'done', done_at = now(), identifier_enc = null, phone_enc = null,"
                  " changes_enc = null, error = %s,"
                  " file_sha256 = %s, file_bytes = %s where id = %s",
                  (res.error, res.file and res.file.sha256, res.file and res.file.bytes, job_id))
        job["file"] = res.file
        job["kinds"] = {(m.source, m.location, m.kind): m.categories for m in res.matches}
        job["hows"] = {(m.source, m.location, m.kind): m.how for m in res.matches}
        _settle_tasks(c, agent_id, job, {(m.source, m.location, m.kind): m.count for m in res.matches}, systems)
        mark_ready(c, agent.tenant_id, job["case_id"])
    return {"matches": len(res.matches)}


def _key(source: str, loc: dict) -> tuple:
    return source, loc["location"], loc.get("kind", "email")


def _settle_tasks(c, agent_id: str, job: dict, got: dict, systems: dict) -> None:
    """Close or annotate each system's open task from what the agent reported. A location the agent
    didn't answer (its error) leaves the task open for a person."""
    by_source: dict[str, list] = {}
    for loc in job["locations"]:
        by_source.setdefault(loc["source"], []).append(loc)
    for source, locs in by_source.items():
        answered = [(x, got[_key(source, x)]) for x in locs if _key(source, x) in got]
        where = ", ".join(f"{x['location']} ({n}{', by phone' if x.get('kind') == 'phone' else ''})"
                          for x, n in answered if n)
        total = sum(n for _, n in answered)
        finished = len(answered) == len(locs)
        if job["action"] == "find":
            if finished and total == 0:
                status, note = "not_found", f"Searched {len(locs)} places automatically: this person was not found."
            elif total:
                kinds = sorted({CATEGORIES[k][0] for x, n in answered if n for k in job["kinds"].get(_key(source, x), [])})
                status, note = "open", (f"Found {total} records automatically in: {where}."
                                        + (f" Data held with them: {', '.join(kinds)}." if kinds else ""))
            else:
                status, note = "open", "The automatic search could not finish here: please check by hand."
        elif job["action"] == "export":
            if finished and job["file"] and all(n == x["expected"] for x, n in answered):
                status, note = "done", (f"Copied {total} records automatically from: {where}, into access-{job['id']}.json"
                                        f" in the agent's export folder (SHA-256 {job['file'].sha256[:12]}…).")
            else:
                status, note = "open", ("The copy could not be prepared here (the records changed since the search,"
                                        " or the agent hit an error): please collect them by hand.")
        elif job["action"] == "correct":
            if finished and job["file"] and all(n == x["expected"] for x, n in answered):
                cols = ", ".join(sorted({f"{x['location'].rpartition('.')[0]}.{s['column']}" for x in locs for s in x["set"]}))
                status, note = "done", (f"Corrected {total} records automatically ({cols}). The old values are in"
                                        f" correction-{job['id']}.json in the agent's export folder"
                                        f" (SHA-256 {job['file'].sha256[:12]}…).")
            else:
                status, note = "open", ("The automatic correction did not finish here (the records changed since the"
                                        " search, or the agent hit an error): please check by hand.")
        else:
            blanked = [x for x, _ in answered if job["hows"].get(_key(source, x)) == "anonymised"]
            if finished and all(n == x["expected"] for x, n in answered) and blanked:
                cols = sorted({col for x in blanked for col in x.get("blank", [])})
                status, note = "open", (f"Erased {total} records automatically in: {where}. Some couldn't be deleted"
                                        f" because other records depend on them, so their personal fields were blanked"
                                        f" ({', '.join(cols)}). Check the rest of those rows by hand, then mark done.")
            elif finished and all(n == x["expected"] for x, n in answered):
                status, note = "done", f"Erased {total} records automatically in: {where}."
            else:
                status, note = "open", ("The automatic erasure did not finish here (the records changed since the"
                                        " search, or the agent hit an error): please check by hand.")
        c.execute("update case_tasks set status = %s, note = %s,"
                  " done_by = case when %s = 'open' then null else %s end,"
                  " done_at = case when %s = 'open' then null else now() end"
                  " where case_id = %s and system_id = %s and status = 'open'",
                  (status, note, status, f"agent:{agent_id}", status, job["case_id"], systems[source]))
