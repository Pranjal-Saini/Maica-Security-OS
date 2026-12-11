"""Security alerts as breach candidates (D76): a key that can only send alerts, a review queue,
and a breach whose 72-hour clock starts when the alert arrived."""
import psycopg

from app import cli
from conftest import TEST_DSN, token
from test_week3 import drain

ALERT = {"source": "Wazuh", "title": "Bulk export from CRM by svc-report", "severity": "high",
         "details": "user asha.rao@example.in exported 40,000 rows", "external_id": "wz-1001"}


def alert_key(client, tenant):
    return {"Authorization": "Bearer " + client.post("/api-keys", json={"name": "wazuh", "role": "alert_sender"},
                                                     headers=token(tenant, "owner")).json()["key"]}


def test_alert_key_can_only_send_alerts(client, tenant):
    key = alert_key(client, tenant)
    for method, path in (("get", "/breaches"), ("get", "/alerts"), ("get", "/cases"), ("get", "/data-map"),
                         ("post", "/breaches"), ("get", "/graph/systems"), ("get", "/audit")):
        r = getattr(client, method)(path, headers=key, **({"json": {"title": "x"}} if method == "post" else {}))
        assert r.status_code == 403, (path, r.status_code)
    assert client.post("/alerts", json=ALERT, headers=key).status_code == 201


def test_alerts_are_reviewed_and_become_breaches_or_are_dismissed(client, tenant):
    client.put("/dashboard/owners/breach", json={"owner_email": "breach@acme.test"}, headers=token(tenant, "dpo"))
    key, dpo = alert_key(client, tenant), token(tenant, "dpo")
    drain()
    first = client.post("/alerts", json=ALERT, headers=key).json()
    assert client.post("/alerts", json=ALERT, headers=key).json() == {"id": first["id"], "duplicate": True}
    emails, _ = drain()
    [(to, body)] = [(to, b) for to, subj, b in emails if subj.startswith("Security alert to review")]
    assert to == "breach@acme.test" and "asha.rao" not in body                     # details never in the email

    listed = client.get("/alerts?status=new", headers=dpo).json()
    assert [a["details"] for a in listed] == [ALERT["details"]]
    assert client.get("/alerts", headers=token(tenant, "analyst")).json()[0]["details"] == "(hidden)"
    other = cli.create_tenant("other", dsn=TEST_DSN)
    assert client.get("/alerts", headers=token(other, "dpo")).json() == []
    assert client.post(f"/alerts/{first['id']}/breach", json={}, headers=token(other, "dpo")).status_code == 404
    assert client.post(f"/alerts/{first['id']}/breach", json={}, headers=token(tenant, "analyst")).status_code == 403

    with psycopg.connect(TEST_DSN) as c:                     # pretend the alert arrived 5 hours ago
        c.execute("update security_alerts set received_at = now() - interval '5 hours' where id = %s", (first["id"],))
    b = client.post(f"/alerts/{first['id']}/breach", json={}, headers=dpo).json()
    assert 66.5 < b["hours_left"] < 67.5                       # the clock started at arrival, not at the click
    assert client.post(f"/alerts/{first['id']}/breach", json={}, headers=dpo).status_code == 404   # decided once

    second = client.post("/alerts", json={**ALERT, "external_id": "wz-1002", "title": "Port scan"}, headers=key).json()
    assert client.post(f"/alerts/{second['id']}/dismiss", json={"reason": ""}, headers=dpo).status_code == 422
    done = client.post(f"/alerts/{second['id']}/dismiss", json={"reason": "Routine scan by our own tester"}, headers=dpo)
    assert done.json()["status"] == "dismissed"
    assert {a["status"] for a in client.get("/alerts", headers=dpo).json()} == {"breach", "dismissed"}
