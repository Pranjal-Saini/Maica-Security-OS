import base64
import csv
import io
import json
import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app import cli
from conftest import TEST_DSN, token

PATH = "/agent/v1/findings"


class Agent:
    """Test double for sos_agent: same signing scheme."""

    def __init__(self, client, tenant):
        self.client, self.key = client, Ed25519PrivateKey.generate()
        tok = client.post("/agents/tokens", headers=token(tenant, "owner")).json()["token"]
        self.token = tok
        pub = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        r = client.post("/agent/v1/register", json={"token": tok, "name": "dc-1", "public_key": base64.b64encode(pub).decode()})
        assert r.status_code == 201, r.text
        self.id = r.json()["agent_id"]

    def send(self, payload, ts=None, key=None, agent_id=None):
        body = json.dumps(payload).encode()
        ts = str(ts or int(time.time()))
        sig = (key or self.key).sign(b"\n".join([b"POST", PATH.encode(), ts.encode(), body]))
        return self.client.post(PATH, content=body, headers={
            "content-type": "application/json", "x-agent-id": agent_id or self.id, "x-timestamp": ts,
            "x-signature": base64.b64encode(sig).decode()})


def scan(*findings, name="CRM db", country="IN"):
    return {"system": {"name": name, "kind": "database", "country": country},
            "findings": [{"location": loc, "category": cat, "matches": m, "sampled": 100} for loc, cat, m in findings]}


def audit_ops(client, tenant):
    return [(e["op"], e["table"]) for e in client.get("/audit?limit=1000", headers=token(tenant, "owner")).json()]


# ---- registration ----------------------------------------------------------------------

def test_registration_token_is_one_time_and_role_gated(client, tenant):
    assert client.post("/agents/tokens", headers=token(tenant, "analyst")).status_code == 403
    a = Agent(client, tenant)
    pub = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    again = client.post("/agent/v1/register", json={"token": a.token, "name": "x", "public_key": pub})
    assert again.status_code == 401
    bogus = client.post("/agent/v1/register", json={"token": "x" * 40, "name": "x", "public_key": pub})
    assert bogus.status_code == 401
    agents = client.get("/agents", headers=token(tenant, "auditor")).json()
    assert [x["id"] for x in agents] == [a.id]


def test_expired_token_rejected(client, tenant):
    tok = client.post("/agents/tokens", headers=token(tenant, "owner")).json()["token"]
    import psycopg
    with psycopg.connect(TEST_DSN) as c:
        c.execute("update agent_tokens set expires_at = now() - interval '1 minute'")
    pub = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    assert client.post("/agent/v1/register", json={"token": tok, "name": "x", "public_key": pub}).status_code == 401


# ---- signed ingest ----------------------------------------------------------------------

def test_ingest_requires_valid_fresh_signature_from_live_agent(client, tenant):
    a = Agent(client, tenant)
    payload = scan(("public.customers.pan", "IN_PAN", 40))
    assert a.send(payload, key=Ed25519PrivateKey.generate()).status_code == 401  # wrong key
    assert a.send(payload, ts=int(time.time()) - 3600).status_code == 401  # stale
    assert a.send(payload, agent_id="00000000-0000-0000-0000-00000000dead").status_code == 401
    assert client.post(PATH, json=payload).status_code == 401  # unsigned
    assert a.send(payload).status_code == 200
    assert client.post(f"/agents/{a.id}/revoke", headers=token(tenant, "owner")).status_code == 200
    assert a.send(payload).status_code == 401  # revoked


def test_findings_contract_rejects_anything_outside_it(client, tenant):
    a = Agent(client, tenant)
    ok = scan(("public.customers.pan", "IN_PAN", 40))
    extra = json.loads(json.dumps(ok)); extra["findings"][0]["sample"] = "ABCPE1234F"
    assert a.send(extra).status_code == 422
    extra_top = {**ok, "values": ["x"]}
    assert a.send(extra_top).status_code == 422
    assert a.send(scan(("t.c", "US_SSN", 1))).status_code == 422  # unknown category
    for leaky in ["files/234123412346.csv", "hr/ABCPE1234F.txt", "mail/rahul@example.com.txt"]:
        assert a.send(scan((leaky, "IN_PAN", 1))).status_code == 422, leaky
    bad_counts = scan(("t.c", "IN_PAN", 1)); bad_counts["findings"][0]["matches"] = 101
    assert a.send(bad_counts).status_code == 422
    assert a.send({"system": {"name": "x", "kind": "database"}, "findings": [ok["findings"][0]] * 5001}).status_code == 422


def test_ingest_builds_graph_and_audits_only_changes(client, tenant):
    a = Agent(client, tenant)
    first = scan(("public.customers.pan", "IN_PAN", 40), ("public.customers.phone", "IN_MOBILE", 90))
    r = a.send(first)
    assert r.status_code == 200 and r.json()["findings"] == 2
    owner = token(tenant, "owner")
    systems = client.get("/graph/systems", headers=owner).json()
    assert [(s["name"], s["connected"]) for s in systems] == [("CRM db", True)]
    cats = {c["name"] for c in client.get("/graph/data-categories", headers=owner).json()}
    assert cats == {"PAN", "Mobile number"}

    before = len(audit_ops(client, tenant))
    assert a.send(first).status_code == 200  # identical rescan
    new = audit_ops(client, tenant)[: len(audit_ops(client, tenant)) - before]
    assert new == [("UPDATE", "systems")]  # last_scan_at only; findings untouched

    a.send(scan(("public.customers.pan", "IN_PAN", 41)))  # phone column gone, PAN count changed
    ops = audit_ops(client, tenant)[:3]
    assert sorted(ops) == [("DELETE", "findings"), ("UPDATE", "findings"), ("UPDATE", "systems")]
    assert client.get("/audit/verify", headers=owner).json()["ok"]


def test_agents_write_only_into_their_own_tenant(client, tenant):
    other = cli.create_tenant("other", dsn=TEST_DSN)
    Agent(client, tenant).send(scan(("public.customers.pan", "IN_PAN", 40)))
    assert client.get("/data-map", headers=token(other, "owner")).json() == []


# ---- data map and RoPA ------------------------------------------------------------------

def test_data_map_flags_undeclared_data_and_transfers(client, tenant):
    a = Agent(client, tenant)
    a.send(scan(("public.customers.pan", "IN_PAN", 40), ("public.customers.email", "EMAIL_ADDRESS", 80), country="SG"))
    h = token(tenant, "dpo")
    [system] = client.get("/data-map", headers=h).json()
    assert {f["code"] for f in system["discovered"]} == {"IN_PAN", "EMAIL_ADDRESS"}
    assert sorted(r["type"] for r in system["risks"]) == ["stored_abroad", "undeclared_data", "undeclared_data"]

    pan = next(f for f in system["discovered"] if f["code"] == "IN_PAN")
    purpose = client.post("/graph/purposes", json={"name": "KYC", "legal_basis": "legal_obligation"}, headers=h).json()
    proc = client.post("/graph/processors", json={"name": "MailCo", "country": "US"}, headers=h).json()
    edge = {"system_id": system["id"], "data_category_id": pan["id"], "purpose_id": purpose["id"],
            "processor_id": proc["id"], "retention_days": 2555}
    assert client.post("/graph/processing-activities", json=edge, headers=h).status_code == 201

    [system] = client.get("/data-map", headers=h).json()
    assert sorted(r["type"] for r in system["risks"]) == [
        "no_processor_contract", "processor_abroad", "stored_abroad", "undeclared_data"]  # only email undeclared now


def test_ropa_export_is_csv_and_audited(client, tenant):
    h = token(tenant, "dpo")
    s = client.post("/graph/systems", json={"name": "=HYPERLINK(evil)", "kind": "database"}, headers=h).json()
    d = client.post("/graph/data-categories", json={"name": "Aadhaar", "sensitivity": "high"}, headers=h).json()
    p = client.post("/graph/purposes", json={"name": "Payroll", "legal_basis": "legitimate_use"}, headers=h).json()
    client.post("/graph/processing-activities", json={"system_id": s["id"], "data_category_id": d["id"],
                                                      "purpose_id": p["id"], "retention_days": 365}, headers=h)
    assert client.get("/ropa.csv", headers=token(tenant, "analyst")).status_code == 403
    r = client.get("/ropa.csv", headers=token(tenant, "auditor"))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert rows == [{"system": "'=HYPERLINK(evil)", "system_country": "", "data_category": "Aadhaar",
                     "sensitivity": "high", "children": "False", "purpose": "Payroll",
                     "legal_basis": "legitimate_use", "processor": "", "processor_country": "",
                     "processor_contract": "", "retention_days": "365"}]
    latest = client.get("/audit?limit=1", headers=h).json()[0]
    assert (latest["op"], latest["row"], latest["actor"]) == ("EXPORT", {"report": "ropa", "rows": 1}, "user-1")
    assert client.get("/audit/verify", headers=h).json()["ok"]


@pytest.mark.parametrize("payload", [b"not json", b'{"system": 1}'])
def test_malformed_body_after_valid_signature(client, tenant, payload):
    a = Agent(client, tenant)
    ts = str(int(time.time()))
    sig = a.key.sign(b"\n".join([b"POST", PATH.encode(), ts.encode(), payload]))
    r = client.post(PATH, content=payload, headers={"x-agent-id": a.id, "x-timestamp": ts,
                                                     "x-signature": base64.b64encode(sig).decode()})
    assert r.status_code == 422


def test_connector_is_recorded_and_refused_outside_the_list(client, tenant):
    a = Agent(client, tenant)
    payload = scan(("crm.customers.pan", "IN_PAN", 3))
    payload["system"]["connector"] = "mysql"
    assert a.send(payload).status_code == 200
    [system] = client.get("/data-map", headers=token(tenant, "auditor")).json()
    assert system["connector"] == "mysql"
    del payload["system"]["connector"]                       # an older agent: the recorded connector stays
    assert a.send(payload).status_code == 200
    assert client.get("/data-map", headers=token(tenant, "auditor")).json()[0]["connector"] == "mysql"
    payload["system"]["connector"] = "oracle; drop table x"
    assert a.send(payload).status_code == 422
