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
    try:
        key = jwks.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=AUDIENCE, issuer=ISSUER,
                            options={"require": ["exp", "iss", "aud", "sub"]})
        tenant = str(uuid.UUID(claims["tenant_id"]))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise HTTPException(401, "invalid token")
    roles = frozenset(claims.get("realm_access", {}).get("roles", [])) & ROLES
    return User(claims["sub"], tenant, roles, request.client.host if request.client else "")


def require(*allowed: str):
    def dep(user: User = Depends(current_user)) -> User:
        if not user.roles & set(allowed):
            raise HTTPException(403, "role not allowed")
        return user
    return dep
