---
title: Handoff
date: 2026-12-11
tags: [security-os, handoff, plan]
aliases: [Handoff, Session handoff]
---

# Handoff, 11 Dec 2026

For whoever picks this up next, whether a person or an AI session. Read this first, then [CLAUDE.md](CLAUDE.md) for the rules. Everything else is linked rather than repeated here.

## Where things stand
- **Built and tested:**
  - V1 (weeks 1 to 4) and the hardening after it;
  - every V1 card from the wireframe;
  - the vendor hub;
  - rights requests that run themselves, with opt-in agent erasure ([D72](plan/decision-log.md));
  - a separate test account, access copies prepared by the agent, and better matching, including by phone ([D73, D74](plan/decision-log.md); [build log](build/2026-12-11-copies-and-matching.md)).
  - testing rules, the ML checkpoint, erasing more ways, security alerts, the policy library and the digest timer ([build log](build/2026-12-11-rules-and-checkpoints.md)).
  - corrections by the agent after a DPO approves, and optional AI reply drafts with each company's own Claude key ([D78, D79](plan/decision-log.md); [build log](build/2026-12-11-corrections-and-ai-help.md)).
- **Tests last run 11 Dec (night):** `bash dev/checkpoint.sh` passes (API 105/105, agent 26/26, SDK, lint); browser 11/11; the canary passed after the scan payload gained `correct_enabled`.
- **Card-by-card status:** [Feature coverage](product/feature-coverage.md).
- **What's left, in plain words:** [To-do list](plan/todo.md). That list is the backlog; this note doesn't repeat it.

## Do first
1. **Ask Pranjal before pushing.** Nothing since 7 Dec has been pushed (from `d231c08` on).
2. **Leave these two files alone:** `build/2026-12-06-week1-platform-base.md` and `build/2026-12-06-week2-data-map.md`. Pranjal edited their tables in Obsidian. Never stage or revert them.
3. **Tests sign in to their own tenant** (`owner@e2e.test`, tenant `…00e2`), not the demo one. Leftover test rows there are harmless; clear them with `purge-tenant-data`.
4. **Never clear the demo account** (`…0001`). Pranjal decided this on 11 Dec.
5. **Before you commit, run `bash dev/checkpoint.sh`.** The rules are in [Testing rules and checkpoints](runbooks/testing-rules.md).
6. **Next tasks:** the [to-do list](plan/todo.md), from the top.
7. **Write docs in very plain, simple language.** Pranjal asked for this.

## Run it (Windows dev machine)
1. Start **Docker Desktop**, then run `docker compose up -d`. Add `--profile agent-test up -d mysql` for the canary and the agent's MySQL test.
2. **API**, in `api/`:
   ```sh
   uv run python -m app.cli migrate
   SOS_MASTER_KEY=<key> SOS_WEBHOOK_ALLOW_PRIVATE=1 uv run uvicorn app.main:app --port 8000
   ```
   **Don't use `--reload`.** On Windows it misses new modules and returns 404s.
3. **Web**, in `web/`:
   ```sh
   npm run build
   python -m http.server 3000 --bind 127.0.0.1 -d out
   ```
   Sign in at http://localhost:3000 as `owner@demo.test` or `auditor@demo.test`, password `dev`.
4. Emails arrive in Mailpit at http://localhost:8025. API docs are at http://localhost:8000/docs.

> [!WARNING]
> The dev `SOS_MASTER_KEY` is in a temporary scratchpad file, `C:/Users/Acer/AppData/Local/Temp/claude/s/382063938844/scratchpad/dev_master_key`, which a reboot or cleanup can delete. Without it, every encrypted field in the dev database is unreadable. Copy it somewhere durable and outside git, or accept resetting the dev database (see [Dev setup](build/dev-setup.md#reset)).

## Test it
| What | Command | Needs |
| --- | --- | --- |
| API | `cd api && SOS_MASTER_KEY=<key> uv run pytest -q` | Postgres |
| Agent | `cd agent && uv run pytest -q -rs` | Postgres; MySQL for one test |
| Web | `cd web && npm run lint && npm run build && npx playwright test` | API on :8000, Keycloak, export served on :3000 |
| Canary (launch gate) | `cd agent && uv run python ../dev/canary-check.py --api-log <uvicorn log>` | API, MySQL |
| Vault | `vault_lint.py . --exclude .venv api agent sdk node_modules .agents web` | the obsidian-notes skill |

Required whenever code changes:
- Security rules get a test against real Postgres, plus a mutation check: break the rule on purpose and confirm a test fails.
- Any change to what the agent sends must pass the canary check.

## Known traps
- **Python heredocs turn `"\n"` inside string literals into real line breaks.** For escapes, edit with the Edit tool.
- **The outbox worker (`sos_worker`) sees a table only with both a grant and a `worker_read` policy.** Missing the policy fails silently; see migration 015.
- **The audit trigger logs every `cases` update.** New case columns, such as `ready_at`, add timeline entries, so `test_week3` pins that list.
- **Playwright:** `getByLabel` matches substrings, so use `exact: true` or IDs. For the Base UI checkbox, use `getByRole("checkbox", {name})`.
- **Agent code lives in `agent/sos_agent/`.** On 11 Dec it had been dragged into `agent/tests/` by accident and was moved back. If imports suddenly read `agent.tests.sos_agent`, it has happened again.
- **Detector codes and the `VALUE_SHAPED` location guard must stay identical** in `agent/sos_agent/detect.py` and `api/app/agents.py`.

## Recent decisions to know
- [D70](plan/decision-log.md): the agent receives the requester's email over its signed channel, returns counts only, and the email is wiped afterwards.
- [D71](plan/decision-log.md): vendor risk is computed when read, with reasons. DPA reminders are keyed by vendor and end date.
- [D72](plan/decision-log.md): the agent may erase, but only when all three hold:
  - the client switched erasure on for that source and gave it a separate write login;
  - a DPO or Owner approved;
  - the re-count is unchanged and no more than 100 per place.

  This is the one exception to "the agent is read-only".
- [D73](plan/decision-log.md): access copies are written by the agent to `export_dir` on the client's server; we keep only counts, the SHA-256 and the size.
- [D74](plan/decision-log.md): a phone number is added to a case only by an Owner or DPO, because the email code doesn't prove it.

## Open decisions (ask, don't resolve)
All of these are in [Open questions](plan/open-questions.md):
- 11: SaaS connectors;
- 14: pen test;
- 18: Consent Manager;
- 19: billing;
- 20: masking.

Legal wording (notices, the drafted rights reply, breach steps) needs a lawyer before real use.

## Key files
- **Rights flow:** `api/app/rights.py` (cases, tasks, drafted reply), `api/app/find.py` (find and erase jobs, task settling, `mark_ready`, `/cases/{id}/erase`), `agent/sos_agent/find.py` (search and `erase_sql`).
- **Agent:** `agent/sos_agent/__main__.py` (scan, jobs, signing) and `api/app/agents.py` (findings contract, `_verify`).
- **Readiness and evidence pack:** `api/app/dashboard.py`. Vendors: `api/app/vendors.py`. Reminders: `api/app/reminders.py`.
- **Migrations** are in `api/migrations/`; the latest is `024_ai_help.sql`.
- **New modules:** `api/app/alerts.py` (security alerts), `api/app/policies.py` (policy library). Add a new numbered file and never edit an applied one.
- **Build logs:** [8 Dec, wireframe gaps](build/2026-12-08-wireframe-gaps.md), [8 Dec, later phases](build/2026-12-08-later-phases.md), [11 Dec, automatic rights](build/2026-12-11-automatic-rights.md), [11 Dec, copies and matching](build/2026-12-11-copies-and-matching.md).

Related: [CLAUDE.md](CLAUDE.md), [To-do list](plan/todo.md), [Dev setup](build/dev-setup.md), [Decision log](plan/decision-log.md)
