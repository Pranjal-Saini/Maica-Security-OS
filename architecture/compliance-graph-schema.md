---
title: Compliance graph schema
date: 2026-12-06
tags: [security-os, architecture, database, security]
aliases: [Schema, Database]
---

# Compliance graph schema

The data model as built (source of truth: `api/migrations/001_init.sql`). It implements decision 1 of the [Architecture overview](architecture-overview.md): one graph that every module reads and writes.

## Tables
| Table | Holds | Key rules |
| --- | --- | --- |
| `tenants` | One row per client company | Created only by the operator CLI |
| `systems` | Every place personal data sits | `kind`: database, saas, file_store, website, app, other. `country` is a 2-letter ISO code (for cross-border flags). `connected = false` means a manual inventory entry |
| `data_categories` | Aadhaar, PAN, UPI ID, phone… | `sensitivity`: low, medium, high. `children` flag for DPDP s.9. Name unique per tenant |
| `purposes` | Why data is processed | `legal_basis`: consent, legitimate_use (DPDP) or a GDPR basis. Name unique per tenant |
| `processors` | Vendors that handle data for the client | `contract_signed` for DPDP s.8(2) |
| `processing_activities` | The edges: system × data category × purpose, optionally a processor | `retention_days`. This is the RoPA |
| `assessments` | Readiness questionnaire answers and score | Insert-only for the API |
| `audit_log` | Hash-chained record of every write | Append-only; written only by the trigger |

Not built yet, on purpose: `consents`, `cases` (rights requests, breaches) and `evidence`. They arrive in Weeks 3 and 4, when the modules that write them exist.

## How tenant isolation works
1. The API checks the Keycloak token and reads `tenant_id` from it, never from the request.
2. Each request runs in one transaction that sets `app.tenant_id`, `app.actor` and `app.ip` as transaction-local settings.
3. Every table has an RLS policy `tenant_id = current_tenant()` for reads and writes.
4. `tenant_id` defaults to `current_tenant()`, so the API never sends it; a body containing it is rejected.
5. Edges use composite foreign keys `(tenant_id, x_id)`. Foreign-key checks skip RLS, so this is what stops a row linking to another tenant's row.
6. The API logs in as `sos_app`, which does not own the tables, so RLS can't be bypassed. Migrations run as `sos_owner`.

With no tenant set, `sos_app` sees nothing (tested).

## How the audit log works
- An `AFTER INSERT/UPDATE/DELETE` trigger on every table writes one entry, so no write can skip it, including writes that don't go through the API.
- `entry` is a JSON text: time, operation, table, the full row, actor, IP. Keeping the full row means the log also serves as **row version history** (the "versioned rows" in [Layers and tech stack](layers-and-tech-stack.md)).
- `hash = sha256(prev_hash ‖ entry)`, one chain per tenant. A per-tenant advisory lock stops the chain forking under concurrent writes (this relies on Postgres' default READ COMMITTED isolation).
- `sos_app` may only `SELECT` the log. An update, delete or truncate raises an error, even for the owner.
- `/audit/verify` re-hashes the chain and returns the first broken entry. If someone disables the guard and edits a row, verification finds it (tested).

## Roles and permissions (provisional)
| Action | Owner | DPO | Analyst | System owner | Auditor |
| --- | --- | --- | --- | --- | --- |
| Read the graph | yes | yes | yes | yes | yes |
| Write the graph | yes | yes | yes | yes (all systems for now) | no |
| Submit a readiness assessment | yes | yes | no | no | no |
| Read assessments and the audit log | yes | yes | no | no | yes |

The role set was picked on 6 Dec 2026 pending Youson's confirmation: see [Open questions](../plan/open-questions.md) and [Decision log](../plan/decision-log.md).

Related: [Architecture overview](architecture-overview.md), [Security controls and threat model](security-controls-and-threat-model.md), [DPDP and GDPR duty map](dpdp-gdpr-duty-map.md), [Build log: Week 1 platform base](../build/2026-12-06-week1-platform-base.md)
