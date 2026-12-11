---
title: "Build log: rights requests that run themselves, 11 Dec 2026"
date: 2026-12-11
tags: [security-os, build, rights, scanner-agent]
aliases: [Automatic rights requests build, Agent erasure build]
---

# Build log: rights requests that run themselves, 11 Dec 2026

**The problem.** When someone asked us to delete their data, staff had to check every system by hand, including systems where the person wasn't present, and then delete the records themselves. The agent already searched for the person, but its answer didn't change anything.

**What changes for the user.** Once systems are connected:
1. The agent searches for the person.
2. Systems where they aren't found are ticked off automatically.
3. For an erasure request, the DPO clicks one button and the agent deletes the matched records.
4. When everything is dealt with, the DPO gets an email that a reply is ready to check and send.

Decision: [D72](../plan/decision-log.md). Migration 016.

## 8. Milestone 8: automatic tasks and agent erasure
- **Tasks close themselves.**
  - Where the search finds nothing, the task is closed as "not found", signed by the agent.
  - Where it finds the person, the task says where and how many records ("Found 2 records automatically in: public.customers.email (2)").
  - If the agent couldn't search somewhere (an error), the task stays open for a person.
  - Systems no agent covers stay as tasks for a person, as before.
- **Erasure by the agent, only when switched on.**
  - The client adds two lines to `agent.toml` for a database: `actions = ["erase"]` and a separate `write_dsn` login that can delete. Without both, the agent never writes anything.
  - At each scan the agent tells us "erasure on" or "off" (yes or no only). The login itself never leaves the client's network.
- **A person approves.** On an erasure request, a DPO or Owner sees which records the agent can erase and clicks *Approve erasure*. The screen reminds them to check first that no law requires keeping the records (for example KYC or tax).
- **The agent double-checks before deleting.**
  - For each place, inside one database transaction, it counts again.
  - It deletes only if the count matches what the search found and is no more than 100.
  - If anything changed, it deletes nothing there and the task stays open.
  - It reports how many records it deleted, and the task closes itself only if every number matches.
- **Ready for review.**
  - When no task is left open, the case is marked ready and the rights duty owner (or the DPO) is emailed and posted to Slack or Teams.
  - The reply is drafted from what happened in each system ("CRM db: your records were erased", "HR db: no records about you were found").
  - The DPO edits it if needed and clicks *Complete*. Reopening a task takes the case out of "ready".
  - The draft wording needs legal review before real use.
- **Housekeeping:**
  - The agent's code had been moved by accident into `agent/tests/`. It's back in `agent/sos_agent/`; only two blank lines differed.
  - CLAUDE.md now names erasure as the one exception to "the agent is read-only".

**Checked:**
- **API tests:** 85 of 85 pass, including 2 new ones covering:
  - the whole flow, from search to approval to erasure to ready;
  - only Owners and DPOs can approve, and only in their own company;
  - no erasure where it's switched off;
  - a short deletion leaves the task open;
  - a half-finished search leaves the task open;
  - only erasure requests can be erased;
  - the email is wiped from every job afterwards.
- **Agent tests:** 15 of 15 pass, including 3 new ones:
  - it deletes exactly the matched rows;
  - it refuses when the count changed, when there are more than 100, or when the place isn't a real column;
  - it does nothing unless both switches are set.
- **Mutation checks** (break a rule on purpose and confirm a test fails): removing the "switched on" filter, the "exact count" rule for closing a task, the "search must finish" rule, the agent's re-count, or the agent's switch-on rule each makes a test fail.
- **Real run with the agent on the dev stack:**
  1. A throwaway database held 2 records for the requester and 40 for other people.
  2. The search found 2. After approval, the agent deleted 2 and left the other 40 untouched.
  3. The task closed itself with "Erased 2 records automatically".
- **No-raw-data check (canary) passed** with the agent's new scan payload: none of the planted fake values reached our database or API log.
- **Browser tests:** 8 of 8 pass. A screenshot of the real case showed the search, the erasure and the result.

**Not built yet** (on the [to-do list](../plan/todo.md)): copies of a person's data for access requests, erasure in files and S3, anonymising instead of deleting (for records other records depend on), matching by phone number, and correction requests.

Related: [Consent and rights](../architecture/consent-and-rights.md), [Scanner agent](../architecture/scanner-agent.md), [Build log: wireframe feature gaps](2026-12-08-wireframe-gaps.md), [Feature coverage](../product/feature-coverage.md)
