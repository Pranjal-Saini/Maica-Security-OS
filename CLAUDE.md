# Security OS

Compliance-and-security operating system for companies under India's DPDP Act 2023 / Rules 2025 (and GDPR). It connects to the software a client already runs, keeps a live record of what personal data they hold and why, runs the legal workflows (consent, notices, rights requests, breaches, vendors, audits), and enforces security controls. Every security event becomes compliance evidence.

Status (6 Dec 2026): Weeks 1 (platform base) and 2 (agent, data map) built and tested; Week 3 (notices, consent, rights) next. Decisions await Youson's confirmation.

## Knowledge base
This file is the brief. Everything else is in the Obsidian vault; start at [INDEX.md](INDEX.md) and read only the note the task needs.
- Spec: `architecture/dpdp-gdpr-duty-map.md` (duty → module → evidence). A feature with no row there is out of scope.
- Build order: `plan/v1-build-plan.md`. Pending: `plan/open-questions.md`. Made: `plan/decision-log.md`.
- As built: `architecture/compliance-graph-schema.md`, `architecture/scanner-agent.md`. Build logs: `build/`.
- Stack detail: `architecture/layers-and-tech-stack.md`. Controls: `architecture/security-controls-and-threat-model.md`.

## Non-negotiables
- **Raw personal data never leaves the client network.** Only the agent touches it. Our cloud holds metadata, consent records, cases and evidence. The ingest endpoint enforces a schema allowlist; sample fingerprints are HMAC-SHA256 with a client-held per-tenant key. A canary-value test proves this.
- **Tenant isolation:** `tenant_id` on every table, Postgres RLS set from the token's session variable, never from the request body. Cross-tenant tests in CI.
- **Audit:** append-only hash-chained log on every write (actor, IP, timestamp), exported daily to S3 Object Lock.
- **Agent:** outbound-only TLS 1.3, no inbound ports, mTLS cert pinned to tenant, signed images (Cosign), non-root, read-only DB credentials kept in the agent.
- **LLM calls** (Claude API) are opt-in, off by default, metadata-only.
- Secrets in AWS Secrets Manager; never in env files or images. Encryption: KMS envelope, per-tenant data key; field-level for DSR identity and consent records.
- CI: Semgrep, Trivy, Gitleaks, Dependabot, SBOM per build.
- Plug in, don't replace: connect to client systems, never ask them to migrate.
- Map every feature to a DPDP/GDPR clause so its output works as evidence.

## Architecture (v0.2)
- Data plane in the client, control plane in AWS Mumbai (ap-south-1).
- **Compliance graph** at the centre: Postgres 17 tables (systems, data categories, purposes, legal basis, processors, consents, retention, risks, cases, evidence). Every module reads and writes it.
- **Compliance layer** turns duties into workflows; **Security layer** runs controls (discovery, Rule 6 checks, masking, monitoring). Both write evidence to the graph.
- Modular monolith: each module owns its tables, talks to others only through its service interface.
- Three stable contracts: REST API, event bus (`bus.publish()`, Redis Streams in V1 → Kafka later), Connector/Detector plugin interfaces (Python entry points). Scale by swapping implementations behind them, never by rewriting.

## V1 stack
Python 3.13 + FastAPI · Celery on Redis · Postgres 17 + RLS · Presidio + spaCy with Indian recognizers (Aadhaar with Verhoeff checksum, PAN, GSTIN, UPI, mobile) · SQLAlchemy, boto3, Apache Tika connectors · Next.js 15 + TypeScript + shadcn/ui · Keycloak (SSO, SAML, OIDC, 2FA) · AWS KMS · Docker Compose → Kubernetes later · Sentry + OpenTelemetry · Terraform.

Monorepo: `api/` (FastAPI), `agent/` (Python, Docker), `web/` (Next.js), `sdk/` (JS consent SDK), `infra/` (Terraform). Create each folder in the week it's built.

## Commands
`docker compose up -d` (Postgres :5434, Keycloak :8080; MySQL :3307 via `--profile agent-test`) · in `api/`: `uv sync`, `uv run pytest -q`, `uv run python -m app.cli migrate`, `uv run uvicorn app.main:app --reload` · in `agent/`: `uv run pytest -q -rs`, `uv run python -m sos_agent scan --config agent.toml --dry-run`. More: `build/dev-setup.md`.

## Code conventions
- New tables: `tenant_id ... default current_tenant()`, RLS policy, audit trigger and grants, all in the loop in the migration. Edges use composite `(tenant_id, x_id)` FKs.
- New migrations are new numbered `api/migrations/NNN_*.sql` files; never edit an applied one.
- Every security property gets a test against real Postgres (`api/tests/`). Anything that changes what the agent sends needs the canary test to still pass (`agent/tests/`).
- Detector codes live in two places that must match: `agent/sos_agent/detect.py` and `api/app/agents.py` `CATEGORIES`.

## V1 scope (4 weeks, DPDP readiness core)
1. Platform base: monorepo, graph schema with RLS, Keycloak roles, audit log, readiness questionnaire → gap list + score.
2. Data map: scanner agent (Postgres, MySQL, S3, files), two pilot-chosen SaaS connectors, manual inventory, RoPA export.
3. Notices (versioned, multilingual), consent banner + JS SDK, consent ledger with withdrawal webhooks; hosted rights and grievance portal with SLA timers.
4. Breach register with 72-hour countdown, readiness dashboard, evidence pack export, pen test, pilot onboarding.

**Launch gate:** a pilot completes the assessment, connects 3+ systems, publishes a notice and banner, runs one rights request and one breach drill end to end, with zero raw personal data in our cloud.

Deferred, do not build in V1 unless asked: masking/tokenisation, retention engine, vendor hub, IdP/cloud/SIEM connectors, OCR/video/audio detection, CDC (Debezium + Kafka), DLP, DPIA/SDF workspace, sector packs (RBI, SEBI, IRDAI, CERT-In), DPO assistant, mobile SDKs.

## Key dates
- 13 May 2027: most DPDP Data Fiduciary duties apply (the product's deadline).
- Phase 2 Jan–Feb 2027, Phase 3 Mar–Apr 2027.
- Breach report to the Data Protection Board: 72 hours. DPDP rights requests: 90-day outer limit; GDPR: one month.

## Working rules
- Legal specifics (retention, penalties, GDPR articles, CERT-In) are unverified; don't put them in product copy without legal review.
- Known contradictions (roles, vendor phase, V1 connectors) are in `plan/open-questions.md`. Ask before resolving one.
- Knowledge goes in the vault, not here: one note per topic, frontmatter `title`/`date`/`tags`, relative markdown links (not wikilinks), a `Related:` line at the end, linked from [INDEX.md](INDEX.md). Keep this file under about 2k tokens.
- After each piece of work: add a dated build log in `build/`, record decisions in `plan/decision-log.md`, update `INDEX.md`, then commit the milestone on `main` (never push without asking).
