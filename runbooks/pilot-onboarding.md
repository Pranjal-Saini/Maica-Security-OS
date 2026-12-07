---
title: "Runbook: pilot onboarding"
date: 2026-12-06
tags: [security-os, runbook, pilot, launch]
aliases: [Onboarding, Launch gate checklist]
---

# Runbook: pilot onboarding

Takes a pilot client from nothing to the launch gate in the [V1 build plan](../plan/v1-build-plan.md). Each step leaves evidence the dashboard picks up.

## Before day one (us)
1. **Create the tenant:** `python -m app.cli create-tenant "Client name"`. Note the tenant id.
2. **Create users in Keycloak** (realm `securityos`): set the `tenant_id` attribute (admin-only) and assign roles. Every pilot needs at least one Owner and one DPO. System owners are optional, and an auditor can be added later.
3. Send the dashboard URL and sign-in details through a separate channel from the tenant id.

## Day one (client, with us on a call)
| # | Step | Where | Launch-gate evidence |
| --- | --- | --- | --- |
| 1 | Take the readiness assessment | Dashboard → Assessment | assessment saved, score shown |
| 2 | Install the scanner agent on a host that can reach their data | Integrations → New registration token; on the host `sos_agent register`, `scan --dry-run`, then `scan` ([Dev setup](../build/dev-setup.md)) | agent listed |
| 3 | Connect at least 3 systems (databases, S3, file shares); add the rest by hand | Agent config; Data map → Add a system by hand | 3+ systems in the data map |
| 4 | Record a purpose and legal basis for every category found | Data map → *record purpose* next to each finding | Data map duty turns green |
| 5 | Draft, review and publish the privacy notice | Notice & consent → New draft from the data map → edit, add languages → Publish | Notice duty green |
| 6 | Create a site and embed the consent banner | Notice & consent → Create site; paste the embed code shown | Consent duty green |
| 7 | Run one test rights request end to end | hosted portal `/portal/<site key>` → verify → tasks → close | case completed |
| 8 | Run one breach drill end to end | Dashboard → Breaches, tick "This is a drill" ([runbook](breach-response.md)) | Breach duty green |
| 9 | Assign an owner to every duty; the Rights and Breach owners get deadline reminders | Dashboard → Duties → assign | owners listed |
| 10 | Download the evidence pack | Dashboard → Download evidence pack | zip with manifest |

## Gate check (us)
- [ ] Steps 1, 3, 5, 6, 7 and 8 done.
- [ ] Canary check: `cd agent && uv run python ../dev/canary-check.py --api-log <API log>` passes. It plants fresh fake Aadhaar, PAN, UPI, mobile and email values, runs the real agent, confirms they were detected, and finds none of them in a full database dump or the API log. In production, point it at a staging tenant, or run its steps by hand against the pilot's test table.
- [ ] Audit chain verifies (`GET /audit/verify`).
- [ ] The client's legal reviewer has signed off the notice and breach templates.

## Known limits to tell the pilot
English-only portal and banner buttons; manual erasure tasks (or their own webhook automation); no SLA reminder emails yet; two SaaS connectors still to come (they choose which).

Related: [V1 build plan](../plan/v1-build-plan.md), [Breach register, readiness dashboard and evidence pack](../architecture/breach-and-dashboard.md), [Notices, consent and rights](../architecture/consent-and-rights.md), [Scanner agent](../architecture/scanner-agent.md)
