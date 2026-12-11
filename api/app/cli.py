"""Operator commands, run with the owner role (never exposed over HTTP).

python -m app.cli migrate
python -m app.cli create-tenant "Demo Co" [--id UUID]
python -m app.cli purge-tenant-data <tenant-uuid> --yes   # wipes a tenant's data, keeps the tenant and its audit log
SOS_MASTER_KEY=<old> SOS_NEW_MASTER_KEY=<new> python -m app.cli rotate-master-key   # keys never on the command line
"""
import argparse
import graphlib
import os
from pathlib import Path

import psycopg
from psycopg import sql

OWNER_DSN = os.environ.get("SOS_OWNER_DSN", "postgresql://sos_owner:sos_owner_dev@localhost:5434/securityos")
# Login roles the services use; both are created on first migrate.
ROLES = {"sos_app": os.environ.get("SOS_APP_DB_PASSWORD", "sos_app_dev"),
         "sos_worker": os.environ.get("SOS_WORKER_DB_PASSWORD", "sos_worker_dev")}
MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def migrate(dsn=OWNER_DSN):
    with psycopg.connect(dsn, autocommit=True) as c:
        for role, password in ROLES.items():
            if not c.execute("select 1 from pg_roles where rolname = %s", (role,)).fetchone():
                c.execute(sql.SQL("create role {} login password {}").format(sql.Identifier(role), sql.Literal(password)))  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        c.execute("create table if not exists schema_migrations (name text primary key,"
                  " applied_at timestamptz not null default now())")
        done = {r[0] for r in c.execute("select name from schema_migrations")}
        for f in sorted(MIGRATIONS.glob("*.sql")):
            if f.name not in done:
                with c.transaction():
                    c.execute(f.read_text(encoding="utf-8"))
                    c.execute("insert into schema_migrations (name) values (%s)", (f.name,))
                print("applied", f.name)


def create_tenant(name, tenant_id=None, dsn=OWNER_DSN):
    with psycopg.connect(dsn) as c:
        c.execute("select set_config('app.actor', 'cli', true)")
        row = c.execute("insert into tenants (id, name) values (coalesce(%s::uuid, gen_random_uuid()), %s)"
                        " returning id", (tenant_id, name)).fetchone()
        return str(row[0])


def purge_tenant_data(tenant_id, dsn=OWNER_DSN):
    """Delete every row a tenant owns, children before parents. Keeps the tenant row and its
    audit log (append-only), so the purge itself stays on the tenant's hash chain."""
    with psycopg.connect(dsn) as c:
        c.execute("select set_config('app.actor', 'cli:purge', true), set_config('app.tenant_id', %s, true)",
                  (tenant_id,))
        if not c.execute("select 1 from tenants where id = %s", (tenant_id,)).fetchone():
            raise SystemExit(f"no tenant {tenant_id}")
        tables = {r[0] for r in c.execute(
            "select c.relname from pg_class c join pg_attribute a on a.attrelid = c.oid and a.attname = 'tenant_id'"
            " where c.relkind = 'r' and c.relnamespace = 'public'::regnamespace and c.relname <> 'audit_log'")}
        order = graphlib.TopologicalSorter({t: set() for t in tables})
        for child, parent in c.execute("select conrelid::regclass::text, confrelid::regclass::text"
                                       " from pg_constraint where contype = 'f' and conrelid <> confrelid"):
            if child in tables and parent in tables:
                order.add(parent, child)  # delete the child first
        counts = {t: c.execute(sql.SQL("delete from {} where tenant_id = %s").format(sql.Identifier(t)),  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
                               (tenant_id,)).rowcount for t in order.static_order()}
        return {t: n for t, n in counts.items() if n}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    t = sub.add_parser("create-tenant")
    t.add_argument("name")
    t.add_argument("--id")
    pg = sub.add_parser("purge-tenant-data", help="delete all of one tenant's data (not the tenant or its audit log)")
    pg.add_argument("tenant_id")
    pg.add_argument("--yes", action="store_true", help="required: confirms the delete")
    sub.add_parser("rotate-master-key", help="re-encrypt everything under SOS_NEW_MASTER_KEY")
    a = p.parse_args()
    if a.cmd == "migrate":
        migrate()
    elif a.cmd == "purge-tenant-data":
        if not a.yes:
            raise SystemExit("this deletes all of the tenant's data; add --yes to confirm")
        print(purge_tenant_data(a.tenant_id) or "nothing to delete")
    elif a.cmd == "rotate-master-key":
        from . import crypto, rekey
        print(rekey.rekey(OWNER_DSN, crypto.parse_master(os.environ.get("SOS_MASTER_KEY")),
                          crypto.parse_master(os.environ.get("SOS_NEW_MASTER_KEY"), "SOS_NEW_MASTER_KEY")))
        print("done: restart the API and the worker with SOS_MASTER_KEY set to the new key")
    else:
        print(create_tenant(a.name, a.id))
