"""Evidence locker and the activity log: encrypted, immutable, tenant-bound, in the pack, filterable."""
import hashlib
import io
import json
import zipfile

import psycopg

from app import cli
from conftest import TEST_DSN, token

PDF = b"%PDF-1.4 signed DPA with Mailer Ltd " + bytes(range(256))


def upload(client, tenant, data=PDF, role="dpo", **params):
    q = {"title": "Mailer DPA", "filename": "mailer dpa.pdf", "duty": "processors"} | params
    return client.post("/evidence", params=q, content=data, headers=token(tenant, role) | {"content-type": "application/pdf"})


def test_upload_list_download_delete(client, tenant):
    assert upload(client, tenant, role="analyst").status_code == 403
    assert upload(client, tenant, duty="nonsense").status_code == 422
    assert upload(client, tenant, data=b"").status_code == 422
    assert upload(client, tenant, data=b"x" * (10 * 1024 * 1024 + 1)).status_code == 413
    f = upload(client, tenant).json()
    assert f["sha256"] == hashlib.sha256(PDF).hexdigest() and f["size"] == len(PDF) and f["duty"] == "processors"

    [listed] = client.get("/evidence", headers=token(tenant, "auditor")).json()
    assert listed["id"] == f["id"] and "content_enc" not in listed
    r = client.get(f"/evidence/{f['id']}/download", headers=token(tenant, "auditor"))
    assert r.content == PDF and r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"] == 'attachment; filename="mailer_dpa.pdf"'

    with psycopg.connect(TEST_DSN) as c:
        blob = bytes(c.execute("select content_enc from evidence_files where id = %s", (f["id"],)).fetchone()[0])
        log = "\n".join(e for (e,) in c.execute("select entry from audit_log where tenant_id = %s", (tenant,)))
    assert b"signed DPA" not in blob and "signed DPA" not in log           # encrypted; audit has a fingerprint only
    assert '"evidence_file"' in log                                          # downloads are logged

    other = cli.create_tenant("other", dsn=TEST_DSN)
    assert client.get(f"/evidence/{f['id']}/download", headers=token(other, "owner")).status_code == 404
    assert client.get("/evidence", headers=token(other, "owner")).json() == []
    assert client.delete(f"/evidence/{f['id']}", headers=token(tenant, "dpo")).status_code == 403
    assert client.delete(f"/evidence/{f['id']}", headers=token(tenant, "owner")).status_code == 204
    assert client.get("/evidence", headers=token(tenant, "owner")).json() == []


def test_evidence_files_are_in_the_pack_with_hashes(client, tenant):
    f = upload(client, tenant).json()
    r = client.get("/evidence-pack", headers=token(tenant, "owner"))
    z = zipfile.ZipFile(io.BytesIO(r.content))
    name = f"evidence/{f['id']}-mailer_dpa.pdf"
    assert z.read(name) == PDF
    assert json.loads(z.read("manifest.json"))["files"][name] == hashlib.sha256(PDF).hexdigest()


def test_activity_log_pages_and_filters(client, tenant):
    h = token(tenant, "owner")
    for i in range(5):
        client.post("/graph/systems", json={"name": f"S{i}", "kind": "saas"}, headers=h)
    client.post("/graph/purposes", json={"name": "P", "legal_basis": "consent"}, headers=h)
    first = client.get("/audit", params={"limit": 2}, headers=token(tenant, "auditor")).json()
    second = client.get("/audit", params={"limit": 2, "before": first[-1]["id"]}, headers=h).json()
    assert len(first) == 2 and all(e["id"] < first[-1]["id"] for e in second)
    systems = client.get("/audit", params={"table": "systems"}, headers=h).json()
    assert len(systems) == 5 and {e["table"] for e in systems} == {"systems"}
    assert client.get("/audit", headers=token(tenant, "analyst")).status_code == 403
