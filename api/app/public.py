"""Shared pieces for unauthenticated endpoints called from client websites (SDK, hosted portal).

Public requests identify a tenant only through a site key. There are no ambient credentials, so
CORS is open; the site's allowed_origins stops other websites from writing into its ledger.
"""
import hmac
import re
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException, Request

from . import crypto
from .auth import User
from .db import pool

ANON = re.compile(r"anon:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_hits: dict[tuple, deque] = defaultdict(deque)


def rate_limit(request: Request, bucket: str, limit: int, per_seconds: int):
    # ponytail: in-process sliding window; per-instance and unbounded keys. Move to Redis or the WAF at scale.
    key = (bucket, request.client.host if request.client else "")
    q, now = _hits[key], time.monotonic()
    while q and q[0] < now - per_seconds:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "too many requests")
    q.append(now)


@dataclass(frozen=True)
class Site:
    id: str
    tenant_id: str
    secret: str
    user: User  # tenant context for tenant_tx; actor is the site
    previous: str | None = None  # the rotated-out secret, while its overlap window lasts


def site_ctx(site_key: UUID, request: Request) -> Site:
    with pool.connection() as c:
        row = c.execute("select * from site_lookup(%s)", (site_key,)).fetchone()
    if not row:
        raise HTTPException(404, "unknown site")
    origin = request.headers.get("origin")
    if origin and origin not in row["allowed_origins"]:
        raise HTTPException(403, "origin not allowed for this site")
    tenant = str(row["tenant_id"])
    ip = request.client.host if request.client else ""
    previous = row["previous_secret_enc"] and crypto.decrypt(tenant, row["previous_secret_enc"])
    return Site(str(site_key), tenant, crypto.decrypt(tenant, row["secret_enc"]),
                User(f"site:{site_key}", tenant, frozenset(), ip), previous)


def resolve_principal(site: Site, principal: str) -> str:
    """'anon:<uuid>' from the SDK, or '<id>.<sig>' signed by the client's backend with the site secret,
    so nobody can record or withdraw consent for an identified person they don't control."""
    if ANON.fullmatch(principal):
        return principal
    value, _, sig = principal.rpartition(".")
    valid = [crypto.b64url(hmac.new(k.encode(), value.encode(), "sha256").digest()) for k in (site.secret, site.previous) if k]
    if not value or not any(hmac.compare_digest(sig, v) for v in valid):
        raise HTTPException(401, "principal must be anon:<uuid> or signed with the site secret")
    return value
