"""Access copies (D73): a DPO asks for a copy, the agent writes it on the client's server and sends back
only counts plus the file's SHA-256 and size; the task closes only when every count matches."""
from app import cli
from conftest import TEST_DSN, token
from test_erasure import agent_with, answer, tasks
from test_find import post
from test_week3 import setup, submit

SHA = "ab" * 32


def access_case(client, s):
    req, requester, code = submit(client, s, kind="access")
    client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": code})
    return req["case_id"], requester


def test_access_copy_round_trip(client, tenant):
    s = setup(client, tenant)
    crm = agent_with(client, tenant, ("crm.customers.email", "EMAIL_ADDRESS", 50), name="CRM db", erase=False)
    hr = agent_with(client, tenant, ("hr.staff.email", "EMAIL_ADDRESS", 5), name="HR db", erase=False)
    case_id, requester = access_case(client, s)
    answer(crm, [("CRM db", "crm.customers.email", 3)])
    answer(hr, [("HR db", "hr.staff.email", 0)])

    url = f"/cases/{case_id}/export"
    assert client.post(url, headers=token(tenant, "analyst")).status_code == 403
    assert client.post(url, headers=token(cli.create_tenant("other", dsn=TEST_DSN), "dpo")).status_code == 404
    assert client.post(f"/cases/{case_id}/erase", headers=token(tenant, "dpo")).status_code == 409   # not erasure
    assert client.post(url, headers=token(tenant, "dpo")).json() == {"jobs": 1, "locations": 1}  # no switch needed
    assert client.post(url, headers=token(tenant, "dpo")).status_code == 409                       # already waiting

    [job] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert job["action"] == "export" and job["email"] == requester.lower()
    assert job["locations"] == [{"source": "CRM db", "location": "crm.customers.email", "kind": "email", "expected": 3}]
    res = {"matches": [{"source": "CRM db", "location": "crm.customers.email", "count": 3}]}
    for bad in ({**res, "file": {"sha256": "not-a-hash", "bytes": 10}},
                {**res, "file": {"sha256": SHA, "bytes": 10, "name": requester}}):   # strict: nothing extra
        assert post(crm, f"/agent/v1/jobs/{job['id']}/result", bad).status_code == 422
    assert post(crm, f"/agent/v1/jobs/{job['id']}/result", {**res, "file": {"sha256": SHA, "bytes": 812}}).status_code == 200

    case, t = tasks(client, tenant, case_id)
    assert t["CRM db"]["status"] == "done" and f"access-{job['id']}.json" in t["CRM db"]["note"]
    [export] = [j for j in case["find"]["jobs"] if j["action"] == "export"]
    assert export["file_sha256"] == SHA and export["file_bytes"] == 812
    assert "CRM db: your records are included in the copy" in case["draft"]


def test_access_copy_stays_open_without_a_file_or_exact_counts(client, tenant):
    s = setup(client, tenant)
    crm = agent_with(client, tenant, ("crm.customers.email", "EMAIL_ADDRESS", 50), name="CRM db", erase=False)
    erase_case, _, code = submit(client, s)
    client.post(f"/public/{s['site']}/requests/{erase_case['case_id']}/verify", json={"code": code})
    answer(crm, [("CRM db", "crm.customers.email", 2)])
    assert client.post(f"/cases/{erase_case['case_id']}/export", headers=token(tenant, "dpo")).status_code == 409

    for result in ({"matches": [], "error": "export_dir is not set in agent.toml"},              # no folder
                   {"matches": [{"source": "CRM db", "location": "crm.customers.email", "count": 1}],
                    "file": {"sha256": SHA, "bytes": 5}},                                      # fewer than found
                   {"matches": [{"source": "CRM db", "location": "crm.customers.email", "count": 2}]}):  # no file
        case_id, _ = access_case(client, s)
        answer(crm, [("CRM db", "crm.customers.email", 2)])
        client.post(f"/cases/{case_id}/export", headers=token(tenant, "dpo"))
        [job] = post(crm, "/agent/v1/jobs/claim", {}).json()
        assert post(crm, f"/agent/v1/jobs/{job['id']}/result", result).status_code == 200
        _, t = tasks(client, tenant, case_id)
        assert t["CRM db"]["status"] == "open" and "could not be prepared" in t["CRM db"]["note"]

    case_id, _ = access_case(client, s)                                     # a find job can't carry a file
    [job] = post(crm, "/agent/v1/jobs/claim", {}).json()
    assert post(crm, f"/agent/v1/jobs/{job['id']}/result",
                {"matches": [], "file": {"sha256": SHA, "bytes": 5}}).status_code == 422
