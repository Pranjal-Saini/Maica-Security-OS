#!/usr/bin/env bash
# Checkpoints: run every check a change must pass, in order, and say plainly what passed.
# Rules behind each step: runbooks/testing-rules.md
#
#   bash dev/checkpoint.sh            # quick: after every change (needs the compose stack up)
#   API_LOG=<uvicorn log> bash dev/checkpoint.sh full   # before a milestone commit or a push
#
# "full" also needs the API on :8000 (logging to API_LOG), Keycloak, MySQL
# (docker compose --profile agent-test up -d mysql) and the web export served on :3000.
set -uo pipefail
cd "$(dirname "$0")/.."
MODE=${1:-quick}
FAILED=()

step() {  # step "name" command...
  echo "== $1"
  if (shift; "$@"); then echo "   passed: $1"; else echo "   FAILED: $1"; FAILED+=("$1"); fi
}

step "API tests (security rules against real Postgres)" bash -c "cd api && uv run pytest -q"
step "Agent tests (incl. the detector accuracy floors)" bash -c "cd agent && uv run pytest -q -rs"
step "Consent SDK tests" bash -c "cd sdk && npm test --silent"
step "Web lint" bash -c "cd web && npm run lint --silent"

if [ "$MODE" = full ]; then
  step "Web build" bash -c "cd web && npm run build --silent"
  step "Browser tests (e2e account)" bash -c "cd web && npx playwright test"
  if [ -z "${API_LOG:-}" ]; then
    echo "== Canary: FAILED: set API_LOG to the running API's log file"; FAILED+=("canary")
  else
    step "Canary: no raw personal data in our cloud" bash -c "cd agent && uv run python ../dev/canary-check.py --api-log '$API_LOG'"
  fi
  LINT=$(ls ~/.claude/plugins/synced/*/*/skills/obsidian-notes/scripts/vault_lint.py 2>/dev/null | head -1)
  if [ -n "$LINT" ]; then
    step "Vault links and notes" python "$LINT" . --exclude .venv api agent sdk node_modules .agents web
  else
    echo "== Vault lint: skipped (obsidian-notes skill not installed here)"
  fi
fi

echo
if [ ${#FAILED[@]} -eq 0 ]; then echo "CHECKPOINT ($MODE) PASSED"; else printf 'CHECKPOINT (%s) FAILED: %s\n' "$MODE" "${FAILED[*]}"; exit 1; fi
