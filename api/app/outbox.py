"""Transactional outbox: webhooks and emails are written in the same transaction as the change
that caused them, then delivered by a worker with retries.

  python -m app.outbox          # worker loop; also queues deadline reminders (app/reminders.py) every minute

Webhook requests carry  x-sos-event  and  x-sos-signature: t=<unix>,v1=<hex HMAC-SHA256(secret, "t.body")>.
"""
import hashlib
import hmac
import ipaddress
import json
import os
import smtplib
import socket
import time
from email.message import EmailMessage
from urllib.parse import urlparse

import httpx
import psycopg
from psycopg.rows import dict_row

from . import crypto

# The worker's own login: every tenant's queue, nothing else (migrations/006_worker_role.sql).
WORKER_DSN = os.environ.get("SOS_WORKER_DSN", "postgresql://sos_worker:sos_worker_dev@localhost:5434/securityos")
MAX_ATTEMPTS = 10


# ---- enqueue (inside a tenant transaction) ----------------------------------------------

def enqueue_event(c, tenant_id: str, event: str, data: dict) -> int:
    hooks = c.execute("select id from webhooks where %s = any(events)", (event,)).fetchall()
    payload = json.dumps({"event": event, "data": data}, default=str)
    for h in hooks:
        c.execute("insert into outbox (kind, webhook_id, payload_enc) values ('webhook', %s, %s)",
                  (h["id"], crypto.encrypt(tenant_id, payload)))
    return len(hooks)


def enqueue_email(c, tenant_id: str, to: str, subject: str, body: str):
    payload = json.dumps({"to": to, "subject": subject, "body": body})
    c.execute("insert into outbox (kind, payload_enc) values ('email', %s)", (crypto.encrypt(tenant_id, payload),))


def enqueue_chat(c, tenant_id: str, text: str) -> int:
    """Copy an alert to the tenant's Slack / Teams channels (Settings). Text only: never personal data.
    Filters by tenant explicitly because the worker's role sees every tenant's settings."""
    row = c.execute("select slack_url_enc, teams_url_enc from org_settings where tenant_id = %s", (tenant_id,)).fetchone()
    urls = [crypto.decrypt(tenant_id, enc) for enc in (row["slack_url_enc"], row["teams_url_enc"]) if enc] if row else []
    for url in urls:
        c.execute("insert into outbox (kind, payload_enc) values ('chat', %s)",
                  (crypto.encrypt(tenant_id, json.dumps({"url": url, "text": text})),))
    return len(urls)


# ---- delivery ---------------------------------------------------------------------------

def allow_private() -> bool:
    return os.environ.get("SOS_WEBHOOK_ALLOW_PRIVATE") == "1"  # dev and tests only


def check_webhook_url(url: str):
    """SSRF guard: https only, and the host must resolve to public addresses only."""
    u = urlparse(url)
    if u.scheme != "https" and not allow_private():
        raise ValueError("webhook url must be https")
    if not u.hostname:
        raise ValueError("webhook url has no host")
    if allow_private():
        return
    # ponytail: checked at send time, not pinned; a DNS rebind between check and connect is possible.
    for info in socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("webhook host resolves to a private address")


def sign_webhook(secret: str, ts: str, body: bytes) -> str:
    return "t=%s,v1=%s" % (ts, hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest())


def send_smtp(to: str, subject: str, body: str):
    msg = EmailMessage()
    msg["From"] = os.environ.get("SOS_MAIL_FROM", "privacy@securityos.local")
    msg["To"], msg["Subject"] = to, subject
    msg.set_content(body)
    with smtplib.SMTP(os.environ.get("SOS_SMTP_HOST", "localhost"), int(os.environ.get("SOS_SMTP_PORT", "1025"))) as s:
        if os.environ.get("SOS_SMTP_STARTTLS") == "1":
            s.starttls()
        if user := os.environ.get("SOS_SMTP_USER"):
            s.login(user, os.environ["SOS_SMTP_PASSWORD"])
        s.send_message(msg)


def _deliver(job, http, smtp):
    tenant = str(job["tenant_id"])
    payload = crypto.decrypt(tenant, job["payload_enc"])
    if job["kind"] == "email":
        p = json.loads(payload)
        smtp(p["to"], p["subject"], p["body"])
        return
    if job["kind"] == "chat":  # Slack and Teams incoming webhooks both accept {"text": ...}
        p = json.loads(payload)
        check_webhook_url(p["url"])
        try:
            r = http.post(p["url"], json={"text": p["text"]}, timeout=10, follow_redirects=False)
        except httpx.HTTPError as e:  # its message names the URL, which is a secret: keep it out of last_error
            raise RuntimeError(f"chat delivery failed: {type(e).__name__}") from None
        if r.status_code >= 400:
            raise RuntimeError(f"chat endpoint returned {r.status_code}")
        return
    check_webhook_url(job["url"])
    body, ts = payload.encode(), str(int(time.time()))
    r = http.post(job["url"], content=body, timeout=10, follow_redirects=False, headers={
        "content-type": "application/json", "x-sos-event": json.loads(payload)["event"],
        "x-sos-signature": sign_webhook(crypto.decrypt(tenant, job["secret_enc"]), ts, body)})
    r.raise_for_status()


def run_once(dsn=WORKER_DSN, http=httpx, smtp=send_smtp, batch=50) -> int:
    """Deliver due jobs across all tenants, as sos_worker.
    ponytail: holds row locks during HTTP calls; fine for small batches, split claim/deliver if slow."""
    with psycopg.connect(dsn, row_factory=dict_row) as c:
        jobs = c.execute(
            "select o.*, w.url, w.secret_enc from outbox o left join webhooks w on w.id = o.webhook_id"
            " where o.done_at is null and o.next_at <= now() and o.attempts < %s"
            " order by o.id limit %s for update of o skip locked", (MAX_ATTEMPTS, batch)).fetchall()
        for job in jobs:
            try:
                _deliver(job, http, smtp)
                c.execute("update outbox set done_at = now(), attempts = attempts + 1, last_error = null"
                          " where id = %s", (job["id"],))
            except Exception as e:  # retry with exponential backoff: 1, 2, 4 ... minutes
                c.execute("update outbox set attempts = attempts + 1, last_error = %s,"
                          " next_at = now() + interval '1 minute' * power(2, attempts) where id = %s",
                          (f"{type(e).__name__}: {e}"[:500], job["id"]))
    return len(jobs)


if __name__ == "__main__":
    from .reminders import enqueue_reminders
    last_reminders = 0.0
    while True:
        if time.monotonic() - last_reminders > 60:
            last_reminders = time.monotonic()
            try:
                enqueue_reminders()
            except Exception as e:  # a reminder bug must not stop delivery of everything else
                print(f"reminders failed: {type(e).__name__}: {e}", flush=True)
        if run_once():
            continue
        time.sleep(5)
