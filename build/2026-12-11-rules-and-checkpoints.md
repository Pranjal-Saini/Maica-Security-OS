---
title: "Build log: testing rules, ML checkpoint, and four improvements, 11 Dec 2026"
date: 2026-12-11
tags: [security-os, build, testing, ml, breach, rights, governance]
aliases: [Rules and checkpoints build, Policies build, Security alerts build]
---

# Build log: testing rules, ML checkpoint, and four improvements, 11 Dec 2026

Second round of 11 Dec. Pranjal asked for rules and checkpoints for tests and the ML part, then more improvements, all written in plain words. Pranjal also decided **not** to clear the demo account; it stays as it is. Decisions: [D75](../plan/decision-log.md), [D76](../plan/decision-log.md), [D77](../plan/decision-log.md). Migrations 020 to 022.

## 1. Testing rules and checkpoints
- **One rulebook:** [Testing rules and checkpoints](../runbooks/testing-rules.md). It sets out the eight rules every change follows. Among them: test against the real database, break each important rule on purpose to prove a test catches it, use only made-up personal data, never touch the demo account, and never weaken a test to make it pass.
- **One command for every check:** `bash dev/checkpoint.sh`. It runs the API, agent and consent SDK tests and the web lint, then ends with `CHECKPOINT (quick) PASSED` or names what failed. `API_LOG=<file> bash dev/checkpoint.sh full` adds the web build, browser tests, the canary and the vault link check, for use before a push.

## 2. A checkpoint for the machine-learning part
The detector decides what counts as personal data. Before today nothing measured how accurate it was overall.
- **A fixed test set:** about 70 labelled, made-up lines in `agent/tests/detector_cases.jsonl`. Every category has things to find and traps to ignore, such as wrong check digits, order numbers and landlines.
- **Scores with floors:** for each category, how much of what it flagged was right (precision) and how much of what was there it found (recall). The agent tests now fail if any score drops below its floor. Run `cd agent && uv run python tests/test_detector_eval.py` to see the scoreboard.
- **It found a real gap straight away:** mobile numbers written as `98765 43210` or `987 654 3210` were missed. Fixed; mobile recall went from 0.89 to 1.00.
- **Known weak spot:** names. spaCy's small English model finds 73% of names, and a third of what it flags isn't a name. The floor is set at today's score so it can't get worse. Improving it is the next ML task (see the rulebook).

## 3. More ways to erase (D75)
- **When a row can't be deleted** because other records point at it (an order pointing at a customer), the agent now blanks that row's personal columns instead. Personal columns are the ones where the scan found personal data. It does this only if every one of them can be empty. The task stays open so a person checks the rest of the row.
- **Files and S3:** the agent removes the person's lines and writes the rest back, keeping no copy. It must be switched on (`actions = ["erase"]`, plus a folder it can write, or a separate AWS profile for S3).

## 4. Security alerts become breach candidates (D76)
- The client's security tools post alerts using a new kind of API key that can only send alerts. It can't read anything.
- Alerts wait at the top of the Breaches page. A DPO clicks *It's a breach* or *Not a breach*. A breach's 72-hour clock starts when the alert **arrived**, so slow review can't hide time. *Not a breach* needs a written reason, which is kept.
- Alert details may name people, so they're encrypted and shown only to Owners and DPOs. Emails and chat messages never include them, and stop after 20 alerts an hour.

## 5. Policy library and staff acknowledgement (D77)
A new Policies page. Write a policy, publish it (then it can't change), and send staff a personal link. They read it and click "I have read and understood". The page shows who has confirmed which version. A new version retires the old one. Details: [Policies and staff acknowledgement](../architecture/policies.md).

## 6. Weekly summary email on a timer
`python -m app.digest --every 3600` keeps itself running and sends the digest once a week, after Monday 09:00 IST. If it was down on Monday, it catches up later that week. It stays a separate process, so the background worker keeps its smaller database login.

## 7. Designed, not built
**Correction requests** and **optional AI writing help** both need decisions first. The proposed design and the questions are in [Open questions](../plan/open-questions.md) 21 and 22.

## Checked
- **Quick checkpoint passes:**
  - API 98/98 (6 more tests);
  - agent 24/24 (5 more, including the detector floors);
  - consent SDK tests;
  - web lint.
- **Mutation checks** (break a rule on purpose; a test must fail). Each of these was caught:
  - the old mobile pattern (the detector floor catches it);
  - blanking without checking the columns can be empty, or without the matched column;
  - erasing lines without the re-count;
  - closing a task after blanking;
  - giving the alert key normal roles;
  - starting the breach clock at the click instead of the arrival;
  - showing policy text without escaping it;
  - confirming a replaced policy version.
- **Real MySQL** (from round 1): phone matching. **Real S3:** simulated with moto in the tests.
- **Browser tests:** 8 of 8 pass. **Not yet checked in a browser:** the new alerts queue and Policies page. The API running on port 8000 is an older process and doesn't have the new endpoints yet. Restart it, then click through both screens and add browser tests for them.
- **Canary:** not rerun. The scan payload didn't change; job results gained only fixed, allowlisted values.

Related: [Testing rules and checkpoints](../runbooks/testing-rules.md), [To-do list](../plan/todo.md), [Build log: test account, copies and matching](2026-12-11-copies-and-matching.md), [Policies](../architecture/policies.md), [Breach and dashboard](../architecture/breach-and-dashboard.md)
