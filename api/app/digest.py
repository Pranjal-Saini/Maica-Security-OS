"""Weekly leadership digest (wireframe: Compliance overview). Run once a week from a scheduler:

  python -m app.digest                  # once: cron or EventBridge Scheduler, e.g. Mondays 09:00 IST
  python -m app.digest --every 3600     # or keep running: checks hourly, sends after Monday 09:00 IST

Runs as sos_app, one tenant at a time under RLS, so the numbers are exactly the dashboard's. Goes to
the DPO email in Settings (and the chat channels) when the digest is switched on; at most once per
tenant per ISO week, however often it runs. Carries no personal data: counts, duty names, deadlines.
"""
import argparse
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import psycopg
from psycopg.rows import dict_row

from . import outbox
from .dashboard import build_overview
from .db import APP_DSN
from .reminders import WEB_URL


IST = timezone(timedelta(hours=5, minutes=30))


def due(now: datetime) -> bool:
    """Any time in the week except Monday before 09:00 IST, so a run that was down Monday catches up."""
    ist = now.astimezone(IST)
    return not (ist.weekday() == 0 and ist.hour < 9)


def week_of(day: date) -> str:
    y, w, _ = day.isocalendar()
    return f"{y}-W{w:02d}"


def compose(org: dict, o: dict, week: str) -> tuple[str, str, str]:
    r, n = o["readiness"], o["counts"]
    soon = [d for d in o["deadlines"] if (d["due_at"] - datetime.now(timezone.utc)).days < 7]
    lines = [f"Weekly privacy digest for {org.get('legal_name') or 'your organisation'}, {week}", "",
             f"Readiness: {r['score']}/100. {o['days_to_dpdp']} days until most DPDP duties apply.", "",
             "Biggest gaps:"]
    lines += [f"- {g['duty']}: {g['status']} (owner: {g['owner'] or 'nobody yet'})" for g in r["gaps"][:5]] or ["- none"]
    lines += ["", f"Rights requests: {n['open_requests']} open, {n['overdue_requests']} overdue.",
              f"Breaches: {n['open_breaches']} open.", "", "Deadlines in the next 7 days (or overdue):"]
    lines += [f"- {'[DRILL] ' if d['is_drill'] else ''}{'Breach report: ' + d['label'] if d['kind'] == 'breach' else d['label'] + ' request'}"
              f", due {d['due_at']:%d %b %Y %H:%M} UTC" for d in soon] or ["- none"]
    lines += ["", f"Open the dashboard: {WEB_URL}/", "",
              "You get this because you are the DPO in Security OS. Switch it off in Settings."]
    subject = f"Weekly privacy digest: readiness {r['score']}/100"
    chat = (f"{subject}. {n['open_requests']} open rights requests ({n['overdue_requests']} overdue), "
            f"{n['open_breaches']} open breaches. {WEB_URL}/")
    return subject, "\n".join(lines), chat


def send_digests(dsn: str = APP_DSN, today: date | None = None) -> int:
    week = week_of(today or datetime.now(timezone.utc).date())
    subject_id = uuid.uuid5(uuid.NAMESPACE_URL, f"securityos:digest:{week}")
    with psycopg.connect(dsn, row_factory=dict_row) as c:
        tenants = [str(r["tenant_id"]) for r in c.execute("select tenant_id from digest_tenants()")]
    sent = 0
    for tenant in tenants:  # one transaction per tenant: one tenant's failure doesn't block the rest
        with psycopg.connect(dsn, row_factory=dict_row) as c:
            c.execute("select set_config('app.tenant_id', %s, true), set_config('app.actor', 'digest', true)", (tenant,))
            org = c.execute("select legal_name, dpo_email from org_settings").fetchone()
            if not c.execute("insert into reminders (kind, subject_id, sent_to) values ('weekly_digest', %s, %s)"
                             " on conflict do nothing returning id", (subject_id, org["dpo_email"])).fetchone():
                continue  # already sent this week
            subject, body, chat = compose(org, build_overview(c), week)
            outbox.enqueue_email(c, tenant, org["dpo_email"], subject, body)
            outbox.enqueue_chat(c, tenant, chat)
            sent += 1
    return sent


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--every", type=int, help="keep running, checking every N seconds")
    a = p.parse_args()
    while True:
        now = datetime.now(timezone.utc)
        if not a.every or due(now):
            print(f"{now:%Y-%m-%d %H:%M} digests queued: {send_digests(today=now.astimezone(IST).date())}", flush=True)
        if not a.every:
            break
        time.sleep(a.every)
