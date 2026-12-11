---
title: Dev setup
date: 2026-12-06
tags: [security-os, build, how-to]
aliases: [Run locally]
---

# Dev setup

How to run Security OS on a laptop. Needs Docker Desktop, Python 3.13 and [uv](https://docs.astral.sh/uv/).

## Start
```sh
docker compose up -d                 # Postgres :5434, Keycloak :8080 (~40 s to import), Mailpit :8025
cd api
uv sync                              # creates api/.venv
export SOS_MASTER_KEY=$(python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())")
export SOS_WEBHOOK_ALLOW_PRIVATE=1   # dev only: lets webhooks hit localhost
uv run python -m app.cli migrate
uv run python -m app.cli create-tenant "Demo Co" --id 00000000-0000-0000-0000-000000000001
uv run python -m app.cli create-tenant "E2E tests" --id 00000000-0000-0000-0000-0000000000e2  # browser tests and canary sign in here
uv run uvicorn app.main:app --reload # API on :8000, docs at http://localhost:8000/docs
uv run python -m app.outbox         # second terminal: delivers webhooks and emails
```
Keep the same `SOS_MASTER_KEY` for the API and the worker, and across restarts, or stored personal data can't be decrypted. Emails land in Mailpit at http://localhost:8025. The hosted portal is at `http://localhost:8000/portal/<site key>`, the SDK at `/sdk/consent.js`.

## Test
```sh
cd api && uv run pytest -q           # needs the Postgres container; makes a fresh securityos_test database each run
```

## Get a token (dev realm only)
```sh
curl -s -d "grant_type=password&client_id=sos-web&username=owner@demo.test&password=dev" \
  http://localhost:8080/realms/securityos/protocol/openid-connect/token
```
Dev users (password `dev`, tenant `…0001`): `owner@demo.test` (owner, dpo), `auditor@demo.test` (auditor). Browser tests and the canary use `owner@e2e.test` and `auditor@e2e.test` (tenant `…00e2`), so their made-up rows stay out of the demo account. After pulling realm changes, run `docker compose up -d --force-recreate keycloak` (the realm is imported only into a fresh container). Keycloak admin console: http://localhost:8080, `admin` / `admin`.

## Scanner agent
```sh
cd agent && uv sync
# make a one-time token (Owner or DPO token from the step above)
curl -s -X POST localhost:8000/agents/tokens -H "Authorization: Bearer $TOKEN"
uv run python -m sos_agent register --config agent.toml --token <token>
uv run python -m sos_agent scan --config agent.toml --dry-run   # see exactly what would be sent
uv run python -m sos_agent scan --config agent.toml
```
Example `agent.toml` (credentials as `${ENV}` references, never inline):
```toml
control_plane = "http://localhost:8000"   # https required except for localhost
name = "dc-mumbai-1"
state_dir = "."                            # where agent-state.json (id + private key) is kept

[[sources]]
name = "CRM database"
type = "postgres"                          # postgres | mysql | s3 | files
dsn = "${CRM_DSN}"                         # e.g. postgresql+psycopg://reader:...@host/db, mysql+pymysql://...
country = "IN"

[[sources]]
name = "HR share"
type = "files"
path = "/mnt/hr"

[[sources]]
name = "Exports bucket"
type = "s3"
bucket = "acme-exports"
region = "ap-south-1"                      # AWS credentials from the host's normal AWS config
```
To let the agent erase a person's records for approved erasure requests, add to a database source: `actions = ["erase"]` and `write_dsn = "${CRM_WRITE_DSN}"` (a separate login allowed to delete). Without both, the agent never writes.

Find jobs for verified rights requests run on their own when the agent runs with `scan --every`; to run pending ones once: `uv run python -m sos_agent jobs --config agent.toml`.

Agent tests: `cd agent && uv run pytest -q -rs`. They use the compose Postgres and an opt-in MySQL: `docker compose --profile agent-test up -d mysql`.

Docker: `docker build -t securityos/agent:dev agent/`; usage is in the comment at the top of `agent/Dockerfile`.

## Consent SDK
```sh
cd sdk && npm install && npm test
```
Embedding and signed principals: see the comment at the top of `sdk/src/consent.js` and [Notices, consent and rights](../architecture/consent-and-rights.md#consent-sdk-sdksrcconsentjs).

## Web dashboard
Needs Node 24. The API must be running on :8000.
```sh
cd web && npm install
npm run dev                          # http://localhost:3000 with hot reload; signs in through Keycloak
npm run lint && npm run build        # static export to web/out
```
Keycloak only allows redirects to `http://localhost:3000`. Settings: `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`), `NEXT_PUBLIC_OIDC_AUTHORITY` (default the dev realm). Before changing Next.js code, read `web/AGENTS.md`: Next 16 differs from older docs.

Browser e2e (real Keycloak, API and the built export):
```sh
cd web && npx playwright install chromium        # once
npm run build && python -m http.server 3000 --bind 127.0.0.1 -d out   # second terminal
npx playwright test
```
CI runs the same suite on every push (job `web-e2e` in `.github/workflows/ci.yml`): a fresh database, a throwaway master key, and the API log and Playwright traces uploaded if it fails.

## Security scans and restore drill
The same scanners as CI, run through Docker from the repo root:
```sh
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source /repo --redact
docker run --rm -v "$PWD:/repo" -v trivy-cache:/root/.cache aquasec/trivy:latest fs --scanners vuln --severity HIGH,CRITICAL /repo/api/uv.lock
docker run --rm -v "$PWD:/src" semgrep/semgrep semgrep scan --config p/default --metrics off /src/api /src/agent /src/web/src
bash dev/restore-drill.sh            # see runbooks/backup-and-restore.md
```
On Git Bash for Windows, prefix with `MSYS_NO_PATHCONV=1` and use `$(pwd -W)`. Scans through the Windows bind mount are very slow: point Trivy at lockfiles, and give Semgrep a copy of the tracked sources (`git ls-files api agent sdk web/src | tar -cf - -T - | tar -xf - -C <dir>`).

## Ports and settings
| Setting | Default | Notes |
| --- | --- | --- |
| Postgres | `localhost:5434` | 5432 and 5433 are taken by local Postgres installs on the dev machine |
| MySQL (agent tests only) | `localhost:3307`, root / `root_dev`, db `crm` | 3306 is taken by a local MySQL |
| `SOS_APP_DSN` | `postgresql://sos_app:sos_app_dev@localhost:5434/securityos` | the API's login; RLS applies |
| `SOS_OWNER_DSN` | `postgresql://sos_owner:sos_owner_dev@localhost:5434/securityos` | migrations and CLI only |
| `SOS_APP_DB_PASSWORD` | `sos_app_dev` | used when `migrate` creates the `sos_app` role |
| `SOS_WORKER_DSN` | `postgresql://sos_worker:sos_worker_dev@localhost:5434/securityos` | the outbox worker's login |
| `SOS_WORKER_DB_PASSWORD` | `sos_worker_dev` | used when `migrate` creates the `sos_worker` role |
| `SOS_OIDC_ISSUER` | `http://localhost:8080/realms/securityos` | |
| `SOS_OIDC_AUDIENCE` | `sos-api` | |
| `SOS_MASTER_KEY` | none (required) | base64 of 32 random bytes; encrypts personal data |
| `SOS_WEBHOOK_ALLOW_PRIVATE` | off | `1` in dev only |
| `SOS_WEB_URL` | `http://localhost:3000` | dashboard base URL used in reminder email links |
| `SOS_SMTP_HOST` / `SOS_SMTP_PORT` | `localhost` / `1025` (Mailpit) | plus `SOS_SMTP_STARTTLS`, `SOS_SMTP_USER`, `SOS_SMTP_PASSWORD`, `SOS_MAIL_FROM` in production |

All passwords above are dev-only. Production secrets come from AWS Secrets Manager.

## Alerts and the weekly digest
Slack and Teams URLs are set in Settings; the outbox worker delivers them like email. In dev, start the API with `SOS_WEBHOOK_ALLOW_PRIVATE=1` to test against a local receiver. The weekly digest is a separate command for a scheduler (cron, or EventBridge Scheduler in production), Mondays 09:00 IST for example:
```sh
cd api && uv run python -m app.digest      # needs SOS_MASTER_KEY; sends at most once per tenant per ISO week
cd api && uv run python -m app.digest --every 3600   # or leave it running: sends after Monday 09:00 IST, catches up if it was down
```
It goes to the DPO email in Settings when the digest is switched on.

## Rotate the master key
See [Agent compromise and key rotation](../runbooks/agent-compromise-and-key-rotation.md#rotating-the-master-key). In dev: stop the API, run `SOS_MASTER_KEY=<old> SOS_NEW_MASTER_KEY=<new> uv run python -m app.cli rotate-master-key` in `api/`, then restart with the new key.

## Reset
`docker compose down -v` deletes the database volume; then run `migrate` and `create-tenant` again.

To empty one tenant and keep everything else: `uv run python -m app.cli purge-tenant-data <tenant id> --yes` in `api/`. It deletes all the tenant's rows except the tenant itself and its audit log, which records the deletes. For example, clear leftover test rows with tenant `00000000-0000-0000-0000-0000000000e2`.

Related: [Build log: Week 1 platform base](2026-12-06-week1-platform-base.md), [Build log: Week 2 data map](2026-12-06-week2-data-map.md), [Build log: Week 3 notices, consent and rights](2026-12-06-week3-consent-rights.md), [Scanner agent](../architecture/scanner-agent.md), [Compliance graph schema](../architecture/compliance-graph-schema.md)
