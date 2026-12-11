import os
import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, Request

ISSUER = os.environ.get("SOS_OIDC_ISSUER", "http://localhost:8080/realms/securityos")
AUDIENCE = os.environ.get("SOS_OIDC_AUDIENCE", "sos-api")
jwks = jwt.PyJWKClient(f"{ISSUER}/protocol/openid-connect/certs")

# Keycloak realm roles. Provisional set from the V1 build plan (see plan/open-questions.md).
OWNER, DPO, ANALYST, SYSTEM_OWNER, AUDITOR = "owner", "dpo", "analyst", "system_owner", "auditor"
ROLES = {OWNER, DPO, ANALYST, SYSTEM_OWNER, AUDITOR}
# API keys only, and deliberately not in ROLES: endpoints open to "any role" must not open to it.
ALERT_SENDER = "alert_sender"


@dataclass(frozen=True)
class User:
    sub: str
    tenant_id: str
    roles: frozenset
    ip: str


def current_user(request: Request) -> User:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(401, "missing bearer token")
    token = header[7:]
    ip = request.client.host if request.client else ""
    if token.startswith("sos_"):  # API key (app/settings.py): one role, never Owner
        import hashlib
        from .db import pool
        with pool.connection() as c:
            row = c.execute("select * from api_key_auth(%s)", (hashlib.sha256(token.encode()).digest(),)).fetchone()
        if not row:
            raise HTTPException(401, "invalid token")
        return User(f"api-key:{row['id']}", str(row["tenant_id"]), frozenset({row["role"]}) & (ROLES | {ALERT_SENDER}), ip)
    try:
        key = jwks.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=AUDIENCE, issuer=ISSUER,
                            options={"require": ["exp", "iss", "aud", "sub"]})
        tenant = str(uuid.UUID(claims["tenant_id"]))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise HTTPException(401, "invalid token")
    roles = frozenset(claims.get("realm_access", {}).get("roles", [])) & ROLES
    return User(claims["sub"], tenant, roles, ip)


def require(*allowed: str):
    def dep(user: User = Depends(current_user)) -> User:
        if not user.roles & set(allowed):
            raise HTTPException(403, "role not allowed")
        return user
    return dep
