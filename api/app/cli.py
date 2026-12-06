"""Operator commands, run with the owner role (never exposed over HTTP).

python -m app.cli migrate
python -m app.cli create-tenant "Demo Co" [--id UUID]
"""
import argparse
import os
from pathlib import Path

import psycopg
from psycopg import sql

OWNER_DSN = os.environ.get("SOS_OWNER_DSN", "postgresql://sos_owner:sos_owner_dev@localhost:5434/securityos")
APP_DB_PASSWORD = os.environ.get("SOS_APP_DB_PASSWORD", "sos_app_dev")
MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def migrate(dsn=OWNER_DSN):
    with psycopg.connect(dsn, autocommit=True) as c:
        if not c.execute("select 1 from pg_roles where rolname = 'sos_app'").fetchone():
            c.execute(sql.SQL("create role sos_app login password {}").format(sql.Literal(APP_DB_PASSWORD)))  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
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


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    t = sub.add_parser("create-tenant")
    t.add_argument("name")
    t.add_argument("--id")
    a = p.parse_args()
    if a.cmd == "migrate":
        migrate()
    else:
        print(create_tenant(a.name, a.id))
