"""Master key rotation: re-encrypt every encrypted field and recompute every keyed lookup hash
under a new SOS_MASTER_KEY, in one transaction (all or nothing).

  SOS_MASTER_KEY=<old> SOS_NEW_MASTER_KEY=<new> python -m app.cli rotate-master-key

Stop the API and the worker first (they cache the old key), restart them with the new key after.
A wrong old key fails AES-GCM authentication on the first row and nothing changes.
Limits: email codes pending during the rotation stop working (only their hash is stored; the
requester asks again), and past audit entries keep the old ciphertext (the chain is append-only).
Runbook: runbooks/agent-compromise-and-key-rotation.md
"""
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Json

from . import crypto

# table -> (encrypted columns, {hash column: encrypted column whose plaintext it hashes})
FIELDS = {
    "consents": (["principal_enc"], {"principal_hash": "principal_enc"}),
    "cases": (["requester_enc", "details_enc", "response_enc", "phone_enc", "corrections_enc"], {"requester_hash": "requester_enc"}),
    "find_jobs": (["identifier_enc", "phone_enc", "changes_enc"], {}),
    "security_alerts": (["details_enc"], {}),
    "policy_acks": (["email_enc"], {"email_hash": "email_enc"}),
    "sites": (["secret_enc", "previous_secret_enc"], {}),
    "webhooks": (["secret_enc"], {}),
    "outbox": (["payload_enc"], {}),
    "org_settings": (["slack_url_enc", "teams_url_enc", "ai_key_enc"], {}),
    "evidence_files": (["content_enc"], {}),
}
KEY = {"org_settings": "tenant_id"}  # row key where it isn't "id"


def rekey(dsn: str, old: bytes, new: bytes) -> dict[str, int]:
    """Returns rows rewritten per table. Runs as the owner role."""
    counts = {}
    with psycopg.connect(dsn, row_factory=dict_row) as c:
        c.execute("select set_config('app.actor', 'cli:rotate-master-key', true)")
        c.execute("alter table consents disable trigger consents_append_only")  # transactional; re-enabled below
        for table, (enc_cols, hash_cols) in FIELDS.items():
            key = KEY.get(table, "id")
            cols = sql.SQL(", ").join(map(sql.Identifier, dict.fromkeys([key, "tenant_id", *enc_cols])))
            rows = c.execute(sql.SQL("select {} from {} for update").format(cols, sql.Identifier(table))).fetchall()
            for r in rows:
                t = str(r["tenant_id"])
                plain = {col: crypto.decrypt(t, r[col], old) for col in enc_cols if r[col] is not None}
                values = {col: crypto.encrypt(t, p, new) for col, p in plain.items()}
                values |= {h: crypto.lookup_hash(t, plain[src], new) for h, src in hash_cols.items()}
                if values:
                    sets = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in values)
                    c.execute(sql.SQL("update {} set {} where {} = %s").format(sql.Identifier(table), sets, sql.Identifier(key)),
                              [*values.values(), r[key]])
            counts[table] = len(rows)
        c.execute("alter table consents enable trigger consents_append_only")
        for t in c.execute("select id from tenants").fetchall():  # evidence in each tenant's audit chain
            c.execute("select set_config('app.tenant_id', %s, true)", (str(t["id"]),))
            c.execute("select log_event('KEY_ROTATION', %s::jsonb)", (Json({"tables": list(FIELDS)}),))
    return counts
