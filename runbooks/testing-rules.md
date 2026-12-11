---
title: Testing rules and checkpoints
date: 2026-12-11
tags: [security-os, runbook, testing, ml]
aliases: [Testing rules, Checkpoints, ML rules]
---

# Testing rules and checkpoints

This note sets out the rules every change must follow, and the checks (we call them "checkpoints") that prove it. It covers normal code and the machine-learning part, the detector that spots personal data. If a rule here and a habit disagree, the rule wins.

## The short version
- After every change, run `bash dev/checkpoint.sh`. It must end with `CHECKPOINT (quick) PASSED`.
- Before a milestone commit or a push, run the full checkpoint (see [The checkpoints](#the-checkpoints)).
- If you can't run a check, say so in the commit and the build log. Never let it look as if it passed.

## Rules for all tests
1. **Test against the real thing.** Security rules (one company can't see another's data, the audit log can't be changed, roles) are tested against a real Postgres database, never a fake one. A fake database can't prove that a database rule works.
2. **Break it on purpose.** For each important rule, change the code to break the rule and check that a test fails, then put the code back. If no test fails, the test doesn't guard anything. We call this a mutation check. Write in the build log which rules you checked this way.
3. **Only made-up personal data.** Tests, test cases and demos use invented names, emails and numbers. Never copy real data from a client, even "just once". Made-up ID numbers should still pass their check digit, so they look real to the code (see [Adding a detector case](#adding-a-detector-case)).
4. **Tests use their own account.** Browser tests and the canary sign in as `owner@e2e.test` and `auditor@e2e.test` (tenant `…00e2`). They never use the demo account. The demo account (`…0001`) is never wiped; Pranjal decided this on 11 Dec 2026.
5. **A bug gets a test first.** When something breaks, first write a test that shows the bug, then fix it. That stops the bug from coming back.
6. **Don't weaken a test to make it pass.** If a test is wrong, fix it and write why in the commit message. Don't delete it or loosen it quietly.
7. **What the agent sends is special.** If a change touches what the agent sends to us, the canary must pass. The canary plants fake personal data, runs the real agent, and searches our database and logs for it.
8. **Same answer every run.** A test must not depend on the time of day, the order tests run in, or the internet. If it fails only sometimes, treat that as a bug.

## The checkpoints
| When | Run | What it proves |
| --- | --- | --- |
| After every change | `bash dev/checkpoint.sh` | API, agent, consent SDK and web lint all pass. This includes the detector's accuracy floors |
| Before a milestone commit or a push | `API_LOG=<API log file> bash dev/checkpoint.sh full` | Also: the web app builds, the browser tests pass, the canary finds no raw personal data in our cloud, and the vault has no broken links |
| On every push (automatic) | GitHub CI (`.github/workflows/ci.yml`) | The same tests, plus secret scanning, dependency and code scanning |
| Before launch with a pilot | the canary plus the [pilot gate](pilot-onboarding.md) | The launch gate in CLAUDE.md |

The full checkpoint needs the dev stack running: the API on port 8000 writing its log to a file, Keycloak, MySQL (`docker compose --profile agent-test up -d mysql`), and the web export served on port 3000. How to start each: [Dev setup](../build/dev-setup.md).

## Rules for the machine-learning part (the detector)
The agent decides what counts as personal data using fixed rules (patterns and check digits, for Aadhaar, PAN, GSTIN, UPI, mobile, email and card numbers) and one machine-learning model, spaCy's small English model, for people's names.

1. **A fixed set of labelled cases is the yardstick.** `agent/tests/detector_cases.jsonl` holds about 70 lines of text. Each line says what the detector should find in it. Every category has things to find and traps to ignore, such as order numbers, landlines and wrong check digits.
2. **Every category has a floor.** For each kind of data we measure two scores:
   - *precision*: of what it flagged, how much was right;
   - *recall*: of what was really there, how much it found.

   Each has a minimum, set in `agent/tests/test_detector_eval.py`. If any score drops below its minimum, the agent tests fail.
3. **Floors only go up.** When the detector gets better, raise the floor to the new score. Lower a floor only with a written reason in the [decision log](../plan/decision-log.md).
4. **Any change to detection gets a before-and-after.** That means a new pattern, a new Presidio or spaCy version, a different model or a new score threshold. Run the scoreboard before and after, and put both results in the build log.
5. **Every mistake from real use becomes a case.** When a pilot reports a miss or a false alarm, add a made-up line of the same shape to the case set. Then the mistake can't return unnoticed.
6. **The model never sees client data in our cloud.** Detection runs only inside the agent, on the client's network. We evaluate and tune only on made-up cases.
7. **AI writing help (Claude), when built, gets the same treatment.** It stays off by default and sends descriptions only, never personal data. It also needs its own case set and floors before it ships.

### The scoreboard
Run `cd agent && uv run python tests/test_detector_eval.py`. Scores on 11 Dec 2026:

| Kind of data | Precision | Recall | Notes |
| --- | --- | --- | --- |
| Aadhaar, PAN, GSTIN, UPI, card number | 1.00 | 1.00 | Check digits make these reliable |
| Mobile number | 1.00 | 1.00 | Was 0.89; now also finds `98765 43210` and `987 654 3210` |
| Email | 1.00 | 1.00 | |
| Person's name | 0.67 | 0.73 | The weak spot: misses some Indian names, and flags stray words like "ph" or "kyc doc" |

**Next ML improvement:** names. Try spaCy's larger English model, or a model trained on Indian names, and compare it on the scoreboard. A larger model makes the agent image bigger and scans slower, so write those costs down next to the scores.

### Adding a detector case
1. Write a line of text the way it would really appear (a CSV row, a log line, a form field), using made-up values.
2. For Aadhaar, PAN and GSTIN, make the value pass its check digit; `aadhaar_ok`, `pan_ok` and `gstin_ok` in `agent/sos_agent/detect.py` check this. Otherwise the detector is right to ignore it.
3. Add it to `detector_cases.jsonl` as `{"text": "...", "expect": ["IN_PAN"]}`. Add a `"note"` if it's a trap.
4. Run the scoreboard. If the detector now misses it, either fix the detector or record it as a known weakness. Don't drop the case.

Related: [Dev setup](../build/dev-setup.md), [Scanner agent](../architecture/scanner-agent.md), [Pilot onboarding](pilot-onboarding.md), [Decision log](../plan/decision-log.md), [Build log: testing rules and checkpoints](../build/2026-12-11-rules-and-checkpoints.md)
