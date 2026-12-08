"""Breach register (DPDP s.8(6), Rule 7; GDPR Art. 33-34).

The Board's detailed report is due 72 hours after the tenant becomes aware (aware_at). Affected
systems link the breach to the data map, so affected data categories come for free. Notice and
report drafts follow Rule 7's headings from memory: legal review before use.
"""
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field

from . import outbox, reminders
from .auth import ANALYST, DPO, OWNER, ROLES, SYSTEM_OWNER, User, require
from .db import tenant_tx

router = APIRouter(tags=["breaches"])
BOARD_DEADLINE = timedelta(hours=72)
STAFF = (OWNER, DPO, ANALYST, SYSTEM_OWNER)

# (id, step, timestamp column it sets). Order is the order to work through in the panic moment.
CHECKLIST = [
    ("contain", "Contain it: stop the leak, revoke access, isolate affected systems", None),
    ("assess", "Assess which data and which people are affected (see affected systems and categories)", None),
    ("intimate_board", "Inform the Data Protection Board without delay (short intimation)", "board_intimated_at"),
    ("notify_people", "Tell affected people without delay, in plain language", "people_notified_at"),
    ("report_board", "Send the detailed report to the Board within 72 hours of becoming aware", "board_reported_at"),
    ("cert_in", "If it is a cyber security incident, check CERT-In reporting (short deadline; confirm applicability)", None),
    ("review", "Post-incident review: root cause, fixes and lessons recorded", None),
]
STEP_COLUMN = {i: col for i, _, col in CHECKLIST}

BREACH_SQL = ("select b.*, b.aware_at + interval '72 hours' as board_due_at,"
              " (b.board_reported_at is null and now() > b.aware_at + interval '72 hours') as overdue,"
              " extract(epoch from (b.aware_at + interval '72 hours' - now())) / 3600 as hours_left from breaches b")


def _shape(row: dict) -> dict:
    row["hours_left"] = None if row["board_reported_at"] else round(float(row["hours_left"]), 1)
    row["checklist"] = [{"id": i, "step": text, "done": i in row["checklist"], **row["checklist"].get(i, {})}
                        for i, text, _ in CHECKLIST]
    return row


class BreachIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, Field(min_length=1, max_length=200)]
    description: Annotated[str, Field(max_length=10_000)] = ""
    severity: Literal["low", "medium", "high"] = "medium"
    is_drill: bool = False
    aware_at: datetime | None = None
    system_ids: list[UUID] = []


def _alert_opened(c, tenant_id: str, breach_id, body: BreachIn):
    """Tell the breach duty owner (email) and the alert channels (chat) at once: the 72-hour clock is running."""
    drill = "[DRILL] " if body.is_drill else ""
    subject = f"{drill}Breach reported: {body.title} ({body.severity})"
    text = (f"{subject}\nThe 72-hour Board report clock has started.\n"
            f"Open it: {reminders.WEB_URL}/breaches/view/?id={breach_id}")
    owner = c.execute("select owner_email from duty_owners where duty = 'breach'").fetchone()
    if owner:
        c.execute("insert into reminders (kind, subject_id, sent_to) values ('breach_opened', %s, %s)",
                  (breach_id, owner["owner_email"]))
        outbox.enqueue_email(c, tenant_id, owner["owner_email"], subject,
                             text + "\n\nYou get this because you own the breach duty in Security OS.")
    outbox.enqueue_chat(c, tenant_id, text)


@router.post("/breaches", status_code=201)
def create_breach(body: BreachIn, user: User = Depends(require(*STAFF))):
    """Anyone on staff can open a breach record: speed matters more than polish here."""
    if body.aware_at and body.aware_at > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise HTTPException(422, "aware_at cannot be in the future")
    with tenant_tx(user) as c:
        b = c.execute("insert into breaches (title, description, severity, is_drill, aware_at, created_by)"
                      " values (%s, %s, %s, %s, coalesce(%s, now()), %s) returning id",
                      (body.title, body.description, body.severity, body.is_drill, body.aware_at, user.sub)).fetchone()
        for sid in body.system_ids:
            c.execute("insert into breach_systems (breach_id, system_id) values (%s, %s)", (b["id"], sid))
        _alert_opened(c, user.tenant_id, b["id"], body)
        return _detail(c, b["id"])


@router.get("/breaches")
def list_breaches(user: User = Depends(require(*ROLES))):
    with tenant_tx(user) as c:
        return [_shape(r) for r in c.execute(BREACH_SQL + " order by b.status = 'closed', b.aware_at desc").fetchall()]  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query


def _detail(c, breach_id) -> dict:
    row = c.execute(BREACH_SQL + " where b.id = %s", (breach_id,)).fetchone()  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
    if not row:
        raise HTTPException(404, "not found")
    row = _shape(row)
    row["systems"] = c.execute("select s.id, s.name, s.kind, s.country from breach_systems bs join systems s"
                               " on s.id = bs.system_id where bs.breach_id = %s order by s.name", (breach_id,)).fetchall()
    # Affected categories: what agents found in those systems plus what is declared there.
    row["categories"] = c.execute(
        "select d.name, d.sensitivity, d.children from data_categories d where d.id in ("
        " select f.data_category_id from findings f join breach_systems bs on bs.system_id = f.system_id"
        "  where bs.breach_id = %s union"
        " select pa.data_category_id from processing_activities pa join breach_systems bs on bs.system_id = pa.system_id"
        "  where bs.breach_id = %s) order by d.sensitivity = 'high' desc, d.name", (breach_id, breach_id)).fetchall()
    return row


@router.get("/breaches/{breach_id}")
def get_breach(breach_id: UUID, user: User = Depends(require(*ROLES))):
    with tenant_tx(user) as c:
        return _detail(c, breach_id)


class BreachPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    description: Annotated[str, Field(max_length=10_000)] | None = None
    severity: Literal["low", "medium", "high"] | None = None
    status: Literal["open", "contained", "closed"] | None = None
    affected_count: Annotated[int, Field(ge=0)] | None = None
    cause: Annotated[str, Field(max_length=10_000)] | None = None
    measures: Annotated[str, Field(max_length=10_000)] | None = None
    system_ids: list[UUID] | None = None


@router.patch("/breaches/{breach_id}")
def update_breach(breach_id: UUID, body: BreachPatch, user: User = Depends(require(OWNER, DPO))):
    d = body.model_dump(exclude_unset=True)
    systems = d.pop("system_ids", None)
    with tenant_tx(user) as c:
        if not c.execute("select 1 from breaches where id = %s", (breach_id,)).fetchone():
            raise HTTPException(404, "not found")
        if d:
            if "status" in d:
                d["closed_at"] = datetime.now(timezone.utc) if d["status"] == "closed" else None
            sets = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in d)
            c.execute(sql.SQL("update breaches set {} where id = %s").format(sets), [*d.values(), breach_id])  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        if systems is not None:
            c.execute("delete from breach_systems where breach_id = %s and not (system_id = any(%s))", (breach_id, systems))
            for sid in systems:
                c.execute("insert into breach_systems (breach_id, system_id) values (%s, %s) on conflict do nothing",
                          (breach_id, sid))
        return _detail(c, breach_id)


class StepIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    done: bool


@router.post("/breaches/{breach_id}/checklist/{step}")
def mark_step(breach_id: UUID, step: str, body: StepIn, user: User = Depends(require(*STAFF))):
    if step not in STEP_COLUMN:
        raise HTTPException(404, "unknown step")
    col = STEP_COLUMN[step]
    with tenant_tx(user) as c:
        ts = sql.SQL("")
        if body.done:
            if col:
                ts = sql.SQL(", {0} = coalesce({0}, now())").format(sql.Identifier(col))
            q = sql.SQL("update breaches set checklist = checklist || jsonb_build_object(%s::text, jsonb_build_object("
                        "'at', now(), 'by', %s::text)){} where id = %s returning id").format(ts)
            params = (step, user.sub, breach_id)
        else:
            if col:
                ts = sql.SQL(", {} = null").format(sql.Identifier(col))
            q = sql.SQL("update breaches set checklist = checklist - %s::text{} where id = %s returning id").format(ts)
            params = (step, breach_id)
        if c.execute(q, params).fetchone() is None:
            raise HTTPException(404, "not found")
        return _detail(c, breach_id)


@router.get("/breaches/{breach_id}/templates")
def templates(breach_id: UUID, user: User = Depends(require(OWNER, DPO))):
    """Drafts for the notice to affected people and the detailed Board report. Legal review required."""
    with tenant_tx(user) as c:
        b = _detail(c, breach_id)
        org = c.execute("select name from tenants").fetchone()["name"]
    cats = ", ".join(x["name"] for x in b["categories"]) or "[data categories]"
    systems = ", ".join(x["name"] for x in b["systems"]) or "[systems]"
    when = b["aware_at"].strftime("%d %b %Y %H:%M %Z")
    count = b["affected_count"] if b["affected_count"] is not None else "[number]"
    measures = b["measures"] or "[steps taken to contain the breach and reduce harm]"
    drill = "DRILL - NOT A REAL INCIDENT\n\n" if b["is_drill"] else ""
    people = f"""{drill}Subject: Important information about your personal data

{org} discovered a personal data breach on {when}.

What happened: {b['description'] or '[plain description of the breach: nature, extent, timing, location]'}
What data was involved: {cats}.
What it could mean for you: [likely consequences for you].
What we have done: {measures}
What you can do: [safety steps, e.g. change passwords, watch for suspicious calls or messages, never share OTPs].
Who to contact: [DPO or contact person, email and phone].
"""
    board = f"""{drill}Detailed report of personal data breach to the Data Protection Board of India

Data Fiduciary: {org}
Became aware: {when}
Report due by: {b['board_due_at'].strftime('%d %b %Y %H:%M %Z')}
Severity (internal): {b['severity']}

1. Facts, circumstances and reasons: {b['description'] or '[...]'}
   Cause: {b['cause'] or '[root cause, if known]'}
2. Systems affected: {systems}
3. Personal data affected: {cats}
4. Number of people affected (estimate): {count}
5. Measures taken to mitigate risk: {measures}
6. Findings about the person(s) who caused the breach: [...]
7. Remedial measures to prevent recurrence: [...]
8. Intimations to affected people: {b['people_notified_at'].strftime('%d %b %Y %H:%M %Z') if b['people_notified_at'] else '[not yet sent]'}
"""
    return {"people_notice": people, "board_report": board,
            "note": "Drafts from memory of DPDP Rule 7 headings; have legal review them before sending."}
