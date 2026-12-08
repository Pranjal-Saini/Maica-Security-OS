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

Related: [Feature coverage](../product/feature-coverage.md), [Build log: after V1](2026-12-07-after-v1.md), [Wireframe screens explained](../product/wireframe-screens.md), [Compliance graph schema](../architecture/compliance-graph-schema.md)
