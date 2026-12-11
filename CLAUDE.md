# Security OS

Compliance-and-security operating system for companies under India's DPDP Act 2023 / Rules 2025 (and GDPR). It connects to the software a client already runs, keeps a live record of what personal data they hold and why, runs the legal workflows (consent, notices, rights requests, breaches, vendors, audits), and enforces security controls. Every security event becomes compliance evidence.

Status (11 Dec 2026): V1 Weeks 1 to 4 built and tested, plus post-V1 hardening, every V1 wireframe card, the vendor hub, self-running rights requests with opt-in agent erasure (D72-D75), access copies, phone matching, security alerts (D76), the policy library (D77), agent corrections (D78), optional AI reply drafts (D79), and testing rules with an ML checkpoint (`runbooks/testing-rules.md`). What's left, in plain words: `plan/todo.md`.

## Knowledge base
This file is the brief; the Obsidian vault holds the rest. Start at [INDEX.md](INDEX.md) and read only the note the task needs.
- Spec: `architecture/dpdp-gdpr-duty-map.md` (duty → module → evidence). A feature with no row there is out of scope.
- Plan: `plan/v1-build-plan.md`. Pending: `plan/open-questions.md`. Made: `plan/decision-log.md`.
- As built: `architecture/compliance-graph-schema.md`, `scanner-agent.md`, `consent-and-rights.md`, `breach-and-dashboard.md`. Build logs: `build/`. Runbooks: `runbooks/`.

## Non-negotiables
- **Raw personal data never leaves the client network.** Only the agent touches it and sends counts, never values (strict findings contract; canary test).
- **Tenant isolation:** `tenant_id` + Postgres RLS on every table, tenant from the token or agent/site record, never the request body. Cross-tenant tests.
- **Audit:** append-only hash-chained log on every write (actor, IP, time) plus `log_event()` for exports.
- **Agent:** outbound-only, one-time registration, Ed25519-signed requests pinned to tenant (D14), non-root, read-only. One exception: erasure, only where the client switches it on with a separate write login, after a DPO approves (D72).
- Personal data we must hold (consent ids, requester identity) is field-encrypted (`app/crypto.py`). Secrets never in code or images.
- LLM calls (Claude API) opt-in, off by default, metadata-only.
- Plug in, don't replace. Map every feature to a DPDP/GDPR clause so its output is evidence.

## Architecture and stack
Data plane in the client, control plane in AWS Mumbai. Postgres 17 compliance graph at the centre; modular monolith (each module owns its tables). Python 3.13 + FastAPI + psycopg (no ORM) · Presidio + spaCy with Indian recognizers · SQLAlchemy/boto3 in the agent · Keycloak · Postgres outbox + worker for webhooks/email (no Celery yet) · plain-JS consent SDK · Next.js 16 static export + shadcn (Base UI) + oidc-client-ts in `web/` (read `web/AGENTS.md` first) · Terraform planned for `infra/`. Create each folder in the week it's built.

## Commands
`docker compose up -d` (Postgres :5434, Keycloak :8080, Mailpit :8025; MySQL :3307 via `--profile agent-test`) · `api/`: `uv run pytest -q`, `uv run python -m app.cli migrate`, `uv run uvicorn app.main:app --reload`, `uv run python -m app.outbox` (both need `SOS_MASTER_KEY`) · `agent/`: `uv run pytest -q -rs` · `sdk/`: `npm test` · `web/`: `npm run lint`, `npm run build`, `npx playwright test` (needs API, Keycloak, export on :3000) · `bash dev/checkpoint.sh [full]` (every check; rules in `runbooks/testing-rules.md`) · `bash dev/restore-drill.sh` · `agent/`: `uv run python ../dev/canary-check.py --api-log <log>` (launch-gate canary). More: `build/dev-setup.md`.

## Code conventions
- New tables: `tenant_id ... default current_tenant()`, RLS policy, audit trigger, grants, in the migration's loop. Edges use composite `(tenant_id, x_id)` FKs. New numbered migration per change; never edit an applied one.
- Every security property gets a test against real Postgres; mutation-check the important ones. Changes to what the agent sends must keep the canary test passing. Detector changes must keep the accuracy floors (`agent/tests/test_detector_eval.py`).
- Webhooks and emails go through `app/outbox.py` in the same transaction as the change.
- Detector codes and the `VALUE_SHAPED` location guard must match in `agent/sos_agent/detect.py` and `api/app/agents.py`.

## Remaining V1 scope
Pilot onboarding, external pen test, production infra (Terraform, KMS, RDS backups), two SaaS connectors once pilots choose.

**Launch gate:** a pilot completes the assessment, connects 3+ systems, publishes a notice and banner, runs one rights request and one breach drill end to end, with zero raw personal data in our cloud.

Deferred unless asked: masking/tokenisation, retention engine, IdP/cloud/SIEM connectors, OCR/video/audio, CDC, DLP, DPIA/SDF, sector packs, DPO assistant, mobile SDKs.

## Key dates
13 May 2027: most DPDP duties apply. Phase 2 Jan–Feb 2027, Phase 3 Mar–Apr 2027. Breach report to the Board: 72 hours.

## Working rules
- Legal specifics (SLAs, retention, penalties, GDPR articles, CERT-In) are unverified; no product copy without legal review.
- Contradictions and provisional calls live in `plan/open-questions.md`; ask before resolving one.
- Knowledge goes in the vault: one note per topic, frontmatter `title`/`date`/`tags`, relative markdown links, a `Related:` line, linked from INDEX.md. Keep this file under ~2k tokens.
- After each milestone: dated build log in `build/`, decisions in `plan/decision-log.md`, update INDEX.md, commit on `main` staging files by name (never push without asking).
