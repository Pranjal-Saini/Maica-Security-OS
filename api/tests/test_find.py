"""Auto-find a person's data: jobs go only to the right agent, carry the email once, come back as
counts for the asked locations only, and leave no email behind."""
import base64
import json
import time

import psycopg

from app import cli
from conftest import TEST_DSN, token
from test_agents import Agent, scan
from test_week3 import setup, submit


def post(agent, path, payload):
    body = json.dumps(payload).encode()
    ts = str(int(time.time()))
    sig = agent.key.sign(b"\n".join([b"POST", path.encode(), ts.encode(), body]))
    return agent.client.post(path, content=body, headers={"content-type": "application/json", "x-agent-id": agent.id,
                                                          "x-timestamp": ts, "x-signature": base64.b64encode(sig).decode()})


def verified_case(client, s):
    req, requester, code = submit(client, s)
    assert client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": code}).status_code == 200
    return req["case_id"], requester


def test_find_job_round_trip(client, tenant):
    s = setup(client, tenant)            # before the scans: it declares an "Email address" category by hand
    crm = Agent(client, tenant)
    crm.send(scan(("crm.customers.email", "EMAIL_ADDRESS", 50), ("crm.customers.pan", "IN_PAN", 20)))
    hr = Agent(client, tenant)
    hr.send(scan(("hr.staff.pan", "IN_PAN", 5), name="HR db"))          # no emails seen: no job
    case_id, requester = verified_case(client, s)

    assert post(hr, "/agent/v1/jobs/claim", {}).json() == []            # first in line, still not its job
    [job] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert job["email"] == requester.lower()
    assert job["locations"] == [{"source": "CRM db", "location": "crm.customers.email", "kind": "email"}]   # only email locations
    assert post(crm, "/agent/v1/jobs/claim", {}).json() == []           # claimed once

    url = f"/agent/v1/jobs/{job['id']}/result"
    assert post(crm, url, {"matches": [{"source": "CRM db", "location": "crm.customers.pan", "count": 1}]}).status_code == 422
    assert post(crm, url, {"matches": [{"source": "CRM db", "location": "a@b.in", "count": 1}]}).status_code == 422
    assert post(crm, url, {"matches": [{"source": "CRM db", "location": "crm.customers.email", "count": 2}],
                           "extra": 1}).status_code == 422
    assert post(hr, url, {"matches": []}).status_code == 409           # not hr's job
    assert post(crm, url, {"matches": [{"source": "CRM db", "location": "crm.customers.email", "count": 2}]}).status_code == 200
    assert post(crm, url, {"matches": []}).status_code == 409          # answered once

    found = client.get(f"/cases/{case_id}", headers=token(tenant, "analyst")).json()["find"]
    assert [(m["system"], m["location"], m["matches"]) for m in found["matches"]] == [("CRM db", "crm.customers.email", 2)]
    assert [j["status"] for j in found["jobs"]] == ["done"]
    with psycopg.connect(TEST_DSN) as c:
        assert c.execute("select identifier_enc from find_jobs where id = %s", (job["id"],)).fetchone()[0] is None
        log = "\n".join(e for (e,) in c.execute("select entry from audit_log where tenant_id = %s", (tenant,)))
    assert requester not in log and requester.lower() not in log


def test_find_jobs_stay_in_their_tenant_and_search_again(client, tenant):
    s = setup(client, tenant)
    mine = Agent(client, tenant)
    mine.send(scan(("crm.customers.email", "EMAIL_ADDRESS", 9)))
    other = cli.create_tenant("other", dsn=TEST_DSN)
    theirs = Agent(client, other)
    theirs.send(scan(("crm.customers.email", "EMAIL_ADDRESS", 9)))
    case_id, _ = verified_case(client, s)
    assert post(theirs, "/agent/v1/jobs/claim", {}).json() == []

    assert client.post(f"/cases/{case_id}/find", headers=token(tenant, "analyst")).status_code == 403
    assert client.post(f"/cases/{case_id}/find", headers=token(other, "owner")).status_code == 404
    assert client.post(f"/cases/{case_id}/find", headers=token(tenant, "dpo")).json() == {"jobs": 1}
    jobs = client.get(f"/cases/{case_id}", headers=token(tenant, "dpo")).json()["find"]["jobs"]
    assert sorted(j["status"] for j in jobs) == ["expired", "pending"]   # the first job was replaced
    with psycopg.connect(TEST_DSN) as c:
        assert c.execute("select count(*) from find_jobs where case_id = %s and status = 'expired'"
                         " and identifier_enc is not null", (case_id,)).fetchone()[0] == 0
    assert len(post(mine, "/agent/v1/jobs/claim", {}).json()) == 1


def test_revoked_agent_gets_no_job(client, tenant):
    s = setup(client, tenant)
    a = Agent(client, tenant)
    a.send(scan(("crm.customers.email", "EMAIL_ADDRESS", 9)))
    client.post(f"/agents/{a.id}/revoke", headers=token(tenant, "owner"))
    case_id, _ = verified_case(client, s)
    assert client.get(f"/cases/{case_id}", headers=token(tenant, "owner")).json()["find"]["jobs"] == []
    assert post(a, "/agent/v1/jobs/claim", {}).status_code == 401


def test_find_reports_kinds_of_data_as_codes_only(client, tenant):
    from test_erasure import agent_with, tasks
    s = setup(client, tenant)
    crm = agent_with(client, tenant, ("crm.customers.email", "EMAIL_ADDRESS", 50), name="CRM db", erase=False)
    case_id, _ = verified_case(client, s)
    [job] = post(crm, "/agent/v1/jobs/claim", {}).json()
    url = f"/agent/v1/jobs/{job['id']}/result"
    match = {"source": "CRM db", "location": "crm.customers.email", "count": 2}
    for bad in (["ABCPE1234F"], ["IN_PAN"] * 9):                        # a value, or more codes than exist
        assert post(crm, url, {"matches": [{**match, "categories": bad}]}).status_code == 422
    assert post(crm, url, {"matches": [{**match, "categories": ["IN_PAN", "IN_MOBILE", "IN_PAN"]}]}).status_code == 200
    case, t = tasks(client, tenant, case_id)
    assert "Data held with them: Mobile number, PAN." in t["CRM db"]["note"]
    assert case["find"]["matches"][0]["categories"] == ["Mobile number", "PAN"]
