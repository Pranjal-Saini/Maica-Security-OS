---
title: Layers and tech stack
date: 2026-11-24
tags: [security-os, architecture, tech-stack]
aliases: [Tech stack, V1 stack]
---

# Layers and tech stack

Six layers, each behind one contract, so the technology inside a layer can change without touching the others.

| Layer            | Job                                                                       | V1 technology                                                                                                           | Later, behind the same contract                                                                      |
| ---------------- | ------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| Integration      | Talk to client software                                                   | Docker scanner agent, OAuth connectors, REST API + webhooks, JS consent SDK                                             | Connector SDK for partners, mobile SDKs, Debezium CDC + Kafka, SIEM and IdP connectors               |
| Compliance layer | Turn legal duties into workflows and evidence                             | FastAPI modules: data map and RoPA, notices and consent, rights and grievances, breach response; Celery timers for SLAs | Temporal for long workflows; retention, vendor, transfer, DPIA and audit modules                     |
| Security layer   | Keep personal data safe and watched                                       | Presidio + spaCy with Indian recognizers (Aadhaar, PAN, GSTIN, UPI, mobile), Rule 6 control checklist                   | OPA policy engine, masking and tokenisation vault, access monitoring, OCR and Whisper detectors, DLP |
| Compliance graph | One record of systems, data, purposes, consents, vendors, risks, evidence | Postgres 17 tables with RLS, versioned rows                                                                             | Graph queries via recursive CTEs, then an OpenSearch read model for search                           |
| Experience       | People see status and act                                                 | Next.js + shadcn: DPO dashboard, readiness score, hosted rights and consent portal                                      | Embeddable widgets, Slack and Teams apps, Claude-powered DPO assistant                               |
| Platform         | Identity, tenancy, keys, audit                                            | Keycloak, Postgres RLS, AWS KMS and Secrets Manager, hash-chained audit log, OpenTelemetry, AWS Mumbai                  | Vault, multi-region with an EU region for GDPR clients, ClickHouse analytics                         |

## The V1 stack and why (from 19 Nov 2026)
- **Backend: Python 3.13 + FastAPI.** The best PII detection and data libraries are in Python; FastAPI gives OpenAPI docs for free.
- **PII discovery: Microsoft Presidio + spaCy**, with custom recognizers for Aadhaar, PAN, GSTIN, UPI and Indian phone numbers. Open source, handles masking too.
- **Optional AI: Claude API** for messy unstructured text, behind a switch for clients who forbid external calls; off by default and metadata-only.
- **Scanning connectors:** SQLAlchemy for Postgres, MySQL, SQL Server; boto3 and the Google Drive API for files; Apache Tika for PDFs and Office files.
- **Background jobs: Celery (or Dramatiq) on Redis.** Scans are long-running.
- **Database: PostgreSQL 17** with row-level security per tenant.
- **Encryption and masking:** AES-256-GCM, keys in AWS KMS or HashiCorp Vault; format-preserving tokenisation so masked data fits client schemas.
- **Frontend: Next.js 15 + TypeScript + shadcn/ui.**
- **Auth: Keycloak** for SSO, SAML, OIDC, roles and two-factor login.
- **Integration:** REST + webhooks, Python and JS SDK, read-only scanner agent as a Docker image or Helm chart.
- **Hosting: AWS Mumbai** (ap-south-1), Docker Compose for V1, Kubernetes later; Sentry and OpenTelemetry for monitoring.
- **Delivery model:** SaaS hosted in India, plus a Docker package clients can run in their own cloud; big clients can run everything on-premise.

## Alternatives if preferred
- Backend: Go or Java/Spring (faster at huge scale, slower for AI features).
- Frontend: React + Vite instead of Next.js.
- Login: Auth0 or AWS Cognito (easier start, more cost, less control).
- Cloud: Azure or GCP India regions if a client insists.
- Database: MongoDB could be added for flexible data, but Postgres alone is enough for a long time.

Recommendation: stick with the V1 stack; every piece has a clear upgrade path (see [Scaling roadmap](scaling-roadmap.md)).

Related: [Architecture overview](architecture-overview.md), [Open-source repos to study](../research/open-source-repos.md), [Security controls and threat model](security-controls-and-threat-model.md)
