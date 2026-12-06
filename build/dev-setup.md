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
docker compose up -d                 # Postgres on :5434, Keycloak on :8080 (about 40 s to import the realm)
cd api
uv sync                              # creates api/.venv
uv run python -m app.cli migrate
uv run python -m app.cli create-tenant "Demo Co" --id 00000000-0000-0000-0000-000000000001
uv run uvicorn app.main:app --reload # API on :8000, docs at http://localhost:8000/docs
```

## Test
```sh
cd api && uv run pytest -q           # needs the Postgres container; makes a fresh securityos_test database each run
```

## Get a token (dev realm only)
```sh
curl -s -d "grant_type=password&client_id=sos-web&username=owner@demo.test&password=dev" \
  http://localhost:8080/realms/securityos/protocol/openid-connect/token
```
Dev users (password `dev`, tenant `…0001`): `owner@demo.test` (owner, dpo), `auditor@demo.test` (auditor). Keycloak admin console: http://localhost:8080, `admin` / `admin`.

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
Agent tests: `cd agent && uv run pytest -q -rs`. They use the compose Postgres and an opt-in MySQL: `docker compose --profile agent-test up -d mysql`.

Docker: `docker build -t securityos/agent:dev agent/`; usage is in the comment at the top of `agent/Dockerfile`.

## Ports and settings
| Setting | Default | Notes |
| --- | --- | --- |
| Postgres | `localhost:5434` | 5432 and 5433 are taken by local Postgres installs on the dev machine |
| MySQL (agent tests only) | `localhost:3307`, root / `root_dev`, db `crm` | 3306 is taken by a local MySQL |
| `SOS_APP_DSN` | `postgresql://sos_app:sos_app_dev@localhost:5434/securityos` | the API's login; RLS applies |
| `SOS_OWNER_DSN` | `postgresql://sos_owner:sos_owner_dev@localhost:5434/securityos` | migrations and CLI only |
| `SOS_APP_DB_PASSWORD` | `sos_app_dev` | used when `migrate` creates the `sos_app` role |
| `SOS_OIDC_ISSUER` | `http://localhost:8080/realms/securityos` | |
| `SOS_OIDC_AUDIENCE` | `sos-api` | |

All passwords above are dev-only. Production secrets come from AWS Secrets Manager.

## Reset
`docker compose down -v` deletes the database volume; then run `migrate` and `create-tenant` again.

Related: [Build log: Week 1 platform base](2026-12-06-week1-platform-base.md), [Build log: Week 2 data map](2026-12-06-week2-data-map.md), [Scanner agent](../architecture/scanner-agent.md), [Compliance graph schema](../architecture/compliance-graph-schema.md)
