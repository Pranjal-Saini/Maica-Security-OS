---
title: Decision log
date: 2026-12-06
tags: [security-os, plan, decisions]
aliases: [ADR, Decisions]
---

# Decision log

Build decisions with their reasons, newest first. **Provisional** marked calls that needed sign-off; Pranjal approved all six (D1, D13, D14, D32, D45, D50) on 7 Dec 2026. Everything else is an engineering call that can be revisited. Questions not yet decided stay in [Open questions](open-questions.md).

## 11 Dec 2026
| # | Decision | Why | Status |
| --- | --- | --- | --- |
| D74 | Rights requests can also be matched by mobile number, but only an Owner or DPO adds the number to a case (*Match by phone too*), after checking the person's identity themselves. Searches then also cover the places where the agent found mobile numbers; each place in a job says whether it matches the email or the phone. A phone matches on its 10 digits, with or without a 0 or 91 prefix and spaces or dashes. The number is field-encrypted on the case and the job, wiped from the job when it ends, and masked for Analysts | The email code proves only the email. A phone typed into the public form would let anyone get another person's records in an access copy, or erased. A person vouching keeps that hole shut without an SMS provider; an SMS code can replace the manual check later | Done |
| D73 | Access copies: on an access request a DPO or Owner clicks *Prepare copy*. Each agent whose search found the person gets an `export` job for exactly the matched places. It reads the whole matching rows (or lines, for files and S3), writes them to `access-<job id>.json` in the client's own `export_dir`, and returns only the counts, the file's SHA-256 and its size. The task closes itself when every count equals the search's and a file was written; no switch beyond `export_dir` is needed, since the agent only reads. More than 1,000 records in one place is left for a person | Staff collected copies by hand. The copy stays on the client's server, so no personal data reaches us; the hash lets staff confirm the file they send is the one the agent wrote. The fixed file name carries no personal data. Recorded as agreed in the to-do list; the button (rather than an automatic copy) keeps a person in charge of when a file of personal data is written | Done |

## 7 Dec 2026 (after V1)
| # | Decision | Why | Status |
| --- | --- | --- | --- |
| D53 | Dashboard links don't prefetch (`prefetch={false}`) | Next 16.5's static export writes segment prefetch files as `route/__next.route/__PAGE__.txt` but the client requests `route/__next.route.__PAGE__.txt`. On a plain static host these 404s left the page blank after navigation. Every page renders client-side anyway, so prefetch gains nothing | Done; revisit on a Next upgrade |
| D54 | Browser e2e tests run one at a time | They share one dev database and Keycloak, and Python's static server stalled under parallel cold loads | Done |
| D55 | Deadline reminders go to the duty owner set on the dashboard (`rights`, `breach`), once per deadline: rights requests 7 days before and when overdue, breaches under 24 hours before the Board deadline and when overdue, drills included. No owner, no email | Uses the ownership the dashboard already records; once-only is a unique row per (kind, subject), and that row is audited evidence that the owner was told | Done; thresholds can change |
| D56 | The agent masks the same value shapes the control plane refuses in a location (10+ digits, PAN shape, `@`) after Presidio redaction. The two regexes must stay in step | Found by the canary check: a table named `canary_<unix time>` got a whole scan rejected with 422. A pilot's `backup_1796562358` table would have done the same and left the data map empty | Done |
| D57 | The outbox worker logs in as `sos_worker`: column-level grants on only what delivery and reminders read, and cross-tenant access through policies scoped `TO sos_worker`. No `BYPASSRLS` | Least privilege: a worker compromise exposes the encrypted queue and deadlines, not identities, consents or the data map. Policies instead of `BYPASSRLS` also work on RDS, where that attribute is restricted | Done |
| D58 | Site secrets rotate with an overlap: the previous secret verifies for 0 to 720 hours (default 168), then `site_lookup()` stops returning it. A second rotation during an overlap drops the oldest secret. The UI accepts only an explicit number, since an empty answer must never mean "cut off now" | Clients sign from their own backends and need time to deploy; 0 handles leaks. Only one previous secret keeps the model simple | Done |
| D59 | Master key rotation is an operator command run with services stopped. It re-encrypts every `*_enc` column, recomputes the keyed lookup hashes from the decrypted values, and writes a `KEY_ROTATION` event to every tenant's audit chain, all in one transaction. The consent ledger's append-only trigger is disabled only inside that transaction | All or nothing, and AES-GCM authentication makes a wrong old key abort before anything changes. Rewriting ciphertext doesn't change what any consent record says | Done |
| D60 | Browser e2e runs in CI (job `web-e2e`) with Postgres and Keycloak started by `docker compose`, not as service containers. The API starts on a fresh database with a throwaway master key | Service containers start before checkout, so Keycloak couldn't get its `start-dev --import-realm` command or the realm file; compose keeps CI and the dev stack identical | Done |
| D61 | Audit entries replace every `*_enc` column with `sha256:<hex>` of its ciphertext (migration 008); the rest of the row is kept as before (D4). Older entries are unchanged | Resolves open question 17: entries still show that an encrypted field was set or changed, but hold nothing a leaked master key opens, and a rotation leaves nothing behind under the old key. Approved by Pranjal | Done |
| D62 | The portal and banner ship in English first; notices stay multilingual | Pranjal's call (open question 13). The current build already does this, so nothing changes; more languages when a pilot asks | Done |
| D63 | Retention is set per data category (migration 009) as the default; a processing activity's own `retention_days` overrides it, and the RoPA shows whichever applies | The wireframe asks for retention per category; keeping the per-activity value means no recorded retention changes | Done |
| D64 | API keys (`sos_…`) for machine access: shown once, stored as SHA-256, one role each and never Owner, revocable; writes are audited as `api-key:<id>` | The Settings card asks for API keys. A key that can't be Owner can't mint keys, change settings or revoke agents, so a leaked key is contained |  Done |
| D65 | Users, roles and SSO stay in Keycloak; the Settings screen shows the role matrix and links Owners to the Keycloak console | Plug in, don't replace: Keycloak already brokers Google, Entra ID and SAML; a second user store would drift |  Done |
| D66 | The weekly digest is a scheduled command (`python -m app.digest`) that runs as `sos_app`, one tenant at a time under RLS, with `digest_tenants()` (security definer) listing who wants one; once per ISO week through `reminders` | Its numbers must match the dashboard, which reads tables the worker role can't. Widening the worker (D57) would undo its least privilege |  Done |
| D67 | Slack and Teams alerts go through the outbox as kind `chat`; the URL travels inside the encrypted payload, and delivery errors name the failure type, never the URL | Incoming-webhook URLs are bearer secrets; `last_error` is stored in plain text |  Done |
| D68 | Evidence files live in Postgres for now, encrypted like any field (base64 then AES-GCM), 10 MiB cap, uploaded as the raw request body and always downloaded as `application/octet-stream` attachments. Move to S3 with KMS during production infra | No new dependency (no multipart, no S3 in dev); the rotation tool covers them; octet-stream stops an uploaded HTML file running on the API origin |  Done |
| D72 | The agent may delete a person's records for an erasure request, but only when (1) the client switches erasure on for that source and gives the agent a separate write login, (2) a DPO or Owner clicks *Approve erasure*, and (3) on re-counting, the agent finds exactly the number of records the search found, and no more than 100 per place. Otherwise it changes nothing and leaves the task for a person. Search results also close tasks on their own ("not found"), and a case with no open task is marked ready for review with a drafted reply. Approved by Pranjal (8 Dec 2026) | Rights requests should run themselves once systems are connected. Deleting can't be undone and some records must be kept by law (KYC, tax), so a person approves, the scan login stays read-only, and the agent stops if anything changed since the search |  Done |
| D71 | Vendor risk is computed on read from explainable points (contract, DPA date, country, data sensitivity, questionnaire), tiers at 5 and 2; DPA reminders are keyed by processor and end date | A stored score goes stale when any input changes; reasons let a DPO see why. Keying by date makes a renewal produce a fresh reminder |  Done |
| D70 | Auto-find: when a rights request is verified, one find job per agent whose findings include email addresses. The agent pulls jobs over its signed channel, counts exact matches (lowercased) in the locations the job names, and returns location plus count only. The email is stored encrypted on the job and wiped when the result arrives or the job expires (7 days); a location that wasn't asked for or looks value-shaped is refused | The person's email already exists in the client's systems, so sending it to their own agent adds no exposure; nothing found flows back except counts. Outbound-only polling keeps the agent with no inbound ports |  Done |
| D69 | The findings contract gains an optional `connector` field (postgres, mysql, s3, files), stored on `systems` (migration 013) | The connector catalogue needs per-connector status; it is metadata about the agent's own config, never data, and the canary check still passes |  Done |

## 6 Dec 2026 (Week 4)
| # | Decision | Why | Status |
| --- | --- | --- | --- |
| D41 | The dashboard uses Next.js 16 (current release), not the 15 named in the stack note | `create-next-app` installs 16; same App Router, nothing in the plan depended on 15 | Done |
| D42 | The dashboard is a static export (`output: "export"`, trailing slashes) rendered fully in the browser; sign-in is OIDC code + PKCE with `oidc-client-ts`, token in session storage | No Node server to run or patch; hosts on S3 + CloudFront; every permission is enforced by the API anyway | Done |
| D43 | Detail pages take `?id=` instead of `/breaches/[id]` | Static export can't pre-render ids it doesn't know | Done |
| D44 | Where the platform can check a duty itself (data map, notice, consent, rights, breach, processors, transfers), its evidence replaces the self-assessed answer | A score clients can't talk up; the "why" column says which source was used | Done |
| D45 | The 72-hour Board clock runs from `aware_at`, which can be backdated but not set in the future; any staff role can report a breach, only Owner or DPO edit it | Whoever notices first must be able to start the clock; the deadline counts from awareness | Approved by Pranjal (7 Dec); legal review of the 72 hours and the steps still pending |
| D46 | Drills are breaches with `is_drill = true`: same flow, DRILL on the drafts, excluded from the "missed 72 hours" count | The launch gate needs a drill end to end, and it should exercise the real path | Done |
| D47 | The breach checklist is a fixed list in code; four steps write their own timestamp columns | The Board-facing timestamps are queryable evidence; the rest is a jsonb trail | Done |
| D48 | Notice and Board-report templates are drafts only; the platform doesn't send them | Wording needs counsel; clients send through their own channels | Done |
| D49 | The evidence pack is a zip with a SHA-256 manifest and the audit chain head; rights requests are exported without identities | Tamper-evident and safe to hand to auditors | Done |
| D50 | The Week 4 pen test is automated: Gitleaks, Trivy and Semgrep, an auth test over every endpoint, the cross-tenant tests and the browser e2e. An external pen test happens before production go-live | No external tester was engaged yet; these catch the common classes | Approved by Pranjal (7 Dec); the external test is still to book |
| D51 | Restore is proven by `dev/restore-drill.sh` (dump, restore, row counts, audit chain); production uses RDS point-in-time recovery plus nightly dumps (planned with Terraform) | The audit chain turns "restore worked" into a checkable fact | Done (dev); prod planned |
| D52 | Semgrep false positives are suppressed inline by rule id (`# nosemgrep: <rule>`), never by turning rules off: the SQLAlchemy raw-query rule on psycopg code that only formats `sql.Identifier`s from model fields, and the wildcard CORS that D31 chose. CI actions are pinned to commit SHAs; Dependabot waits 7 days before proposing a release | Keeps `semgrep --error` meaningful in CI; pinning and the cooldown blunt hijacked-release attacks | Done |

## 6 Dec 2026 (Week 3)
| # | Decision | Why | Status |
| --- | --- | --- | --- |
| D26 | Webhooks and emails go through a Postgres outbox table and a small worker, not Celery on Redis | Same delivery guarantees with no new infrastructure; the outbox is written in the same transaction as the change | Done |
| D27 | The outbox worker connects as the owner role (it must see all tenants) | Simplest working option; replace with a dedicated role that can only read and update `outbox` | Superseded by D57 |
| D28 | Personal data we hold (consent ids, requester emails and details, outbox payloads, site and webhook secrets) is AES-256-GCM encrypted with per-tenant keys derived by HKDF from one master key; HMAC hashes for lookups | Meets "field-level encryption for DSR identity and consent records". The master key moves behind AWS KMS at deployment | Done |
| D29 | The consent ledger is append-only, records only changes, and is not copied into the audit hash chain | Immutable by itself; copying every banner click into the chain would swamp it | Done |
| D30 | Identified people must be signed by the client's backend (HMAC with the site secret); anonymous ids are `anon:<uuid>` | Stops anyone recording or withdrawing consent for a person they don't control | Done |
| D31 | CORS is open for all origins; each site has an Origin allowlist checked on public endpoints | We use bearer tokens, never cookies, so open CORS adds no risk; the allowlist stops other sites writing into a ledger | Done |
| D32 | Rights requests are due 30 days after verification | GDPR's one month; inside DPDP's 90-day outer limit (Rule 14, needs legal check) | Approved by Pranjal (7 Dec); legal review still pending |
| D33 | Identity check is a 6-digit email code (30 min, 5 attempts); intake capped at 5 requests per hour per IP | Proves control of the address without accounts; limits email bombing | Done |
| D34 | One manual task per system that holds personal data; automation is via the `rights_request.verified` webhook | Automatic erasure in client production databases needs per-column mapping and client sign-off; webhooks let clients automate now | Done |
| D35 | Owners and DPOs see the requester's identity; Analysts, System owners and Auditors see a masked email | Matches "Analyst: masked data only"; least privilege for Auditors | Done |
| D36 | A notice version holds every language; published versions are immutable (DB trigger); translations are written by people | Consent records point at the exact text shown; no machine translation of legal text | Done |
| D37 | The hosted portal is a static page and script served by the API, with a strict CSP, English UI | No frontend build needed this week; the Next.js dashboard arrives in Week 4 | Done |
| D38 | The consent SDK is plain JavaScript with no build step, served by the API in dev | Easiest possible embed for clients; move to a CDN at deployment | Done |
| D39 | Rate limits are in memory, per API instance | Enough for V1 traffic; move to Redis or the AWS WAF when we run more than one instance | Done; revisit at scale |
| D40 | Mailpit catches email in dev; production sends over SMTP (Amazon SES) | Same code path in both, and tests can read the inbox | Done |

## 6 Dec 2026 (Week 2)
| # | Decision | Why | Status |
| --- | --- | --- | --- |
| D13 | V1 connectors are the build plan's set: Postgres, MySQL, S3, files. MongoDB and SharePoint come later | The build plan is the critical path; a new connector is one function in `agent/sos_agent/connectors.py` | Approved by Pranjal (7 Dec) |
| D14 | Agents authenticate with a one-time registration token, then Ed25519-signed requests (key made on the agent, public key pinned to the tenant), instead of mTLS client certificates | Same guarantees (no shared secret, pinned to tenant, tamper-evident payloads) without running a CA, and it works behind any load balancer. mTLS can be added at the edge later | Approved by Pranjal (7 Dec) |
| D15 | Findings carry counts only: no sample fingerprints, even HMAC'd | Strictly less data leaves the client than the threat model allows; add fingerprints only when a feature needs them | Done |
| D16 | Each scan is the full picture for its system: removed findings are deleted, unchanged ones are not rewritten | The audit log then records only real changes in where personal data sits | Done |
| D17 | Agent heartbeats (`last_seen_at`) are not audited; everything else on agents is | Heartbeats would flood the chain and aren't compliance events | Done |
| D18 | spaCy small English model (`en_core_web_sm`) | Small agent image; Indian IDs rely on regex and checksums, not NER. The large model is a config change | Done |
| D19 | Connectors are a plain dict, not Python entry points | Entry points only matter once third parties ship plugins | Done |
| D20 | Agents push scans on their own schedule (default every 24 h); pulling jobs from the control plane waits for Week 3 | Rights requests are the first feature that needs control-plane-triggered jobs | Done |
| D21 | Text formats only (CSV, JSON, logs and others); PDF and Office via Apache Tika later | Tika needs a Java sidecar; text covers the common export formats | Done |
| D22 | Sample the first 200 rows or lines; report a category at 5% or more of samples | Simple and predictable; random sampling when skew matters | Done |
| D23 | Home country for cross-border flags is India (`IN`), hard-coded | All V1 tenants are Indian; make it a tenant setting later | Done |
| D24 | Exports are logged into the audit chain with `log_event()`; the API can only append to its own tenant's chain | The threat model requires exports to be audited, and they aren't table writes | Done |
| D25 | MySQL for agent tests runs on port 3307, opt-in (`--profile agent-test`) | 3306 is used by a local MySQL on the dev machine | Done |

## 6 Dec 2026 (Week 1)
| #   | Decision                                             | Why                                                                                           | Status          |
| --- | ---------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------- |
| D1  | Roles are Owner, DPO, Analyst, System owner, Auditor | Matches the V1 build plan and threat model; chosen by Pranjal over the wireframe's four roles | Approved by Pranjal (7 Dec) |
| D2 | Tenant comes from the token and is stored in a transaction-local setting; `tenant_id` columns default to it | The API never handles a tenant id, so it can't be spoofed through the request | Done |
| D3 | The audit log is written by a database trigger, not by API code | No write can skip it, even ones made outside the API | Done |
| D4 | The audit log keeps the full row, so it doubles as row version history | Meets "versioned rows" without a second history table | Done |
| D5 | The database is the validator (NOT NULL, CHECK, composite FKs); API models only reject unknown fields | One place for the rules; bad input becomes a 422 | Done |
| D6 | The API uses psycopg directly, with no ORM | Raw SQL keeps RLS and session settings obvious. SQLAlchemy stays planned for the agent's connectors | Done |
| D7 | Plain SQL migrations with a small runner (`app.cli migrate`), not Alembic | Fewer moving parts; switch if migrations get complex | Done |
| D8 | `consents`, `cases`, `evidence` tables wait for Weeks 3 and 4 | Their shape depends on modules not designed yet (and on field-level encryption) | Done |
| D9 | Only `api/` exists; `agent/`, `web/`, `sdk/`, `infra/` are created in the week they are built | No empty scaffolding | Done |
| D10 | Keycloak `tenant_id` is a declared user-profile attribute that only admins can edit | Users must never be able to change their own tenant | Done |
| D11 | Readiness: one question per duty-map row, answers yes / partial / no / na, equal weights | Simple and traceable to the spec; weights can come later | Done; wording needs legal review |
| D12 | Dev Postgres on port 5434 | 5432 and 5433 are used by local Postgres installs on the dev machine | Done |

Related: [Open questions](open-questions.md), [Build log: Week 1 platform base](../build/2026-12-06-week1-platform-base.md), [Compliance graph schema](../architecture/compliance-graph-schema.md)
