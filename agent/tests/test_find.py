"""Rights-request search on the agent: counts only, and hostile locations from the control plane are ignored."""
import psycopg
import pytest

from sos_agent.find import find_files, find_sql, run_job

PG = "postgresql+psycopg://sos_owner:sos_owner_dev@localhost:5434"
EMAIL = "asha.rao@example.in"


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
    got = find_sql({"dsn": crm_db}, EMAIL, ["public.customers.email", "public.customers.note", "public.nope.email",
                                            "public.customers.email; drop table customers", "pg_catalog.pg_class.relname"])
    assert got == {"public.customers.email": 2, "public.customers.note": 0}
    with psycopg.connect("postgresql://sos_owner:sos_owner_dev@localhost:5434/agent_find") as c:
        assert c.execute("select count(*) from customers").fetchone()[0] == 3   # nothing dropped


def test_files_stay_inside_the_folder(tmp_path):
    share = tmp_path / "share"
    share.mkdir()
    (share / "export.csv").write_text(f"id,email\n1,{EMAIL.upper()}\n2,other@x.in\n3,{EMAIL}\n")
    (tmp_path / "outside.csv").write_text(f"{EMAIL}\n")
    got = find_files({"path": str(share)}, EMAIL, ["export.csv", "../outside.csv", "missing.csv"])
    assert got == {"export.csv": 2}


def test_run_job_returns_counts_never_the_email(tmp_path, crm_db):
    (tmp_path / "notes.txt").write_text(f"call {EMAIL} back\n")
    cfg = {"sources": [{"name": "CRM", "type": "postgres", "dsn": crm_db},
                       {"name": "Share", "type": "files", "path": str(tmp_path)},
                       {"name": "Broken", "type": "postgres", "dsn": f"{PG}/no_such_database"}]}
    job = {"id": "j1", "email": " Asha.Rao@Example.in ", "locations": [
        {"source": "CRM", "location": "public.customers.email"}, {"source": "Share", "location": "notes.txt"},
        {"source": "Broken", "location": "public.t.email"}]}
    result = run_job(cfg, job)
    assert result["matches"] == [{"source": "CRM", "location": "public.customers.email", "count": 2},
                                 {"source": "Share", "location": "notes.txt", "count": 1}]
    assert result["error"] == "Broken: OperationalError"
    assert "asha" not in str(result).lower()
