"""Correction requests (D78): the person says which detail is wrong and the right value, a DPO approves,
and the agent changes the one column the scan found for that detail, where the search found the person.
Values travel encrypted on the job and are wiped when it ends; only a receipt fingerprint comes back."""
import re
import uuid

import psycopg

from app import cli
from conftest import TEST_DSN, token
from test_agents import Agent, scan
from test_erasure import answer, tasks
from test_find import post
from test_week3 import drain, setup

SHA = "cd" * 32


def agent_correcting(client, tenant, *findings, name, on=True):
    a = Agent(client, tenant)
    payload = scan(*findings, name=name)
    payload["system"] |= {"connector": "postgres", "correct_enabled": on}
    assert a.send(payload).status_code == 200
    return a


def verified(client, s, corrections, kind="correction"):
    email = f"req-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"/public/{s['site']}/requests", json={"kind": kind, "email": email, "corrections": corrections})
    assert r.status_code == 201, r.text
    code = re.search(r"\b(\d{6})\b", next(b for to, _, b in drain()[0] if to == email)).group(1)
    assert client.post(f"/public/{s['site']}/requests/{r.json()['case_id']}/verify", json={"code": code}).status_code == 200
    return r.json()["case_id"]


def test_intake_checks_the_new_values(client, tenant):
    s = setup(client, tenant)
    for kind, corrections in (("erasure", {"PERSON": "Asha Rao"}),         # only with a correction request
                              ("correction", {"PERSON": "<script>x</script>"}),
                              ("correction", {"PERSON": "Robert'); drop table--"}),
                              ("correction", {"PERSON": "4242"}),
                              ("correction", {"IN_MOBILE": "12345"}),
                              ("correction", {"EMAIL_ADDRESS": "not-an-email"}),
                              ("correction", {"IN_PAN": "ABCDE1234F"})):    # not a detail we correct
        r = client.post(f"/public/{s['site']}/requests",
                        json={"kind": kind, "email": "x@example.com", "corrections": corrections})
        assert r.status_code == 422, (kind, corrections)


def test_correction_round_trip(client, tenant):
    s = setup(client, tenant)
    crm = agent_correcting(client, tenant, ("crm.customers.email", "EMAIL_ADDRESS", 50),
                           ("crm.customers.full_name", "PERSON", 50), ("crm.orders.email", "EMAIL_ADDRESS", 50),
                           name="CRM db")
    hr = agent_correcting(client, tenant, ("hr.staff.email", "EMAIL_ADDRESS", 5), ("hr.staff.first_name", "PERSON", 5),
                          ("hr.staff.last_name", "PERSON", 5), name="HR db")   # two name columns: unclear
    case_id = verified(client, s, {"PERSON": "  Asha   Rao ", "IN_MOBILE": "+91 98765 43210"})
    answer(crm, [("CRM db", "crm.customers.email", 1), ("CRM db", "crm.orders.email", 2)])
    answer(hr, [("HR db", "hr.staff.email", 1)])

    case, _ = tasks(client, tenant, case_id)
    assert case["corrections"] == [{"what": "Person name", "value": "Asha Rao"}, {"what": "Mobile number", "value": "9876543210"}]
    seen = client.get(f"/cases/{case_id}", headers=token(tenant, "analyst")).json()
    assert [x["value"] for x in seen["corrections"]] == [None, None]                    # values only for Owner and DPO
    assert case["correction_plan"] == {"changes": [{"source": "CRM db", "table": "crm.customers",
                                                    "column": "full_name", "what": "Person name"}],
                                       "by_hand": ["HR db"]}

    url = f"/cases/{case_id}/correct"
    assert client.post(url, headers=token(tenant, "analyst")).status_code == 403
    assert client.post(url, headers=token(cli.create_tenant("other", dsn=TEST_DSN), "dpo")).status_code == 404
    assert client.post(url, headers=token(tenant, "dpo")).json() == {"jobs": 1, "locations": 1, "by_hand": ["HR db"]}
    assert client.post(url, headers=token(tenant, "dpo")).status_code == 409                       # already waiting
    assert post(hr, "/agent/v1/jobs/claim", {}).json() == []                                       # HR left to a person

    [job] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert job["action"] == "correct" and job["changes"] == {"PERSON": "Asha Rao", "IN_MOBILE": "9876543210"}
    assert job["locations"] == [{"source": "CRM db", "location": "crm.customers.email", "kind": "email", "expected": 1,
                                 "set": [{"column": "full_name", "category": "PERSON"}]}]
    res = {"matches": [{"source": "CRM db", "location": "crm.customers.email", "count": 1}]}
    assert post(crm, f"/agent/v1/jobs/{job['id']}/result",
                {"matches": [{**res["matches"][0], "how": "deleted"}]}).status_code == 422   # not an erasure
    assert post(crm, f"/agent/v1/jobs/{job['id']}/result", {**res, "file": {"sha256": SHA, "bytes": 300}}).status_code == 200

    case, t = tasks(client, tenant, case_id)
    assert t["CRM db"]["status"] == "done" and f"correction-{job['id']}.json" in t["CRM db"]["note"]
    assert "crm.customers.full_name" in t["CRM db"]["note"] and t["HR db"]["status"] == "open"
    with psycopg.connect(TEST_DSN) as c:   # the new values are wiped from the job
        assert c.execute("select changes_enc, identifier_enc from find_jobs where id = %s", (job["id"],)).fetchone() == (None, None)


def test_correction_stays_open_without_a_receipt(client, tenant):
    s = setup(client, tenant)
    crm = agent_correcting(client, tenant, ("crm.customers.email", "EMAIL_ADDRESS", 50),
                           ("crm.customers.full_name", "PERSON", 50), name="CRM db")
    case_id = verified(client, s, {"PERSON": "Asha Rao"})
    answer(crm, [("CRM db", "crm.customers.email", 1)])
    client.post(f"/cases/{case_id}/correct", headers=token(tenant, "dpo"))
    [job] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert post(crm, f"/agent/v1/jobs/{job['id']}/result",
                {"matches": [{"source": "CRM db", "location": "crm.customers.email", "count": 1}]}).status_code == 200
    _, t = tasks(client, tenant, case_id)
    assert t["CRM db"]["status"] == "open" and "did not finish" in t["CRM db"]["note"]


def test_correction_needs_details_the_switch_and_a_correction_case(client, tenant):
    s = setup(client, tenant)
    off = agent_correcting(client, tenant, ("crm.customers.email", "EMAIL_ADDRESS", 50),
                           ("crm.customers.full_name", "PERSON", 50), name="CRM db", on=False)
    for corrections, kind, why in (({}, "correction", "by hand"),                 # free text only
                                   ({"PERSON": "Asha Rao"}, "correction", "switched on"),
                                   ({}, "erasure", "only correction requests")):
        case_id = verified(client, s, corrections, kind)
        answer(off, [("CRM db", "crm.customers.email", 1)])
        r = client.post(f"/cases/{case_id}/correct", headers=token(tenant, "dpo"))
        assert r.status_code == 409 and why in r.json()["detail"], r.text
