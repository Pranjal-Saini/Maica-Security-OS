import hashlib
import hmac
import json
import re
import uuid

import httpx
import psycopg
import pytest
from cryptography.exceptions import InvalidTag

from app import crypto, outbox
from conftest import TEST_DSN, WORKER_DSN, token

ORIGIN = "https://shop.example.com"


def setup(client, tenant):
    """A tenant with a consent purpose, a legitimate-use purpose, a system holding data, a published notice and a site."""
    h = token(tenant, "dpo")
    mk = lambda path, body: client.post(path, json=body, headers=h).json()  # noqa: E731
    marketing = mk("/graph/purposes", {"name": "Marketing emails", "legal_basis": "consent"})
    payroll = mk("/graph/purposes", {"name": "Payroll", "legal_basis": "legitimate_use"})
    crm = mk("/graph/systems", {"name": "CRM", "kind": "database", "owner_email": "crm-owner@acme.test"})
    mk("/graph/systems", {"name": "Empty wiki", "kind": "saas"})  # holds no personal data: no task
    email = mk("/graph/data-categories", {"name": "Email address"})
    mk("/graph/processing-activities", {"system_id": crm["id"], "data_category_id": email["id"], "purpose_id": marketing["id"]})
    notice = mk("/notices", {"content": {"en": {"title": "Privacy notice", "body": "We use your email."},
                                         "hi": {"title": "गोपनीयता सूचना", "body": "हम आपका ईमेल उपयोग करते हैं।"}}})
    client.post(f"/notices/{notice['id']}/publish", headers=h)
    site = mk("/sites", {"name": "Shop", "allowed_origins": [ORIGIN]})
    return {"h": h, "marketing": marketing["id"], "payroll": payroll["id"], "crm": crm["id"],
            "notice": notice["id"], "site": site["site_key"], "secret": site["secret"]}


def anon():
    return f"anon:{uuid.uuid4()}"


def consent(client, s, principal, granted=True, purpose=None, **kw):
    body = {"principal": principal, "notice_id": s["notice"], "language": "en",
            "choices": {purpose or s["marketing"]: granted}} | kw
    return client.post(f"/public/{s['site']}/consents", json=body, headers={"origin": ORIGIN})


def drain(handler=None):
    """Run the outbox worker once with fake transports; return (emails, webhook requests)."""
    emails, calls = [], []
    def h(request):
        calls.append(request)
        return handler(request) if handler else httpx.Response(200)
    with httpx.Client(transport=httpx.MockTransport(h)) as http:
        outbox.run_once(WORKER_DSN, http=http, smtp=lambda to, subj, body: emails.append((to, subj, body)), batch=1000)
    return emails, calls


@pytest.fixture
def allow_private(monkeypatch):
    monkeypatch.setenv("SOS_WEBHOOK_ALLOW_PRIVATE", "1")


# ---- crypto -----------------------------------------------------------------------------

def test_crypto_is_tenant_bound():
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    blob = crypto.encrypt(a, "rahul@example.com")
    assert b"rahul" not in blob and crypto.decrypt(a, blob) == "rahul@example.com"
    with pytest.raises(InvalidTag):
        crypto.decrypt(b, blob)
    assert crypto.lookup_hash(a, "x") == crypto.lookup_hash(a, "x") != crypto.lookup_hash(b, "x")


# ---- notices ----------------------------------------------------------------------------

def test_notice_draft_versions_and_immutability(client, tenant):
    s = setup(client, tenant)
    draft = client.post("/notices/draft", headers=s["h"]).json()["content"]["en"]["body"]
    assert "Marketing emails: Email address. Basis: your consent." in draft
    assert "Payroll: no data categories recorded yet. Basis: a legitimate use permitted by law." in draft

    published = client.get("/notices", headers=s["h"]).json()[0]
    edit = {"content": {"en": {"title": "x", "body": "y"}}}
    assert client.patch(f"/notices/{published['id']}", json=edit, headers=s["h"]).status_code == 422
    v2 = client.post("/notices", json=edit, headers=s["h"]).json()
    assert v2["version"] == 2 and v2["published_at"] is None
    assert client.patch(f"/notices/{v2['id']}", json={"content": {"en": {"title": "x2", "body": "y"}}},
                        headers=s["h"]).status_code == 200
    assert client.post("/notices", json={"content": {"hi": {"title": "x", "body": "y"}}}, headers=s["h"]).status_code == 422

    # The public endpoint serves the latest *published* version, in the asked language or English.
    pub = client.get(f"/public/{s['site']}/notice?lang=hi").json()
    assert (pub["version"], pub["language"], pub["title"]) == (1, "hi", "गोपनीयता सूचना")
    assert client.get(f"/public/{s['site']}/notice?lang=ta").json()["language"] == "en"
    assert [p["name"] for p in pub["purposes"]] == ["Marketing emails"]  # consent-based only
    client.post(f"/notices/{v2['id']}/publish", headers=s["h"])
    assert client.get(f"/public/{s['site']}/notice").json()["version"] == 2


def test_sites_hide_secret_and_unknown_site_404(client, tenant):
    s = setup(client, tenant)
    assert "secret" not in client.get("/sites", headers=s["h"]).json()[0]
    assert client.get(f"/public/{uuid.uuid4()}/notice").status_code == 404


# ---- consent ----------------------------------------------------------------------------

def test_consent_ledger_records_changes_only(client, tenant, allow_private):
    s = setup(client, tenant)
    client.post("/webhooks", json={"url": f"http://hooks.test/{tenant}", "events": ["consent.withdrawn"]},
                headers=token(tenant, "owner"))
    p = anon()
    assert consent(client, s, p).json() == {"changed": 1}
    assert consent(client, s, p).json() == {"changed": 0}          # same choice: no new event
    assert consent(client, s, p, granted=False).json() == {"changed": 1}
    cur = client.get(f"/public/{s['site']}/consents", params={"principal": p}).json()
    assert cur == {"choices": {s["marketing"]: False}}

    hist = client.get("/consents", params={"principal": p}, headers=s["h"]).json()
    assert hist["current"] == {"Marketing emails": False}
    assert [(e["granted"], e["notice_version"], e["language"], e["source"]) for e in hist["history"]] == [
        (True, 1, "en", "banner"), (False, 1, "en", "banner")]
    assert client.get("/consents/summary", headers=s["h"]).json()[0]["withdrawn_or_refused"] == 1

    with psycopg.connect(TEST_DSN) as c:  # identities and outbox payloads are ciphertext at rest
        assert p.encode() not in b"".join(bytes(r[0]) for r in c.execute(
            "select principal_enc from consents where tenant_id = %s", (tenant,)))
        rows = c.execute("select payload_enc from outbox where tenant_id = %s and kind = 'webhook'", (tenant,)).fetchall()
    assert len(rows) == 1 and p.encode() not in bytes(rows[0][0])  # only the withdrawal was subscribed


def test_consent_guards(client, tenant):
    s = setup(client, tenant)
    assert consent(client, s, anon(), purpose=s["payroll"]).status_code == 422  # not consent-based
    assert client.post(f"/public/{s['site']}/consents", json={
        "principal": anon(), "notice_id": s["notice"], "language": "en", "choices": {s["marketing"]: True}},
        headers={"origin": "https://evil.example"}).status_code == 403
    assert consent(client, s, "customer-42").status_code == 401  # identified principal must be signed
    assert consent(client, s, "customer-42.forged").status_code == 401
    sig = crypto.b64url(hmac.new(s["secret"].encode(), b"customer-42", hashlib.sha256).digest())
    assert consent(client, s, f"customer-42.{sig}").json() == {"changed": 1}
    assert "customer-42" in client.get("/consents", params={"principal": "customer-42"}, headers=s["h"]).text

    other = setup(client, __import__("app.cli", fromlist=["x"]).create_tenant("other", dsn=TEST_DSN))
    assert consent(client, s, anon(), purpose=other["marketing"]).status_code == 422  # another tenant's purpose
    draft = client.post("/notices", json={"content": {"en": {"title": "d", "body": "d"}}}, headers=s["h"]).json()
    assert consent(client, s, anon(), notice_id=draft["id"]).status_code == 422  # unpublished notice


def test_consent_ledger_is_append_only(client, tenant):
    s = setup(client, tenant)
    consent(client, s, anon())
    with psycopg.connect(TEST_DSN.replace("sos_owner:sos_owner_dev", "sos_app:sos_app_dev")) as c, \
            pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute("delete from consents")
    with psycopg.connect(TEST_DSN) as c, pytest.raises(psycopg.errors.RaiseException):
        c.execute("update consents set granted = false where tenant_id = %s", (tenant,))


# ---- webhooks and the outbox worker -----------------------------------------------------

def test_webhooks_are_signed_and_retried(client, tenant, allow_private):
    s = setup(client, tenant)
    url = f"http://hooks.test/{tenant}"
    hook = client.post("/webhooks", json={"url": url, "events": ["consent.granted", "consent.withdrawn"]},
                       headers=token(tenant, "owner")).json()
    p = anon()
    consent(client, s, p)
    _, calls = drain()
    [req] = [r for r in calls if str(r.url) == url]
    sig = dict(kv.split("=", 1) for kv in req.headers["x-sos-signature"].split(","))
    expected = hmac.new(hook["secret"].encode(), sig["t"].encode() + b"." + req.content, hashlib.sha256).hexdigest()
    assert hmac.compare_digest(sig["v1"], expected)
    body = json.loads(req.content)
    assert body["event"] == req.headers["x-sos-event"] == "consent.granted"
    assert body["data"]["principal"] == p and body["data"]["purpose"] == "Marketing emails"

    consent(client, s, p, granted=False)
    drain(lambda r: httpx.Response(500))  # client endpoint down
    with psycopg.connect(TEST_DSN) as c:
        row = c.execute("select attempts, done_at, last_error, next_at > now() as later from outbox"
                        " where webhook_id = %s order by id desc limit 1", (hook["id"],)).fetchone()
    assert row[0] == 1 and row[1] is None and "500" in row[2] and row[3]
    assert client.get("/webhooks", headers=s["h"]).json()[0]["pending"] == 1


def test_webhook_ssrf_guard(client, tenant):
    for url in ["http://example.com/hook", "https://127.0.0.1/hook", "https://localhost/hook", "https://10.0.0.5/x",
                "https://169.254.169.254/latest/meta-data"]:
        with pytest.raises(ValueError):
            outbox.check_webhook_url(url)
    r = client.post("/webhooks", json={"url": "https://127.0.0.1/x", "events": ["consent.granted"]},
                    headers=token(tenant, "owner"))
    assert r.status_code == 422
    assert client.post("/webhooks", json={"url": "https://x.test", "events": ["consent.granted"]},
                       headers=token(tenant, "dpo")).status_code == 403  # Owner only


# ---- rights and grievances --------------------------------------------------------------

def submit(client, s, kind="erasure", email=None):
    email = email or f"req-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"/public/{s['site']}/requests", json={"kind": kind, "email": email, "details": "Delete my account"})
    assert r.status_code == 201, r.text
    emails, _ = drain()
    code = re.search(r"\b(\d{6})\b", next(b for to, _, b in emails if to == email)).group(1)
    return r.json(), email, code


def test_rights_request_end_to_end(client, tenant, allow_private):
    s = setup(client, tenant)
    owner = token(tenant, "owner")
    client.post("/webhooks", json={"url": f"http://hooks.test/{tenant}",
                                   "events": ["rights_request.verified", "rights_request.completed"]}, headers=owner)
    req, email, code = submit(client, s)
    verify = lambda c: client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": c})  # noqa: E731
    assert client.get("/cases", headers=s["h"]).json() == []  # unverified requests stay out of the queue
    assert verify("000000" if code != "000000" else "111111").status_code == 400
    assert verify(code).json() == {"status": "open"}
    assert verify(code).status_code == 404  # code is single-use

    case = client.get(f"/cases/{req['case_id']}", headers=s["h"]).json()
    assert case["requester"] == email and case["details"] == "Delete my account" and not case["overdue"]
    assert [(t["system"], t["status"]) for t in case["tasks"]] == [("CRM", "open")]  # Empty wiki has no data
    masked = client.get(f"/cases/{req['case_id']}", headers=token(tenant, "analyst")).json()
    assert masked["requester"].startswith(email[0] + "***@") and "details" not in masked

    _, calls = drain()
    verified = [json.loads(r.content) for r in calls if str(r.url).endswith(tenant)]
    assert verified[0]["event"] == "rights_request.verified" and verified[0]["data"]["requester"] == email
    assert [x["name"] for x in verified[0]["data"]["systems"]] == ["CRM"]

    close = {"status": "completed", "response": "Your data has been erased from all our systems."}
    assert client.post(f"/cases/{req['case_id']}/close", json=close, headers=s["h"]).status_code == 409
    task = case["tasks"][0]["id"]
    assert client.patch(f"/cases/{req['case_id']}/tasks/{task}", json={"status": "done", "note": "row 991 deleted"},
                        headers=token(tenant, "system_owner")).status_code == 200
    assert client.post(f"/cases/{req['case_id']}/close", json=close, headers=token(tenant, "analyst")).status_code == 403
    assert client.post(f"/cases/{req['case_id']}/close", json=close, headers=s["h"]).json() == {"status": "completed"}

    emails, calls = drain()
    assert (email, "Your privacy request has been completed", close["response"]) in emails
    assert any(json.loads(r.content)["event"] == "rights_request.completed" for r in calls if str(r.url).endswith(tenant))

    status = client.get(f"/public/{s['site']}/requests/{req['case_id']}", params={"token": req["status_token"]}).json()
    assert (status["status"], status["response"]) == ("completed", close["response"])
    assert client.get(f"/public/{s['site']}/requests/{req['case_id']}", params={"token": "nope"}).status_code == 404

    pack = client.get(f"/cases/{req['case_id']}/response-pack", headers=token(tenant, "auditor")).json()
    assert pack["case"]["requester"].startswith(email[0] + "***")  # auditors get masked identity
    assert [(e["table"], e["op"], e["status"]) for e in pack["timeline"]] == [
        ("cases", "INSERT", "unverified"), ("cases", "UPDATE", "unverified"), ("cases", "UPDATE", "unverified"),
        ("cases", "UPDATE", "open"), ("case_tasks", "INSERT", "open"), ("case_tasks", "UPDATE", "done"),
        ("cases", "UPDATE", "open"),                        # marked ready for review
        ("cases", "UPDATE", "completed")]
    assert client.get("/audit?limit=1", headers=owner).json()[0]["op"] == "EXPORT"
    assert client.get("/audit/verify", headers=owner).json()["ok"]


def test_code_lockout_grievance_and_rate_limit(client, tenant):
    s = setup(client, tenant)
    req, _, code = submit(client, s, kind="grievance")
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": wrong})
    assert client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": code}).status_code == 410

    req, _, code = submit(client, s, kind="grievance")
    client.post(f"/public/{s['site']}/requests/{req['case_id']}/verify", json={"code": code})
    assert client.get(f"/cases/{req['case_id']}", headers=s["h"]).json()["tasks"] == []  # grievances have no system tasks

    for _ in range(3):
        client.post(f"/public/{s['site']}/requests", json={"kind": "access", "email": "a@example.com"})
    assert client.post(f"/public/{s['site']}/requests", json={"kind": "access", "email": "a@example.com"}).status_code == 429


def test_portal_page_served_with_csp(client, tenant):
    s = setup(client, tenant)
    r = client.get(f"/portal/{s['site']}")
    assert r.status_code == 200 and "Privacy requests" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert client.get("/static/portal.js").status_code == 200
