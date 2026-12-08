"""Vendor hub: risk from contract, DPA date, location, data and questionnaire; DPA renewal reminders."""
import io
import json
import zipfile
from datetime import date, timedelta

from app import cli
from app.reminders import enqueue_reminders
from conftest import TEST_DSN, WORKER_DSN, token
from test_week3 import drain

ALL_YES = {q: "yes" for q in ["encryption", "access", "breach_notice", "subprocessors", "deletion",
                               "certification", "location", "training"]}


def vendor(client, h, vid):
    return next(v for v in client.get("/vendors", headers=h).json() if v["id"] == vid)


def test_risk_tier_follows_contract_location_data_and_questionnaire(client, tenant):
    h = token(tenant, "owner")
    p = client.post("/graph/processors", json={"name": "MailCo", "country": "US", "services": "email delivery",
                                               "contact_email": "dpo@mailco.test"}, headers=h).json()
    system = client.post("/graph/systems", json={"name": "CRM", "kind": "saas"}, headers=h).json()
    cat = client.post("/graph/data-categories", json={"name": "Aadhaar", "sensitivity": "high"}, headers=h).json()
    purpose = client.post("/graph/purposes", json={"name": "KYC", "legal_basis": "legal_obligation"}, headers=h).json()
    client.post("/graph/processing-activities", json={"system_id": system["id"], "data_category_id": cat["id"],
                                                      "purpose_id": purpose["id"], "processor_id": p["id"]}, headers=h)

    v = vendor(client, h, p["id"])
    assert v["categories"] == ["Aadhaar"] and v["systems"] == ["CRM"]
    assert v["risk"]["tier"] == "high" and v["risk"]["score"] == 3 + 2 + 2 + 2   # contract, abroad, sensitive, no questionnaire
    assert any("questionnaire" in r["why"] for r in v["risk"]["reasons"])

    future = (date.today() + timedelta(days=200)).isoformat()
    assert client.patch(f"/graph/processors/{p['id']}", json={"contract_signed": True, "country": "IN",
                                                               "dpa_expires_on": future}, headers=h).status_code == 200
    r = client.put(f"/vendors/{p['id']}/questionnaire", json={"answers": {**ALL_YES, "certification": "no"}}, headers=h)
    assert r.status_code == 200 and r.json()["reviewed_at"]
    assert r.json()["risk"] == {"score": 3, "tier": "medium", "reasons": [
        {"points": 2, "why": "handles high-sensitivity data"},
        {"points": 1, "why": "no: holds a current iso 27001 or soc 2 report"}]}

    past = (date.today() - timedelta(days=1)).isoformat()
    client.patch(f"/graph/processors/{p['id']}", json={"dpa_expires_on": past}, headers=h)
    assert vendor(client, h, p["id"])["risk"]["tier"] == "high"
    ready = {d["id"]: d for d in client.get("/dashboard", headers=h).json()["readiness"]["duties"]}
    assert ready["processors"]["status"] == "partial" and "expired" in ready["processors"]["why"]

    pack = zipfile.ZipFile(io.BytesIO(client.get("/evidence-pack", headers=h).content))
    assert json.loads(pack.read("vendors.json"))[0]["questionnaire"]["certification"] == "no"


def test_questionnaire_is_validated_role_checked_and_tenant_scoped(client, tenant):
    h = token(tenant, "owner")
    p = client.post("/graph/processors", json={"name": "PayCo"}, headers=h).json()
    url = f"/vendors/{p['id']}/questionnaire"
    assert client.put(url, json={"answers": {"made_up": "yes"}}, headers=h).status_code == 422
    assert client.put(url, json={"answers": {"encryption": "maybe"}}, headers=h).status_code == 422
    assert client.put(url, json={"answers": ALL_YES}, headers=token(tenant, "analyst")).status_code == 403
    assert client.post("/graph/processors", json={"name": "Bad", "contact_email": "not-an-email"},
                       headers=h).status_code >= 400
    other = cli.create_tenant("other", dsn=TEST_DSN)
    assert client.put(url, json={"answers": ALL_YES}, headers=token(other, "owner")).status_code == 404
    assert client.get("/vendors", headers=token(other, "owner")).json() == []
    assert vendor(client, h, p["id"])["questionnaire"] == {}


def test_dpa_reminders_once_per_expiry_date_and_own_tenant(client, tenant):
    h = token(tenant, "owner")
    client.put("/dashboard/owners/processors", json={"owner_email": "vendors@demo.test"}, headers=token(tenant, "dpo"))
    soon = (date.today() + timedelta(days=10)).isoformat()
    p = client.post("/graph/processors", json={"name": "CloudCo", "dpa_expires_on": soon}, headers=h).json()
    client.post("/graph/processors", json={"name": "LaterCo", "dpa_expires_on": "2099-01-01"}, headers=h)
    other = cli.create_tenant("other", dsn=TEST_DSN)
    client.post("/graph/processors", json={"name": "OtherCo", "dpa_expires_on": soon}, headers=token(other, "owner"))
    drain()

    enqueue_reminders(WORKER_DSN)
    emails, _ = drain()
    dpa = [(to, s) for to, s, _ in emails if "processing agreement" in s]
    assert dpa == [("vendors@demo.test", f"Renew soon: data processing agreement with CloudCo ends "
                                          f"{date.fromisoformat(soon).strftime('%d %b %Y')}")]

    enqueue_reminders(WORKER_DSN)                                         # same date: not again
    assert not [e for e in drain()[0] if "processing agreement" in e[1]]
    renewed = (date.today() + timedelta(days=20)).isoformat()             # renewed, ending soon again: told again
    client.patch(f"/graph/processors/{p['id']}", json={"dpa_expires_on": renewed}, headers=h)
    enqueue_reminders(WORKER_DSN)
    assert [s for _, s, _ in drain()[0] if s.startswith("Renew soon: data processing agreement with CloudCo")]
    past = (date.today() - timedelta(days=2)).isoformat()
    client.patch(f"/graph/processors/{p['id']}", json={"dpa_expires_on": past}, headers=h)
    enqueue_reminders(WORKER_DSN)                                         # new date: told it expired
    assert [s for _, s, _ in drain()[0] if s.startswith("Expired: data processing agreement with CloudCo")]
