---
title: Breach register, readiness dashboard and evidence pack
date: 2026-12-06
tags: [security-os, architecture, breach, dashboard, as-built]
aliases: [Breach module, Dashboard, Evidence pack]
---

# Breach register, readiness dashboard and evidence pack

As built in Week 4 ([build log](../build/2026-12-06-week4-breach-dashboard.md)). Duties covered: DPDP s.8(6) and Rule 7 breach intimation; GDPR Art. 33-34; the accountability duty behind the readiness score and evidence pack. All legal specifics are unverified (see [Open questions](../plan/open-questions.md)).

## Breach register (`api/app/breach.py`)
- **Tables** (migration 004): `breaches`, `breach_systems` (which systems were hit), `duty_owners`. RLS and audit triggers on all three, so every edit to a breach is in the hash chain with who and when.
- **The clock** starts at `aware_at` (defaults to the moment it is recorded; it can be backdated but never set in the future). `board_due_at = aware_at + 72 h` is computed in each query; a generated column isn't possible because `timestamptz + interval` isn't immutable in Postgres. `overdue` and `hours_left` come back with every read. The clock stops when the Board report step is ticked.
- **Anyone on staff can report** (Owner, DPO, Analyst, System owner), because the first person to notice should start the clock. Owner and DPO edit, change status and draft notices. Auditors read.
- **Drills** are breaches with `is_drill = true`. They run the same flow and count as launch-gate evidence. Their drafts are prefixed DRILL, and they are kept out of the "missed 72 hours" count.
- **Affected data** is worked out from the data map: findings on the linked systems, plus declared processing activities on them. It lists categories, sensitivity and the children flag. Affected-person count is a human estimate (`affected_count`), since we never hold the rows themselves.

### Checklist
| Step | Sets |
| --- | --- |
| Contain | — |
| Assess affected data and people | — |
| Inform the Board without delay (intimation) | `board_intimated_at` |
| Tell affected people | `people_notified_at` |
| Detailed report to the Board within 72 h | `board_reported_at` (stops the clock) |
| Check CERT-In reporting | — |
| Post-incident review | — |

Ticking a step records who and when in `checklist` (jsonb). Unticking clears the timestamp. Both edits are audited.

### Templates
`GET /breaches/{id}/templates` returns a notice to affected people and a Board report draft. Both are filled from the breach, the affected categories and the systems. Each carries a "needs legal review" note; the wording is not legal advice.

## Security alerts as breach candidates (`api/app/alerts.py`)
The client's security tools can send alerts straight to us, so a possible breach isn't stuck in someone's inbox ([D76](../plan/decision-log.md)).
- **Sending.** An Owner makes an API key with the role "security tool (sends alerts only)" in Settings. The tool posts `POST /alerts` with `Authorization: Bearer sos_…` and a JSON body: `source`, `title`, `severity` (low, medium or high), optional `details`, `external_id` (the tool's own id, so repeats are ignored) and `occurred_at`. That key can't read or change anything else.
- **Telling people.** Each new alert emails the breach duty owner (or the DPO) and posts to Slack or Teams. The message never includes the alert's details. After 20 alerts in an hour the messages stop, so a misbehaving tool can't flood anyone; the alerts are still kept.
- **Deciding.** On the Breaches page, a DPO or Owner clicks *It's a breach* or *Not a breach*.
  - *It's a breach* opens a breach record whose 72-hour clock started when the alert **arrived**, not when someone clicked. A slow review can't hide time.
  - *Not a breach* needs a written reason. It's kept, and shows the alert was looked at.
- **Privacy.** Details may name users or machines, so they're stored encrypted. Only Owners and DPOs see them; others see "(hidden)".

## Readiness dashboard (`api/app/dashboard.py`, `web/`)
One row per duty from the [duty map](dpdp-gdpr-duty-map.md), in the order of `readiness.QUESTIONS`. Each row shows status (yes, partial, no, n/a), why, source and owner.

**Live evidence beats self-assessment.** Where the platform can check a duty itself, that answer replaces the questionnaire's:

| Duty | yes | partial | no |
| --- | --- | --- | --- |
| Data map | systems mapped, every found category has a purpose | found categories with no purpose | no systems |
| Notice | a published notice | — | none published |
| Consent | consent purposes + published notice + site | purposes but no notice or site | — |
| Rights | site live, nothing overdue | overdue requests | no site |
| Breach | a breach or drill reported within 72 h in the last year | no drill yet | a real breach missed 72 h |
| Processors | every processor has a contract | some without | — |
| Transfers | every system and processor has a country | some without | — |

The other duties (security safeguards, retention, children, grievance officer and so on) stay self-assessed until a module can prove them. The score uses the same weights as the questionnaire. The dashboard also lists deadlines (open breaches and rights cases, soonest first), counts and days left to 13 May 2027. Owners for each duty are set by Owner or DPO.

**Reminders** (`api/app/reminders.py`, run by the outbox worker every minute) email the `rights` duty owner when a request is 7 days from due and again when overdue. They email the `breach` duty owner when under 24 hours remain on the Board clock and again when it has passed (drills prefixed DRILL). Each goes once, recorded in `reminders` ([D55](../plan/decision-log.md)). Emails hold a link, never the requester's identity.

## Evidence pack (`GET /evidence-pack`)
A zip for auditors and the Board: `readiness.json`, `data-map.json`, `ropa.csv`, `notices.json`, `consent-summary.json` (counts only), `breaches.json`, `rights-requests.csv` (no requester identities) and `audit-log.jsonl`. It also has a `manifest.json` with a SHA-256 for each file, plus the audit-chain check and head hash at export time. A recipient can recompute every hash and compare the head with a later export. Owner, DPO and Auditor can download; each export is written to the audit log.

## Web dashboard (`web/`)
Next.js 16 static export (no server), Tailwind 4, shadcn/ui on Base UI. Sign-in is OIDC code + PKCE through Keycloak (`oidc-client-ts`), and the token is kept in session storage. The whole app renders client-side inside one shell: routes `/`, `/assessment` (pre-filled from the last answers), `/data-map` (add systems by hand, record processing), `/requests`, `/requests/view?id=`, `/breaches`, `/breaches/view?id=`, `/notices` (notice versions and sites), `/integrations` (agent tokens and revocation, webhooks). Secrets the API returns once (agent tokens, site and webhook secrets) are shown once with a warning and never kept in the browser. Detail pages use a query parameter because static export can't pre-render unknown ids. The UI hides actions a role can't take; the API enforces them anyway. Link prefetching is off ([D53](../plan/decision-log.md)).

Related: [Compliance graph schema](compliance-graph-schema.md), [Notices, consent and rights](consent-and-rights.md), [DPDP and GDPR duty map](dpdp-gdpr-duty-map.md), [Breach response runbook](../runbooks/breach-response.md), [Decision log](../plan/decision-log.md)
