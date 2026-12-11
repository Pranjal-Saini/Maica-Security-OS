"""AI writing help (D79): off unless an Owner saves the company's own key; the key is never shown; only
metadata goes to Claude, and what was sent is in the audit log. Claude is replaced by a fake here."""
import json
import re
import uuid
from types import SimpleNamespace

import pytest

from app import ai
from conftest import token
from test_week3 import drain, setup

KEY = "sk-ant-api03-" + "k" * 40
SECRETS = ("Asha", "9876543210", "lives at 12 MG Road")   # identity, message and correction values


class FakeClaude:
    calls: list = []
    reply = SimpleNamespace(stop_reason="end_turn", model=ai.MODEL,
                            content=[SimpleNamespace(type="thinking", thinking=""),
                                     SimpleNamespace(type="text", text="Dear requester, we corrected your details.")])

    def __init__(self, api_key, timeout):
        self.api_key = api_key
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        FakeClaude.calls.append({"api_key": self.api_key, **kw})
        return FakeClaude.reply


@pytest.fixture
def fake(monkeypatch):
    FakeClaude.calls = []
    monkeypatch.setattr(ai.anthropic, "Anthropic", FakeClaude)
    return FakeClaude


def case_with_personal_data(client, s):
    email = f"asha-{uuid.uuid4().hex[:6]}@example.com"
    r = client.post(f"/public/{s['site']}/requests", json={
        "kind": "correction", "email": email, "details": "I am Asha and I lives at 12 MG Road",
        "corrections": {"PERSON": "Asha Rao", "IN_MOBILE": "9876543210"}})
    code = re.search(r"\b(\d{6})\b", next(b for to, _, b in drain()[0] if to == email)).group(1)
    client.post(f"/public/{s['site']}/requests/{r.json()['case_id']}/verify", json={"code": code})
    return r.json()["case_id"], email


def test_ai_is_off_until_an_owner_saves_a_key_and_the_key_is_never_shown(client, tenant, fake):
    s = setup(client, tenant)
    case_id, _ = case_with_personal_data(client, s)
    url = f"/cases/{case_id}/ai-draft"
    assert client.post(url, headers=token(tenant, "dpo")).status_code == 409 and fake.calls == []
    assert client.put("/settings", json={"ai_key": KEY}, headers=token(tenant, "dpo")).status_code == 403
    assert client.put("/settings", json={"ai_key": "not-a-key"}, headers=token(tenant, "owner")).status_code == 422
    r = client.put("/settings", json={"ai_key": KEY}, headers=token(tenant, "owner"))
    assert r.status_code == 200 and r.json()["ai_enabled"] is True and KEY not in r.text
    assert KEY not in client.get("/settings", headers=token(tenant, "analyst")).text
    assert client.post(url, headers=token(tenant, "analyst")).status_code == 403
    assert client.post(url, headers=token(tenant, "dpo")).json()["draft"].startswith("Dear requester")
    assert fake.calls[0]["api_key"] == KEY                                 # the company's own key pays
    client.put("/settings", json={"ai_key": ""}, headers=token(tenant, "owner"))
    assert client.post(url, headers=token(tenant, "dpo")).status_code == 409


def test_only_metadata_is_sent_and_it_is_recorded(client, tenant, fake):
    s = setup(client, tenant)
    client.put("/settings", json={"ai_key": KEY}, headers=token(tenant, "owner"))
    case_id, email = case_with_personal_data(client, s)
    assert client.post(f"/cases/{case_id}/ai-draft", headers=token(tenant, "dpo")).status_code == 200
    sent = json.dumps({k: fake.calls[0][k] for k in ("system", "messages")})
    assert "correction" in sent and "CRM" in sent                          # the facts it needs
    for secret in (email, *SECRETS):
        assert secret not in sent, secret
    [entry] = [e for e in client.get("/audit?limit=1000", headers=token(tenant, "owner")).json() if e["op"] == "AI_CALL"]
    assert entry["row"]["sent"]["request_type"] == "correction"


def test_a_refusal_is_reported_not_returned_as_a_draft(client, tenant, fake, monkeypatch):
    s = setup(client, tenant)
    client.put("/settings", json={"ai_key": KEY}, headers=token(tenant, "owner"))
    case_id, _ = case_with_personal_data(client, s)
    monkeypatch.setattr(FakeClaude, "reply", SimpleNamespace(stop_reason="refusal", model=ai.MODEL, content=[]))
    assert client.post(f"/cases/{case_id}/ai-draft", headers=token(tenant, "dpo")).status_code == 502
