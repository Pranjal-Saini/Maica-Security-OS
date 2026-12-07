---
title: To-do list
date: 2026-12-07
tags: [security-os, plan, todo]
aliases: [Todo, Backlog]
---

# To-do list

The working backlog after V1 Weeks 1 to 4. Ticked items link to where they were done. Order is priority: launch-gate items first, then hardening. Items that need someone else's decision are listed separately and are not started.

## Doing now (no decision needed)
- [x] **Dashboard screens for the pilot path** (7 Dec, [build log](../build/2026-12-07-after-v1.md)). [Pilot onboarding](../runbooks/pilot-onboarding.md) steps 2 to 6 no longer need the API docs. Screens for:
  - agents: create a registration token, list agents, revoke;
  - declared processing: systems, purposes and processing activities on the data map;
  - notices: draft from the data map, edit, publish;
  - sites: create, show the secret once with the embed snippet;
  - webhooks (Owner).
- [x] **Assessment pre-filled** from the last saved answers (7 Dec).
- [x] **Reminder emails** (7 Dec) through the outbox: rights requests due in 7 days or overdue; breaches with 24 hours left on the Board clock. Each reminder is sent once.
- [x] **End-to-end canary check script** (7 Dec, `dev/canary-check.py`) for the launch gate. It plants known fake Aadhaar and PAN values in the test MySQL, runs the real agent, and proves the values appear nowhere in our database or API logs.
- [x] **Dedicated outbox worker role** (7 Dec, [D57](decision-log.md)) instead of the owner role ([D27](decision-log.md)).
- [x] **Site signing-secret rotation** (7 Dec, [D58](decision-log.md)) with an overlap window ([open question 15](open-questions.md), first half).
- [x] **Master key rotation tool** (7 Dec, [D59](decision-log.md)): re-encrypt every encrypted field under a new `SOS_MASTER_KEY` ([open question 15](open-questions.md), second half).
- [x] **Playwright in CI** (7 Dec, [D60](decision-log.md)): the `web-e2e` job runs the browser suite against real Postgres, Keycloak and the API.
- [x] **Pranjal's approvals** (7 Dec): D1, D13, D14, D32, D45, D50 approved; encrypted columns kept out of audit entries ([D61](decision-log.md), open question 17); `.agents/` and `skills-lock.json` untracked (still in the history of the Week 2 commit); the Week 1 decision table fixed.
- [x] Docs for each finished item: build log, decisions, runbooks, schema note, INDEX, CLAUDE.md status; commit per milestone.

## Waiting on someone else
| Item                                                                | Waiting on                                                        | Where it's tracked                                  |
| ------------------------------------------------------------------- | ----------------------------------------------------------------- | --------------------------------------------------- |
| Onboard the first pilot                                             | a pilot client                                                    | [Pilot onboarding](../runbooks/pilot-onboarding.md) |
| External pen test                                                   | Youson to book a tester                                           | [Open question 14](open-questions.md)               |
| Two SaaS connectors                                                 | pilots to choose (Zoho, Salesforce, HubSpot, Freshworks, an HRMS) | [Open question 11](open-questions.md)               |
| Production infra: Terraform, KMS, RDS backups, S3 + CloudFront      | AWS account, domain and budget                                    | [V1 build plan](v1-build-plan.md)                   |
| Portal and banner languages                                         | which languages first                                             | [Open question 13](open-questions.md)               |
| Legal review: breach steps, rights SLA, notice and template wording | counsel                                                           | [Open questions 12 and 16](open-questions.md)       |

## Not planned (deferred unless asked)
Masking and tokenisation, retention engine, vendor hub, IdP, cloud and SIEM connectors, OCR, video and audio, CDC, DLP, DPIA and SDF, sector packs, DPO assistant, mobile SDKs. Shared rate limits (Redis or WAF) wait until we run more than one API instance ([D39](decision-log.md)).

Related: [V1 build plan](v1-build-plan.md), [Open questions](open-questions.md), [Decision log](decision-log.md), [Build log: Week 4 breach, dashboard and launch prep](../build/2026-12-06-week4-breach-dashboard.md)
