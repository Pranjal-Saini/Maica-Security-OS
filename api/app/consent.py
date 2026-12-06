"""Consent ledger (DPDP s.6) and webhooks that push withdrawals to the client's systems."""
import secrets
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from . import crypto, outbox
from .auth import DPO, OWNER, User, require
from .db import tenant_tx
from .public import rate_limit, resolve_principal, site_ctx

router = APIRouter(tags=["consent"])
Principal = Annotated[str, Field(min_length=1, max_length=500)]


def _current(c, principal_hash: bytes) -> dict:
    rows = c.execute("select distinct on (purpose_id) purpose_id, granted, at from consents"
                     " where principal_hash = %s order by purpose_id, id desc", (principal_hash,)).fetchall()
    return {r["purpose_id"]: r for r in rows}


def record(c, tenant_id: str, principal: str, choices: dict[UUID, bool], notice_id: UUID, language: str,
           source: str, site_id: str | None) -> list[dict]:
    """Append an event for each choice that differs from the current state; queue webhooks for them."""
    if not c.execute("select 1 from notices where id = %s and published_at is not null", (notice_id,)).fetchone():
        raise HTTPException(422, "notice_id must be a published notice")
    consent_purposes = {r["id"]: r["name"] for r in c.execute(
        "select id, name from purposes where legal_basis = 'consent' and id = any(%s)", (list(choices),))}
    if missing := set(choices) - set(consent_purposes):
        raise HTTPException(422, f"not consent-based purposes of this tenant: {sorted(map(str, missing))}")
    h = crypto.lookup_hash(tenant_id, principal)
    current = _current(c, h)
    changed = []
    for purpose_id, granted in choices.items():
        if purpose_id in current and current[purpose_id]["granted"] == granted:
            continue
        row = c.execute(
            "insert into consents (principal_hash, principal_enc, purpose_id, granted, notice_id, language, site_id, source)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s) returning at",
            (h, crypto.encrypt(tenant_id, principal), purpose_id, granted, notice_id, language, site_id, source)).fetchone()
        event = "consent.granted" if granted else "consent.withdrawn"
        data = {"principal": principal, "purpose_id": purpose_id, "purpose": consent_purposes[purpose_id],
                "granted": granted, "at": row["at"]}
        outbox.enqueue_event(c, tenant_id, event, data)
        changed.append(data)
    return changed


class ConsentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    principal: Principal
    notice_id: UUID
    language: Annotated[str, Field(pattern=r"^[a-z]{2,3}$")]
    choices: Annotated[dict[UUID, bool], Field(min_length=1, max_length=100)]


@router.post("/public/{site_key}/consents", tags=["public"])
def give_or_withdraw(site_key: UUID, body: ConsentIn, request: Request):
    rate_limit(request, "consent", 60, 60)
    site = site_ctx(site_key, request)
    principal = resolve_principal(site, body.principal)
    with tenant_tx(site.user) as c:
        changed = record(c, site.tenant_id, principal, body.choices, body.notice_id, body.language, "banner", site.id)
    return {"changed": len(changed)}


@router.get("/public/{site_key}/consents", tags=["public"])
def public_current(site_key: UUID, principal: str, request: Request):
    rate_limit(request, "consent-read", 120, 60)
    site = site_ctx(site_key, request)
    p = resolve_principal(site, principal)
    with tenant_tx(site.user) as c:
        current = _current(c, crypto.lookup_hash(site.tenant_id, p))
    return {"choices": {str(k): v["granted"] for k, v in current.items()}}


@router.get("/consents")
def lookup(principal: str, user: User = Depends(require(OWNER, DPO))):
    """Current consent state and full history for one person (exact principal id)."""
    with tenant_tx(user) as c:
        h = crypto.lookup_hash(user.tenant_id, principal)
        history = c.execute("select c.id, p.name as purpose, c.granted, c.notice_id, n.version as notice_version,"
                            " c.language, c.source, c.at from consents c join purposes p on p.id = c.purpose_id"
                            " join notices n on n.id = c.notice_id where principal_hash = %s order by c.id", (h,)).fetchall()
    current = {}
    for e in history:
        current[e["purpose"]] = e["granted"]
    return {"principal": principal, "current": current, "history": history}


@router.get("/consents/summary")
def summary(user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        return c.execute(
            "select p.id, p.name, count(*) filter (where s.granted) as granted,"
            " count(*) filter (where not s.granted) as withdrawn_or_refused"
            " from purposes p left join (select distinct on (principal_hash, purpose_id) purpose_id, granted"
            " from consents order by principal_hash, purpose_id, id desc) s on s.purpose_id = p.id"
            " where p.legal_basis = 'consent' group by p.id order by p.name").fetchall()


# ---- webhooks ---------------------------------------------------------------------------

Event = Literal["consent.granted", "consent.withdrawn", "rights_request.verified", "rights_request.completed"]


class WebhookIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: Annotated[str, Field(max_length=2000)]
    events: Annotated[list[Event], Field(min_length=1)]


@router.post("/webhooks", status_code=201, tags=["webhooks"])
def create_webhook(body: WebhookIn, user: User = Depends(require(OWNER))):
    """The signing secret is shown once. Deliveries are signed (see app/outbox.py)."""
    try:
        outbox.check_webhook_url(body.url)
    except (ValueError, OSError) as e:
        raise HTTPException(422, str(e))
    secret = secrets.token_urlsafe(32)
    with tenant_tx(user) as c:
        row = c.execute("insert into webhooks (url, events, secret_enc) values (%s, %s, %s)"
                        " returning id, url, events, created_at",
                        (body.url, sorted(set(body.events)), crypto.encrypt(user.tenant_id, secret))).fetchone()
    return {**row, "secret": secret}


@router.get("/webhooks", tags=["webhooks"])
def list_webhooks(user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        hooks = c.execute("select id, url, events, created_at from webhooks order by created_at").fetchall()
        stats = c.execute("select webhook_id, count(*) filter (where done_at is null) as pending,"
                          " max(last_error) filter (where done_at is null) as last_error"
                          " from outbox where kind = 'webhook' group by webhook_id").fetchall()
    by_id = {s["webhook_id"]: s for s in stats}
    return [{**h, "pending": by_id.get(h["id"], {}).get("pending", 0),
             "last_error": by_id.get(h["id"], {}).get("last_error")} for h in hooks]


@router.delete("/webhooks/{webhook_id}", status_code=204, tags=["webhooks"])
def delete_webhook(webhook_id: UUID, user: User = Depends(require(OWNER))):
    with tenant_tx(user) as c:
        if not c.execute("delete from webhooks where id = %s returning id", (webhook_id,)).fetchone():
            raise HTTPException(404, "not found")
