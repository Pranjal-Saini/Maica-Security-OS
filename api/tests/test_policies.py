"""Policy library and staff acknowledgement (D77)."""
import re

from app import cli
from conftest import TEST_DSN, token
from test_week3 import drain

POLICY = {"title": "Acceptable use", "body": "Lock your screen.\n<script>alert(1)</script>"}


def links(emails):
    return {to: re.search(r"/ack/(\S+)", body).group(1) for to, subj, body in emails if subj.startswith("Please read")}


def test_publish_send_and_acknowledge(client, tenant):
    dpo = token(tenant, "dpo")
    assert client.post("/policies", json=POLICY, headers=token(tenant, "analyst")).status_code == 403
    p = client.post("/policies", json=POLICY, headers=dpo).json()
    assert client.post(f"/policies/{p['id']}/send", json={"emails": ["a@acme.test"]}, headers=dpo).status_code == 409  # draft
    client.post(f"/policies/{p['id']}/publish", headers=dpo)
    assert client.patch(f"/policies/{p['id']}", json=POLICY, headers=dpo).status_code == 409    # published text is fixed

    drain()
    r = client.post(f"/policies/{p['id']}/send", json={"emails": ["Ravi@acme.test", "meena@acme.test", "ravi@acme.test"]},
                    headers=dpo).json()
    assert r == {"sent": 2, "already_asked": 0}
    assert client.post(f"/policies/{p['id']}/send", json={"emails": ["ravi@acme.test"]}, headers=dpo).json() == \
        {"sent": 0, "already_asked": 1}
    tokens = links(drain()[0])
    assert set(tokens) == {"ravi@acme.test", "meena@acme.test"}

    page = client.get(f"/ack/{tokens['ravi@acme.test']}")
    assert "Lock your screen." in page.text and "<script>" not in page.text and "&lt;script&gt;" in page.text
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert client.post(f"/ack/{tokens['ravi@acme.test']}").status_code == 200
    assert client.get("/ack/not-a-real-token").status_code == 404

    view = client.get(f"/policies/{p['id']}", headers=dpo).json()
    assert {x["email"]: bool(x["acknowledged_at"]) for x in view["people"]} == {"ravi@acme.test": True, "meena@acme.test": False}
    assert all("*" in x["email"] for x in client.get(f"/policies/{p['id']}", headers=token(tenant, "auditor")).json()["people"])
    assert [(x["sent"], x["acknowledged"]) for x in client.get("/policies", headers=dpo).json()] == [(2, 1)]
    other = cli.create_tenant("other", dsn=TEST_DSN)
    assert client.get(f"/policies/{p['id']}", headers=token(other, "dpo")).status_code == 404


def test_a_new_version_retires_the_old_one_and_its_open_links(client, tenant):
    dpo = token(tenant, "dpo")
    p = client.post("/policies", json=POLICY, headers=dpo).json()
    client.post(f"/policies/{p['id']}/publish", headers=dpo)
    drain()
    client.post(f"/policies/{p['id']}/send", json={"emails": ["ravi@acme.test"]}, headers=dpo)
    old_link = links(drain()[0])["ravi@acme.test"]

    v2 = client.post(f"/policies/{p['id']}/new-version", headers=dpo).json()
    assert v2["version"] == 2 and v2["status"] == "draft"
    client.patch(f"/policies/{v2['id']}", json={**POLICY, "body": "Lock your screen. Use a password manager."}, headers=dpo)
    client.post(f"/policies/{v2['id']}/publish", headers=dpo)
    assert client.get(f"/policies/{p['id']}", headers=dpo).json()["status"] == "retired"
    assert client.post(f"/ack/{old_link}").status_code == 409                   # can't confirm a replaced version
    assert "replaced" in client.get(f"/ack/{old_link}").text
