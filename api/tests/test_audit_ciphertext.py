"""Audit entries keep a fingerprint of each encrypted column, never the ciphertext (D61)."""
import hashlib

import psycopg

from conftest import TEST_DSN, token
from test_week3 import allow_private, setup  # noqa: F401  (allow_private is a fixture)


def test_audit_entries_hold_fingerprints_not_ciphertext(client, tenant, allow_private):
    s = setup(client, tenant)
    assert client.post("/webhooks", json={"url": "http://127.0.0.1:9/hook", "events": ["consent.granted"]},
                       headers=token(tenant, "owner")).status_code == 201
    with psycopg.connect(TEST_DSN) as c:
        blobs = [bytes(b) for (b,) in c.execute(
            "select secret_enc from sites where tenant_id = %s union all "
            "select secret_enc from webhooks where tenant_id = %s", (tenant, tenant))]
        log = "\n".join(e for (e,) in c.execute("select entry from audit_log where tenant_id = %s", (tenant,)))
    assert len(blobs) >= 2
    for b in blobs:
        assert b.hex() not in log                                              # no ciphertext copy
        assert "sha256:" + hashlib.sha256(("\\x" + b.hex()).encode()).hexdigest() in log  # but its fingerprint
