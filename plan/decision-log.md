---
title: Decision log
date: 2026-12-06
tags: [security-os, plan, decisions]
aliases: [ADR, Decisions]
---

# Decision log

Build decisions with their reasons, newest first. **Provisional** means it needs Youson's confirmation; everything else is an engineering call that can be revisited. Questions not yet decided stay in [Open questions](open-questions.md).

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
