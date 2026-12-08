"""Deadline reminders: sent once, to the right tenant's duty owner, without requester identity."""
import json
import uuid
from datetime import datetime, timedelta, timezone

import psycopg

from app.reminders import enqueue_reminders
from conftest import TEST_DSN, WORKER_DSN, token
from test_week3 import drain, setup, submit


def owner(client, tenant, duty):
    email = f"{duty}-{uuid.uuid4().hex[:6]}@acme.test"
    assert client.put(f"/dashboard/owners/{duty}", json={"owner_email": email}, headers=token(tenant, "dpo")).status_code == 200
    return email


def mails_to(addr):
    enqueue_reminders(WORKER_DSN)
    emails, _ = drain()
    return [(subj, body) for to, subj, body in emails if to == addr]


def test_rights_reminders_once_each_without_identity(client, tenant):
    s = setup(client, tenant)
    req, requester, code = submit(client, s)
    client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": code})
    to = owner(client, tenant, "rights")
    assert mails_to(to) == []  # due in 30 days: nothing yet

    with psycopg.connect(TEST_DSN) as c:
        c.execute("update cases set due_at = now() + interval '3 days' where id = %s", (req["case_id"],))
    [(subj, body)] = mails_to(to)
    assert subj.startswith("Due soon: erasure request") and f"/requests/view/?id={req['case_id']}" in body
    assert requester not in body and requester.split("@")[0] not in subj + body
    assert mails_to(to) == []  # sent once

    with psycopg.connect(TEST_DSN) as c:
        c.execute("update cases set due_at = now() - interval '1 day' where id = %s", (req["case_id"],))
    [(subj, _)] = mails_to(to)
    assert subj.startswith("Overdue:")
    assert mails_to(to) == []

    with psycopg.connect(TEST_DSN) as c:  # each reminder is audited as the worker
        rows = c.execute("select entry from audit_log where tenant_id = %s and entry like %s",
                         (tenant, '%"reminders"%')).fetchall()
    kinds = {json.loads(e)["row"]["kind"] for (e,) in rows if json.loads(e)["actor"] == "reminders"}
    assert kinds == {"rights_due_soon", "rights_overdue"}


def test_breach_reminders_thresholds_drills_and_isolation(client, tenant):
    dpo = token(tenant, "dpo")
    other = __import__("app.cli", fromlist=["x"]).create_tenant("other", dsn=TEST_DSN)
    other_to = owner(client, other, "breach")       # registered first, so a missing tenant join would pick it
    to = owner(client, tenant, "breach")
    ago = lambda h: (datetime.now(timezone.utc) - timedelta(hours=h)).isoformat()  # noqa: E731
    new = lambda title, h, **kw: client.post("/breaches", json={"title": title, "aware_at": ago(h), **kw}, headers=dpo).json()  # noqa: E731
    new("Fresh", 10)                                 # 62 h left: no reminder
    new("Soon", 50)                                  # 22 h left
    new("Late", 80)                                  # past 72 h: overdue only
    new("Practice", 55, is_drill=True)               # drills rehearse the reminders too
    done = new("Reported", 60)
    client.post(f"/breaches/{done['id']}/checklist/report_board", json={"done": True}, headers=dpo)

    enqueue_reminders(WORKER_DSN)
    emails, _ = drain()                              # one drain: see every recipient
    opened = [subj for addr, subj, _ in emails if addr == to and "Breach reported:" in subj]
    assert len(opened) == 5 and "[DRILL] Breach reported: Practice (medium)" in opened  # told at once, each breach
    got = sorted(subj for addr, subj, _ in emails if addr == to and "Breach reported:" not in subj)
    assert len(got) == 3, got
    assert got[0].startswith("Overdue: breach report") and got[1].startswith("Under 24 hours")
    assert got[2].startswith("[DRILL] Under 24 hours")
    assert not [e for e in emails if e[0] == other_to]  # another tenant's owner hears nothing
    assert mails_to(to) == []


def test_no_duty_owner_no_reminder(client, tenant):
    client.post("/breaches", json={"title": "Unowned", "aware_at": (datetime.now(timezone.utc) - timedelta(hours=50)).isoformat()},
                headers=token(tenant, "dpo"))
    enqueue_reminders(WORKER_DSN)
    with psycopg.connect(TEST_DSN) as c:
        assert c.execute("select count(*) from reminders where tenant_id = %s", (tenant,)).fetchone()[0] == 0
