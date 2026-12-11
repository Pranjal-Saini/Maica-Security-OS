"""Rights-request search on the agent: counts only, and hostile locations from the control plane are ignored."""
import psycopg
import pytest

from sos_agent import find
from sos_agent.find import erase_enabled, find_files, find_sql, run_job

PG = "postgresql+psycopg://sos_owner:sos_owner_dev@localhost:5434"
EMAIL = "asha.rao@example.in"
WHO = ("email", EMAIL)


@pytest.fixture
def crm_db():
    try:
        admin = psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/securityos", autocommit=True)
    except psycopg.OperationalError:
        pytest.skip("postgres not running")
    with admin:
        admin.execute("drop database if exists agent_find with (force)")
        admin.execute("create database agent_find")
    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_find") as c:
        c.execute("create table customers (id serial, email text, note text)")
        c.execute("insert into customers (email, note) values ('Asha.Rao@example.in', 'a'), ('asha.rao@example.in', 'b'),"
                  " ('someone@example.in', 'c')")
    yield f"{PG}/agent_find"


def test_sql_counts_case_insensitively_and_ignores_unknown_locations(crm_db):
    got = find_sql({"dsn": crm_db}, WHO, ["public.customers.email", "public.customers.note", "public.nope.email",
                                            "public.customers.email; drop table customers", "pg_catalog.pg_class.relname"])
    assert {k: n for k, (n, _) in got.items()} == {"public.customers.email": 2, "public.customers.note": 0}
    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_find") as c:
        assert c.execute("select count(*) from customers").fetchone()[0] == 3   # nothing dropped


def test_files_stay_inside_the_folder(tmp_path):
    share = tmp_path / "share"
    share.mkdir()
    (share / "export.csv").write_text(f"id,email\n1,{EMAIL.upper()}\n2,other@x.in\n3,{EMAIL}\n4,x{EMAIL}\n"
                                      f"5,{EMAIL}.co\n6,first.{EMAIL}\n7,<{EMAIL}>.\n")   # 4-6 are other people
    (tmp_path / "outside.csv").write_text(f"{EMAIL}\n")
    got = find_files({"path": str(share)}, WHO, ["export.csv", "../outside.csv", "missing.csv"])
    assert {k: n for k, (n, _) in got.items()} == {"export.csv": 3}


def test_run_job_returns_counts_never_the_email(tmp_path, crm_db):
    (tmp_path / "notes.txt").write_text(f"call {EMAIL} back\n")
    cfg = {"sources": [{"name": "CRM", "type": "postgres", "dsn": crm_db},
                       {"name": "Share", "type": "files", "path": str(tmp_path)},
                       {"name": "Broken", "type": "postgres", "dsn": f"{PG}/no_such_database"}]}
    job = {"id": "j1", "email": " Asha.Rao@Example.in ", "locations": [
        {"source": "CRM", "location": "public.customers.email"}, {"source": "Share", "location": "notes.txt"},
        {"source": "Broken", "location": "public.t.email"}]}
    result = run_job(cfg, job)
    assert [(m["source"], m["location"], m["count"]) for m in result["matches"]] == [
        ("CRM", "public.customers.email", 2), ("Share", "notes.txt", 1)]
    assert result["error"] == "Broken: OperationalError"
    assert "asha" not in str(result).lower()


def rows(db="agent_find"):
    with psycopg.connect(f"postgresql://sos_owner:sos_owner_dev@localhost:5434/{db}") as c:
        return sorted(e for (e,) in c.execute("select email from customers"))


def crm(crm_db, **extra):
    return {"name": "CRM", "type": "postgres", "dsn": crm_db, **extra}




def test_erase_deletes_exactly_the_matched_rows(crm_db):
    src = crm(crm_db, actions=["erase"], write_dsn=crm_db)
    assert erase_enabled(src)
    job = {"id": "e1", "action": "erase", "email": EMAIL,
           "locations": [{"source": "CRM", "location": "public.customers.email", "expected": 2}]}
    result = run_job({"sources": [src]}, job)
    assert result == {"matches": [{"source": "CRM", "location": "public.customers.email", "kind": "email", "count": 2,
                                   "how": "deleted"}],
                      "error": None}
    assert rows() == ["someone@example.in"]


def test_erase_refuses_when_records_changed_or_too_many(crm_db, monkeypatch):
    src = crm(crm_db, actions=["erase"], write_dsn=crm_db)
    loc = {"source": "CRM", "location": "public.customers.email"}
    assert find.erase_sql(src, WHO, [{**loc, "expected": 3}]) == {}        # count changed since the search
    monkeypatch.setattr(find, "MAX_ERASE", 1)
    assert find.erase_sql(src, WHO, [{**loc, "expected": 2}]) == {}        # wider than one person
    assert find.erase_sql(src, WHO, [{**loc, "location": "public.customers.email; drop table customers",
                                        "expected": 2}]) == {}
    assert len(rows()) == 3                                                   # nothing touched


def test_erase_is_off_unless_switched_on(crm_db):
    job = {"id": "e2", "action": "erase", "email": EMAIL,
           "locations": [{"source": "CRM", "location": "public.customers.email", "expected": 2}]}
    for src in (crm(crm_db), crm(crm_db, write_dsn=crm_db), crm(crm_db, actions=["erase"])):
        assert not erase_enabled(src)
        result = run_job({"sources": [src]}, job)
        assert result == {"matches": [], "error": "CRM: PermissionError"}
    assert not erase_enabled({"type": "s3", "bucket": "b", "actions": ["erase"], "write_dsn": "x"})   # S3 needs write_profile
    assert erase_enabled({"type": "files", "path": ".", "actions": ["erase"]})
    assert len(rows()) == 3


def test_export_writes_the_copy_locally_and_returns_only_counts_and_a_hash(tmp_path, crm_db):
    import hashlib
    import json

    share, out = tmp_path / "share", tmp_path / "exports"
    share.mkdir()
    out.mkdir()
    (share / "log.txt").write_text(f"call {EMAIL} back\nunrelated\n")
    cfg = {"export_dir": str(out), "sources": [crm(crm_db), {"name": "Share", "type": "files", "path": str(share)}]}
    job = {"id": "x1", "action": "export", "email": EMAIL, "locations": [
        {"source": "CRM", "location": "public.customers.email", "expected": 2},
        {"source": "Share", "location": "log.txt", "expected": 1}]}
    result = run_job(cfg, job)
    assert result["matches"] == [{"source": "CRM", "location": "public.customers.email", "kind": "email", "count": 2},
                                 {"source": "Share", "location": "log.txt", "kind": "email", "count": 1}]
    assert result["error"] is None and "asha" not in str(result).lower()
    data = (out / "access-x1.json").read_bytes()
    assert result["file"] == {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    copy = json.loads(data)
    assert sorted(r["note"] for r in copy["records"][0]["records"]) == ["a", "b"]   # whole rows, only theirs
    assert copy["records"][1]["records"] == [f"call {EMAIL} back"]


def test_export_needs_an_export_dir_and_skips_wide_matches(tmp_path, crm_db, monkeypatch):
    job = {"id": "x2", "action": "export", "email": EMAIL,
           "locations": [{"source": "CRM", "location": "public.customers.email", "expected": 2}]}
    assert run_job({"sources": [crm(crm_db)]}, job) == {"matches": [], "error": "export_dir is not set in agent.toml"}
    missing = run_job({"export_dir": str(tmp_path / "nope"), "sources": [crm(crm_db)]}, job)
    assert missing["matches"] == [] and missing["error"] == "export_dir: FileNotFoundError"
    monkeypatch.setattr(find, "MAX_EXPORT", 1)
    wide = run_job({"export_dir": str(tmp_path), "sources": [crm(crm_db)]}, job)
    assert wide["matches"] == [] and wide["file"]["bytes"] > 0      # 2 rows > limit: left for a person


def test_find_reports_which_kinds_of_data_sit_with_the_person(tmp_path, crm_db):
    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_find") as c:
        c.execute("update customers set note = 'PAN ABCPE1234F' where note = 'a'")
        c.execute("update customers set note = 'call +91 9876543210' where note = 'c'")   # someone else's row
    (tmp_path / "log.txt").write_text(f"{EMAIL} paid via asha@okaxis\nother@x.in PAN ABCPE1234F\n")
    got = find_sql({"dsn": crm_db}, WHO, ["public.customers.email"])["public.customers.email"]
    assert got[0] == 2 and "IN_PAN" in got[1] and "EMAIL_ADDRESS" in got[1] and "IN_MOBILE" not in got[1]
    n, kinds = find_files({"path": str(tmp_path)}, WHO, ["log.txt"])["log.txt"]
    assert n == 1 and "IN_UPI" in kinds and "IN_PAN" not in kinds
    result = run_job({"sources": [crm(crm_db)]}, {"id": "k1", "email": EMAIL, "locations": [
        {"source": "CRM", "location": "public.customers.email"}]})
    assert "ABCPE" not in str(result) and "IN_PAN" in result["matches"][0]["categories"]


def test_phone_matches_on_digits_in_sql_and_files(tmp_path, crm_db):
    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_find") as c:
        c.execute("alter table customers add column mobile text")
        c.execute("update customers set mobile = '+91 98765-43210' where note = 'a'")
        c.execute("update customers set mobile = '098765 43210' where note = 'b'")
        c.execute("update customers set mobile = '19876543210' where note = 'c'")          # someone else
    phone = ("phone", "9876543210")
    assert find_sql({"dsn": crm_db}, phone, ["public.customers.mobile"])["public.customers.mobile"][0] == 2
    (tmp_path / "calls.txt").write_text("call +91 98765 43210 now\n9876543210\n919876543210\n"
                                        "acct 29876543210\n98765432101\n9876-543-210\n")
    assert find_files({"path": str(tmp_path)}, phone, ["calls.txt"])["calls.txt"][0] == 4

    job = {"id": "p1", "email": EMAIL, "phone": "9876543210", "locations": [
        {"source": "CRM", "location": "public.customers.email", "kind": "email"},
        {"source": "CRM", "location": "public.customers.mobile", "kind": "phone"}]}
    result = run_job({"sources": [crm(crm_db)]}, job)
    assert [(m["location"], m["kind"], m["count"]) for m in result["matches"]] == [
        ("public.customers.email", "email", 2), ("public.customers.mobile", "phone", 2)]
    assert "98765" not in str(result)
    del job["phone"]                                                    # no phone: phone places are skipped
    assert [m["kind"] for m in run_job({"sources": [crm(crm_db)]}, job)["matches"]] == ["email"]

    src = crm(crm_db, actions=["erase"], write_dsn=crm_db)
    assert find.erase_sql(src, phone, [{"location": "public.customers.mobile", "expected": 2}]) == {"public.customers.mobile": (2, "deleted")}
    assert rows() == ["someone@example.in"]


def test_erase_blanks_personal_columns_when_other_rows_depend_on_them(crm_db):
    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_find") as c:
        c.execute("alter table customers add primary key (id)")
        c.execute("create table orders (id serial, customer_id int references customers (id), total int)")
        c.execute("insert into orders (customer_id, total) select id, 500 from customers where note = 'a'")
    src = crm(crm_db, actions=["erase"], write_dsn=crm_db)
    loc = {"location": "public.customers.email", "expected": 2, "blank": ["email", "note"]}
    assert find.erase_sql(src, WHO, [loc]) == {"public.customers.email": (2, "anonymised")}
    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_find") as c:
        left = c.execute("select email, note from customers order by id").fetchall()
        assert left == [(None, None), (None, None), ("someone@example.in", "c")]     # rows stay, fields blank
        assert c.execute("select count(*) from orders").fetchone()[0] == 1           # the order is untouched

    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_find") as c:
        c.execute("update customers set email = %s, note = 'x' where email is null", (EMAIL,))
    assert find.erase_sql(src, WHO, [{**loc, "blank": ["note"]}]) == {}            # must blank the matched column
    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_find") as c:
        c.execute("alter table customers alter column note set not null")
    assert find.erase_sql(src, WHO, [loc]) == {}                                   # can't blank a NOT NULL column
    assert rows().count(EMAIL) == 2                                                # nothing touched


def test_erase_in_files_removes_only_the_persons_lines(tmp_path):
    (tmp_path / "list.csv").write_text(f"id,email\n1,{EMAIL}\n2,x{EMAIL}\n3,{EMAIL.upper()}\n4,other@x.in\n")
    src = {"name": "Share", "type": "files", "path": str(tmp_path), "actions": ["erase"]}
    assert find.erase_files(src, WHO, [{"location": "list.csv", "expected": 3}]) == {}     # count changed
    assert find.erase_files(src, WHO, [{"location": "list.csv", "expected": 2}]) == {"list.csv": (2, "deleted")}
    assert (tmp_path / "list.csv").read_text() == f"id,email\n2,x{EMAIL}\n4,other@x.in\n"
    assert [p.name for p in tmp_path.iterdir()] == ["list.csv"]                            # no copy left behind
    with pytest.raises(PermissionError):
        find.erase_files({**src, "actions": []}, WHO, [{"location": "list.csv", "expected": 1}])


def test_erase_in_s3_uses_its_own_profile(tmp_path, monkeypatch):
    moto = pytest.importorskip("moto")
    import boto3
    (tmp_path / "creds").write_text("[sos-erase]\naws_access_key_id = testing\naws_secret_access_key = testing\n")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "creds"))
    with moto.mock_aws():
        s3 = boto3.Session(profile_name="sos-erase").client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="exp")
        s3.put_object(Bucket="exp", Key="2026/list.csv", Body=f"{EMAIL}\nother@x.in\n".encode())
        src = {"name": "S3", "type": "s3", "bucket": "exp", "region": "us-east-1", "actions": ["erase"],
               "write_profile": "sos-erase"}
        assert find.erase_s3(src, WHO, [{"location": "2026/list.csv", "expected": 1}]) == {"2026/list.csv": (1, "deleted")}
        assert s3.get_object(Bucket="exp", Key="2026/list.csv")["Body"].read() == b"other@x.in\n"


def notes(db="agent_find"):
    with psycopg.connect(f"postgresql://sos_owner:sos_owner_dev@localhost:5434/{db}") as c:
        return sorted(n for (n,) in c.execute("select note from customers"))


CORRECT = {"id": "c1", "action": "correct", "email": EMAIL, "changes": {"PERSON": "Asha R. Rao"},
           "locations": [{"source": "CRM", "location": "public.customers.email", "expected": 2,
                          "set": [{"column": "note", "category": "PERSON"}]}]}


def test_correct_changes_only_their_rows_and_keeps_a_receipt_of_the_old_values(tmp_path, crm_db):
    import hashlib
    import json

    src = crm(crm_db, actions=["correct"], write_dsn=crm_db)
    assert find.correct_enabled(src) and not erase_enabled(src)
    result = run_job({"export_dir": str(tmp_path), "sources": [src]}, CORRECT)
    assert result["matches"] == [{"source": "CRM", "location": "public.customers.email", "kind": "email", "count": 2}]
    assert result["error"] is None and "asha" not in str(result).lower()      # no values go back
    assert notes() == ["Asha R. Rao", "Asha R. Rao", "c"]
    data = (tmp_path / "correction-c1.json").read_bytes()
    assert result["file"] == {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    change = json.loads(data)["changes"][0]
    assert change["new"] == {"note": "Asha R. Rao"} and sorted(r["note"] for r in change["rows"]) == ["a", "b"]


def test_correct_changes_nothing_without_a_receipt_or_the_switch_or_the_same_count(tmp_path, crm_db):
    on = crm(crm_db, actions=["correct"], write_dsn=crm_db)
    missing = run_job({"export_dir": str(tmp_path / "nope"), "sources": [on]}, CORRECT)
    assert missing == {"matches": [], "error": "CRM: FileNotFoundError"}       # receipt failed: rolled back
    assert run_job({"sources": [on]}, CORRECT)["error"] == "export_dir is not set in agent.toml"
    for src in (crm(crm_db, actions=["erase"], write_dsn=crm_db), crm(crm_db, actions=["correct"]),
                {**on, "type": "files"}):
        assert not find.correct_enabled(src)
    assert run_job({"export_dir": str(tmp_path), "sources": [crm(crm_db, actions=["erase"], write_dsn=crm_db)]},
                   CORRECT)["error"] == "CRM: PermissionError"
    changed = {**CORRECT, "locations": [{**CORRECT["locations"][0], "expected": 3}]}
    assert run_job({"export_dir": str(tmp_path), "sources": [on]}, changed)["matches"] == []
    assert notes() == ["a", "b", "c"]
