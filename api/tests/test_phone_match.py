"""Matching a rights request by mobile number: only an Owner or DPO adds the phone (the email code doesn't
prove it); searches then cover the places where the agent saw mobile numbers too."""
import psycopg

from app import cli
from app.find import normalise_phone
from conftest import TEST_DSN, token
from test_erasure import agent_with, tasks
from test_find import post, verified_case
from test_week3 import setup


def test_normalise_phone():
    for raw in ("9876543210", "+91 98765-43210", "098765 43210", "91 9876543210"):
        assert normalise_phone(raw) == "9876543210"
    for bad in ("12345", "5876543210", "+1 415 555 0100", "98765432101"):
        try:
            normalise_phone(bad)
            raise AssertionError(bad)
        except ValueError:
            pass


def test_phone_is_added_by_a_dpo_and_searched_by_kind(client, tenant):
    s = setup(client, tenant)
    crm = agent_with(client, tenant, ("crm.customers.email", "EMAIL_ADDRESS", 50), ("crm.customers.mobile", "IN_MOBILE", 40),
                     name="CRM db", erase=True)
    case_id, _ = verified_case(client, s)
    [first] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert "phone" not in first and {x["kind"] for x in first["locations"]} == {"email"}   # no phone yet

    url = f"/cases/{case_id}/phone"
    assert client.post(url, json={"phone": "9876543210"}, headers=token(tenant, "analyst")).status_code == 403
    assert client.post(url, json={"phone": "12345"}, headers=token(tenant, "dpo")).status_code == 422
    other = cli.create_tenant("other", dsn=TEST_DSN)
    assert client.post(url, json={"phone": "9876543210"}, headers=token(other, "dpo")).status_code == 404
    assert client.post(url, json={"phone": "+91 98765-43210"}, headers=token(tenant, "dpo")).json() == {"jobs": 1}

    [job] = post(crm, "/agent/v1/jobs/claim", {}).json()            # the earlier search expired
    assert job["id"] != first["id"] and job["phone"] == "9876543210"
    assert job["locations"] == [{"source": "CRM db", "location": "crm.customers.email", "kind": "email"},
                                {"source": "CRM db", "location": "crm.customers.mobile", "kind": "phone"}]
    rurl = f"/agent/v1/jobs/{job['id']}/result"
    wrong = {"source": "CRM db", "location": "crm.customers.email", "kind": "phone", "count": 1}
    assert post(crm, rurl, {"matches": [wrong]}).status_code == 422                # not asked by phone there
    assert post(crm, rurl, {"matches": [
        {"source": "CRM db", "location": "crm.customers.email", "kind": "email", "count": 0},
        {"source": "CRM db", "location": "crm.customers.mobile", "kind": "phone", "count": 1}]}).status_code == 200

    case, t = tasks(client, tenant, case_id)
    assert case["phone"] == "9876543210" and "crm.customers.mobile (1, by phone)" in t["CRM db"]["note"]
    analyst = client.get(f"/cases/{case_id}", headers=token(tenant, "analyst")).json()
    assert analyst["phone"] == "******3210"

    client.post(f"/cases/{case_id}/erase", headers=token(tenant, "dpo"))
    [erase] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert erase["phone"] == "9876543210"
    assert erase["locations"] == [{"source": "CRM db", "location": "crm.customers.mobile", "kind": "phone", "expected": 1}]
    with psycopg.connect(TEST_DSN) as c:
        assert c.execute("select count(*) from find_jobs where case_id = %s and status in ('done', 'expired')"
                         " and phone_enc is not null", (case_id,)).fetchone()[0] == 0
