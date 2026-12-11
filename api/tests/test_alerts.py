"""Slack / Teams alerts and the weekly digest: right tenant, once, no personal data, no secret leaks."""
import json
import os
from datetime import date

import httpx
import psycopg

from app import cli, digest
from conftest import TEST_DSN, token
from test_week3 import allow_private, drain, setup, submit  # noqa: F401  (allow_private is a fixture)

APP_DSN = os.environ["SOS_APP_DSN"]
SLACK = "http://127.0.0.1:9/services/T000/B000/slack-secret"
TEAMS = "http://127.0.0.1:9/webhookb2/teams-secret"


def chat_texts(calls, url):
    return [json.loads(c.content)["text"] for c in calls if str(c.url) == url]


def test_breach_and_rights_alerts_reach_both_channels(client, tenant, allow_private):
    owner = token(tenant, "owner")
    assert client.put("/settings", json={"slack_url": SLACK, "teams_url": TEAMS}, headers=owner).status_code == 200
    s = setup(client, tenant)
    req, requester, code = submit(client, s)
    client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": code})
    r = client.post("/breaches", json={"title": "Laptop stolen", "is_drill": True}, headers=token(tenant, "analyst"))
    assert r.status_code == 201, r.text

    _, calls = drain()
    for url in (SLACK, TEAMS):
        texts = chat_texts(calls, url)
        assert any(t.startswith("[DRILL] Breach reported: Laptop stolen") for t in texts), texts
        assert any(t.startswith("New erasure request verified") for t in texts)
        assert not any(requester in t for t in texts)                     # no identity in chat


def test_failed_chat_delivery_keeps_the_url_out_of_the_queue(client, tenant, allow_private):
    client.put("/settings", json={"slack_url": SLACK}, headers=token(tenant, "owner"))
    client.post("/breaches", json={"title": "Phish", "is_drill": True}, headers=token(tenant, "dpo"))
    def fail_with(handler):
        drain(handler)
        with psycopg.connect(TEST_DSN) as c:
            errors = [e for (e,) in c.execute("select last_error from outbox where tenant_id = %s and kind = 'chat'", (tenant,))]
            c.execute("update outbox set next_at = now() where tenant_id = %s", (tenant,))  # due again for the next try
        return errors
    def unreachable(request):
        raise httpx.ConnectError(f"cannot reach {request.url}")
    for errors in (fail_with(lambda request: httpx.Response(500)), fail_with(unreachable)):
        assert errors and all(e and "secret" not in e and "127.0.0.1" not in e for e in errors), errors
    assert "ConnectError" in errors[0]


def test_weekly_digest_once_per_week_own_tenant_only(client, tenant, allow_private):
    owner = token(tenant, "owner")
    other = cli.create_tenant("other", dsn=TEST_DSN)
    client.post("/breaches", json={"title": "Other tenant incident"}, headers=token(other, "dpo"))
    client.put("/settings", json={"dpo_email": "dpo-other@demo.test", "digest_enabled": False}, headers=token(other, "owner"))
    client.post("/breaches", json={"title": "Our incident"}, headers=token(tenant, "dpo"))
    client.put("/settings", json={"legal_name": "Demo Co", "dpo_email": "dpo@demo.test", "slack_url": SLACK}, headers=owner)

    monday = date(2026, 12, 7)
    assert digest.send_digests(APP_DSN, monday) >= 1
    emails, calls = drain()
    [(subj, body)] = [(s_, b) for to, s_, b in emails if to == "dpo@demo.test" and "digest" in s_]
    score = client.get("/dashboard", headers=owner).json()["readiness"]["score"]
    assert subj == f"Weekly privacy digest: readiness {score}/100"           # the dashboard's number
    assert "Demo Co, 2026-W50" in body and "Breach report: Our incident" in body
    assert "Other tenant incident" not in body
    assert not [e for e in emails if e[0] == "dpo-other@demo.test"]           # switched off: nothing
    assert any(t.startswith("Weekly privacy digest") for t in chat_texts(calls, SLACK))

    digest.send_digests(APP_DSN, date(2026, 12, 10))                         # same ISO week: not again
    assert not [e for e in drain()[0] if e[0] == "dpo@demo.test" and "digest" in e[1]]
    digest.send_digests(APP_DSN, date(2026, 12, 14))                         # next week: again
    assert [e for e in drain()[0] if e[0] == "dpo@demo.test" and "digest" in e[1]]


def test_worker_reminders_post_only_to_their_own_tenants_channel(client, tenant, allow_private):
    from datetime import datetime, timedelta, timezone
    from app.reminders import enqueue_reminders
    from conftest import WORKER_DSN
    other = cli.create_tenant("other", dsn=TEST_DSN)
    other_slack = "http://127.0.0.1:9/services/OTHER/slack-secret"
    client.put("/settings", json={"slack_url": other_slack}, headers=token(other, "owner"))   # first row the worker sees
    client.put("/settings", json={"slack_url": SLACK}, headers=token(tenant, "owner"))
    client.put("/dashboard/owners/breach", json={"owner_email": "b@demo.test"}, headers=token(tenant, "dpo"))
    aware = (datetime.now(timezone.utc) - timedelta(hours=60)).isoformat()
    client.post("/breaches", json={"title": "Due soon", "aware_at": aware}, headers=token(tenant, "dpo"))
    drain()
    enqueue_reminders(WORKER_DSN)
    _, calls = drain()
    assert any("Under 24 hours" in t for t in chat_texts(calls, SLACK))
    assert chat_texts(calls, other_slack) == []


def test_digest_timer_waits_for_monday_morning_ist():
    from datetime import datetime, timezone

    from app.digest import due
    utc = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731   14 Dec 2026 is a Monday
    assert not due(utc(2026, 12, 14, 3, 0))      # Monday 08:30 IST
    assert due(utc(2026, 12, 14, 3, 30))         # Monday 09:00 IST
    assert due(utc(2026, 12, 16, 12, 0))         # Wednesday: catches up if it was down on Monday
    assert due(utc(2026, 12, 13, 18, 0))         # Sunday 23:30 IST: still last week, which was due
