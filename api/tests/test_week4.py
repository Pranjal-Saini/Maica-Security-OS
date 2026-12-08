import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from app.main import app
from app.readiness import QUESTIONS
from conftest import TEST_DSN, token

PUBLIC = ("/public/", "/agent/v1/", "/portal/", "/healthz")


# ---- security sweep: every non-public endpoint demands a valid token ---------------------

def test_every_private_endpoint_requires_auth(client):
    ops = [(m.upper(), path) for path, item in app.openapi()["paths"].items() for m in item
           if not path.startswith(PUBLIC)]
    assert len(ops) > 40  # sanity: the sweep really sees the routers
    for method, path in ops:
        url = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000001", path)
        r = client.request(method, url, json={})
        assert r.status_code == 401, (method, path, r.status_code)
        r = client.request(method, url, json={}, headers={"Authorization": "Bearer not-a-jwt"})
        assert r.status_code == 401, (method, path, "garbage token", r.status_code)


# ---- breaches ---------------------------------------------------------------------------

def graph(client, h):
    crm = client.post("/graph/systems", json={"name": "CRM", "kind": "database"}, headers=h).json()
    aad = client.post("/graph/data-categories", json={"name": "Aadhaar", "sensitivity": "high"}, headers=h).json()
    kyc = client.post("/graph/purposes", json={"name": "KYC", "legal_basis": "legal_obligation"}, headers=h).json()
    client.post("/graph/processing-activities", json={"system_id": crm["id"], "data_category_id": aad["id"],
                                                      "purpose_id": kyc["id"]}, headers=h)
    return crm


def test_breach_countdown_checklist_and_templates(client, tenant):
    dpo = token(tenant, "dpo")
    crm = graph(client, dpo)
    aware = datetime.now(timezone.utc) - timedelta(hours=10)
    r = client.post("/breaches", json={"title": "Leaked export", "description": "CSV posted publicly", "severity": "high",
                                       "aware_at": aware.isoformat(), "system_ids": [crm["id"]]},
                    headers=token(tenant, "system_owner"))  # any staff member can open one
    assert r.status_code == 201, r.text
    b = r.json()
    assert 61.5 < b["hours_left"] < 62.5 and not b["overdue"]
    assert [x["name"] for x in b["systems"]] == ["CRM"]
    assert b["categories"] == [{"name": "Aadhaar", "sensitivity": "high", "children": False}]
    assert [s["done"] for s in b["checklist"]] == [False] * 7

    b = client.post(f"/breaches/{b['id']}/checklist/report_board", json={"done": True}, headers=dpo).json()
    assert b["board_reported_at"] and b["hours_left"] is None
    step = next(s for s in b["checklist"] if s["id"] == "report_board")
    assert step["done"] and step["by"] == "user-1"
    b = client.post(f"/breaches/{b['id']}/checklist/report_board", json={"done": False}, headers=dpo).json()
    assert b["board_reported_at"] is None
    assert client.post(f"/breaches/{b['id']}/checklist/nope", json={"done": True}, headers=dpo).status_code == 404

    b = client.patch(f"/breaches/{b['id']}", json={"affected_count": 1200, "measures": "Link revoked",
                                                   "status": "contained"}, headers=dpo).json()
    assert (b["affected_count"], b["status"], b["closed_at"]) == (1200, "contained", None)
    assert client.patch(f"/breaches/{b['id']}", json={"status": "closed"}, headers=token(tenant, "analyst")).status_code == 403

    t = client.get(f"/breaches/{b['id']}/templates", headers=dpo).json()
    assert "Aadhaar" in t["people_notice"] and "Link revoked" in t["people_notice"]
    assert "Number of people affected (estimate): 1200" in t["board_report"] and "Systems affected: CRM" in t["board_report"]
    assert "DRILL" not in t["board_report"]


def test_breach_overdue_and_guards(client, tenant):
    dpo = token(tenant, "dpo")
    old = datetime.now(timezone.utc) - timedelta(hours=80)
    b = client.post("/breaches", json={"title": "Old", "aware_at": old.isoformat()}, headers=dpo).json()
    assert b["overdue"] and b["hours_left"] < 0
    future = datetime.now(timezone.utc) + timedelta(days=1)
    assert client.post("/breaches", json={"title": "x", "aware_at": future.isoformat()}, headers=dpo).status_code == 422
    assert client.post("/breaches", json={"title": "x"}, headers=token(tenant, "auditor")).status_code == 403
    other = __import__("app.cli", fromlist=["x"]).create_tenant("other", dsn=TEST_DSN)
    assert client.get("/breaches", headers=token(other, "dpo")).json() == []
    foreign = graph(client, token(other, "dpo"))
    assert client.post("/breaches", json={"title": "x", "system_ids": [foreign["id"]]}, headers=dpo).status_code == 422


# ---- dashboard --------------------------------------------------------------------------

def test_dashboard_merges_self_assessment_with_evidence(client, tenant):
    dpo = token(tenant, "dpo")
    all_yes = {q["id"]: "yes" for q in QUESTIONS}
    client.post("/readiness/assessments", json={"answers": all_yes}, headers=dpo)
    d = client.get("/dashboard", headers=token(tenant, "auditor")).json()
    duty = {x["id"]: x for x in d["readiness"]["duties"]}
    # Self-assessed "yes" is overridden by what the platform can see.
    assert duty["notice"]["status"] == "no" and duty["notice"]["source"] == "evidence"
    assert duty["data_map"]["status"] == "no" and duty["rights"]["status"] == "no"
    assert duty["breach"]["status"] == "partial"  # no drill yet
    assert duty["security"] == {**duty["security"], "status": "yes", "source": "self"}
    assert d["readiness"]["score"] < 100 and d["days_to_dpdp"] > 0
    assert {g["id"] for g in d["readiness"]["gaps"]} >= {"notice", "data_map", "rights", "breach"}

    # Evidence appears -> status follows.
    graph(client, dpo)
    n = client.post("/notices", json={"content": {"en": {"title": "N", "body": "B"}}}, headers=dpo).json()
    client.post(f"/notices/{n['id']}/publish", headers=dpo)
    drill = client.post("/breaches", json={"title": "Drill", "is_drill": True}, headers=dpo).json()
    client.post(f"/breaches/{drill['id']}/checklist/report_board", json={"done": True}, headers=dpo)
    duty = {x["id"]: x for x in client.get("/dashboard", headers=dpo).json()["readiness"]["duties"]}
    assert duty["notice"]["status"] == "yes" and duty["data_map"]["status"] == "yes" and duty["breach"]["status"] == "yes"
    assert duty["transfers"]["status"] == "partial"  # CRM has no country

    assert client.put("/dashboard/owners/notice", json={"owner_email": "legal@acme.test"}, headers=dpo).status_code == 200
    assert client.put("/dashboard/owners/nope", json={"owner_email": "a@b.c"}, headers=dpo).status_code == 404
    assert client.put("/dashboard/owners/notice", json={"owner_email": "x"}, headers=token(tenant, "analyst")).status_code == 403
    duty = {x["id"]: x for x in client.get("/dashboard", headers=dpo).json()["readiness"]["duties"]}
    assert duty["notice"]["owner"] == "legal@acme.test"


def test_dashboard_deadlines_and_real_breach_failure(client, tenant):
    dpo = token(tenant, "dpo")
    late = datetime.now(timezone.utc) - timedelta(hours=73)
    client.post("/breaches", json={"title": "Missed", "aware_at": late.isoformat()}, headers=dpo)
    d = client.get("/dashboard", headers=dpo).json()
    assert next(x for x in d["readiness"]["duties"] if x["id"] == "breach")["status"] == "no"
    assert [(x["kind"], x["label"]) for x in d["deadlines"]] == [("breach", "Missed")]
    assert d["counts"]["open_breaches"] == 1


# ---- evidence pack ----------------------------------------------------------------------

def test_evidence_pack_is_complete_and_tamper_evident(client, tenant):
    dpo = token(tenant, "dpo")
    graph(client, dpo)
    client.post("/breaches", json={"title": "Drill", "is_drill": True}, headers=dpo)
    assert client.get("/evidence-pack", headers=token(tenant, "analyst")).status_code == 403
    r = client.get("/evidence-pack", headers=token(tenant, "auditor"))
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    manifest = json.loads(z.read("manifest.json"))
    assert set(manifest["files"]) == {"readiness.json", "data-map.json", "ropa.csv", "notices.json", "vendors.json",
                                      "consent-summary.json", "breaches.json", "rights-requests.csv", "audit-log.jsonl"}
    for name, digest in manifest["files"].items():
        assert hashlib.sha256(z.read(name)).hexdigest() == digest, name
    assert manifest["audit_chain"]["ok"] and manifest["tenant"]["id"] == tenant
    lines = z.read("audit-log.jsonl").decode().splitlines()
    assert json.loads(lines[-1])["hash"] == manifest["audit_chain"]["head_hash"]
    assert "KYC" in z.read("ropa.csv").decode()
    assert json.loads(z.read("breaches.json"))[0]["is_drill"] is True
    assert client.get("/audit?limit=1", headers=dpo).json()[0]["row"]["report"] == "evidence_pack"


def test_evidence_pack_has_no_requester_identities(client, tenant):
    from test_week3 import setup, submit
    s = setup(client, tenant)
    req, email, code = submit(client, s)
    client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": code})
    z = zipfile.ZipFile(io.BytesIO(client.get("/evidence-pack", headers=s["h"]).content))
    blob = b"".join(z.read(n) for n in z.namelist())
    assert email.encode() not in blob and email.split("@")[0].encode() not in blob
    assert req["case_id"].encode() in z.read("rights-requests.csv")


@pytest.mark.parametrize("role", ["owner", "dpo", "analyst", "system_owner", "auditor"])
def test_dashboard_readable_by_every_role(client, tenant, role):
    assert client.get("/dashboard", headers=token(tenant, role)).status_code == 200
