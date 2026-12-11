"""Security alerts as breach candidates (DPDP s.8(6), Rule 7; GDPR Art. 33). Duty map: Breach response.

The client's security tools post alerts here with an API key of role 'alert_sender', which can do
nothing else. A DPO or Owner then decides: open a breach record (its 72-hour clock starts when the
alert arrived, so slow triage can't hide time) or dismiss it with a reason, which stays as evidence.
"""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import crypto, outbox, reminders
from .auth import ALERT_SENDER, ANALYST, AUDITOR, DPO, OWNER, SYSTEM_OWNER, User, require
from .breach import BreachIn, _alert_opened, _detail
from .db import tenant_tx

router = APIRouter(tags=["breaches"])
NOTIFY_PER_HOUR = 20   # ponytail: a flooding tool stops pinging people after 20 alerts an hour; per-source limits if needed


class AlertIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Annotated[str, Field(min_length=1, max_length=100)]           # e.g. "Wazuh", "GuardDuty"
    title: Annotated[str, Field(min_length=1, max_length=200)]
    severity: Literal["low", "medium", "high"] = "medium"
    details: Annotated[str, Field(max_length=10_000)] = ""
    external_id: Annotated[str, Field(min_length=1, max_length=200)] | None = None   # the tool's own id: repeats are ignored
    occurred_at: datetime | None = None


@router.post("/alerts", status_code=201)
def receive(body: AlertIn, user: User = Depends(require(ALERT_SENDER, OWNER, DPO, ANALYST))):
    with tenant_tx(user) as c:
        row = c.execute(
            "insert into security_alerts (source, external_id, title, severity, details_enc, occurred_at)"
            " values (%s, %s, %s, %s, %s, %s) on conflict (tenant_id, source, external_id) do nothing returning id",
            (body.source, body.external_id, body.title, body.severity,
             crypto.encrypt(user.tenant_id, body.details) if body.details else None, body.occurred_at)).fetchone()
        if not row:
            old = c.execute("select id from security_alerts where source = %s and external_id = %s",
                            (body.source, body.external_id)).fetchone()
            return {"id": old["id"], "duplicate": True}
        recent = c.execute("select count(*) as n from security_alerts where received_at > now() - interval '1 hour'"
                           ).fetchone()["n"]
        if recent <= NOTIFY_PER_HOUR:
            text = (f"Security alert from {body.source} ({body.severity}): {body.title}\n"
                    f"Decide whether it's a breach. If it is, its 72-hour clock runs from now.\n"
                    f"Review it: {reminders.WEB_URL}/breaches/")
            owner = c.execute("select coalesce((select owner_email from duty_owners where duty = 'breach'),"
                              " (select dpo_email from org_settings)) as email").fetchone()["email"]
            if owner:
                outbox.enqueue_email(c, user.tenant_id, owner, f"Security alert to review: {body.title}", text)
            outbox.enqueue_chat(c, user.tenant_id, text)
    return {"id": row["id"], "duplicate": False}


@router.get("/alerts")
def list_alerts(status: Literal["new", "dismissed", "breach"] | None = None,
                user: User = Depends(require(OWNER, DPO, ANALYST, SYSTEM_OWNER, AUDITOR))):
    full = bool(user.roles & {OWNER, DPO})   # details may name people: others see that there are some
    with tenant_tx(user) as c:
        rows = c.execute("select * from security_alerts where %s::text is null or status = %s"
                         " order by status <> 'new', received_at desc limit 500", (status, status)).fetchall()
    for r in rows:
        enc = r.pop("details_enc")
        r["details"] = (crypto.decrypt(user.tenant_id, enc) if full else "(hidden)") if enc else ""
    return rows


def _new_alert(c, alert_id) -> dict:
    a = c.execute("select * from security_alerts where id = %s and status = 'new' for update", (alert_id,)).fetchone()
    if not a:
        raise HTTPException(404, "no such alert waiting for a decision")
    return a


class BreachFromAlert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system_ids: list[UUID] = []


@router.post("/alerts/{alert_id}/breach", status_code=201)
def open_breach(alert_id: UUID, body: BreachFromAlert, user: User = Depends(require(OWNER, DPO))):
    """It's a breach: open a record whose clock started when the alert arrived."""
    with tenant_tx(user) as c:
        a = _new_alert(c, alert_id)
        b = BreachIn(title=f"From security alert: {a['title']}"[:200], severity=a["severity"],
                     description=f"Opened from a {a['source']} security alert received {a['received_at']:%d %b %Y %H:%M %Z}."
                                 " The alert's details are on the Breaches page.", system_ids=body.system_ids)
        row = c.execute("insert into breaches (title, description, severity, aware_at, created_by)"
                        " values (%s, %s, %s, %s, %s) returning id",
                        (b.title, b.description, b.severity, a["received_at"], user.sub)).fetchone()
        for sid in b.system_ids:
            c.execute("insert into breach_systems (breach_id, system_id) values (%s, %s)", (row["id"], sid))
        c.execute("update security_alerts set status = 'breach', breach_id = %s, decided_by = %s, decided_at = now()"
                  " where id = %s", (row["id"], user.sub, alert_id))
        _alert_opened(c, user.tenant_id, row["id"], b)
        return _detail(c, row["id"])


class DismissIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Annotated[str, Field(min_length=3, max_length=1000)]


@router.post("/alerts/{alert_id}/dismiss")
def dismiss(alert_id: UUID, body: DismissIn, user: User = Depends(require(OWNER, DPO))):
    """Not a breach. The written reason is kept: it shows the alert was looked at, and why."""
    with tenant_tx(user) as c:
        _new_alert(c, alert_id)
        return c.execute("update security_alerts set status = 'dismissed', reason = %s, decided_by = %s,"
                         " decided_at = now() where id = %s returning id, status, reason, decided_at",
                         (body.reason, user.sub, alert_id)).fetchone()
