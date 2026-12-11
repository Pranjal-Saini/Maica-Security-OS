"""Rights and grievance portal (DPDP s.11-14; GDPR Art. 15-22).

Intake on the hosted portal -> email code proves the requester controls the address -> one task
per system holding personal data -> staff close tasks -> DPO completes with a response -> response pack.
"""
import json
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import crypto, find, outbox, reminders
from .agents import CATEGORIES
from .auth import ANALYST, AUDITOR, DPO, OWNER, SYSTEM_OWNER, User, require
from .db import tenant_tx
from .public import rate_limit, site_ctx

router = APIRouter(tags=["rights"])
# Internal target. GDPR allows one month; DPDP Rule 14 sets a 90-day outer limit (needs legal check).
SLA_DAYS = 30
CODE_TTL = timedelta(minutes=30)
MAX_CODE_ATTEMPTS = 5
TASK_KINDS = {"access", "correction", "erasure"}  # these need every system checked
STATIC = Path(__file__).parent / "static"


# ---- public intake ----------------------------------------------------------------------

class RequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["access", "correction", "erasure", "nomination", "grievance"]
    email: Annotated[str, Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]  # the code proves it
    details: Annotated[str, Field(max_length=5000)] = ""
    # Correction requests: which detail is wrong and its right value (D78). Checked and normalised here.
    corrections: dict[Literal[find.CORRECTABLE], Annotated[str, Field(max_length=254)]] = {}

    @model_validator(mode="after")
    def clean(self):
        if self.corrections and self.kind != "correction":
            raise ValueError("corrections only go with a correction request")
        self.corrections = {k: find.clean_correction(k, v) for k, v in self.corrections.items() if v.strip()}
        return self


def _new_code(tenant_id: str, case_id) -> tuple[str, bytes]:
    code = f"{secrets.randbelow(10**6):06d}"
    return code, crypto.lookup_hash(tenant_id, f"{case_id}:{code}")


@router.post("/public/{site_key}/requests", status_code=201, tags=["public"])
def submit(site_key: UUID, body: RequestIn, request: Request):
    rate_limit(request, "request", 5, 3600)  # also caps verification emails per address owner
    site = site_ctx(site_key, request)
    email = body.email.lower()
    status_token = secrets.token_urlsafe(24)
    with tenant_tx(site.user) as c:
        case_id = c.execute(
            "insert into cases (kind, requester_hash, requester_enc, details_enc, site_id, status_token_hash,"
            " corrections_enc) values (%s, %s, %s, %s, %s, %s, %s) returning id",
            (body.kind, crypto.lookup_hash(site.tenant_id, email), crypto.encrypt(site.tenant_id, email),
             crypto.encrypt(site.tenant_id, body.details) if body.details else None, site.id,
             crypto.token_hash(status_token),
             crypto.encrypt(site.tenant_id, json.dumps(body.corrections)) if body.corrections else None)).fetchone()["id"]
        code, code_hash = _new_code(site.tenant_id, case_id)
        c.execute("update cases set code_hash = %s, code_expires_at = now() + %s where id = %s",
                  (code_hash, CODE_TTL, case_id))
        outbox.enqueue_email(c, site.tenant_id, email, "Confirm your privacy request",
                             f"Your confirmation code is {code}. It expires in 30 minutes.\n"
                             f"If you did not make this request, ignore this email.")
    return {"case_id": case_id, "status_token": status_token}


class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Annotated[str, Field(pattern=r"^\d{6}$")]


@router.post("/public/{site_key}/requests/{case_id}/verify", tags=["public"])
def verify(site_key: UUID, case_id: UUID, body: VerifyIn, request: Request):
    rate_limit(request, "verify", 20, 3600)
    site = site_ctx(site_key, request)
    with tenant_tx(site.user) as c:
        case = c.execute("select * from cases where id = %s and status = 'unverified' for update", (case_id,)).fetchone()
        if not case:
            raise HTTPException(404, "no pending request")
        if case["code_attempts"] >= MAX_CODE_ATTEMPTS or case["code_expires_at"] is None:
            raise HTTPException(410, "too many attempts; submit a new request")
        ok = crypto.lookup_hash(site.tenant_id, f"{case_id}:{body.code}") == bytes(case["code_hash"])
        expired = c.execute("select now() > %s as x", (case["code_expires_at"],)).fetchone()["x"]
        if not ok or expired:
            c.execute("update cases set code_attempts = code_attempts + 1 where id = %s", (case_id,))
            raise_after = HTTPException(410 if expired else 400, "code expired" if expired else "wrong code")
        else:
            raise_after = None
            _open_case(c, site.tenant_id, case)
    if raise_after:  # raised outside the block so the failed attempt is committed
        raise raise_after
    return {"status": "open"}


def _open_case(c, tenant_id: str, case: dict):
    c.execute("update cases set status = 'open', verified_at = now(), due_at = now() + %s, code_hash = null,"
              " code_expires_at = null where id = %s", (timedelta(days=SLA_DAYS), case["id"]))
    systems = []
    if case["kind"] in TASK_KINDS:
        systems = c.execute(
            "select id, name, owner_email from systems s where exists (select 1 from findings f where f.system_id = s.id)"
            " or exists (select 1 from processing_activities pa where pa.system_id = s.id) order by name").fetchall()
        for s in systems:
            c.execute("insert into case_tasks (case_id, system_id) values (%s, %s)", (case["id"], s["id"]))
        find.enqueue_jobs(c, tenant_id, case["id"], crypto.decrypt(tenant_id, case["requester_enc"]))
    due = c.execute("select due_at from cases where id = %s", (case["id"],)).fetchone()["due_at"]
    outbox.enqueue_chat(c, tenant_id, f"New {case['kind']} request verified, due {due:%d %b %Y}.\n"  # no identity
                                      f"Open it: {reminders.WEB_URL}/requests/view/?id={case['id']}")
    outbox.enqueue_event(c, tenant_id, "rights_request.verified", {
        "case_id": case["id"], "kind": case["kind"], "requester": crypto.decrypt(tenant_id, case["requester_enc"]),
        "due_at": due, "systems": [{"id": s["id"], "name": s["name"]} for s in systems]})


@router.get("/public/{site_key}/requests/{case_id}", tags=["public"])
def public_status(site_key: UUID, case_id: UUID, token: str, request: Request):
    rate_limit(request, "status", 60, 60)
    site = site_ctx(site_key, request)
    with tenant_tx(site.user) as c:
        case = c.execute("select kind, status, created_at, due_at, closed_at, response_enc, status_token_hash"
                         " from cases where id = %s", (case_id,)).fetchone()
    if not case or crypto.token_hash(token) != bytes(case["status_token_hash"]):
        raise HTTPException(404, "not found")
    response = crypto.decrypt(site.tenant_id, case["response_enc"]) if case["response_enc"] else None
    return {k: case[k] for k in ("kind", "status", "created_at", "due_at", "closed_at")} | {"response": response}


@router.get("/portal/{site_key}", include_in_schema=False)
def portal(site_key: UUID):
    """Hosted rights and grievance portal. Static page; it calls the public endpoints above."""
    return FileResponse(STATIC / "portal.html", headers={
        "content-security-policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
        "referrer-policy": "no-referrer"})


# ---- staff ------------------------------------------------------------------------------

def _view(user: User, case: dict, tasks=None) -> dict:
    email = crypto.decrypt(user.tenant_id, case["requester_enc"])
    full = bool(user.roles & {OWNER, DPO})  # Analysts and others see masked identity
    out = {k: case[k] for k in ("id", "kind", "status", "created_at", "verified_at", "due_at", "closed_at", "ready_at")}
    out["requester"] = email if full else crypto.mask_email(email)
    if case.get("phone_enc"):
        phone = crypto.decrypt(user.tenant_id, case["phone_enc"])
        out["phone"] = phone if full else "******" + phone[-4:]
    if full:
        out["details"] = crypto.decrypt(user.tenant_id, case["details_enc"]) if case["details_enc"] else ""
        out["response"] = crypto.decrypt(user.tenant_id, case["response_enc"]) if case["response_enc"] else None
    if case.get("corrections_enc"):   # the details to correct; only Owner and DPO see the new values
        asked = json.loads(crypto.decrypt(user.tenant_id, case["corrections_enc"]))
        out["corrections"] = [{"what": CATEGORIES[k][0], "value": v if full else None} for k, v in asked.items()]
    out["overdue"] = case["overdue"]
    if tasks is not None:
        out["tasks"] = tasks
    return out


CASE_SQL = "select *, (status = 'open' and due_at < now()) as overdue from cases"
STAFF = (OWNER, DPO, ANALYST, SYSTEM_OWNER)


@router.get("/cases")
def list_cases(status: str | None = None, user: User = Depends(require(*STAFF, AUDITOR))):
    with tenant_tx(user) as c:
        rows = c.execute(CASE_SQL + " where status <> 'unverified' and (%s::text is null or status = %s)"  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
                         " order by due_at nulls last", (status, status)).fetchall()
    return [_view(user, r) for r in rows]


def _tasks(c, case_id):
    return c.execute("select t.id, t.system_id, s.name as system, s.owner_email, t.status, t.note, t.done_by, t.done_at"
                     " from case_tasks t join systems s on s.id = t.system_id where case_id = %s order by s.name",
                     (case_id,)).fetchall()


@router.get("/cases/{case_id}")
def get_case(case_id: UUID, user: User = Depends(require(*STAFF, AUDITOR))):
    with tenant_tx(user) as c:
        case = c.execute(CASE_SQL + " where id = %s", (case_id,)).fetchone()  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        if not case:
            raise HTTPException(404, "not found")
        tasks = _tasks(c, case_id)
        plan = find.correction_plan(c, user.tenant_id, case_id) if case["kind"] == "correction" else None
        return {**_view(user, case, tasks), "find": find.case_find(c, case_id), "draft": _draft(case["kind"], tasks),
                "correction_plan": plan}


def _draft(kind: str, tasks: list[dict]) -> str:
    """A starting point for the reply, built from what happened in each system. Wording needs legal review."""
    lines = [f"We have completed your {kind} request. Here is what we did in each of our systems:", ""]
    for t in tasks:
        if t["status"] == "not_found":
            what = "no records about you were found"
        elif t["status"] == "done":
            what = {"erasure": "your records were erased", "correction": "your records were corrected",
                    "access": "your records are included in the copy we are sending you"}.get(kind, "done")
        else:
            what = "still being checked"
        lines.append(f"- {t['system']}: {what}")
    lines += ["", "If you have questions or are not satisfied, reply to this email or contact our grievance officer."]
    return "\n".join(lines)


class TaskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "done", "not_found"]
    note: Annotated[str, Field(max_length=2000)] = ""


@router.patch("/cases/{case_id}/tasks/{task_id}")
def update_task(case_id: UUID, task_id: UUID, body: TaskIn, user: User = Depends(require(*STAFF))):
    with tenant_tx(user) as c:
        row = c.execute(
            "update case_tasks t set status = %s, note = %s, done_by = %s,"
            " done_at = case when %s = 'open' then null else now() end"
            " from cases k where t.id = %s and t.case_id = %s and k.id = t.case_id and k.status = 'open' returning t.*",
            (body.status, body.note, user.sub, body.status, task_id, case_id)).fetchone()
        if row:
            find.mark_ready(c, user.tenant_id, case_id)
    if not row:
        raise HTTPException(404, "no such task on an open case")
    return row


class CloseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["completed", "rejected"]
    response: Annotated[str, Field(min_length=1, max_length=20_000)]


@router.post("/cases/{case_id}/close")
def close_case(case_id: UUID, body: CloseIn, user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        case = c.execute("select * from cases where id = %s and status = 'open' for update", (case_id,)).fetchone()
        if not case:
            raise HTTPException(404, "no open case")
        if body.status == "completed" and c.execute(
                "select 1 from case_tasks where case_id = %s and status = 'open'", (case_id,)).fetchone():
            raise HTTPException(409, "close every system task first")
        c.execute("update cases set status = %s, closed_at = now(), response_enc = %s where id = %s",
                  (body.status, crypto.encrypt(user.tenant_id, body.response), case_id))
        email = crypto.decrypt(user.tenant_id, case["requester_enc"])
        outbox.enqueue_email(c, user.tenant_id, email, f"Your privacy request has been {body.status}", body.response)
        if body.status == "completed":
            outbox.enqueue_event(c, user.tenant_id, "rights_request.completed",
                                 {"case_id": case_id, "kind": case["kind"], "requester": email})
    return {"status": body.status}


@router.get("/cases/{case_id}/response-pack")
def response_pack(case_id: UUID, user: User = Depends(require(OWNER, DPO, AUDITOR))):
    """Evidence for one request: the case, every system task, and its timeline from the audit chain."""
    with tenant_tx(user) as c:
        case = c.execute(CASE_SQL + " where id = %s", (case_id,)).fetchone()  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        if not case:
            raise HTTPException(404, "not found")
        tasks = _tasks(c, case_id)
        timeline = c.execute(
            "select id, entry from audit_log where (entry::jsonb->'row'->>'id' = %s and entry::jsonb->>'table' = 'cases')"
            " or entry::jsonb->'row'->>'case_id' = %s order by id", (str(case_id), str(case_id))).fetchall()
        c.execute("select log_event('EXPORT', %s::jsonb)", (json.dumps({"report": "response_pack", "case_id": str(case_id)}),))
    events = []
    for t in timeline:
        e = json.loads(t["entry"])
        events.append({"audit_id": t["id"], "at": e["at"], "op": e["op"], "table": e["table"], "actor": e["actor"],
                       "status": e["row"].get("status")})
    return {"case": _view(user, case, tasks), "timeline": events}
