"""Policy library and staff acknowledgement (wireframe: Policies & notices, Phase 2). Duty map: Security
safeguards (organisational measures) and Accountability.

A DPO or Owner writes a policy and publishes it. A published policy never changes: a change is a new
version, and publishing it retires the old one. Staff get a one-time link by email; the page shows the
policy and records when they confirm they've read it. Staff emails are field-encrypted; the link's
secret is stored only as a hash.
"""
import html
import os
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from . import crypto, outbox
from .auth import ANALYST, AUDITOR, DPO, OWNER, SYSTEM_OWNER, User, require
from .db import pool, tenant_tx
from .public import rate_limit

router = APIRouter(tags=["policies"])
API_URL = os.environ.get("SOS_API_URL", "http://localhost:8000").rstrip("/")
READERS = (OWNER, DPO, ANALYST, SYSTEM_OWNER, AUDITOR)
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

COUNTS = ("select p.id, p.title, p.version, p.status, p.published_at, p.replaces, p.created_at,"
          " count(a.id) as sent, count(a.acknowledged_at) as acknowledged"
          " from policies p left join policy_acks a on a.policy_id = p.id")


class PolicyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, Field(min_length=1, max_length=200)]
    body: Annotated[str, Field(min_length=1, max_length=100_000)]


@router.post("/policies", status_code=201)
def create(body: PolicyIn, user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        return c.execute("insert into policies (title, body) values (%s, %s) returning *", (body.title, body.body)).fetchone()


@router.get("/policies")
def list_policies(user: User = Depends(require(*READERS))):
    with tenant_tx(user) as c:
        return c.execute(COUNTS + " group by p.id order by p.status = 'retired', p.title, p.version desc").fetchall()


@router.get("/policies/{policy_id}")
def get_policy(policy_id: UUID, user: User = Depends(require(*READERS))):
    full = bool(user.roles & {OWNER, DPO})
    with tenant_tx(user) as c:
        p = c.execute("select * from policies where id = %s", (policy_id,)).fetchone()
        if not p:
            raise HTTPException(404, "not found")
        acks = c.execute("select email_enc, sent_at, acknowledged_at from policy_acks where policy_id = %s"
                         " order by acknowledged_at nulls first, sent_at", (policy_id,)).fetchall()
    people = []
    for a in acks:
        email = crypto.decrypt(user.tenant_id, a.pop("email_enc"))
        people.append({**a, "email": email if full else crypto.mask_email(email)})
    return {**p, "people": people}


@router.patch("/policies/{policy_id}")
def edit(policy_id: UUID, body: PolicyIn, user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        row = c.execute("update policies set title = %s, body = %s where id = %s and status = 'draft' returning *",
                        (body.title, body.body, policy_id)).fetchone()
    if not row:
        raise HTTPException(409, "only a draft can be edited: make a new version instead")
    return row


@router.post("/policies/{policy_id}/publish")
def publish(policy_id: UUID, user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        row = c.execute("update policies set status = 'published', published_at = now()"
                        " where id = %s and status = 'draft' returning *", (policy_id,)).fetchone()
        if not row:
            raise HTTPException(409, "only a draft can be published")
        if row["replaces"]:
            c.execute("update policies set status = 'retired' where id = %s and status = 'published'", (row["replaces"],))
    return row


@router.post("/policies/{policy_id}/new-version", status_code=201)
def new_version(policy_id: UUID, user: User = Depends(require(OWNER, DPO))):
    """A draft copy to edit; publishing it retires this one, and staff confirm the new one again."""
    with tenant_tx(user) as c:
        row = c.execute("insert into policies (title, body, version, replaces) select title, body, version + 1, id"
                        " from policies where id = %s and status = 'published' returning *", (policy_id,)).fetchone()
    if not row:
        raise HTTPException(409, "only a published policy can get a new version")
    return row


class SendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    emails: Annotated[list[Annotated[str, Field(max_length=254, pattern=EMAIL)]], Field(min_length=1, max_length=500)]


@router.post("/policies/{policy_id}/send")
def send(policy_id: UUID, body: SendIn, user: User = Depends(require(OWNER, DPO))):
    """Email each person a link to read and confirm the policy. People already asked are skipped."""
    with tenant_tx(user) as c:
        p = c.execute("select title, version from policies where id = %s and status = 'published'", (policy_id,)).fetchone()
        if not p:
            raise HTTPException(409, "only a published policy can be sent")
        sent = 0
        for email in {e.strip().lower() for e in body.emails}:
            token = secrets.token_urlsafe(24)
            if not c.execute("insert into policy_acks (policy_id, email_enc, email_hash, token_hash) values (%s, %s, %s, %s)"
                             " on conflict (policy_id, email_hash) do nothing returning id",
                             (policy_id, crypto.encrypt(user.tenant_id, email), crypto.lookup_hash(user.tenant_id, email),
                              crypto.token_hash(token))).fetchone():
                continue
            outbox.enqueue_email(c, user.tenant_id, email, f"Please read: {p['title']} (version {p['version']})",
                                 f"Please read our policy \"{p['title']}\" and confirm you have read it:\n"
                                 f"{API_URL}/ack/{token}\n\nThe link is personal to you.")
            sent += 1
    return {"sent": sent, "already_asked": len({e.strip().lower() for e in body.emails}) - sent}


# ---- the public page staff open from the email -------------------------------------------

PAGE_HEADERS = {"content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self';"
                                           " frame-ancestors 'none'", "referrer-policy": "no-referrer",
                "cache-control": "no-store"}


def _page(title: str, inner: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:2rem auto;padding:0 1rem}}
.policy{{white-space:pre-wrap;border:1px solid #ccc;border-radius:6px;padding:1rem}}button{{font:inherit;padding:.5rem 1rem}}</style>
</head><body><main>{inner}</main></body></html>""", status_code=status, headers=PAGE_HEADERS)


def _ack_ctx(token: str):
    with pool.connection() as c:
        row = c.execute("select * from policy_ack_lookup(%s)", (crypto.token_hash(token),)).fetchone()
    if not row:
        raise HTTPException(404, "unknown link")
    return str(row["tenant_id"]), row["ack_id"]


def _ack_view(c, ack_id):
    return c.execute("select p.title, p.version, p.body, p.status, a.acknowledged_at from policy_acks a"
                     " join policies p on p.id = a.policy_id where a.id = %s", (ack_id,)).fetchone()


@router.get("/ack/{token}", include_in_schema=False)
def ack_page(token: str, request: Request):
    rate_limit(request, "ack", 60, 3600)
    tenant, ack_id = _ack_ctx(token)
    with tenant_tx(User("ack-link", tenant, frozenset(), request.client.host if request.client else "")) as c:
        v = _ack_view(c, ack_id)
    head = f"<h1>{html.escape(v['title'])}</h1><p>Version {v['version']}</p>"
    if v["acknowledged_at"]:
        return _page(v["title"], head + f"<p>You confirmed you read this on {v['acknowledged_at']:%d %b %Y}. Thank you.</p>"
                     f"<div class=policy>{html.escape(v['body'])}</div>")
    if v["status"] != "published":
        return _page(v["title"], head + "<p>This version has been replaced. You'll get a link to the new one.</p>")
    return _page(v["title"], head + f"<div class=policy>{html.escape(v['body'])}</div>"
                 "<form method=post><p><button>I have read and understood this policy</button></p></form>")


@router.post("/ack/{token}", include_in_schema=False)
def acknowledge(token: str, request: Request):
    rate_limit(request, "ack", 60, 3600)
    tenant, ack_id = _ack_ctx(token)
    with tenant_tx(User("ack-link", tenant, frozenset(), request.client.host if request.client else "")) as c:
        c.execute("update policy_acks a set acknowledged_at = now() from policies p where a.id = %s"
                  " and p.id = a.policy_id and p.status = 'published' and a.acknowledged_at is null", (ack_id,))
        v = _ack_view(c, ack_id)
    if not v["acknowledged_at"]:
        return _page(v["title"], "<p>This version has been replaced. You'll get a link to the new one.</p>", 409)
    return _page(v["title"], f"<h1>Thank you</h1><p>We've recorded that you read \"{html.escape(v['title'])}\""
                 f" (version {v['version']}) on {v['acknowledged_at']:%d %b %Y}.</p>")
