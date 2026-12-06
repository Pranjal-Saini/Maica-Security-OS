#!/usr/bin/env bash
# Restore drill: dump the database, restore it into a fresh one, prove nothing was lost.
# Checks: same row count in every table, every tenant's audit chain verifies, same chain head.
# Usage (repo root, compose stack up): bash dev/restore-drill.sh [source_db]
# Runbook: runbooks/backup-and-restore.md
set -euo pipefail
SRC=${1:-securityos}
DST=restore_drill_$(date +%s)
PG="docker compose exec -T postgres"
start=$(date +%s)

$PG pg_dump -U sos_owner -Fc "$SRC" > "${TMPDIR:-/tmp}/$DST.dump"
echo "dump: $(wc -c < "${TMPDIR:-/tmp}/$DST.dump") bytes"
$PG createdb -U sos_owner "$DST"
trap '$PG dropdb -U sos_owner "$DST"; echo "elapsed: $(( $(date +%s) - start ))s"' EXIT
$PG pg_restore -U sos_owner -d "$DST" --exit-on-error < "${TMPDIR:-/tmp}/$DST.dump"
rm "${TMPDIR:-/tmp}/$DST.dump"

cd "$(dirname "$0")/../api"
uv run python - "$SRC" "$DST" <<'EOF'
import sys, psycopg
from psycopg.rows import dict_row
from app.main import verify_chain

def snapshot(db):
    with psycopg.connect(f"postgresql://sos_owner:sos_owner_dev@localhost:5434/{db}", row_factory=dict_row) as c:
        tables = [r["tablename"] for r in c.execute("select tablename from pg_tables where schemaname='public' order by 1")]
        counts = {t: c.execute(f'select count(*) n from "{t}"').fetchone()["n"] for t in tables}  # names from pg_tables
        chains = {}
        for t in c.execute("select distinct tenant_id from audit_log").fetchall():
            rows = c.execute("select id, entry, prev_hash, hash from audit_log where tenant_id=%s order by id", (t["tenant_id"],)).fetchall()
            chains[str(t["tenant_id"])] = {**verify_chain(rows), "head": rows[-1]["hash"].hex() if rows else None}
        return counts, chains

src, dst = snapshot(sys.argv[1]), snapshot(sys.argv[2])
ok = src == dst and all(c["ok"] for c in dst[1].values())
for t, n in dst[0].items():
    print(f"  {t:24} {n:>6} {'ok' if src[0].get(t) == n else 'MISMATCH ' + str(src[0].get(t))}")
for t, c in dst[1].items():
    print(f"  audit chain {t}: ok={c['ok']} entries={c['entries']} head={c['head'][:16]}...")
print("RESTORE DRILL", "PASSED" if ok else "FAILED")
sys.exit(0 if ok else 1)
EOF
