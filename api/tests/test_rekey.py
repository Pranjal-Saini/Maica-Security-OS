"""Master key rotation: everything encrypted or keyed moves to the new key, all or nothing."""
import base64
import os

import psycopg
import pytest

from app import crypto, rekey
from conftest import TEST_DSN, token
from test_site_rotation import signed
from test_week3 import allow_private, consent, drain, setup, submit  # noqa: F401  (allow_private is a fixture)


def use_key(monkeypatch, key_b64):
    monkeypatch.setenv("SOS_MASTER_KEY", key_b64)
    crypto._master.cache_clear()
    crypto._key.cache_clear()


def test_rotation_moves_every_field_to_the_new_key(client, tenant, allow_private, monkeypatch):
    old_b64, new_b64 = os.environ["SOS_MASTER_KEY"], base64.b64encode(os.urandom(32)).decode()
    old, new = crypto.parse_master(old_b64), crypto.parse_master(new_b64)
    s = setup(client, tenant)
    who = signed(s["secret"], "customer-7")
    assert client.post("/webhooks", json={"url": "http://127.0.0.1:9/hook", "events": ["consent.granted", "consent.withdrawn"]},
                       headers=token(tenant, "owner")).status_code == 201
    assert consent(client, s, who).status_code == 200
    req, requester, code = submit(client, s)
    client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": code})
    rotated = client.post(f"/sites/{s['site']}/rotate-secret", json={"overlap_hours": 24}, headers=s["h"]).json()
    owner = token(tenant, "owner")
    assert client.put("/settings", json={"slack_url": "http://127.0.0.1:9/slack-hook"}, headers=owner).status_code == 200
    doc = client.post("/evidence", params={"title": "DPA", "filename": "dpa.pdf"}, content=b"%PDF signed",
                      headers=owner).json()
    assert consent(client, s, who, granted=False).status_code == 200  # leaves a webhook pending in the outbox

    counts = rekey.rekey(TEST_DSN, old, new)
    assert counts["consents"] >= 2 and counts["cases"] >= 1 and counts["sites"] >= 1 and counts["outbox"] >= 1
    assert counts["org_settings"] >= 1 and counts["evidence_files"] >= 1
    use_key(monkeypatch, new_b64)
    try:
        case = client.get(f"/cases/{req['case_id']}", headers=s["h"]).json()
        assert case["requester"] == requester and case["details"] == "Delete my account"
        history = client.get("/consents", params={"principal": "customer-7"}, headers=s["h"]).json()["history"]
        assert [e["granted"] for e in history] == [True, False]       # lookup hashes were recomputed
        assert consent(client, s, signed(rotated["secret"], "customer-7")).status_code == 200   # current site secret
        assert consent(client, s, signed(s["secret"], "customer-7"), granted=False).status_code == 200  # previous one
        _, calls = drain()                                             # queued payloads and webhook secrets decrypt
        assert calls and all("t=" in c.headers["x-sos-signature"] for c in calls)
        assert client.get(f"/evidence/{doc['id']}/download", headers=owner).content == b"%PDF signed"
        client.post("/breaches", json={"title": "After rotation", "is_drill": True}, headers=owner)   # reads the Slack URL
        assert any(str(c.url) == "http://127.0.0.1:9/slack-hook" for c in drain()[1])

        with psycopg.connect(TEST_DSN) as c:
            blob = c.execute("select requester_enc from cases where id = %s", (req["case_id"],)).fetchone()[0]
            events = c.execute("select count(*) from audit_log where tenant_id = %s and entry like %s",
                               (tenant, '%KEY_ROTATION%')).fetchone()[0]
        with pytest.raises(Exception):
            crypto.decrypt(tenant, blob, old)                          # the old key no longer opens anything
        assert events == 1
    finally:
        rekey.rekey(TEST_DSN, new, old)                                # the test database is shared: put it back
        use_key(monkeypatch, old_b64)


def test_wrong_old_key_changes_nothing(client, tenant):
    s = setup(client, tenant)
    consent(client, s, f"anon:{os.urandom(16).hex()[:8]}-0000-4000-8000-000000000000")
    with psycopg.connect(TEST_DSN) as c:
        before = c.execute("select secret_enc from sites where id = %s", (s["site"],)).fetchone()[0]
    with pytest.raises(Exception):
        rekey.rekey(TEST_DSN, os.urandom(32), os.urandom(32))
    with psycopg.connect(TEST_DSN) as c:
        assert c.execute("select secret_enc from sites where id = %s", (s["site"],)).fetchone()[0] == before
        with pytest.raises(psycopg.errors.RaiseException):             # the ledger is append-only again
            c.execute("update consents set granted = not granted")


def test_rotation_covers_every_encrypted_column(client):
    import psycopg

    from app import rekey
    from conftest import TEST_DSN
    with psycopg.connect(TEST_DSN) as c:
        cols = set(c.execute("select table_name, column_name from information_schema.columns"
                             " where table_schema = 'public' and column_name like '%\\_enc'").fetchall())
    covered = {(t, col) for t, (encs, _) in rekey.FIELDS.items() for col in encs}
    assert cols == covered   # a new *_enc column needs a FIELDS entry, or rotation strands it
