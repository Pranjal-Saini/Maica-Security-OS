---
title: To-do list
date: 2026-12-11
tags: [security-os, plan, todo]
aliases: [Todo, Backlog]
---

# To-do list

What's done, what's next, and what's waiting on someone else. Updated 11 Dec 2026. Written in plain words so anyone on the team can follow it. Each item says *what* it is and *why* it matters.

## Done
- [x] **V1, weeks 1 to 4:** the platform, the scanner agent and data map, notices, consent and rights requests, breaches, the dashboard and the evidence pack.
- [x] **Hardening after V1** (7 Dec, [build log](../build/2026-12-07-after-v1.md)):
  - screens for every pilot step;
  - reminder emails;
  - the no-raw-data check (canary);
  - a separate login for the background worker;
  - key rotation;
  - browser tests in CI.
- [x] **Every V1 card from the wireframe** (8 Dec, [build log](../build/2026-12-08-wireframe-gaps.md)):
  - inventory and the data-flow picture;
  - settings (officers, regulations, alerts, API keys);
  - Slack and Teams alerts and a weekly summary email;
  - an evidence locker and the activity log;
  - the connector catalogue and Docker setup;
  - finding a person's data for a rights request.
- [x] **Vendors and due diligence** (8 Dec, [build log](../build/2026-12-08-later-phases.md)): each vendor's contract, contract end date, security questions and risk level, with reminders before a contract ends.
- [x] **Rights requests that run themselves** (11 Dec, [build log](../build/2026-12-11-automatic-rights.md), [D72](decision-log.md)):
  - systems where the person isn't found are ticked off automatically;
  - the agent deletes records for an erasure request after a DPO approves, where the client has switched this on;
  - the DPO gets a drafted reply to check and send.

## Next up (we can do these ourselves)
1. **Clean up the demo account.** Every automated browser test run leaves made-up items behind ("Salary 1796…", "Mailer…", "Ledger…", "Find e2e CRM…", "Canary CRM…"). That makes the screens look broken and fills a real request with dozens of fake tasks. Fix:
   - give the tests their own account in the dev sign-in setup;
   - add a command that clears one account's data;
   - clear the demo account once.
2. **Copies of a person's data for access requests.** Already decided: the agent writes the copy to a folder on the client's own server, and we only receive the file name, a fingerprint (hash) and counts. Staff send it to the person. Why: today staff collect the copy by hand.
3. **More accurate matching.**
   - Match the whole email in files, so that a@x.in no longer counts aa@x.in.
   - Show which kinds of data were found with the person (for example "PAN and mobile number in crm.customers").
   - Then let requests be matched by phone number, not only email.
4. **More ways to erase.**
   - Anonymise (blank out the personal fields) instead of deleting, for records that other records depend on.
   - Erase in files and S3, not only databases.
5. **Correction requests.** The agent would need to know which field to change and the new value. It needs a short design first.
6. **Policy library and staff acknowledgement** (Phase 2 card): store policies, and have staff confirm they've read them, with a record kept as evidence.
7. **Security alerts as breach candidates** (Phase 2 card): accept alerts from the client's security tools over a signed link and turn them into draft breach records, so the 72-hour clock starts on time.
8. **Optional AI assistant:** off by default, sends only descriptions (never personal data), helps the DPO draft notices and answers.
9. **Run the weekly summary email on a timer.** It works, but someone has to start it by hand until there's a scheduler (comes with production servers).

## Waiting on someone else
| Item | Waiting on | Where it's tracked |
| --- | --- | --- |
| Onboard the first pilot | a pilot client | [Pilot onboarding](../runbooks/pilot-onboarding.md) |
| External security test (pen test) | Youson to book a tester | [Open question 14](open-questions.md) |
| Two SaaS connectors (Zoho, Salesforce, HubSpot, Freshworks or an HR system) | pilots to choose | [Open question 11](open-questions.md) |
| Production servers: Terraform, managed keys (KMS), database backups, hosting the web app | AWS account, domain and budget | [V1 build plan](v1-build-plan.md) |
| Legal review: breach steps, rights deadline, notice, reply and email wording | a lawyer | [Open questions 12 and 16](open-questions.md) |
| "Consent Manager ready" | the government to publish how Consent Managers connect | [Open question 18](open-questions.md) |
| Billing | a pricing decision | [Open question 19](open-questions.md) |
| Masking data in client systems | a decision: reuse the new opt-in erasure switch, give recommendations only, or leave it to the client's tools | [Open question 20](open-questions.md) |
| Push the commits to GitHub | Pranjal's go-ahead (nothing since 7 Dec has been pushed) | — |

## Not planned (only if asked)
Real-time sync (CDC), mobile and Python SDKs, reading scanned documents, video and audio (OCR), data loss prevention (DLP), DPIA and Significant Data Fiduciary workspace, sector rule packs (RBI, SEBI, IRDAI), the retention engine (automatic deletion when the keep-for period ends), connectors for sign-in, cloud and SIEM tools. Shared rate limits (Redis or a WAF) wait until we run more than one API server ([D39](decision-log.md)).

Related: [V1 build plan](v1-build-plan.md), [Open questions](open-questions.md), [Decision log](decision-log.md), [Feature coverage](../product/feature-coverage.md), [Build log: rights requests that run themselves](../build/2026-12-11-automatic-rights.md)
