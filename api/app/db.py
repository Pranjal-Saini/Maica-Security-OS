import os
from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

# The API connects as sos_app: not the table owner, so Postgres RLS always applies.
APP_DSN = os.environ.get("SOS_APP_DSN", "postgresql://sos_app:sos_app_dev@localhost:5434/securityos")

pool = ConnectionPool(APP_DSN, kwargs={"row_factory": dict_row}, open=False)


@contextmanager
def tenant_tx(user):
    """One transaction scoped to the caller's tenant. Commits on success, rolls back on error.

    tenant, actor and ip are transaction-local settings read by the RLS policies and the
    audit trigger; they come from the verified token, never from the request body.
    """
    with pool.connection() as conn:
        conn.execute(
            "select set_config('app.tenant_id', %s, true), set_config('app.actor', %s, true),"
            " set_config('app.ip', %s, true)",
            (user.tenant_id, user.sub, user.ip),
        )
        yield conn
