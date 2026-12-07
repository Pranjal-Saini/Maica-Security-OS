"""Site signing-secret rotation: old signatures keep working only for the overlap window."""
import hashlib
import hmac

import psycopg

from app import crypto
from conftest import TEST_DSN, token
from test_week3 import consent, setup


def signed(secret, who="customer-42"):
    return f"{who}." + crypto.b64url(hmac.new(secret.encode(), who.encode(), hashlib.sha256).digest())


def rotate(client, s, hours, role="dpo"):
    return client.post(f"/sites/{s['site']}/rotate-secret", json={"overlap_hours": hours}, headers=token(s["tenant"], role))


def test_rotation_overlap_then_expiry(client, tenant):
    s = setup(client, tenant) | {"tenant": tenant}
    old = s["secret"]
    r = rotate(client, s, 24)
    assert r.status_code == 200 and r.json()["previous_valid_until"]
    new = r.json()["secret"]
    assert new != old and "secret" not in str(client.get("/sites", headers=s["h"]).json())
    assert client.get("/sites", headers=s["h"]).json()[0]["previous_valid_until"]
    assert consent(client, s, signed(new)).status_code == 200      # new secret works
    assert consent(client, s, signed(old), granted=False).status_code == 200  # old one too, during overlap

    with psycopg.connect(TEST_DSN) as c:                            # overlap ends
        c.execute("update sites set previous_expires_at = now() - interval '1 second' where id = %s", (s["site"],))
    assert consent(client, s, signed(old)).status_code == 401
    assert consent(client, s, signed(new), granted=False).status_code == 200


def test_rotation_after_a_leak_cuts_off_at_once(client, tenant):
    s = setup(client, tenant) | {"tenant": tenant}
    r = rotate(client, s, 0)
    assert r.json()["previous_valid_until"] is None
    assert consent(client, s, signed(s["secret"])).status_code == 401
    assert consent(client, s, signed(r.json()["secret"])).status_code == 200


def test_rotation_guards(client, tenant):
    s = setup(client, tenant) | {"tenant": tenant}
    assert rotate(client, s, 24, role="analyst").status_code == 403
    assert rotate(client, s, 721).status_code == 422
    other = __import__("app.cli", fromlist=["x"]).create_tenant("other", dsn=TEST_DSN)
    assert client.post(f"/sites/{s['site']}/rotate-secret", json={}, headers=token(other, "dpo")).status_code == 404
    new = rotate(client, s, 24).json()["secret"]
    with psycopg.connect(TEST_DSN) as c:                            # the change is audited, as ciphertext only
        entries = [e for (e,) in c.execute("select entry from audit_log where tenant_id = %s and entry like '%%UPDATE%%sites%%'",
                                            (tenant,)).fetchall()]
    assert entries and not any(new in e or s["secret"] in e for e in entries)
