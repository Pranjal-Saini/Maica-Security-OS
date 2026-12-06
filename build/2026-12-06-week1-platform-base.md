---
title: "Build log: Week 1 platform base"
date: 2026-12-06
tags: [security-os, build, v1, week-1]
aliases: [Week 1 build]
---

# Build log: Week 1 platform base

First code for Security OS: Week 1 of the [V1 build plan](../plan/v1-build-plan.md) (platform base and compliance graph). Built and verified on 6 Dec 2026. Status: **done, awaiting review**.

## What was built
| Piece | Where | What it does |
| --- | --- | --- |
| Dev stack | `docker-compose.yml` | Postgres 17 on port 5434, Keycloak 26 on port 8080 with the dev realm imported |
| Compliance graph schema | `api/migrations/001_init.sql` | Tenants, systems, data categories, purposes, processors, processing activities, assessments, audit log. Details: [Compliance graph schema](../architecture/compliance-graph-schema.md) |
| Tenant isolation | same migration + `api/app/db.py` | RLS on every table; tenant comes from the token, set per transaction |
| Hash-chained audit log | same migration | A DB trigger logs every insert, update and delete with actor, IP, time; append-only; one chain per tenant |
| Auth and roles | `api/app/auth.py`, `dev/keycloak/securityos-realm.json` | Keycloak tokens checked (signature, issuer, audience, expiry); roles Owner, DPO, Analyst, System owner, Auditor |
| Graph API | `api/app/main.py` | List, create, update, delete for the five graph entities under `/graph/...` |
| Readiness assessment | `api/app/readiness.py` | 13 questions, one per row of the [duty map](../architecture/dpdp-gdpr-duty-map.md); score 0 to 100 plus a gap list |
| Audit API | `api/app/main.py` | `/audit` (recent entries) and `/audit/verify` (re-checks the hash chain) |
| Operator CLI | `api/app/cli.py` | `migrate`, `create-tenant` |
| CI | `.github/workflows/ci.yml`, `.github/dependabot.yml` | Tests against Postgres, Gitleaks, Trivy, Semgrep, Dependabot |

How to run it: [Dev setup](dev-setup.md).

## How it was verified
**Automated: 10 of 10 tests pass** (`api/tests/test_platform.py`, real Postgres, about 2 s):
- Tokens: missing, forged (wrong key), wrong audience and non-UUID tenant are all rejected; unknown roles are dropped.
- Roles: Auditor can read but not write; Analyst cannot read the audit log; a user with no roles gets nothing.
- **Cross-tenant:** tenant B cannot see, edit or delete tenant A's rows, and cannot link A's system into its own graph even with the id.
- `tenant_id` in a request body is rejected.
- The app's database role with no tenant set sees zero rows.
- The database rejects bad input: missing required fields, unknown `kind`, a country that isn't a 2-letter code, an empty body, deleting a row that something still references.
- Every write is audited in order with actor and IP; the chain verifies.
- The app role cannot delete audit rows; even the owner cannot update them; and if someone disables the guard and edits history, `/audit/verify` reports the exact broken entry.
- Readiness scoring (including "not applicable") and its endpoints.

**Mutation check:** with RLS switched off on `systems`, the app role saw 4 rows from other tenants; switched back on, 0. So the isolation tests do catch a missing policy.

**End to end with real Keycloak:** a password-grant token for `owner@demo.test` carried `aud: sos-api`, the demo `tenant_id` and roles `owner, dpo`. The owner created a system (201), the auditor was refused (403), and the auditor's `/audit/verify` returned `ok: true` over 2 entries.

## Not done yet (from the Week 1 list or its controls)
- **CI has never run:** the repo has no GitHub remote yet. The workflow is written but untested.
- **Audit export to S3 Object Lock** (daily): needs AWS and Terraform (`infra/`).
- **AWS KMS envelope encryption:** production infrastructure only. Field-level encryption arrives with the first sensitive columns (consents, rights requests) in Week 3.
- **Two-factor login and real SSO (SAML/OIDC federation):** Keycloak supports both. They are production realm settings; the dev realm has neither.
- **Login events** are in Keycloak's own event log, not in our hash chain.
- **System owner scope:** a System owner can currently edit any system in the tenant; limit it to their own systems once ownership is modelled.
- `consents`, `cases` and `evidence` tables: deferred to the weeks that write them (see [Decision log](../plan/decision-log.md)).

## Next
Week 2, data map: the scanner agent (Postgres, MySQL, S3, files) with Presidio and Indian recognizers, sending findings only; manual inventory screens; RoPA export. Two SaaS connectors once pilots pick them.

Related: [V1 build plan](../plan/v1-build-plan.md), [Decision log](../plan/decision-log.md), [Compliance graph schema](../architecture/compliance-graph-schema.md), [Security controls and threat model](../architecture/security-controls-and-threat-model.md)
