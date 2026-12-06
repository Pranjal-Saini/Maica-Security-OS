---
title: "Build log: Week 2 data map"
date: 2026-12-06
tags: [security-os, build, v1, week-2]
aliases: [Week 2 build]
---

# Build log: Week 2 data map

Week 2 of the [V1 build plan](../plan/v1-build-plan.md): the scanner agent, the data map and the RoPA export. Built and verified on 6 Dec 2026. Status: **done except the two SaaS connectors (waiting on pilots), awaiting review**.

## What was built
| Piece | Where | What it does |
| --- | --- | --- |
| Scanner agent | `agent/sos_agent/` | Connectors for Postgres, MySQL, S3 and files; Presidio with Indian recognizers; signed upload; `--dry-run`. Details: [Scanner agent](../architecture/scanner-agent.md) |
| Agent image | `agent/Dockerfile` | Non-root, read-only, scans every 24 h |
| Agent registration | `api/app/agents.py`, migration `002` | One-time tokens, Ed25519 keys, revoke |
| Findings ingest | same | Strict contract, values refused, idempotent upsert, audits only changes |
| Data map | `api/app/datamap.py` → `GET /data-map` | Per system: discovered categories, declared processing, and risks (undeclared data, stored abroad, processor abroad, processor without contract) |
| RoPA export | `GET /ropa.csv` | Record of processing as CSV; each export is logged in the audit chain; spreadsheet formula injection blocked |
| Audit events | migration `002` | `log_event()` adds non-write events (exports) to the tenant's chain |
| Manual inventory | Week 1 graph API | Already covered by `/graph/systems` and friends; the screens come with the dashboard in Week 4 |
| CI | `.github/workflows/ci.yml` | New agent-tests job with Postgres and MySQL services |

## How it was verified
**API: 20 of 20 tests pass** (10 from Week 1 still pass after the audit refactor, plus 10 new):
- Registration tokens are one-time, expire, and need Owner or DPO.
- Ingest refuses a wrong key, a stale timestamp, an unknown agent, an unsigned request and a revoked agent.
- **Contract:** extra fields, unknown categories, `matches > sampled`, more than 5,000 findings, and value-shaped locations (an Aadhaar-like number, a PAN, an email) are all refused.
- A rescan with nothing changed writes exactly one audit entry (the system's `last_scan_at`). A changed count and a removed finding are audited as UPDATE and DELETE.
- An agent writes only into its own tenant.
- The data map flags undeclared data and transfers, and the flags clear when a processing activity is declared.
- The RoPA CSV has the right columns, neutralises `=HYPERLINK(...)`, is refused for Analysts, and logs an EXPORT event that keeps the chain valid.

**Agent: 8 of 8 tests pass, none skipped** (about 20 s):
- Verhoeff, PAN and GSTIN checksums, including rejecting a wrong check digit.
- Detection per category, and emails are not mistaken for UPI IDs.
- **Canary test** on all four connectors (real Postgres, real MySQL 8.4, a temp folder, mocked S3): canary Aadhaar, PAN, GSTIN, UPI, phone, email and a name are seeded, every expected category is found, and **none of the canary strings appear in the outgoing payload**.
- A file named after an Aadhaar number is reported as `kyc_[IN_AADHAAR].txt`.
- The control-plane URL must be https (except localhost).

**Mutation check:** with path redaction switched off, the files test fails; so the canary test does catch a leak.

**End to end** (real API, real agent CLI, Keycloak owner token):
1. Created a registration token, registered `laptop-dc`; registering again with the same token gave 401.
2. `--dry-run` printed the HR share payload: `hr/payroll.csv` with PAN, mobile and name counts, no values.
3. A real scan sent the CRM database (7 categories) and the HR share (3).
4. `/data-map` showed both as connected systems with their categories and risks, alongside the manual system from Week 1.
5. `/agents` showed `last_seen_at`, and `/audit/verify` returned `ok` over 24 entries.

**Docker image:** `securityos/agent:dev` builds. Run with `--read-only --network none`, it runs as uid 10001, can't write to its own filesystem, and a `--dry-run` scan of a mounted folder found the PAN column. **It is 1.44 GB**, too big for an easy client install; slimming it (multi-stage build, trimming spaCy and boto3 extras) is a follow-up.

## Not done yet
- **Two SaaS connectors:** waiting for pilots to choose (for example Zoho, Salesforce).
- **MongoDB and SharePoint:** listed on the Integrations screen but not in the build plan; logged as provisional ([D13](../plan/decision-log.md)).
- **PDF and Office files** (Apache Tika), and images, audio and video (Phase 2).
- **mTLS:** agents use signed requests instead ([D14](../plan/decision-log.md)); mTLS at the load balancer can be added on top at deployment.
- **Cosign image signing and SBOM:** CI release step, not written yet.
- **Job pulling:** the agent scans on its own schedule; the control plane can't trigger scans or erasure yet (needed for Week 3 rights requests).
- **Per-tenant rate limits:** only the payload size cap so far.
- CI still has never run (no GitHub remote).

## Next
Week 3: notice builder, consent banner and JS SDK, consent ledger with withdrawal webhooks, and the hosted rights and grievance portal. Rights requests will need the agent to pull "find" and "erase" jobs.

Related: [Scanner agent](../architecture/scanner-agent.md), [Build log: Week 1 platform base](2026-12-06-week1-platform-base.md), [Decision log](../plan/decision-log.md), [Compliance graph schema](../architecture/compliance-graph-schema.md)
