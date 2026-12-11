"""Agent tests. Postgres (:5434) and MySQL (:3307, `docker compose --profile agent-test up -d mysql`)
come from docker compose; S3 is mocked with moto. Tests needing a missing DB are skipped.
"""
import re
import json

import pytest

from sos_agent.__main__ import load_config, scan_source
from sos_agent.detect import aadhaar_ok, detect, gstin_ok, pan_ok, redact, verhoeff_ok

PG = "postgresql+psycopg://sos_owner:sos_owner_dev@localhost:5434"
MYSQL = "mysql+pymysql://root:root_dev@localhost:3307/crm"


def make_aadhaar(base11: str) -> str:
    return next(base11 + str(d) for d in range(10) if verhoeff_ok(base11 + str(d)))


def make_gstin(base14: str) -> str:
    return next(base14 + ch for ch in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ" if gstin_ok(base14 + ch))


AADHAAR = make_aadhaar("23412341234")
GSTIN = make_gstin("27ABCPE1234F1Z")
# Canary values: if any of these strings appears in an outgoing payload, the core promise is broken.
CANARIES = {
    "aadhaar": f"{AADHAAR[:4]} {AADHAAR[4:8]} {AADHAAR[8:]}",
    "pan": "ABCPE1234F",
    "gstin": GSTIN,
    "upi": "canary.priya@okhdfc",
    "phone": "+91 9876543210",
    "email": "canary.rahul@example.com",
    "name": "Rahul Sharma",
}


# ---- validators -------------------------------------------------------------------------

def test_checksums():
    assert aadhaar_ok(AADHAAR) and aadhaar_ok(CANARIES["aadhaar"])
    assert not aadhaar_ok(AADHAAR[:-1] + str((int(AADHAAR[-1]) + 1) % 10))  # wrong check digit
    assert not aadhaar_ok("1" + AADHAAR[1:])  # cannot start with 0 or 1
    assert pan_ok("ABCPE1234F") and not pan_ok("ABCXE1234F")  # X is not a holder type
    assert gstin_ok(GSTIN)
    assert sum(gstin_ok("27ABCPE1234F1Z" + ch) for ch in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ") == 1


def test_detect():
    assert detect(f"Aadhaar {CANARIES['aadhaar']}") == {"IN_AADHAAR"}
    assert "IN_AADHAAR" not in detect("invoice 123412341234")  # starts with 1
    assert detect("PAN ABCPE1234F") == {"IN_PAN"}
    assert "IN_GSTIN" in detect(f"GSTIN {GSTIN}")
    assert detect("pay to canary.priya@okhdfc") == {"IN_UPI"}
    assert "IN_UPI" not in detect("mail canary.rahul@example.com")  # emails are not UPI IDs
    assert "EMAIL_ADDRESS" in detect("mail canary.rahul@example.com")
    assert detect("call +91 9876543210") == {"IN_MOBILE"}
    assert detect("") == set()


def test_redact_paths():
    assert redact(f"kyc/{AADHAAR}.txt") == "kyc/[IN_AADHAAR].txt"
    assert redact("exports/customers.csv") == "exports/customers.csv"


def test_redacted_locations_pass_the_control_plane_guard():
    server_guard = re.compile(r"\d{10,}|[A-Z]{5}\d{4}[A-Z]|@")  # api/app/agents.py VALUE_SHAPED
    for loc in ["crm.backup_1796562358.note", "s3://exports/user@host/2026.csv", "hr/ABCPE1234F_form.pdf",
                "crm.customers.email"]:
        out = redact(loc)
        assert not server_guard.search(out), (loc, out)
    assert redact("crm.customers.email") == "crm.customers.email"  # ordinary names pass unchanged


def test_control_plane_must_be_https(tmp_path):
    cfg = tmp_path / "a.toml"
    cfg.write_text('control_plane = "http://example.com"\n')
    with pytest.raises(SystemExit):
        load_config(cfg)
    cfg.write_text('control_plane = "http://localhost:8000"\n[[sources]]\nname = "x"\ntype = "files"\npath = "${HOME}"\n')
    assert load_config(cfg)["sources"][0]["path"] != "${HOME}"  # env vars expanded


# ---- connectors + the canary test -------------------------------------------------------

ROWS = [(f"{CANARIES['name']} {i}", CANARIES["pan"], CANARIES["aadhaar"], CANARIES["phone"], CANARIES["email"],
         CANARIES["upi"], GSTIN, i * 100) for i in range(20)]
COLS = "full_name, pan, aadhaar, phone, email, upi, gstin, amount"


def assert_no_canaries(payload):
    text = json.dumps(payload)
    for k, v in CANARIES.items():
        assert v not in text, f"{k} canary leaked"
    assert AADHAAR not in text and "9876543210" not in text


def assert_found(payload, prefix):
    got = {(f["location"].split(".")[-1], f["category"]) for f in payload["findings"]}
    for col, cat in [("pan", "IN_PAN"), ("aadhaar", "IN_AADHAAR"), ("phone", "IN_MOBILE"),
                     ("email", "EMAIL_ADDRESS"), ("upi", "IN_UPI"), ("gstin", "IN_GSTIN")]:
        assert (col, cat) in got, (col, cat, got)
    assert all(f["location"].startswith(prefix) for f in payload["findings"])
    assert not any(f["location"].endswith(".amount") for f in payload["findings"])


def test_postgres_source():
    psycopg = pytest.importorskip("psycopg")
    try:
        admin = psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/securityos", autocommit=True)
    except psycopg.OperationalError:
        pytest.skip("postgres not running")
    with admin:
        admin.execute("drop database if exists agent_test with (force)")
        admin.execute("create database agent_test")
    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_test") as c:
        c.execute(f"create table customers (id serial, {COLS.replace(', ', ' text, ').replace('amount', 'amount int')})")
        c.cursor().executemany(f"insert into customers ({COLS}) values (%s, %s, %s, %s, %s, %s, %s, %s)", ROWS)
    payload = scan_source({"name": "CRM", "type": "postgres", "dsn": f"{PG}/agent_test", "country": "IN"})
    assert payload["system"] == {"name": "CRM", "kind": "database", "country": "IN", "connector": "postgres",
                                 "erase_enabled": False, "correct_enabled": False}   # yes/no only; the write login never leaves
    assert_found(payload, "public.customers.")
    assert_no_canaries(payload)


def test_mysql_source():
    pymysql = pytest.importorskip("pymysql")
    try:
        c = pymysql.connect(host="localhost", port=3307, user="root", password="root_dev", database="crm")
    except pymysql.err.OperationalError:
        pytest.skip("mysql not running (docker compose --profile agent-test up -d mysql)")
    with c, c.cursor() as cur:
        cur.execute("drop table if exists customers")
        cur.execute(f"create table customers (id int auto_increment primary key, "
                    f"{COLS.replace(', ', ' varchar(100), ').replace('amount', 'amount int')})")
        cur.executemany(f"insert into customers ({COLS}) values (%s, %s, %s, %s, %s, %s, %s, %s)", ROWS)
        c.commit()
    payload = scan_source({"name": "HRMS", "type": "mysql", "dsn": MYSQL})
    assert_found(payload, "crm.customers.")
    assert_no_canaries(payload)


def test_files_source(tmp_path):
    (tmp_path / "exports").mkdir()
    lines = ["name,pan,aadhaar,phone,email,upi,gstin"] + [",".join(r[:7]) for r in ROWS]
    (tmp_path / "exports" / "customers.csv").write_text("\n".join(lines))
    (tmp_path / f"kyc_{AADHAAR}.txt").write_text(f"PAN {CANARIES['pan']}\n")
    (tmp_path / "photo.png").write_bytes(b"\x89PNG not text")
    (tmp_path / "readme.txt").write_text("nothing personal here\n")
    payload = scan_source({"name": "HR share", "type": "files", "path": str(tmp_path)})
    found = {(f["location"], f["category"]) for f in payload["findings"]}
    assert {("exports/customers.csv", c) for c in ["IN_PAN", "IN_AADHAAR", "IN_MOBILE", "EMAIL_ADDRESS",
                                                    "IN_UPI", "IN_GSTIN"]} <= found
    assert ("kyc_[IN_AADHAAR].txt", "IN_PAN") in found  # the filename itself was redacted
    assert not any(loc.startswith(("photo", "readme")) for loc, _ in found)
    assert_no_canaries(payload)


def test_s3_source(monkeypatch):
    moto = pytest.importorskip("moto")
    import boto3
    for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(k, "testing")
    with moto.mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="acme-exports")
        s3.put_object(Bucket="acme-exports", Key="2026/customers.jsonl",
                      Body="\n".join(json.dumps(dict(zip(COLS.split(", "), r))) for r in ROWS).encode())
        s3.put_object(Bucket="acme-exports", Key="2026/logo.png", Body=b"\x89PNG")
        payload = scan_source({"name": "Exports", "type": "s3", "bucket": "acme-exports", "region": "us-east-1"})
    assert payload["system"]["kind"] == "file_store"
    cats = {f["category"] for f in payload["findings"] if f["location"] == "2026/customers.jsonl"}
    assert {"IN_PAN", "IN_AADHAAR", "IN_MOBILE", "EMAIL_ADDRESS", "IN_UPI", "IN_GSTIN"} <= cats
    assert_no_canaries(payload)
