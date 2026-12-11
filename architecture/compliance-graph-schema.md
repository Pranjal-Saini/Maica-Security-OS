---
title: Compliance graph schema
date: 2026-12-06
tags: [security-os, architecture, database, security]
aliases: [Schema, Database]
---

# Compliance graph schema

The data model as built (source of truth: `api/migrations/`, 001 for Week 1, 002 for Week 2, 003 for Week 3). It implements decision 1 of the [Architecture overview](architecture-overview.md): one graph that every module reads and writes.

## Tables
| Table | Holds | Key rules |
| --- | --- | --- |
| `tenants` | One row per client company | Created only by the operator CLI |
| `systems` | Every place personal data sits | `kind`: database, saas, file_store, website, app, other. `country` is a 2-letter ISO code (for cross-border flags). `connected = false` means a manual inventory entry. Discovered systems carry `agent_id` + `source` (unique per tenant) and `last_scan_at`; `erase_enabled` says whether the client switched agent erasure on (migration 016) |
| `data_categories` | Aadhaar, PAN, UPI ID, phone… | `sensitivity`: low, medium, high. `children` flag for DPDP s.9. Name unique per tenant. `code` links a category to a detector (e.g. `IN_PAN`). `retention_days` is the default retention for the category (migration 009) |
| `purposes` | Why data is processed | `legal_basis`: consent, legitimate_use (DPDP) or a GDPR basis. Name unique per tenant |
| `processors` | Vendors that handle data for the client | `contract_signed` for DPDP s.8(2); `services`, `contact_email`, `dpa_expires_on`, security `questionnaire` jsonb and `reviewed_at` (migration 015); risk is computed in `app/vendors.py` |
| `processing_activities` | The edges: system × data category × purpose, optionally a processor | `retention_days`. This is the RoPA |
| `assessments` | Readiness questionnaire answers and score | Insert-only for the API |
| `agents` | Registered scanner agents | Ed25519 public key only; `revoked_at`; `last_seen_at` heartbeat (not audited) |
| `agent_tokens` | One-time registration tokens | SHA-256 hash only, 24 h expiry, `used_at` |
| `findings` | What agents discovered: system × location × data category | `matches`, `sampled`, `first_seen`. Unique per (system, location, category); deleted with the system |
| `notices` | Notice versions, all languages in one row | Immutable once published (trigger) |
| `sites` | Consent collection points; `id` is the public site key | `allowed_origins`, encrypted signing secret; after a rotation, the previous secret and when it stops verifying |
| `consents` | Consent ledger: one event per change | Append-only (trigger + grants); encrypted principal + HMAC hash; notice version and language seen; not in the audit chain |
| `webhooks` | Client endpoints for consent and rights events | Encrypted secret; Owner-only |
| `outbox` | Pending webhooks and emails | Encrypted payload; retries with backoff; not audited |
| `cases` | Rights requests and grievances | Encrypted requester and details; email code hash and attempts; `due_at`; `ready_at` when every task is closed (migration 016) |
| `case_tasks` | One task per system for a case | open, done, not_found; who and when |
| `breaches` | Breach register and drills | `aware_at` (never in the future), `is_drill`, checklist jsonb, Board and people timestamps; 72-hour due time computed in queries |
| `breach_systems` | Systems hit by a breach | Composite FKs; unique per (breach, system) |
| `duty_owners` | Who owns each readiness duty | One owner email per duty per tenant; also the reminder recipient |
| `reminders` | Deadline reminders sent | Unique per (kind, subject) so each goes once; written only by the worker; audited |
| `org_settings` | One row per tenant: legal name, DPO and grievance officer, regulations in scope, alert channels, digest switch | Slack and Teams URLs encrypted and never returned (migration 010) |
| `api_keys` | Keys for machine access to the REST API | SHA-256 hash only; one role, never Owner; `revoked_at`; `last_used_at` written at most hourly; checked by the security-definer `api_key_auth()` (migration 010) |
| `evidence_files` | Evidence locker: contracts, policies, training records, optionally tied to a duty | Encrypted content (base64 then AES-GCM), SHA-256, 10 MiB cap; no updates, Owner deletes; in the evidence pack (migration 012) |
| `find_jobs` | Jobs from a case to one agent: `action` is `find` (count the person's records) or `erase` (delete them, migration 016) | Encrypted email, set only while pending or claimed (check constraint) and wiped after; asked `locations`; 7-day expiry (migration 014) |
| `case_matches` | Where a person was found | case × system × location × count, from a find job; no values (migration 014) |
| `audit_log` | Hash-chained record of every write, plus events like exports | Append-only; written only by the trigger and `log_event()` |

Not built yet: breach records and `evidence` (Week 4).

## Encryption
Personal data the platform must hold is encrypted per field (`api/app/crypto.py`):
- **AES-256-GCM**, with a per-tenant key derived by HKDF from one master key (`SOS_MASTER_KEY`). The tenant id is bound in as associated data, so ciphertext copied to another tenant won't decrypt.
- **HMAC-SHA256 lookup hashes** (separate derived key) let us find a person by id or email without storing them in clear.
- The API refuses to start encrypting without a master key; there is no default. In AWS the master key will be KMS-wrapped.
- Encrypted: consent principals, requester emails and details, case responses, outbox payloads, site and webhook secrets.

## How tenant isolation works
1. The API checks the Keycloak token and reads `tenant_id` from it, never from the request.
2. Each request runs in one transaction that sets `app.tenant_id`, `app.actor` and `app.ip` as transaction-local settings.
3. Every table has an RLS policy `tenant_id = current_tenant()` for reads and writes.
4. `tenant_id` defaults to `current_tenant()`, so the API never sends it; a body containing it is rejected.
5. Edges use composite foreign keys `(tenant_id, x_id)`. Foreign-key checks skip RLS, so this is what stops a row linking to another tenant's row.
6. The API logs in as `sos_app`, which does not own the tables, so RLS can't be bypassed. Migrations run as `sos_owner`.
7. The outbox worker logs in as `sos_worker` ([D57](../plan/decision-log.md)). It sees every tenant's queue through policies that apply only to that role, and reads only the columns it needs: deadlines and owners, never requester identities, consents or the data map (tested, mutation-checked).

With no tenant set, `sos_app` sees nothing (tested).

**Before a tenant is known** (agent registration and signature checks, public site requests), `security definer` functions run as owner and return only what that step needs: `agent_register()` burns a token and creates the agent; `agent_auth()` returns a live agent's tenant and public key; `site_lookup()` returns a site's tenant, origins and secret. The [Scanner agent](scanner-agent.md) note covers the protocol.

## How the audit log works
- An `AFTER INSERT/UPDATE/DELETE` trigger on every table writes one entry, so no write can skip it, including writes that don't go through the API.
- `entry` is a JSON text: time, operation, table, the full row, actor, IP. Encrypted columns (`*_enc`) appear only as a `sha256:` fingerprint of their ciphertext since migration 008 ([D61](../plan/decision-log.md)), so the log never holds a copy a leaked key could open. Keeping the row means the log also serves as **row version history** (the "versioned rows" in [Layers and tech stack](layers-and-tech-stack.md)).
- `hash = sha256(prev_hash ‖ entry)`, one chain per tenant. A per-tenant advisory lock stops the chain forking under concurrent writes (this relies on Postgres' default READ COMMITTED isolation).
- `sos_app` may only `SELECT` the log. An update, delete or truncate raises an error, even for the owner.
- Non-write events (RoPA exports so far) go into the same chain through `log_event(op, detail)`, which always appends to the caller's own tenant.
- `/audit/verify` re-hashes the chain and returns the first broken entry. If someone disables the guard and edits a row, verification finds it (tested).

## Data map and RoPA
- `GET /data-map`: per system, the categories discovered by agents, the declared processing activities, and risks: `undeclared_data` (found but no purpose recorded), `stored_abroad`, `processor_abroad`, `no_processor_contract`. Home country is India.
- `GET /ropa.csv`: the declared processing activities as CSV (system, data category, purpose, legal basis, processor, retention). Each export is audited.

## Roles and permissions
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
| Notices, sites; consent lookup | yes | yes | no | no | no (notices: read) |
| Webhooks | yes | read | no | no | no |
| Work rights cases and tasks | yes | yes | yes (masked) | yes (masked) | read (masked) |
| Close a case | yes | yes | no | no | no |
| Response pack | yes | yes | no | no | yes (masked) |
| Report a breach, tick checklist steps | yes | yes | yes | yes | no |
| Edit a breach, draft notices | yes | yes | no | no | no |
| Read breaches and the dashboard | yes | yes | yes | yes | yes |
| Assign duty owners | yes | yes | no | no | no |
| Evidence pack | yes | yes | no | no | yes |
| Upload evidence | yes | yes | no | no | no |
| Read and download evidence, read the activity log | yes | yes | no | no | yes |
| Delete evidence | yes | no | no | no | no |
| Read settings (officers, regulations) | yes | yes | yes | yes | yes |
| Change settings and alert channels | yes | no | no | no | no |
| Create or revoke API keys | yes | no | no | no | no (list: yes) |

An API key acts with its one role (never Owner), so the same table applies to it.

The role set was picked on 6 Dec 2026 and approved on 7 Dec 2026: see [Open questions](../plan/open-questions.md) and [Decision log](../plan/decision-log.md).

Related: [Architecture overview](architecture-overview.md), [Security controls and threat model](security-controls-and-threat-model.md), [DPDP and GDPR duty map](dpdp-gdpr-duty-map.md), [Build log: Week 1 platform base](../build/2026-12-06-week1-platform-base.md), [Scanner agent](scanner-agent.md), [Notices, consent and rights](consent-and-rights.md)
