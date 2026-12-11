---
title: To-do list
date: 2026-12-11
tags: [security-os, plan, todo]
aliases: [Todo, Backlog]
---
	
# To-do list

What's done, what's next, and what's waiting on someone else. Updated 11 Dec 2026 (evening). Written in plain words so anyone on the team can follow it. Each item says *what* it is and *why* it matters.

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
- [x] **Test account, access copies, better matching** (11 Dec, [build log](../build/2026-12-11-copies-and-matching.md), [D73](decision-log.md), [D74](decision-log.md)):
  - browser tests and the canary use their own account, and a command clears one account's data;
  - the agent prepares the copy for an access request on the client's server;
  - whole-email matching in files, the kinds of data found with the person, and matching by phone (added by a DPO).
- [x] **Testing rules, ML checkpoint, and four improvements** (11 Dec, [build log](../build/2026-12-11-rules-and-checkpoints.md)):
  - [testing rules](../runbooks/testing-rules.md), one command for every check (`bash dev/checkpoint.sh`), and accuracy floors for the detector;
  - blanking personal fields when a row can't be deleted, and erasing in files and S3 ([D75](decision-log.md));
  - security alerts become breach candidates ([D76](decision-log.md));
  - a policy library with staff acknowledgement ([D77](decision-log.md));
  - the weekly summary email on its own timer.
- [x] **New screens checked, corrections and AI help** (11 Dec, [build log](../build/2026-12-11-corrections-and-ai-help.md)):
  - the alerts queue and the Policies page tested in a real browser, with browser tests;
  - the person types the right name, email or mobile number on the form, a DPO approves, and the agent fixes it with a receipt of the old values on the client's server ([D78](decision-log.md));
  - optional AI drafts of the reply to a rights request, using each company's own Claude key ([D79](decision-log.md)).

## Next up (we can do these ourselves)
1. **Better name detection** (the detector's weak spot): try spaCy's larger English model or one trained on Indian names, and compare on the scoreboard ([testing rules](../runbooks/testing-rules.md)).
2. **Policy reminders:** remind staff who haven't confirmed a policy, and add the confirmation numbers to the evidence pack.
3. **A browser test for a whole rights request** (form, code, case page). Today the API tests cover it, but no browser test opens the request form.
4. **More AI drafts, if pilots want them:** a breach notice and a policy, built the same way as the reply draft ([D79](decision-log.md)).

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
| Clearing the demo account | not doing: Pranjal decided to keep it (11 Dec) | — |
| Push the commits to GitHub | Pranjal's go-ahead (nothing since 7 Dec has been pushed) | — |

## Not planned (only if asked)
Real-time sync (CDC), mobile and Python SDKs, reading scanned documents, video and audio (OCR), data loss prevention (DLP), DPIA and Significant Data Fiduciary workspace, sector rule packs (RBI, SEBI, IRDAI), the retention engine (automatic deletion when the keep-for period ends), connectors for sign-in, cloud and SIEM tools. Shared rate limits (Redis or a WAF) wait until we run more than one API server ([D39](decision-log.md)).

Related: [V1 build plan](v1-build-plan.md), [Open questions](open-questions.md), [Decision log](decision-log.md), [Feature coverage](../product/feature-coverage.md), [Build log: rights requests that run themselves](../build/2026-12-11-automatic-rights.md)
