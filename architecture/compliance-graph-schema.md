---
title: Compliance graph schema
date: 2026-12-06
tags: [security-os, architecture, database, security]
aliases: [Schema, Database]
---

# Compliance graph schema

The data model as built (source of truth: `api/migrations/`, 001 for Week 1 and 002 for Week 2). It implements decision 1 of the [Architecture overview](architecture-overview.md): one graph that every module reads and writes.

## Tables
| Table | Holds | Key rules |
| --- | --- | --- |
| `tenants` | One row per client company | Created only by the operator CLI |
| `systems` | Every place personal data sits | `kind`: database, saas, file_store, website, app, other. `country` is a 2-letter ISO code (for cross-border flags). `connected = false` means a manual inventory entry. Discovered systems carry `agent_id` + `source` (unique per tenant) and `last_scan_at` |
| `data_categories` | Aadhaar, PAN, UPI ID, phone… | `sensitivity`: low, medium, high. `children` flag for DPDP s.9. Name unique per tenant. `code` links a category to a detector (e.g. `IN_PAN`) |
| `purposes` | Why data is processed | `legal_basis`: consent, legitimate_use (DPDP) or a GDPR basis. Name unique per tenant |
| `processors` | Vendors that handle data for the client | `contract_signed` for DPDP s.8(2) |
| `processing_activities` | The edges: system × data category × purpose, optionally a processor | `retention_days`. This is the RoPA |
| `assessments` | Readiness questionnaire answers and score | Insert-only for the API |
| `agents` | Registered scanner agents | Ed25519 public key only; `revoked_at`; `last_seen_at` heartbeat (not audited) |
| `agent_tokens` | One-time registration tokens | SHA-256 hash only, 24 h expiry, `used_at` |
| `findings` | What agents discovered: system × location × data category | `matches`, `sampled`, `first_seen`. Unique per (system, location, category); deleted with the system |
| `audit_log` | Hash-chained record of every write, plus events like exports | Append-only; written only by the trigger and `log_event()` |

Not built yet, on purpose: `consents`, `cases` (rights requests, breaches) and `evidence`. They arrive in Weeks 3 and 4, when the modules that write them exist.

## How tenant isolation works
1. The API checks the Keycloak token and reads `tenant_id` from it, never from the request.
2. Each request runs in one transaction that sets `app.tenant_id`, `app.actor` and `app.ip` as transaction-local settings.
3. Every table has an RLS policy `tenant_id = current_tenant()` for reads and writes.
4. `tenant_id` defaults to `current_tenant()`, so the API never sends it; a body containing it is rejected.
5. Edges use composite foreign keys `(tenant_id, x_id)`. Foreign-key checks skip RLS, so this is what stops a row linking to another tenant's row.
6. The API logs in as `sos_app`, which does not own the tables, so RLS can't be bypassed. Migrations run as `sos_owner`.

With no tenant set, `sos_app` sees nothing (tested).

**Before a tenant is known** (agent registration and signature checks), two `security definer` functions run as owner and return only what that step needs: `agent_register()` burns a token and creates the agent; `agent_auth()` returns a live agent's tenant and public key. The [Scanner agent](scanner-agent.md) note covers the protocol.

## How the audit log works
- An `AFTER INSERT/UPDATE/DELETE` trigger on every table writes one entry, so no write can skip it, including writes that don't go through the API.
- `entry` is a JSON text: time, operation, table, the full row, actor, IP. Keeping the full row means the log also serves as **row version history** (the "versioned rows" in [Layers and tech stack](layers-and-tech-stack.md)).
- `hash = sha256(prev_hash ‖ entry)`, one chain per tenant. A per-tenant advisory lock stops the chain forking under concurrent writes (this relies on Postgres' default READ COMMITTED isolation).
- `sos_app` may only `SELECT` the log. An update, delete or truncate raises an error, even for the owner.
- Non-write events (RoPA exports so far) go into the same chain through `log_event(op, detail)`, which always appends to the caller's own tenant.
- `/audit/verify` re-hashes the chain and returns the first broken entry. If someone disables the guard and edits a row, verification finds it (tested).

## Data map and RoPA
- `GET /data-map`: per system, the categories discovered by agents, the declared processing activities, and risks: `undeclared_data` (found but no purpose recorded), `stored_abroad`, `processor_abroad`, `no_processor_contract`. Home country is India.
- `GET /ropa.csv`: the declared processing activities as CSV (system, data category, purpose, legal basis, processor, retention). Each export is audited.

## Roles and permissions (provisional)
| Action | Owner | DPO | Analyst | System owner | Auditor |
| --- | --- | --- | --- | --- | --- |
| Read the graph | yes | yes | yes | yes | yes |
| Write the graph | yes | yes | yes | yes (all systems for now) | no |
| Submit a readiness assessment | yes | yes | no | no | no |
| Read assessments and the audit log | yes | yes | no | no | yes |
| Read the data map and agents | yes | yes | yes | yes | yes |
| Export the RoPA | yes | yes | no | no | yes |
| Create agent registration tokens | yes | yes | no | no | no |
| Revoke an agent | yes | no | no | no | no |

The role set was picked on 6 Dec 2026 pending Youson's confirmation: see [Open questions](../plan/open-questions.md) and [Decision log](../plan/decision-log.md).

Related: [Architecture overview](architecture-overview.md), [Security controls and threat model](security-controls-and-threat-model.md), [DPDP and GDPR duty map](dpdp-gdpr-duty-map.md), [Build log: Week 1 platform base](../build/2026-12-06-week1-platform-base.md), [Scanner agent](scanner-agent.md)
