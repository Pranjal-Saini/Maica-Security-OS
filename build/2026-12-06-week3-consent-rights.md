---
title: "Build log: Week 3 notices, consent and rights"
date: 2026-12-06
tags: [security-os, build, v1, week-3]
aliases: [Week 3 build]
---

# Build log: Week 3 notices, consent and rights

Week 3 of the [V1 build plan](../plan/v1-build-plan.md). Built and verified on 6 Dec 2026. Status: **done, awaiting review**. How it works: [Notices, consent and rights](../architecture/consent-and-rights.md).

## What was built
| Piece | Where | What it does |
| --- | --- | --- |
| Schema | `api/migrations/003_notices_consent_rights.sql` | notices, sites, consents, webhooks, outbox, cases, case_tasks; RLS everywhere; append-only consent ledger |
| Field-level encryption | `api/app/crypto.py` | AES-256-GCM with per-tenant keys (HKDF from `SOS_MASTER_KEY`), HMAC lookup hashes, email masking |
| Notice builder | `api/app/notices.py` | Draft from the data map, multilingual versions, publish, immutable once published, public notice |
| Sites | same | Site key, allowed origins, signing secret shown once |
| Consent ledger | `api/app/consent.py` | Public grant and withdraw, signed principals, staff lookup and summary |
| Webhooks | same + `api/app/outbox.py` | Owner-only, signed deliveries, SSRF guard, retries with backoff |
| Outbox worker | `python -m app.outbox` | Delivers webhooks and emails (SMTP) |
| Rights portal | `api/app/rights.py`, `api/app/static/portal.*` | Hosted page, email code, tasks per system, SLA due date, close, response pack, public status |
| Consent SDK | `sdk/src/consent.js` | Banner, choices, withdraw; plain JS |
| Dev mail | `docker-compose.yml` | Mailpit at http://localhost:8025 |
| CI | `.github/workflows/ci.yml` | New sdk-tests job; Dependabot for npm |

## How it was verified
**API: 31 of 31 tests pass** (20 from Weeks 1 and 2, plus 11 new):
- Encryption is tenant-bound: another tenant's key can't decrypt.
- Notices: the draft lists purposes with categories and legal basis; published versions refuse edits; versions increment; English is required; the public endpoint serves the latest *published* version with language fallback; only consent-based purposes are offered.
- Sites never return their secret after creation; an unknown site gives 404.
- Consent: only changes are recorded; the history carries the notice version and language; identities and outbox payloads are ciphertext in the database.
- Consent guards: non-consent purposes, the wrong origin, unsigned or forged identified principals, another tenant's purpose and unpublished notices are all refused; a correctly signed principal works.
- The ledger is append-only: the app role can't delete and even the owner can't update.
- Webhooks: the signature verifies with the secret, the payload is correct, a failing endpoint is retried later with the error recorded, and pending counts show in `/webhooks`.
- SSRF: plain http, 127.0.0.1, localhost, 10.x and 169.254.169.254 are refused; registering webhooks is Owner-only.
- Rights, end to end: unverified requests hidden; wrong code refused; code single-use; tasks only for systems holding data; masked view for Analysts; webhook payloads; can't complete with open tasks; Analysts can't close; completion email and webhook; public status with token; response pack masked for Auditors with the exact timeline; audit chain valid.
- Code lockout after 5 wrong attempts; grievances get no system tasks; 429 after 5 requests in an hour; portal served with CSP.

**Mutation check:** with the principal signature check removed, a forged `customer-42.forged` was accepted and the test failed. So that guard is really tested.

**SDK: 5 of 5 tests pass** (Node test runner + jsdom): stable anonymous id; boxes start unticked; HTML in the notice is shown as text, not run; Save sends exactly the ticked choices with the notice version; Reject all and withdraw are single actions; signed principals pass through.

**End to end** (real API, Keycloak, outbox worker, Mailpit, a local webhook receiver):
1. Created a consent purpose, drafted the notice from the data map, published v1, created a site and a webhook.
2. The public notice, the SDK file and the portal page all served.
3. Granted then withdrew consent as the SDK would; the ledger showed both events against notice v1.
4. Submitted an erasure request, read the code from the Mailpit inbox, verified. The case opened, due 5 Jan 2027, with tasks for the two systems holding data (CRM database, HR share) and not for the empty manual system.
5. Closed both tasks and completed the case. The requester got the confirmation and completion emails, the public status showed the response, and the response pack showed the full timeline.
6. All four webhook events arrived with valid signatures. The audit chain verified over 38 entries.

## Not done yet
- **Legal review:** notice draft wording, the 30-day SLA (D32), and the request-form copy.
- **Hosted portal and banner are English-only UI** (notices themselves are multilingual).
- **Automatic find and erase** in client systems: tasks are manual or driven by the client's webhook handler; agent jobs come later.
- **Consent Manager integration** (Phase 2), mobile SDKs (Phase 3), notice translations by machine (off by design).
- **KMS:** the master key is an environment variable for now.
- **Rate limits are per API instance.**
- **The worker runs with the owner role**; give it a dedicated role (D27).
- **SLA reminders:** due dates and `overdue` exist, but nobody is emailed before a deadline yet.
- CI still has never run (no GitHub remote).

## Next
Week 4: breach register with the 72-hour countdown, the readiness dashboard (Next.js), the evidence pack export, pen test, restore drill, runbooks and pilot onboarding.

Related: [Notices, consent and rights](../architecture/consent-and-rights.md), [Build log: Week 2 data map](2026-12-06-week2-data-map.md), [Decision log](../plan/decision-log.md)
