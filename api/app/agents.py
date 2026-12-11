"""Scanner agents: registration, signed findings ingest, admin endpoints.

Agent requests carry x-agent-id, x-timestamp and x-signature = Ed25519 over
"METHOD\\nPATH\\nTIMESTAMP\\n" + body. The key is generated on the agent; we hold only the public half.
"""
import base64
import binascii
import hashlib
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from starlette.concurrency import run_in_threadpool

from .auth import DPO, OWNER, ROLES, User, require
from .db import pool, tenant_tx

router = APIRouter(tags=["agents"])
MAX_SKEW = 300  # seconds; replays inside the window are harmless because ingest is idempotent
TOKEN_TTL = timedelta(hours=24)

# Detector code -> (label, default sensitivity). Mirrors agent/sos_agent/detect.py CATEGORIES.
CATEGORIES = {
    "IN_AADHAAR": ("Aadhaar number", "high"),
    "IN_PAN": ("PAN", "high"),
    "IN_GSTIN": ("GSTIN", "medium"),
    "IN_UPI": ("UPI ID", "high"),
    "IN_MOBILE": ("Mobile number", "medium"),
    "EMAIL_ADDRESS": ("Email address", "medium"),
    "CREDIT_CARD": ("Card number", "high"),
    "PERSON": ("Person name", "medium"),
}
Category = Literal[tuple(CATEGORIES)]
# Defence in depth: a location is a column or path, so anything value-shaped is refused.
VALUE_SHAPED = re.compile(r"\d{10,}|[A-Z]{5}\d{4}[A-Z]|@")


# ---- the findings contract (schema allowlist) ------------------------------------------

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FindingIn(Strict):
    location: Annotated[str, Field(min_length=1, max_length=500)]
    category: Category
    matches: Annotated[int, Field(ge=1, le=1_000_000)]
    sampled: Annotated[int, Field(ge=1, le=1_000_000)]

    @field_validator("location")
    @classmethod
    def no_values(cls, v):
        if VALUE_SHAPED.search(v):
            raise ValueError("location looks like it contains a personal data value")
        return v

    @model_validator(mode="after")
    def counts(self):
        if self.matches > self.sampled:
            raise ValueError("matches > sampled")
        return self


class SystemIn(Strict):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    kind: Literal["database", "file_store", "saas"]
    country: Annotated[str, Field(pattern=r"^[A-Z]{2}$")] | None = None
    connector: Literal["postgres", "mysql", "s3", "files"] | None = None   # metadata only; optional for older agents
    erase_enabled: bool | None = None   # the client switched agent erasure on for this source (D72); yes/no only
    correct_enabled: bool | None = None  # the same for corrections (D78)


class ScanIn(Strict):
    system: SystemIn
    findings: Annotated[list[FindingIn], Field(max_length=5000)]


class RegisterIn(Strict):
    token: Annotated[str, Field(min_length=20, max_length=200)]
    name: Annotated[str, Field(min_length=1, max_length=100)]
    public_key: str  # base64 of the 32-byte Ed25519 public key


# ---- admin endpoints (Keycloak users) ---------------------------------------------------

@router.post("/agents/tokens", status_code=201)
def create_token(user: User = Depends(require(OWNER, DPO))):
    """One-time registration token, shown once; we store only its hash."""
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + TOKEN_TTL
    with tenant_tx(user) as c:
        c.execute("insert into agent_tokens (token_hash, created_by, expires_at) values (%s, %s, %s)",
                  (hashlib.sha256(token.encode()).digest(), user.sub, expires))
    return {"token": token, "expires_at": expires}


@router.get("/agents")
def list_agents(user: User = Depends(require(*ROLES))):
    with tenant_tx(user) as c:
        return c.execute("select id, name, created_at, last_seen_at, revoked_at from agents order by created_at").fetchall()


@router.post("/agents/{agent_id}/revoke")
def revoke_agent(agent_id: UUID, user: User = Depends(require(OWNER))):
    with tenant_tx(user) as c:
        row = c.execute("update agents set revoked_at = now() where id = %s and revoked_at is null returning id, revoked_at",
                        (agent_id,)).fetchone()
    if not row:
        raise HTTPException(404, "not found or already revoked")
    return row


# ---- agent endpoints (signed) -----------------------------------------------------------

@router.post("/agent/v1/register", status_code=201)
def register(body: RegisterIn):
    try:
        key = base64.b64decode(body.public_key, validate=True)
        Ed25519PublicKey.from_public_bytes(key)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "public_key must be base64 of a 32-byte Ed25519 key")
    try:
        with pool.connection() as c:
            row = c.execute("select * from agent_register(%s, %s, %s)",
                            (hashlib.sha256(body.token.encode()).digest(), body.name, key)).fetchone()
    except psycopg.errors.InvalidAuthorizationSpecification:
        raise HTTPException(401, "invalid or used registration token")
    return {"agent_id": row["agent_id"], "tenant_id": row["tenant_id"]}


def _verify(request: Request, body: bytes) -> User:
    h = request.headers
    try:
        agent_id = str(UUID(h["x-agent-id"]))
        ts = h["x-timestamp"]
        sig = base64.b64decode(h["x-signature"], validate=True)
        if abs(time.time() - int(ts)) > MAX_SKEW:
            raise ValueError("stale")
    except (KeyError, ValueError, binascii.Error):
        raise HTTPException(401, "missing, malformed or stale agent signature")
    with pool.connection() as c:
        row = c.execute("select * from agent_auth(%s)", (agent_id,)).fetchone()
    if not row:
        raise HTTPException(401, "unknown or revoked agent")
    msg = b"\n".join([request.method.encode(), request.url.path.encode(), ts.encode(), body])
    try:
        Ed25519PublicKey.from_public_bytes(row["public_key"]).verify(sig, msg)
    except InvalidSignature:
        raise HTTPException(401, "bad agent signature")
    return User(f"agent:{agent_id}", str(row["tenant_id"]), frozenset(), request.client.host if request.client else "")


def _ingest(agent: User, scan: ScanIn) -> dict:
    agent_id = agent.sub.removeprefix("agent:")
    s = scan.system
    with tenant_tx(agent) as c:
        c.execute("update agents set last_seen_at = now() where id = %s", (agent_id,))
        system_id = c.execute(
            "insert into systems (name, kind, country, connected, agent_id, source, connector, erase_enabled,"
            " correct_enabled, last_scan_at) values (%s, %s, %s, true, %s, %s, %s, coalesce(%s, false), coalesce(%s, false), now())"
            " on conflict (tenant_id, agent_id, source) do update set kind = excluded.kind,"
            " connector = coalesce(excluded.connector, systems.connector),"
            " erase_enabled = case when %s::boolean is null then systems.erase_enabled else excluded.erase_enabled end,"
            " correct_enabled = case when %s::boolean is null then systems.correct_enabled else excluded.correct_enabled end,"
            " country = coalesce(excluded.country, systems.country), connected = true, last_scan_at = now()"
            " returning id", (s.name, s.kind, s.country, agent_id, s.name, s.connector, s.erase_enabled,
                              s.correct_enabled, s.erase_enabled, s.correct_enabled)).fetchone()["id"]

        cat_ids = {}
        for code in {f.category for f in scan.findings}:
            label, sensitivity = CATEGORIES[code]
            c.execute("insert into data_categories (name, code, sensitivity) values (%s, %s, %s) on conflict do nothing",
                      (label, code, sensitivity))
            # a manual category with the same name is reused rather than duplicated
            cat_ids[code] = c.execute("select id from data_categories where code = %s or (code is null and name = %s)"
                                      " order by code is null limit 1", (code, label)).fetchone()["id"]

        # The scan is the full picture for this system: drop what is gone, upsert what changed.
        # Unchanged rows are not rewritten, so the audit log records only real changes.
        locs = [f.location for f in scan.findings]
        cats = [cat_ids[f.category] for f in scan.findings]
        c.execute("delete from findings f where system_id = %s and not exists (select 1 from"
                  " unnest(%s::text[], %s::uuid[]) k(loc, cat) where k.loc = f.location and k.cat = f.data_category_id)",
                  (system_id, locs, cats))
        c.cursor().executemany(
            "insert into findings (system_id, data_category_id, location, matches, sampled) values (%s, %s, %s, %s, %s)"
            " on conflict (tenant_id, system_id, location, data_category_id) do update"
            " set matches = excluded.matches, sampled = excluded.sampled"
            " where (findings.matches, findings.sampled) is distinct from (excluded.matches, excluded.sampled)",
            [(system_id, cat_ids[f.category], f.location, f.matches, f.sampled) for f in scan.findings])
    return {"system_id": system_id, "findings": len(scan.findings)}


@router.post("/agent/v1/findings")
async def ingest(request: Request):
    body = await request.body()
    agent = await run_in_threadpool(_verify, request, body)  # authenticate before parsing anything
    try:
        scan = ScanIn.model_validate_json(body)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_input=False, include_context=False))
    return await run_in_threadpool(_ingest, agent, scan)
