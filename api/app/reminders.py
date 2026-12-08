"""Deadline reminders: rights requests due within 7 days or overdue, and breaches with under 24 hours
left on the 72-hour Board clock (or past it). Emailed once per deadline to the duty owner set on the
dashboard (duties `rights` and `breach`); no owner, no reminder. The outbox worker calls
enqueue_reminders() about once a minute. Emails carry no requester identity, only a link.
"""
import os
from datetime import timezone

import psycopg
from psycopg.rows import dict_row

from . import outbox

WEB_URL = os.environ.get("SOS_WEB_URL", "http://localhost:3000").rstrip("/")

# Runs as sos_worker across all tenants; it can read only these columns (migrations/006_worker_role.sql).
RIGHTS = ("select c.tenant_id, c.id, c.kind as what, c.due_at, false as is_drill, o.owner_email,"
          " case when c.due_at < now() then 'rights_overdue' else 'rights_due_soon' end as reminder"
          " from cases c join duty_owners o on o.tenant_id = c.tenant_id and o.duty = 'rights'"
          " where c.status = 'open' and c.due_at < now() + interval '7 days'")
BREACHES = ("select b.tenant_id, b.id, b.title as what, b.aware_at + interval '72 hours' as due_at, b.is_drill,"
            " o.owner_email, case when b.aware_at + interval '72 hours' < now()"
            " then 'breach_overdue' else 'breach_due_soon' end as reminder"
            " from breaches b join duty_owners o on o.tenant_id = b.tenant_id and o.duty = 'breach'"
            " where b.status <> 'closed' and b.board_reported_at is null"
            " and b.aware_at + interval '72 hours' < now() + interval '24 hours'")


def _message(r: dict) -> tuple[str, str]:
    due = r["due_at"].astimezone(timezone.utc).strftime("%d %b %Y %H:%M UTC")
    drill = "[DRILL] " if r["is_drill"] else ""
    footer = "\n\nYou get this because you own this duty in Security OS. Change owners on the dashboard."
    if r["reminder"].startswith("rights"):
        link = f"{WEB_URL}/requests/view/?id={r['id']}"
        if r["reminder"] == "rights_overdue":
            return (f"Overdue: {r['what']} request was due {due}",
                    f"A {r['what']} request was due on {due} and is still open.\nOpen it: {link}{footer}")
        return (f"Due soon: {r['what']} request due {due}",
                f"A {r['what']} request is due on {due}.\nOpen it: {link}{footer}")
    link = f"{WEB_URL}/breaches/view/?id={r['id']}"
    if r["reminder"] == "breach_overdue":
        return (f"{drill}Overdue: breach report to the Board was due {due}",
                f"The 72-hour Board report for breach \"{r['what']}\" was due on {due} and isn't marked sent.\n"
                f"Open it: {link}{footer}")
    return (f"{drill}Under 24 hours: breach report to the Board due {due}",
            f"The 72-hour Board report for breach \"{r['what']}\" is due on {due}.\nOpen it: {link}{footer}")


def enqueue_reminders(dsn=outbox.WORKER_DSN) -> int:
    """Queue every reminder that is due and not yet sent; returns how many were queued."""
    sent = 0
    with psycopg.connect(dsn, row_factory=dict_row) as c:
        c.execute("select set_config('app.actor', 'reminders', true)")
        for r in c.execute(RIGHTS).fetchall() + c.execute(BREACHES).fetchall():
            tenant = str(r["tenant_id"])
            c.execute("select set_config('app.tenant_id', %s, true)", (tenant,))  # outbox and audit rows
            if c.execute("insert into reminders (kind, subject_id, sent_to) values (%s, %s, %s)"
                         " on conflict do nothing returning id", (r["reminder"], r["id"], r["owner_email"])).fetchone():
                subject, body = _message(r)
                outbox.enqueue_email(c, tenant, r["owner_email"], subject, body)
                outbox.enqueue_chat(c, tenant, subject + "\n" + body.split("\n\n")[0])  # without the email footer
                sent += 1
    return sent
