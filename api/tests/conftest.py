"""Tests run against a real Postgres (docker compose up -d postgres): RLS cannot be mocked.

A fresh securityos_test database is created per run. Tokens are signed with a throwaway RSA
key that stands in for Keycloak's JWKS.
"""
import os
import time
import uuid
from types import SimpleNamespace

import psycopg
import pytest

HOST = os.environ.get("SOS_TEST_PG", "localhost:5434")
OWNER = f"postgresql://sos_owner:sos_owner_dev@{HOST}"
os.environ["SOS_APP_DSN"] = f"postgresql://sos_app:sos_app_dev@{HOST}/securityos_test"
os.environ["SOS_MASTER_KEY"] = "dGVzdC1tYXN0ZXIta2V5LTMyLWJ5dGVzLWxvbmchISE="  # 32 test bytes  gitleaks:allow

import jwt  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth, cli, public  # noqa: E402
from app.main import app  # noqa: E402

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
auth.jwks = SimpleNamespace(get_signing_key_from_jwt=lambda token: SimpleNamespace(key=KEY.public_key()))
TEST_DSN = f"{OWNER}/securityos_test"
WORKER_DSN = f"postgresql://sos_worker:sos_worker_dev@{HOST}/securityos_test"  # the outbox worker's login


@pytest.fixture(scope="session")
def client():
    with psycopg.connect(f"{OWNER}/securityos", autocommit=True) as c:
        c.execute("drop database if exists securityos_test with (force)")
        c.execute("create database securityos_test")
    cli.migrate(TEST_DSN)
    with TestClient(app) as tc:
        yield tc


@pytest.fixture(autouse=True)
def reset_rate_limits():
    public._hits.clear()


@pytest.fixture
def tenant(client):
    return cli.create_tenant(f"t-{uuid.uuid4().hex[:6]}", dsn=TEST_DSN)


def token(tenant_id, *roles, sub="user-1", key=KEY, **extra):
    claims = {"iss": auth.ISSUER, "aud": auth.AUDIENCE, "sub": sub, "exp": int(time.time()) + 300,
              "tenant_id": tenant_id, "realm_access": {"roles": list(roles)}, **extra}
    return {"Authorization": "Bearer " + jwt.encode(claims, key, algorithm="RS256")}
