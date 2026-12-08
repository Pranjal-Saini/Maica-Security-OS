"""Settings: officer details, channels never returned, API keys hashed, role-limited and tenant-bound."""
import psycopg

from app import cli
from conftest import TEST_DSN, token
from test_week3 import allow_private  # noqa: F401  (fixture)


def test_settings_roles_and_channel_secrecy(client, tenant, allow_private):
    assert client.get("/settings", headers=token(tenant, "analyst")).json()["regulations"] == ["dpdp"]
    body = {"legal_name": "Demo Co Pvt Ltd", "dpo_name": "Asha", "dpo_email": "dpo@demo.test",
            "regulations": ["dpdp", "gdpr"], "slack_url": "http://127.0.0.1:9/slack-secret-path"}
    assert client.put("/settings", json=body, headers=token(tenant, "dpo")).status_code == 403
    r = client.put("/settings", json=body, headers=token(tenant, "owner"))
    assert r.status_code == 200, r.text
    got = client.get("/settings", headers=token(tenant, "auditor")).json()
    assert got["dpo_email"] == "dpo@demo.test" and got["regulations"] == ["dpdp", "gdpr"]
    assert got["slack_set"] is True and got["teams_set"] is False
    assert "slack-secret-path" not in r.text + str(got)
    assert client.put("/settings", json={"regulations": ["hipaa"]}, headers=token(tenant, "owner")).status_code == 422
    assert client.put("/settings", json={"dpo_email": "not-an-email"}, headers=token(tenant, "owner")).status_code >= 400
    assert client.put("/settings", json={"slack_url": ""}, headers=token(tenant, "owner")).json()["slack_set"] is False
    with psycopg.connect(TEST_DSN) as c:
        log = "\n".join(e for (e,) in c.execute("select entry from audit_log where tenant_id = %s", (tenant,)))
    assert "slack-secret-path" not in log


def test_api_keys_are_hashed_role_limited_revocable_and_tenant_bound(client, tenant):
    owner = token(tenant, "owner")
    assert client.post("/api-keys", json={"name": "ci", "role": "owner"}, headers=owner).status_code == 422
    assert client.post("/api-keys", json={"name": "ci", "role": "auditor"}, headers=token(tenant, "dpo")).status_code == 403
    made = client.post("/api-keys", json={"name": "reporting", "role": "auditor"}, headers=owner).json()
    key = {"Authorization": f"Bearer {made['key']}"}

    assert client.get("/audit/verify", headers=key).status_code == 200          # auditor may read
    assert client.post("/graph/systems", json={"name": "x", "kind": "saas"}, headers=key).status_code == 403
    assert client.post("/api-keys", json={"name": "y", "role": "auditor"}, headers=key).status_code == 403
    assert client.put("/settings", json={"legal_name": "x"}, headers=key).status_code == 403
    assert client.get("/data-map", headers=key).status_code == 200

    other = cli.create_tenant("other", dsn=TEST_DSN)
    client.post("/graph/systems", json={"name": "Other CRM", "kind": "saas"}, headers=token(other, "owner"))
    assert all(s["name"] != "Other CRM" for s in client.get("/data-map", headers=key).json())

    with psycopg.connect(TEST_DSN) as c:
        stored = c.execute("select key_hash, prefix, last_used_at from api_keys where id = %s", (made["id"],)).fetchone()
        log = "\n".join(e for (e,) in c.execute("select entry from audit_log where tenant_id = %s", (tenant,)))
    assert made["key"].encode() not in bytes(stored[0]) and stored[1] == made["key"][:10] and stored[2] is not None
    assert made["key"] not in log
    analyst = client.post("/api-keys", json={"name": "sync", "role": "analyst"}, headers=owner).json()
    assert client.post("/graph/systems", json={"name": "Synced", "kind": "saas"},
                       headers={"Authorization": f"Bearer {analyst['key']}"}).status_code == 201
    latest = client.get("/audit?limit=1", headers=owner).json()[0]
    assert (latest["table"], latest["actor"]) == ("systems", f"api-key:{analyst['id']}")   # writes are attributed

    assert client.post(f"/api-keys/{made['id']}/revoke", headers=owner).status_code == 200
    assert client.get("/data-map", headers=key).status_code == 401
    assert client.get("/data-map", headers={"Authorization": "Bearer sos_" + "x" * 43}).status_code == 401
    assert client.post(f"/api-keys/{made['id']}/revoke", headers=token(other, "owner")).status_code == 404


def test_notice_draft_names_the_officers(client, tenant):
    h = token(tenant, "owner")
    assert "Data Protection Officer" not in client.post("/notices/draft", headers=h).json()["content"]["en"]["body"]
    client.put("/settings", json={"dpo_name": "Asha Rao", "dpo_email": "dpo@demo.test", "grievance_email": "help@demo.test"}, headers=h)
    body = client.post("/notices/draft", headers=h).json()["content"]["en"]["body"]
    assert "Data Protection Officer: Asha Rao <dpo@demo.test>." in body and "Grievance officer: <help@demo.test>." in body
