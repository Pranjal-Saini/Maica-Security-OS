---
title: "Build log: wireframe feature gaps, 8 Dec 2026"
date: 2026-12-08
tags: [security-os, build, post-v1, wireframe]
aliases: [Wireframe gaps build]
---

# Build log: wireframe feature gaps, 8 Dec 2026

Closing the gaps between the feature-map cards in the [wireframe](../product/wireframe-screens.md) and what V1 had built. The card-by-card status is in [Feature coverage](../product/feature-coverage.md). One section per milestone, each committed separately.

## 1. Data map and inventory
Cards: *Data discovery & map* and *Data inventory & sensitivity*.
- **Processors** panel on the data map: add a processor with its country and contract status, and tick the contract later. The *Record why data is processed* form has a new *Shared with* picker, so the processor-abroad and no-contract flags can now be raised from the dashboard. Before this they could only be set through the API.
- **Data flow picture** at the top of the data map: systems → data → purposes → processors, drawn as plain SVG with no new dependency. Red marks a system or processor outside India, or a processor with no contract. A dashed red line marks data the scanner found that no purpose covers.
- **Inventory** screen (`/inventory`, API `GET /inventory`):
  - every finding with its system, location, matches out of the sample, and owner, editable per system;
  - every category with its sensitivity, children's-data flag and retention period, editable by Owner and DPO.
- **Retention per category** (migration 009, [D63](../plan/decision-log.md)): `data_categories.retention_days`. A processing activity's own retention still wins; the RoPA export falls back to the category's value.

**Verified:**
- API 66 of 66 pass (2 new): the inventory lists findings with owner and retention, the RoPA fallback works, retention 0 is refused, and another tenant sees nothing.
- Playwright 4 of 4 pass (1 new: processor → purpose → flow picture → inventory retention). Two older selectors were made exact, because the data map now has two *Name* and two *Country* fields.

## 2. Settings
Card: *Settings & admin*. New screen `/settings` and migration 010.
- **Organisation and officers:** legal name, industry, DPO and grievance officer. Everyone can read them; only the Owner edits. The notice draft now names the officers when they're recorded.
- **Regulations in scope:** DPDP, GDPR, Significant Data Fiduciary duties, sector rules. Stored for now; nothing filters on them yet.
- **Alert channels:** Slack and Teams incoming-webhook URLs, with the same SSRF check as webhooks, stored encrypted and never returned. Also a weekly-digest switch. Both are used in milestone 3.
- **Users, roles and SSO** stay in Keycloak ([D65](../plan/decision-log.md)). The screen shows the role matrix and the caller's roles, and links Owners to the Keycloak console.
- **API keys** ([D64](../plan/decision-log.md)): `sos_…`, shown once, stored as SHA-256 and checked by the security-definer `api_key_auth()`. Each key has one role and is never Owner, can be revoked, and is audited as `api-key:<id>`. `last_used_at` is written at most hourly, so routine calls don't flood the audit chain.
- **Billing:** not built; pricing isn't decided ([open question 19](../plan/open-questions.md)).

**Verified:**
- API 69 of 69 pass (3 new):
  - only the Owner changes settings;
  - channel URLs appear in no response and no audit entry;
  - bad regulations and emails are refused;
  - a key can't be Owner, can't be created by a DPO, can't write with an Auditor role or mint keys, and sees only its tenant;
  - a key's writes are attributed to it, and a revoked or unknown key gets 401;
  - the notice draft names the officers.
- Mutation check: with `revoked_at` ignored in `api_key_auth()`, the key test fails.
- Playwright 5 of 5 pass (1 new: DPO details and regulations persist; an API key is shown once and revoked).

## 3. Alerts and the weekly digest
Cards: *Compliance overview* (weekly digest) and *Built into every module* (email / Slack / Teams alerts). Migration 011.
- **Chat alerts** ([D67](../plan/decision-log.md)): outbox kind `chat` posts `{"text": …}`, which Slack and Teams incoming webhooks both accept.
  - The URL travels inside the encrypted payload and passes the webhook SSRF check at send time.
  - Delivery errors record the failure type, never the URL.
  - `enqueue_chat()` filters by tenant explicitly, because the worker's role sees every tenant's settings.
- **What gets posted:** deadline reminders (copied from the email), a new breach (also emailed at once to the breach duty owner, because the 72-hour clock has started), a verified rights request (kind and due date only, no identity), and the digest.
- **Weekly digest** ([D66](../plan/decision-log.md)): `python -m app.digest`, run weekly by a scheduler.
  - Runs as `sos_app`, one tenant at a time, using the dashboard's own `build_overview()`, so the numbers match.
  - Contains the readiness score, the five biggest gaps with owners, rights and breach counts, and deadlines in the next 7 days or overdue. No personal data.
  - Goes to the DPO email in Settings when switched on, at most once per tenant per ISO week.
- `dashboard.py` now has `build_overview()` shared by the screen and the digest.

**Verified:**
- API 73 of 73 pass (4 new):
  - breach and rights alerts reach both channels without the requester's identity;
  - a failing channel (HTTP 500, unreachable) leaves no URL in `last_error`;
  - the digest matches the dashboard score, holds only its tenant's data, isn't sent when switched off, and goes once per ISO week;
  - worker reminders post only to their own tenant's channel, even with another tenant's settings row first.
- Mutation checks: dropping the tenant filter in `enqueue_chat()`, and re-raising the raw delivery error, each fail a test.
- The breach reminder test now counts the new "Breach reported" emails separately.

## 4. Audit & reports
Card: *Audit & reports*. New screen `/reports` and migration 012.
- **Reports:** the evidence pack and the RoPA, one click each.
- **Evidence locker** ([D68](../plan/decision-log.md)): upload a file with a title and the duty it proves.
  - Encrypted at rest, SHA-256 recorded, 10 MiB cap.
  - Owner and DPO upload; Owner, DPO and Auditor download (each download is logged); only the Owner deletes, and the deletion is audited.
  - Downloads are always opaque attachments.
  - The evidence pack now includes every file, hashed in its manifest.
  - The audit entry for an upload holds a fingerprint of the content, not the content (D61).
- **Activity log:** newest first, filter by table, "load older" paging (`GET /audit?before=&table=`), and a *Verify chain* button.
- **Fixed on the way:** the master key rotation tool didn't cover the Slack and Teams URLs added in milestone 2. It now covers `org_settings` (keyed by `tenant_id`) and `evidence_files`, and the rotation test proves both still work under the new key.

**Verified:**
- API 76 of 76 pass (3 new, 1 extended): upload limits and roles, encryption at rest, download headers, cross-tenant 404, Owner-only delete, files and hashes in the pack, audit paging and filters, rotation of settings and evidence.
- Mutation check: leaving `org_settings` out of the rotation fails the rotation test.
- Playwright 6 of 6 pass (1 new: upload evidence, verify the chain, filter the log).

## 5. Integrations
Card: *Integrations*. Migration 013.
- **Connected systems** with health: *healthy* (scanned in the last 2 days), *stale*, or *manual*.
- **Connector catalogue:** what is available now (Postgres, MySQL, S3, files, webhooks, the consent SDK, Slack and Teams, the REST API) with how many systems each has connected, and what comes later (MongoDB, SharePoint, the SaaS CRMs, Tally, CDC, mobile and Python SDKs).
- **Per-connector status** needed one new, optional field in the findings contract, `connector` ([D69](../plan/decision-log.md)). The agent sends its source type, and the API stores it on `systems`. Older agents leave it out and the stored value is kept. An unknown value is refused.
- **Docker setup:** each new registration token now shows a starter `agent.toml` and the `docker run` command (read-only, restart policy, state volume, credentials as environment variables), as well as the Python commands. The image builds; run read-only against a mounted folder of fake data, it prints counts only and runs as uid 10001.

**Verified:**
- API 77 of 77 pass (1 new: connector stored, kept for older agents, unknown refused).
- Agent 8 of 8 pass (MySQL test skipped in that run); the payload test now expects `connector`.
- **Canary check passed** with the changed payload: 13 findings, no planted value in the database dump or the API log.
- Playwright 7 of 7 pass (1 new: catalogue statuses and the Docker command with a token).

## 6. Auto-find a person's data
Card: *Rights requests*. Migration 014.
- **Find jobs** ([D70](../plan/decision-log.md)): verifying a request queues one job per agent whose findings include email addresses, naming the locations to search. Owners and DPOs can *Search again* from the case.
- **The agent** pulls jobs over its signed channel, checks every table, column and path against what really exists, counts exact matches and sends back location and count only. The email is encrypted on the job and wiped when the result arrives or the job expires after 7 days.
- **The case** shows "Where this person's data was found": system, location, count, or the agent's error type.
- **Refused:** results from another agent, results for a job not claimed, locations the job didn't ask for, value-shaped locations.
- **Nav:** the top bar now wraps instead of overflowing with 11 entries.

**Verified:**
- API 80 of 80 pass (3 new: the signed claim and result round trip with unasked locations refused and the identifier wiped, jobs stay in their tenant and *Search again* re-queues, a revoked agent gets no job).
- Agent 12 of 12 pass (3 new: case-insensitive SQL count that ignores unknown locations, file search stays in its folder, a job result carries counts and never the email).
- Mutation checks: dropping the asked-locations check, the agent filter on claim, or the path containment each fails a test.
- End to end with the real agent: a verified request found "2 records" at `public.customers.email`, shown on the case page.
- Playwright 7 of 7 pass. The agent's scan payload is unchanged, so the canary result from milestone 5 stands.

Related: [Feature coverage](../product/feature-coverage.md), [Build log: after V1](2026-12-07-after-v1.md), [Wireframe screens explained](../product/wireframe-screens.md), [Compliance graph schema](../architecture/compliance-graph-schema.md)
