---
title: V1 build plan
date: 2026-11-23
tags: [security-os, plan, v1]
aliases: [Critical path, 4-week plan]
---

# V1 build plan

Start with what every Indian company must show by 13 May 2027: a data map, lawful notices and consent, a working rights process, and a breach plan, all backed by evidence. Security foundations (tenancy, identity, audit) go in during week 1 because they cannot be retrofitted. Assumes 4 to 5 engineers; with fewer, breach response moves to week 5.

1. **Week 1: Platform base and compliance graph** (built 6 Dec 2026: [build log](../build/2026-12-06-week1-platform-base.md))
   - Monorepo: `api/` (FastAPI), `agent/` (Python, Docker), `web/` (Next.js), `sdk/` (JS), `infra/` (Terraform, AWS ap-south-1).
   - Postgres 17 with `tenant_id` and RLS on every table; compliance graph schema (systems, data categories, purposes, legal basis, processors, consents, cases, evidence).
   - Keycloak SSO with roles Owner, DPO, Analyst, System owner, Auditor. Hash-chained audit log on every write.
   - DPDP readiness assessment: a guided questionnaire producing a gap list and a first readiness score on day one of onboarding.
2. **Week 2: Data map** (built 6 Dec 2026 except the SaaS connectors: [build log](../build/2026-12-06-week2-data-map.md))
   - Scanner agent with Postgres, MySQL, S3 and file connectors; Presidio with Indian recognizers; only findings leave the client.
   - Two SaaS connectors chosen by pilots (for example Zoho and Salesforce).
   - Manual system inventory for anything not connected, so the map is complete from the start. RoPA export.
3. **Week 3: Notices, consent and rights** (built 6 Dec 2026: [build log](../build/2026-12-06-week3-consent-rights.md))
   - Notice builder with versioning and translations; consent banner and JS SDK; consent ledger with withdrawal pushed to systems by webhook.
   - Hosted rights and grievance portal: intake, identity check, one task per system from the data map, SLA timers, response pack.
4. **Week 4: Breach response, dashboard, launch** (built 6 Dec 2026 except pilot onboarding itself and the external pen test: [build log](../build/2026-12-06-week4-breach-dashboard.md))
   - Breach register with a 72-hour countdown, affected-person estimate from the data map, notice templates and a Board report draft.
   - Readiness dashboard: score per DPDP duty, open gaps, owners, evidence pack export.
   - Pen test of the agent channel and API, restore drill, runbooks, pilot onboarding.

> [!IMPORTANT]
> **Launch gate:** a pilot completes the readiness assessment, connects at least three systems, publishes a notice and consent banner, and runs one test rights request and one breach drill end to end, with no raw personal data in our cloud (checked by a canary-value test).

Related: [Scaling roadmap](../architecture/scaling-roadmap.md), [Security controls and threat model](../architecture/security-controls-and-threat-model.md), [Open questions](open-questions.md)
