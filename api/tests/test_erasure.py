"""Automatic rights requests (D72): search results close tasks, a DPO approves erasure, the agent erases
only on systems where the client switched it on, and the case becomes ready for review."""
import psycopg

from app import cli
from conftest import TEST_DSN, token
from test_agents import Agent, scan
from test_find import post, verified_case
from test_week3 import drain, setup, submit


def agent_with(client, tenant, *findings, name, erase):
    a = Agent(client, tenant)
    payload = scan(*findings, name=name)
    payload["system"]["erase_enabled"] = erase
    assert a.send(payload).status_code == 200
    return a


def answer(agent, counts):
    [job] = post(agent, "/agent/v1/jobs/claim", {}).json()
    r = post(agent, f"/agent/v1/jobs/{job['id']}/result",
             {"matches": [{"source": src, "location": loc, "count": n} for src, loc, n in counts]})
    assert r.status_code == 200, r.text
    return job


def tasks(client, tenant, case_id):
    case = client.get(f"/cases/{case_id}", headers=token(tenant, "dpo")).json()
    return case, {t["system"]: t for t in case["tasks"]}


def test_erasure_runs_itself_after_dpo_approval(client, tenant):
    s = setup(client, tenant)                                   # also a manual "CRM" system: a person checks it
    client.put("/dashboard/owners/rights", json={"owner_email": "rights@demo.test"}, headers=token(tenant, "dpo"))
    crm = agent_with(client, tenant, ("crm.customers.email", "EMAIL_ADDRESS", 50), name="CRM db", erase=True)
    hr = agent_with(client, tenant, ("hr.staff.email", "EMAIL_ADDRESS", 5), name="HR db", erase=False)
    case_id, requester = verified_case(client, s)

    answer(crm, [("CRM db", "crm.customers.email", 2)])
    answer(hr, [("HR db", "hr.staff.email", 0)])
    case, t = tasks(client, tenant, case_id)
    assert t["HR db"]["status"] == "not_found" and t["HR db"]["done_by"] == f"agent:{hr.id}"
    assert t["CRM db"]["status"] == "open" and "Found 2 records" in t["CRM db"]["note"]
    assert t["CRM"]["status"] == "open" and case["ready_at"] is None

    url = f"/cases/{case_id}/erase"
    assert client.post(url, headers=token(tenant, "analyst")).status_code == 403
    assert client.post(url, headers=token(cli.create_tenant("other", dsn=TEST_DSN), "owner")).status_code == 404
    assert client.post(url, headers=token(tenant, "dpo")).json() == {"jobs": 1, "locations": 1}
    assert client.post(url, headers=token(tenant, "dpo")).status_code == 409            # already waiting
    assert post(hr, "/agent/v1/jobs/claim", {}).json() == []                              # erasure off there

    [job] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert job["action"] == "erase" and job["email"] == requester.lower()
    assert job["locations"] == [{"source": "CRM db", "location": "crm.customers.email", "kind": "email", "expected": 2}]
    post(crm, f"/agent/v1/jobs/{job['id']}/result", {"matches": [{"source": "CRM db", "location": "crm.customers.email", "count": 2}]})
    _, t = tasks(client, tenant, case_id)
    assert t["CRM db"]["status"] == "done" and t["CRM db"]["note"].startswith("Erased 2 records automatically")

    drain()
    client.patch(f"/cases/{case_id}/tasks/{t['CRM']['id']}", json={"status": "done", "note": "deleted by hand"},
                 headers=token(tenant, "analyst"))
    case, _ = tasks(client, tenant, case_id)
    assert case["ready_at"]
    assert "CRM db: your records were erased" in case["draft"] and "HR db: no records about you were found" in case["draft"]
    emails, _ = drain()
    [(to, body)] = [(to, b) for to, subj, b in emails if subj == "Ready for review: erasure request"]
    assert to == "rights@demo.test" and requester not in body
    assert client.post(url, headers=token(tenant, "dpo")).status_code == 409             # nothing left to erase

    client.patch(f"/cases/{case_id}/tasks/{t['CRM']['id']}", json={"status": "open"}, headers=token(tenant, "dpo"))
    assert tasks(client, tenant, case_id)[0]["ready_at"] is None                          # reopened: not ready
    with psycopg.connect(TEST_DSN) as c:
        assert c.execute("select count(*) from find_jobs where case_id = %s and identifier_enc is not null",
                         (case_id,)).fetchone()[0] == 0


def test_erasure_needs_switch_on_and_an_exact_result(client, tenant):
    s = setup(client, tenant)
    off = agent_with(client, tenant, ("mail.list.email", "EMAIL_ADDRESS", 9), name="Mail db", erase=False)
    on = agent_with(client, tenant, ("crm.customers.email", "EMAIL_ADDRESS", 9), name="CRM db", erase=True)
    case_id, _ = verified_case(client, s)
    answer(off, [("Mail db", "mail.list.email", 3)])
    answer(on, [("CRM db", "crm.customers.email", 0)])
    r = client.post(f"/cases/{case_id}/erase", headers=token(tenant, "dpo"))
    assert r.status_code == 409 and "switched on" in r.json()["detail"]   # matches only where erasure is off

    case2, _ = verified_case(client, s)
    answer(off, [("Mail db", "mail.list.email", 0)])
    answer(on, [("CRM db", "crm.customers.email", 2)])
    client.post(f"/cases/{case2}/erase", headers=token(tenant, "dpo"))
    answer(on, [("CRM db", "crm.customers.email", 1)])                   # deleted fewer than found
    _, t = tasks(client, tenant, case2)
    assert t["CRM db"]["status"] == "open" and "did not finish" in t["CRM db"]["note"]

    two = agent_with(client, tenant, ("a.t.email", "EMAIL_ADDRESS", 9), ("b.t.email", "EMAIL_ADDRESS", 9),
                     name="Two db", erase=False)
    case3, _ = verified_case(client, s)
    for a in (off, on):
        answer(a, [])
    answer(two, [("Two db", "a.t.email", 0)])                           # b.t.email unanswered (agent error)
    _, t = tasks(client, tenant, case3)
    assert t["Two db"]["status"] == "open" and "could not finish" in t["Two db"]["note"]

    access, _, code = submit(client, s, kind="access")
    client.post(f"/public/{s['site']}/requests/{access['case_id']}/verify", json={"code": code})
    assert client.post(f"/cases/{access['case_id']}/erase", headers=token(tenant, "dpo")).status_code == 409


def test_erasure_blanks_fields_when_rows_cant_be_deleted_and_leaves_the_task_open(client, tenant):
    from test_agents import Agent
    s = setup(client, tenant)
    crm = Agent(client, tenant)
    payload = scan(("crm.customers.email", "EMAIL_ADDRESS", 50), ("crm.customers.pan", "IN_PAN", 20),
                   ("crm.orders.email", "EMAIL_ADDRESS", 9), name="CRM db")
    payload["system"].update(erase_enabled=True, connector="postgres")
    assert crm.send(payload).status_code == 200
    case_id, _ = verified_case(client, s)
    [find] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert post(crm, f"/agent/v1/jobs/{find['id']}/result", {"matches": [               # a search can't say "how"
        {"source": "CRM db", "location": "crm.customers.email", "count": 2, "how": "deleted"}]}).status_code == 422
    post(crm, f"/agent/v1/jobs/{find['id']}/result", {"matches": [
        {"source": "CRM db", "location": "crm.customers.email", "count": 2},
        {"source": "CRM db", "location": "crm.orders.email", "count": 0}]})

    client.post(f"/cases/{case_id}/erase", headers=token(tenant, "dpo"))
    [job] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert job["locations"] == [{"source": "CRM db", "location": "crm.customers.email", "kind": "email", "expected": 2,
                                 "blank": ["email", "pan"]}]                    # same table only
    post(crm, f"/agent/v1/jobs/{job['id']}/result", {"matches": [
        {"source": "CRM db", "location": "crm.customers.email", "count": 2, "how": "anonymised"}]})
    case, t = tasks(client, tenant, case_id)
    assert t["CRM db"]["status"] == "open" and "blanked (email, pan)" in t["CRM db"]["note"]
    assert [m["how"] for m in case["find"]["matches"] if m["action"] == "erase"] == ["anonymised"]
