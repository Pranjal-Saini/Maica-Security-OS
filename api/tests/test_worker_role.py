"""The outbox worker's login (sos_worker) sees every tenant's queue and deadlines, and nothing else."""
import os

import psycopg
import pytest

from conftest import WORKER_DSN
from test_week3 import setup, submit


@pytest.mark.parametrize("query", [
    "select requester_enc from cases",           # requester identity
    "select details_enc from cases",
    "select * from consents",                    # the consent ledger
    "select * from systems",                     # the data map
    "select * from findings",
    "select description from breaches",          # only the deadline columns
    "select * from audit_log",
    "delete from outbox",
    "update cases set status = 'completed'",
    "update reminders set sent_to = 'x@y.z'",
    "insert into audit_log (tenant_id, entry, prev_hash, hash) values (gen_random_uuid(), '', null, '')",
])
def test_worker_cannot(client, query):
    with psycopg.connect(WORKER_DSN) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute(query)


def test_worker_sees_all_tenants_but_app_role_still_isolated(client, tenant):
    s = setup(client, tenant)
    submit(client, s)                            # leaves a delivered email in the outbox
    with psycopg.connect(WORKER_DSN) as c:
        assert c.execute("select count(*) from outbox where tenant_id = %s", (tenant,)).fetchone()[0] >= 1
    with psycopg.connect(os.environ["SOS_APP_DSN"]) as c:  # the API's login
        assert c.execute("select count(*) from outbox").fetchone()[0] == 0  # no tenant set: RLS hides all
        assert c.execute("select count(*) from cases").fetchone()[0] == 0
