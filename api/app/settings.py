"""Settings (wireframe 12): organisation and officer details, regulations in scope, chat alert
channels, and API keys. Users, roles and SSO live in Keycloak; the screen links there."""
import hashlib
import secrets
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field

from . import crypto, outbox
from .auth import AUDITOR, OWNER, ROLES, User, require
from .db import tenant_tx

router = APIRouter(tags=["settings"])
PUBLIC_FIELDS = ("legal_name", "industry", "dpo_name", "dpo_email", "grievance_name", "grievance_email",
                 "regulations", "digest_enabled")
Str200 = Annotated[str, Field(max_length=200)] | None


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    legal_name: Str200 = None
    industry: Str200 = None
    dpo_name: Str200 = None
    dpo_email: Str200 = None
    grievance_name: Str200 = None
    grievance_email: Str200 = None
    regulations: list[Literal["dpdp", "gdpr", "sdf", "sector"]] | None = None
    digest_enabled: bool | None = None
    slack_url: Annotated[str, Field(max_length=2000)] | None = None   # "" clears it
    teams_url: Annotated[str, Field(max_length=2000)] | None = None
    # The company's own Claude API key: switches AI writing help on (D79). "" clears it.
    ai_key: Annotated[str, Field(pattern=r"^(sk-ant-[A-Za-z0-9_-]{20,200})?$")] | None = None


def _view(row: dict | None) -> dict:
    row = row or {}
    out = {k: row.get(k) for k in PUBLIC_FIELDS}
    out["regulations"] = out["regulations"] or ["dpdp"]
    out["digest_enabled"] = row.get("digest_enabled", True)
    out["slack_set"], out["teams_set"] = bool(row.get("slack_url_enc")), bool(row.get("teams_url_enc"))
    out["ai_enabled"] = bool(row.get("ai_key_enc"))
    return out


@router.get("/settings")
def get_settings(user: User = Depends(require(*ROLES))):
    """Everyone can see who the DPO and grievance officer are; channel URLs and the AI key are never returned."""
    with tenant_tx(user) as c:
        return _view(c.execute("select * from org_settings").fetchone())


@router.put("/settings")
def put_settings(body: SettingsIn, user: User = Depends(require(OWNER))):
    d = body.model_dump(exclude_unset=True)
    for channel in ("slack_url", "teams_url"):
        if channel in d:
            url = d.pop(channel)
            if url:
                try:
                    outbox.check_webhook_url(url)
                except (ValueError, OSError) as e:
                    raise HTTPException(422, f"{channel}: {e}")
            d[channel + "_enc"] = crypto.encrypt(user.tenant_id, url) if url else None
    if "ai_key" in d:
        key = d.pop("ai_key")
        d["ai_key_enc"] = crypto.encrypt(user.tenant_id, key) if key else None
    if not d:
        raise HTTPException(422, "empty body")
    cols = [sql.Identifier(k) for k in d]  # keys are SettingsIn fields, never user text
    q = sql.SQL("insert into org_settings ({}) values ({}) on conflict (tenant_id) do update set {}, updated_at = now()"
                " returning *").format(sql.SQL(", ").join(cols), sql.SQL(", ").join(sql.Placeholder() * len(cols)),
                                       sql.SQL(", ").join(sql.SQL("{0} = excluded.{0}").format(k) for k in cols))
    with tenant_tx(user) as c:
        row = c.execute(q, list(d.values())).fetchone()  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
    return _view(row)


# ---- API keys ---------------------------------------------------------------------------

class KeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(min_length=1, max_length=100)]
    role: Literal["dpo", "analyst", "system_owner", "auditor", "alert_sender"]   # alert_sender: security tools


def key_hash(key: str) -> bytes:
    return hashlib.sha256(key.encode()).digest()


@router.post("/api-keys", status_code=201)
def create_key(body: KeyIn, user: User = Depends(require(OWNER))):
    """The key is shown once. Use it as  Authorization: Bearer sos_…"""
    key = "sos_" + secrets.token_urlsafe(32)
    with tenant_tx(user) as c:
        row = c.execute("insert into api_keys (name, role, key_hash, prefix) values (%s, %s, %s, %s)"
                        " returning id, name, role, prefix, created_at",
                        (body.name, body.role, key_hash(key), key[:10])).fetchone()
    return {**row, "key": key}


@router.get("/api-keys")
def list_keys(user: User = Depends(require(OWNER, AUDITOR))):
    with tenant_tx(user) as c:
        return c.execute("select id, name, role, prefix, created_by, created_at, last_used_at, revoked_at"
                         " from api_keys order by created_at").fetchall()


@router.post("/api-keys/{key_id}/revoke")
def revoke_key(key_id: UUID, user: User = Depends(require(OWNER))):
    with tenant_tx(user) as c:
        row = c.execute("update api_keys set revoked_at = now() where id = %s and revoked_at is null"
                        " returning id, revoked_at", (key_id,)).fetchone()
    if not row:
        raise HTTPException(404, "not found or already revoked")
    return row
