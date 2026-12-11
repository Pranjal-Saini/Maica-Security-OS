---
title: "Build log: corrections and AI help"
date: 2026-12-11
tags: [security-os, build-log, rights, agent, ai]
---

# Build log: corrections and AI help, 11 Dec 2026

Third round of the day. Pranjal asked to restart the API and check the new screens, and decided two open questions:
- **Corrections (question 21):** the person who asks types the right values; a DPO approves.
- **AI help (question 22):** each company uses its own Claude API key, so it pays for its own use.

## What was done

| What | In plain words | Where |
| --- | --- | --- |
| New screens checked | Restarted the API and tested the alerts queue and the Policies page in a real browser. A staff member's emailed "I have read it" link was also tried by hand: it works, is locked down, and a second click adds nothing. | `web/e2e/alerts.spec.ts`, `web/e2e/policies.spec.ts` |
| Corrections by the agent ([D78](../plan/decision-log.md)) | On the request form, *Correct my data* now asks for the right name, email or mobile number. A wrong value gets a clear message, like "That doesn't look like a valid person name." The case shows the DPO which column in which table would change. After *Approve correction*, the agent changes it and saves a receipt with the old values on the client's server. | `api/app/find.py`, `api/app/rights.py`, `agent/sos_agent/find.py`, `api/app/static/portal.*`, migration 023 |
| AI reply drafts ([D79](../plan/decision-log.md)) | Off until an Owner saves the company's Claude API key in Settings. Then *Draft with AI* on a request writes a plain reply from the facts only, for the DPO to check. Each use is recorded in the activity log with exactly what was sent. | `api/app/ai.py`, `web/src/app/settings/page.tsx`, migration 024 |

## How corrections stay safe
- **Off by default.** Correction is switched on per database with `actions = ["correct"]`, the separate write login, and `export_dir`.
- **No guessing.** The agent changes only the column where the scan found that kind of data. A table with two possible columns (first and last name) is left for a person.
- **Same checks as erasure.** It counts again first: the same number as the search, and no more than 100.
- **A receipt before every change.** The receipt (old values, new values, each row's key) is saved before the change is committed. If it can't be saved, nothing changes.
- **No values reach us.** We get counts and the receipt's fingerprint only. The new values travel encrypted on the job and are wiped when it ends.
- **Values are checked at the form.** A name can't contain digits or code characters; email and mobile must be valid.

## How AI help stays safe
- **Sent:** the request type, its dates, and each system's name and outcome.
- **Never sent:** the person's email or phone, their message, the values they asked to correct, or staff notes.
- **The key:** stored encrypted, never shown again, and re-encrypted when the master key rotates.
- **Model:** Claude Opus 5.5 at low effort. If it declines a request, the API's automatic fallback tries another model; if that fails too, the DPO writes the reply by hand.

## Checks
- **Quick checkpoint passed:** API 105/105, agent 26/26, the SDK, and web lint. Browser tests 11/11.
- **Canary passed.** The scan now also says yes or no for the correction switch, so the leak test was rerun.
- **A real correction run.** It used a throwaway database, the real agent, and the test account:
  - the agent found the name column on its own and changed one row;
  - the receipt held the old name, and the task closed itself;
  - neither the old name nor the new name appeared in plain text in our database or the API log;
  - the database was dropped afterwards.
- **Mutation checks:** every rule below was broken on purpose, and a test failed each time.
  - Corrections: the "two columns, leave it" rule, the receipt needed to close the task, hiding the values from Analysts, the switch, checking the values, saving the receipt before committing, and the re-count.
  - AI: sending the person's message, the off switch, showing the key, and the audit record.

## Notes
- The Python `anthropic` SDK (2.20) is now an API dependency.
- The system "Shop db …" from the real run stays in the test account, because a request task points at it. Clear it with `purge-tenant-data` if wanted.
- Browser tests don't press *Draft with AI*: that would send a request to Claude. The API tests use a stand-in for Claude instead.

Related: [Testing rules and checkpoints](../runbooks/testing-rules.md), [Scanner agent](../architecture/scanner-agent.md), [Consent and rights](../architecture/consent-and-rights.md), [To-do list](../plan/todo.md)
