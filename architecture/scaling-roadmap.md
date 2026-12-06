---
title: Scaling roadmap
date: 2026-11-23
tags: [security-os, architecture, roadmap]
---

# Scaling roadmap

Scale comes from swapping implementations behind three contracts (REST API, event bus, Connector/Detector interfaces), so no phase rewrites the one before. Phases 1 to 3 land before DPDP obligations apply on 13 May 2027.

## Phases
- **Phase 1 (V1, 4 weeks):** platform, compliance graph and readiness assessment; data map; notices, consent and rights; breach register and readiness dashboard. See [V1 build plan](../plan/v1-build-plan.md).
- **Phase 2, Jan to Feb 2027 (operate).**
- **Phase 3, Mar to Apr 2027 (enforce):** DLP, CDC, DPIA/SDF.
- **Phase 4 (scale).**

## What goes later, and why
| Deferred item | Why it waits | Phase | Slots into |
| --- | --- | --- | --- |
| Retention engine and automated erasure jobs | Needs a trusted data map and agreed retention policies first | 2 | Compliance layer, agent jobs |
| Vendor and partner hub (DPAs, questionnaires, risk scores, transfer register) | Not needed for a first readiness review | 2 | Compliance layer |
| Identity provider and cloud account connectors | Deeper access; pilots grant it after V1 proves value | 2 | Integration layer |
| Access monitoring on personal data stores | Needs IdP and log connectors first | 2 to 3 | Security layer |
| Masking, tokenisation and field encryption with client KMS | Wrong masking breaks client apps; needs trusted findings | 2 | Security layer |
| Image, scanned PDF, audio and video detection (OCR, keyframes, Whisper) | GPU cost and tuning; text covers most V1 data | 2 | Detector plugins |
| Consent Manager integration | Few registered managers yet | 2 | Integration layer |
| DPIA, independent audit workspace, SDF pack | Only some clients are SDFs; first annual cycle after May 2027 | 3 | Compliance layer |
| Real-time CDC (Debezium + Kafka) and DLP enforcement | Batch scans are enough for first clients | 3 | Integration and Security layers |
| CERT-In, RBI, SEBI, IRDAI rule packs | Sector-specific, sold as add-ons | 3 to 4 | Policy packs |
| Claude-powered DPO assistant | Needs metadata-only prompt design and client opt-in | 3 | Experience layer |
| SOC 2 and ISO 27001 certification | Controls built in V1; audits take 6 to 12 months | 2 to 4 | Process |

## How new tech plugs in without rewrites
- **Event bus abstraction.** Modules publish `ScanJob`, `Finding`, `DSRTask` events through one `bus.publish()` wrapper. Redis Streams in V1; Kafka in Phase 3 with no change to producers or consumers.
- **Plugin registries.** Connectors and detectors are Python entry points loaded by name. OCR, Whisper or a fine-tuned model is a new package plus a config line.
- **Modular monolith seams.** Each module owns its tables and talks to others only through its service interface. A module that must scale alone (detection, ingestion) moves to its own container on EKS behind the same interface.
- **Storage tiers by job.** Postgres stays the system of record; OpenSearch and ClickHouse are read models fed from the event bus, so the write path never changes.
- **Temporal** for long multi-step workflows (rights requests, breach handling).

Related: [Layers and tech stack](layers-and-tech-stack.md), [Modules and phases](../product/modules-and-phases.md), [PII detection at scale](../research/pii-detection-at-scale.md)
