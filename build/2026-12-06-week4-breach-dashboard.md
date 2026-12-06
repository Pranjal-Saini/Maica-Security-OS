---
title: "Build log: Week 4 breach, dashboard and launch prep"
date: 2026-12-06
tags: [security-os, build, v1, week-4]
aliases: [Week 4 build]
---

# Build log: Week 4 breach, dashboard and launch prep

Week 4 of the [V1 build plan](../plan/v1-build-plan.md). Built and verified on 6 Dec 2026. Status: **done, awaiting review**. Pilot onboarding itself and the external pen test are still to do. How it works: [Breach register, readiness dashboard and evidence pack](../architecture/breach-and-dashboard.md).

## What was built
| Piece | Where | What it does |
| --- | --- | --- |
| Schema | `api/migrations/004_breaches_dashboard.sql` | breaches, breach_systems, duty_owners; RLS, audit triggers, grants |
| Breach register | `api/app/breach.py` | Report (any staff role), 72-hour clock from awareness, 7-step checklist with timestamps, affected data from the data map, drills, notice and Board-report drafts |
| Readiness dashboard | `api/app/dashboard.py` | Score per duty, live evidence overriding self-assessment, duty owners, deadlines, counts, days to 13 May 2027 |
| Evidence pack | same, `GET /evidence-pack` | Zip of readiness, data map, RoPA, notices, consent summary, breaches, rights requests (no identities) and the audit log, with a SHA-256 manifest and the chain head |
| RoPA refactor | `api/app/datamap.py` | Data map and RoPA builders shared by the endpoints and the evidence pack |
| Web dashboard | `web/` | Next.js 16 static export: overview, assessment, data map, rights requests, breaches; Keycloak sign-in with PKCE |
| Browser e2e | `web/e2e/dashboard.spec.ts` | Playwright against real Keycloak, API and the built export |
| Restore drill | `dev/restore-drill.sh` | Dump, restore into a fresh DB, compare row counts and audit chains, drop |
| Runbooks | `runbooks/` | [Breach response](../runbooks/breach-response.md), [Backup and restore](../runbooks/backup-and-restore.md), [Agent compromise and key rotation](../runbooks/agent-compromise-and-key-rotation.md), [Pilot onboarding](../runbooks/pilot-onboarding.md) |
| CI | `.github/workflows/ci.yml`, `dependabot.yml` | New web lint + build job; actions pinned to commit SHAs; Dependabot for `web/` with a 7-day cooldown |

## How it was verified
**API: 43 of 43 tests pass** (31 from Weeks 1 to 3, plus 12 new):
- **Auth sweep:** every endpoint in the OpenAPI schema (more than 40 operations), apart from the public, agent and portal ones, returns 401 with no token and with a garbage token. New endpoints are covered automatically.
- Breach: the clock is 72 hours from `aware_at`; checklist steps record who and when and set the Board timestamps; reporting to the Board stops the clock; Analysts can't edit; drafts of a real breach carry no DRILL prefix (the drill prefix is checked in the browser e2e).
- Breach guards: a backdated breach shows overdue, a future `aware_at` is refused, Auditors can't report, another tenant sees none of the breaches, and a breach can't link another tenant's system.
- Dashboard: live evidence replaces self-assessed answers and says so; a real breach past 72 hours turns the Breach duty red; deadlines list breaches and rights cases soonest first; every role can read it.
- Evidence pack: every file is listed in the manifest with a hash that matches, the audit chain is ok, and the export is itself audited. It contains no requester email or name, checked against a known requester.

**Mutation check:** with the auth dependency removed from `/dashboard`, the auth sweep failed (got 422 instead of 401). The sweep really guards new endpoints.

**Agent: 8 of 8 pass** (canary test included). **SDK: 5 of 5 pass.**

**Web:** `npm run lint` is clean; `npm run build` exports 9 static routes. **Playwright: 2 of 2 pass** against real Keycloak, the API and the export served on :3000:
1. Owner signs in through the Keycloak form and sees the score and the duty table. They report a drill, see the countdown at about 72 hours, tick *Contain* (who and when appear) and draft notices (DRILL prefix).
2. Auditor signs in, can open Breaches, and gets no report form.

Two bugs were found and fixed by the e2e run. With trailing-slash export, the callback path is `/callback/`, so the shell looped back to sign-in. And the detail pages read the id from `window.location` before a client-side navigation had updated it; they now use `useSearchParams`.

**Pen test (automated; external test still to book, [D50](../plan/decision-log.md)):**
| Tool | Scope | Result |
| --- | --- | --- |
| Gitleaks | full git history + uncommitted Week 4 source | no leaks |
| Trivy (vuln) | `api/uv.lock`, `agent/uv.lock`, `web/package-lock.json` (HIGH, CRITICAL) | 0 |
| Trivy (config) | agent Dockerfile | 0 |
| Semgrep | p/default, p/python, p/typescript, p/dockerfile over 60 source files, 545 rules | 29 found → 0 |

Semgrep triage:
- **11 GitHub Actions on mutable tags:** pinned to commit SHAs. While doing this I found that `trivy-action@0.33.1` named a tag that doesn't exist (`v0.33.1` is right), so the CI security job would have failed on its first run.
- **6 Dependabot entries without a cooldown:** added 7 days.
- **12 "raw SQL" hits** from a SQLAlchemy rule on psycopg code: reviewed one by one. Identifiers come from fixed model fields through `sql.Identifier`, and values are bound parameters. Suppressed inline by rule id ([D52](../plan/decision-log.md)).
- **1 wildcard CORS:** deliberate ([D31](../plan/decision-log.md): bearer tokens, no cookies, `allow_credentials` off). Suppressed inline.

**Restore drill:** passed in 7 s on the dev database. All 22 tables match, and the 41-entry audit chain verifies with the same head hash. Recorded in [Backup and restore](../runbooks/backup-and-restore.md).

## Not done yet
- **Pilot onboarding:** the runbook is ready; needs a pilot.
- **External pen test** of the agent channel and API ([open question 14](../plan/open-questions.md)).
- **Production infra:** Terraform, KMS for the master key, RDS backups, S3 + CloudFront for `web/`.
- **Key rotation** for site secrets and the master key ([open question 15](../plan/open-questions.md)).
- **Legal review** of the breach steps and deadlines, the templates, and the readiness wording ([open question 16](../plan/open-questions.md)).
- **Dashboard gaps:** no screens yet for notices, sites, agents or webhooks (the API has them; pilots use the API docs or we do it on the call); the questionnaire can't be pre-filled from the last answers; no SLA or breach reminder emails.
- **Playwright isn't in CI**: it needs Keycloak and the API as services.
- CI has still never run (no GitHub remote).

## Next
Onboard the first pilot with [Pilot onboarding](../runbooks/pilot-onboarding.md), book the external pen test, then build the two SaaS connectors the pilots choose.

Related: [Breach register, readiness dashboard and evidence pack](../architecture/breach-and-dashboard.md), [Build log: Week 3 notices, consent and rights](2026-12-06-week3-consent-rights.md), [Decision log](../plan/decision-log.md), [Pilot onboarding](../runbooks/pilot-onboarding.md)
