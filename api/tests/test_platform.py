import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app import cli
from app.readiness import QUESTIONS, score
from conftest import TEST_DSN, token

SYSTEM = {"name": "CRM", "kind": "database", "country": "IN"}


# ---- auth -------------------------------------------------------------------------------

def test_auth_rejects_missing_forged_and_tenantless_tokens(client, tenant):
    assert client.get("/me").status_code == 401
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert client.get("/me", headers=token(tenant, "dpo", key=other_key)).status_code == 401
    assert client.get("/me", headers=token("not-a-uuid", "dpo")).status_code == 401
    assert client.get("/me", headers=token(tenant, "dpo", aud="someone-else")).status_code == 401
    me = client.get("/me", headers=token(tenant, "dpo", "made_up_role")).json()
    assert me == {"sub": "user-1", "tenant_id": tenant, "roles": ["dpo"]}


def test_roles(client, tenant):
    auditor = token(tenant, "auditor")
    assert client.get("/graph/systems", headers=auditor).status_code == 200
    assert client.post("/graph/systems", json=SYSTEM, headers=auditor).status_code == 403
    assert client.get("/audit", headers=token(tenant, "analyst")).status_code == 403
    assert client.get("/graph/systems", headers=token(tenant)).status_code == 403  # no roles


# ---- tenant isolation (the CI cross-tenant test) ----------------------------------------

def test_tenants_cannot_see_or_touch_each_other(client, tenant):
    b = token(cli.create_tenant("other", dsn=TEST_DSN), "owner")
    a = token(tenant, "owner")
    sys_a = client.post("/graph/systems", json=SYSTEM, headers=a).json()
    assert sys_a["tenant_id"] == tenant

    assert client.get("/graph/systems", headers=b).json() == []
    assert client.patch(f"/graph/systems/{sys_a['id']}", json={"name": "x"}, headers=b).status_code == 404
    assert client.delete(f"/graph/systems/{sys_a['id']}", headers=b).status_code == 404

    # B cannot link A's system into its own graph, even knowing the id.
    cat = client.post("/graph/data-categories", json={"name": "PAN", "sensitivity": "high"}, headers=b).json()
    pur = client.post("/graph/purposes", json={"name": "KYC", "legal_basis": "legal_obligation"}, headers=b).json()
    edge = {"system_id": sys_a["id"], "data_category_id": cat["id"], "purpose_id": pur["id"]}
    assert client.post("/graph/processing-activities", json=edge, headers=b).status_code == 422


def test_tenant_id_cannot_come_from_body(client, tenant):
    r = client.post("/graph/systems", json={**SYSTEM, "tenant_id": tenant}, headers=token(tenant, "owner"))
    assert r.status_code == 422


def test_app_role_without_tenant_sees_nothing(client, tenant):
    client.post("/graph/systems", json=SYSTEM, headers=token(tenant, "owner"))
    app_dsn = TEST_DSN.replace("sos_owner:sos_owner_dev", "sos_app:sos_app_dev")
    with psycopg.connect(app_dsn) as c:
        assert c.execute("select count(*) from systems").fetchone()[0] == 0
        assert c.execute("select count(*) from audit_log").fetchone()[0] == 0


# ---- graph CRUD and DB-level validation -------------------------------------------------

def test_graph_crud_and_validation(client, tenant):
    h = token(tenant, "dpo")
    assert client.post("/graph/systems", json={"name": "CRM"}, headers=h).status_code == 422  # kind required
    assert client.post("/graph/systems", json={**SYSTEM, "kind": "spaceship"}, headers=h).status_code == 422
    assert client.post("/graph/systems", json={**SYSTEM, "country": "India"}, headers=h).status_code == 422
    assert client.post("/graph/systems", json={}, headers=h).status_code == 422

    s = client.post("/graph/systems", json=SYSTEM, headers=h).json()
    c = client.post("/graph/data-categories", json={"name": "Aadhaar", "sensitivity": "high"}, headers=h).json()
    p = client.post("/graph/purposes", json={"name": "Payroll", "legal_basis": "legitimate_use"}, headers=h).json()
    edge = {"system_id": s["id"], "data_category_id": c["id"], "purpose_id": p["id"], "retention_days": 365}
    assert client.post("/graph/processing-activities", json=edge, headers=h).status_code == 201

    assert client.patch(f"/graph/systems/{s['id']}", json={"connected": True}, headers=h).json()["connected"]
    assert client.delete(f"/graph/systems/{s['id']}", headers=h).status_code == 422  # still referenced


# ---- audit log --------------------------------------------------------------------------

def test_every_write_is_audited_and_chained(client, tenant):
    h = token(tenant, "owner", sub="alice")
    s = client.post("/graph/systems", json=SYSTEM, headers=h).json()
    client.patch(f"/graph/systems/{s['id']}", json={"name": "CRM v2"}, headers=h)
    client.delete(f"/graph/systems/{s['id']}", headers=h)

    entries = client.get("/audit", headers=h).json()
    assert [(e["op"], e["table"]) for e in entries] == [
        ("DELETE", "systems"), ("UPDATE", "systems"), ("INSERT", "systems"), ("INSERT", "tenants")]
    assert entries[0]["actor"] == "alice" and entries[0]["ip"]
    assert client.get("/audit/verify", headers=h).json() == {"ok": True, "entries": 4, "broken_at": None}


def test_audit_log_is_append_only_and_tamper_evident(client, tenant):
    h = token(tenant, "owner")
    client.post("/graph/systems", json=SYSTEM, headers=h)

    app_dsn = TEST_DSN.replace("sos_owner:sos_owner_dev", "sos_app:sos_app_dev")
    with psycopg.connect(app_dsn) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute("delete from audit_log")
    with psycopg.connect(TEST_DSN) as c, pytest.raises(psycopg.errors.RaiseException):
        c.execute("update audit_log set entry = 'x' where tenant_id = %s", (tenant,))

    # Even someone who disables the guard trigger cannot edit history unnoticed.
    with psycopg.connect(TEST_DSN) as c:
        c.execute("alter table audit_log disable trigger audit_log_immutable")
        second = c.execute("select id from audit_log where tenant_id = %s order by id offset 1 limit 1",
                           (tenant,)).fetchone()[0]
        c.execute("update audit_log set entry = replace(entry, 'CRM', 'XXX') where id = %s", (second,))
        c.execute("alter table audit_log enable trigger audit_log_immutable")
    assert client.get("/audit/verify", headers=h).json() == {"ok": False, "entries": 2, "broken_at": second}


# ---- readiness --------------------------------------------------------------------------

def test_readiness_scoring():
    all_yes = {q["id"]: "yes" for q in QUESTIONS}
    assert score(all_yes) == {"score": 100, "gaps": []}
    mixed = {**all_yes, "breach": "partial", "consent": "no", "sdf": "na"}
    r = score(mixed)
    assert r["score"] == round(100 * 10.5 / 12)
    assert [(g["id"], g["answer"]) for g in r["gaps"]] == [("consent", "no"), ("breach", "partial")]
    with pytest.raises(ValueError):
        score({"data_map": "yes"})
    with pytest.raises(ValueError):
        score({**all_yes, "notice": "maybe"})


def test_readiness_endpoints(client, tenant):
    dpo = token(tenant, "dpo")
    assert len(client.get("/readiness/questions", headers=dpo).json()) == len(QUESTIONS)
    assert client.get("/readiness/assessments/latest", headers=dpo).status_code == 404
    answers = {q["id"]: "no" for q in QUESTIONS}
    assert client.post("/readiness/assessments", json={"answers": {"x": "yes"}}, headers=dpo).status_code == 422
    assert client.post("/readiness/assessments", json={"answers": answers},
                       headers=token(tenant, "analyst")).status_code == 403
    r = client.post("/readiness/assessments", json={"answers": answers}, headers=dpo)
    assert r.status_code == 201 and r.json()["score"] == 0 and len(r.json()["gaps"]) == len(QUESTIONS)
    latest = client.get("/readiness/assessments/latest", headers=token(tenant, "auditor")).json()
    assert latest["id"] == r.json()["id"]


def test_purge_tenant_data_clears_one_tenant_and_keeps_its_audit_chain(client, tenant):
    other = cli.create_tenant("other", dsn=TEST_DSN)
    h, o = token(tenant, "owner"), token(other, "owner")
    s = client.post("/graph/systems", json=SYSTEM, headers=h).json()
    c = client.post("/graph/data-categories", json={"name": "PAN", "sensitivity": "high"}, headers=h).json()
    p = client.post("/graph/purposes", json={"name": "KYC", "legal_basis": "legal_obligation"}, headers=h).json()
    edge = {"system_id": s["id"], "data_category_id": c["id"], "purpose_id": p["id"]}
    assert client.post("/graph/processing-activities", json=edge, headers=h).status_code == 201  # child row: FK order
    client.post("/graph/systems", json=SYSTEM, headers=o)

    assert cli.purge_tenant_data(tenant, dsn=TEST_DSN) == {
        "processing_activities": 1, "systems": 1, "data_categories": 1, "purposes": 1}
    assert client.get("/graph/systems", headers=h).json() == []
    assert len(client.get("/graph/systems", headers=o).json()) == 1          # the other tenant is untouched
    assert client.get("/audit", headers=h).json()[0]["op"] == "DELETE"      # the purge is on the chain
    assert client.get("/audit/verify", headers=h).json()["ok"] is True
    with pytest.raises(SystemExit):
        cli.purge_tenant_data("00000000-0000-0000-0000-00000000dead", dsn=TEST_DSN)
