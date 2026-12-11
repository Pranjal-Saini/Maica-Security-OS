---
title: Security OS knowledge base
date: 2026-12-06
tags: [security-os, index]
aliases: [Home, Map of content]
---

# Security OS knowledge base

Entry point to the vault. Agent rules and the condensed brief are in [CLAUDE.md](CLAUDE.md); everything else lives here.

Picking up the work? Start with the [Handoff](handoff.md): current state, how to run and test, traps, and what to do next.

## Product
- [Product vision](product/product-vision.md): what Security OS is, who buys it, how the idea evolved.
- [Modules and phases](product/modules-and-phases.md): every module, its group and its phase.
- [Wireframe screens explained](product/wireframe-screens.md): the 13 screens, Integrations and Settings detail.
- [Feature coverage against the wireframe](product/feature-coverage.md): every feature-map bullet, what is built and where, and what is not and why.

## Architecture
- [Architecture overview](architecture/architecture-overview.md): v0.2 summary and the five decisions to verify.
- [DPDP and GDPR duty map](architecture/dpdp-gdpr-duty-map.md): the product spec; duty to module to evidence.
- [Layers and tech stack](architecture/layers-and-tech-stack.md): six layers, the V1 stack and why, alternatives.
- [Client integration](architecture/client-integration.md): how each kind of client system connects, and when.
- [Security controls and threat model](architecture/security-controls-and-threat-model.md): V1 controls and STRIDE.
- [Scaling roadmap](architecture/scaling-roadmap.md): phases, deferred items, how new tech plugs in.
- [Compliance graph schema](architecture/compliance-graph-schema.md): tables, tenant isolation, audit chain, data map, role permissions (as built).
- [Policies and staff acknowledgement](architecture/policies.md): the policy library, versions, and staff confirming they've read each one (as built).
- [Scanner agent](architecture/scanner-agent.md): detectors, registration and signing, the findings contract (as built).
- [Notices, consent and rights](architecture/consent-and-rights.md): notice builder, consent ledger and SDK, webhooks, rights portal (as built).
- [Breach register, readiness dashboard and evidence pack](architecture/breach-and-dashboard.md): 72-hour clock, evidence-based score, evidence pack, web dashboard (as built).

## Plan
- [V1 build plan](plan/v1-build-plan.md): the 4-week critical path and launch gate.
- [Open questions](plan/open-questions.md): contradictions, strategy and timeline decisions pending.
- [To-do list](plan/todo.md): the working backlog; what's being done now and what waits on whom.
- [Decision log](plan/decision-log.md): build decisions with reasons; the provisional ones were approved on 7 Dec 2026.

## Build
- [Build log: Week 1 platform base](build/2026-12-06-week1-platform-base.md): what was built on 6 Dec 2026, how it was verified, what is left.
- [Build log: Week 2 data map](build/2026-12-06-week2-data-map.md): scanner agent, data map, RoPA; verification and gaps.
- [Build log: Week 3 notices, consent and rights](build/2026-12-06-week3-consent-rights.md): notices, consent, webhooks, rights portal; verification and gaps.
- [Build log: Week 4 breach, dashboard and launch prep](build/2026-12-06-week4-breach-dashboard.md): breach register, dashboard, evidence pack, scans, restore drill; verification and gaps.
- [Build log: after V1, 7 Dec 2026](build/2026-12-07-after-v1.md): pilot path in the dashboard and the hardening items from the to-do list.
- [Build log: wireframe feature gaps, 8 Dec 2026](build/2026-12-08-wireframe-gaps.md): closing the gaps between the wireframe's feature cards and V1.
- [Build log: later-phase cards, 8 Dec 2026](build/2026-12-08-later-phases.md): the Phase 2 and 3 cards, starting with the vendor hub.
- [Build log: rights requests that run themselves, 11 Dec 2026](build/2026-12-11-automatic-rights.md): tasks close from the agent's search; the agent erases records after a DPO approves, where switched on.
- [Build log: test account, access copies and better matching, 11 Dec 2026](build/2026-12-11-copies-and-matching.md): tests get their own account; the agent prepares access copies on the client's server; whole-email, kinds-of-data and phone matching.
- [Build log: testing rules, ML checkpoint and four improvements, 11 Dec 2026](build/2026-12-11-rules-and-checkpoints.md): testing rules, the detector scoreboard, erasing more ways, security alerts, policies, the digest timer.
- [Build log: corrections and AI help, 11 Dec 2026](build/2026-12-11-corrections-and-ai-help.md): new screens checked in a browser; the person gives the right value and a DPO approves the agent's fix; optional AI reply drafts on the company's own key.
- [Dev setup](build/dev-setup.md): run the stack, the agent, tests and tokens locally.

## Runbooks
- [Breach response](runbooks/breach-response.md): the first hour, 24 hours and 72 hours of a breach or drill.
- [Backup and restore](runbooks/backup-and-restore.md): backups, restoring safely, the restore drill and its record.
- [Agent compromise and key rotation](runbooks/agent-compromise-and-key-rotation.md): revoking an agent, rotating every secret, known gaps.
- [Pilot onboarding](runbooks/pilot-onboarding.md): tenant setup to launch gate, step by step.
- [Testing rules and checkpoints](runbooks/testing-rules.md): the rules every change follows, the one command that runs every check, and the detector's accuracy floors.

## Research
- [Customer interviews, Nov 2026](research/2026-11-12-customer-interviews.md): GCC signal, the lawyer's feature list.
- [PII detection at scale](research/pii-detection-at-scale.md): staged multimodal pipeline, CDC.
- [Open-source repos to study](research/open-source-repos.md): Presidio, pdscan, fides, Debezium and others.

## Reference
- [Key dates](reference/key-dates.md): regulation and project timeline.
- [Source links](reference/source-links.md): live artifacts, project files, external sources.
