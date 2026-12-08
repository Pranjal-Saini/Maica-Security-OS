"""Data inventory: every finding with location and owner; retention per category."""
from app import cli
from conftest import TEST_DSN, token
from test_agents import Agent, scan


def test_inventory_lists_findings_with_owner_and_category_retention(client, tenant):
    h = token(tenant, "owner")
    a = Agent(client, tenant)
    assert a.send(scan(("crm.customers.pan", "IN_PAN", 40), ("crm.customers.phone", "IN_MOBILE", 90))).status_code == 200
    inv = client.get("/inventory", headers=token(tenant, "analyst")).json()
    assert {f["location"] for f in inv["findings"]} == {"crm.customers.pan", "crm.customers.phone"}
    system_id = inv["findings"][0]["system_id"]
    pan = next(c for c in inv["categories"] if c["code"] == "IN_PAN")
    assert pan["locations"] == 1 and pan["retention_days"] is None

    assert client.patch(f"/graph/systems/{system_id}", json={"owner_email": "crm-owner@demo.test"}, headers=h).status_code == 200
    assert client.patch(f"/graph/data-categories/{pan['id']}", json={"retention_days": 365}, headers=h).status_code == 200
    assert client.patch(f"/graph/data-categories/{pan['id']}", json={"retention_days": 0}, headers=h).status_code >= 400
    inv = client.get("/inventory", headers=h).json()
    assert {f["owner_email"] for f in inv["findings"]} == {"crm-owner@demo.test"}
    assert next(c for c in inv["categories"] if c["code"] == "IN_PAN")["retention_days"] == 365

    # RoPA falls back to the category's retention when the activity has none
    purpose = client.post("/graph/purposes", json={"name": "KYC", "legal_basis": "legal_obligation"}, headers=h).json()
    assert client.post("/graph/processing-activities", json={"system_id": system_id, "data_category_id": pan["id"],
                                                             "purpose_id": purpose["id"]}, headers=h).status_code == 201
    ropa = client.get("/ropa.csv", headers=h).text
    assert ropa.strip().splitlines()[1].endswith(",365")


def test_inventory_is_tenant_scoped(client, tenant):
    Agent(client, tenant).send(scan(("hr.staff.aadhaar", "IN_AADHAAR", 5), name="HR db"))
    other = cli.create_tenant("other", dsn=TEST_DSN)
    inv = client.get("/inventory", headers=token(other, "owner")).json()
    assert inv == {"findings": [], "categories": []}
