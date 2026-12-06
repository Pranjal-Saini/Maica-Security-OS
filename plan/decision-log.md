---
title: Decision log
date: 2026-12-06
tags: [security-os, plan, decisions]
aliases: [ADR, Decisions]
---

# Decision log

Build decisions with their reasons, newest first. **Provisional** means it needs Youson's confirmation; everything else is an engineering call that can be revisited. Questions not yet decided stay in [Open questions](open-questions.md).

## 6 Dec 2026 (Week 2)
| # | Decision | Why | Status |
| --- | --- | --- | --- |
| D13 | V1 connectors are the build plan's set: Postgres, MySQL, S3, files. MongoDB and SharePoint come later | The build plan is the critical path; a new connector is one function in `agent/sos_agent/connectors.py` | **Provisional** |
| D14 | Agents authenticate with a one-time registration token, then Ed25519-signed requests (key made on the agent, public key pinned to the tenant), instead of mTLS client certificates | Same guarantees (no shared secret, pinned to tenant, tamper-evident payloads) without running a CA, and it works behind any load balancer. mTLS can be added at the edge later | **Provisional**: changes a threat-model control |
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
| # | Decision | Why | Status |
| --- | --- | --- | --- |
| D1 | Roles are Owner, DPO, Analyst, System owner, Auditor | Matches the V1 build plan and threat model; chosen by Pranjal over the wireframe's four roles | **Provisional** |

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
