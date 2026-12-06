---
title: Architecture overview
date: 2026-11-23
tags: [security-os, architecture]
aliases: [Architecture v0.2]
---

# Architecture overview

Architecture doc "Security OS: Compliance and Security OS Architecture", draft v0.2 (v0.1 on 20 Nov 2026 was scanner-centric; v0.2 rewritten 23 Nov 2026 after the product was reframed). Status: awaiting Youson's verification. The live doc is linked in [Source links](../reference/source-links.md).

## Summary
Security OS connects to the software a company already runs, keeps a live record of what personal data it holds and why, runs the DPDP and GDPR workflows, and enforces security controls on that data. The v0.1 scanner is now one module (Discover) feeding a central compliance graph.

**Why now:** the DPDP Rules were notified on 13 Nov 2025, and most Data Fiduciary duties apply from 13 May 2027. V1 sells readiness: operating compliantly before that date, and being able to prove it.

## Five decisions to verify
1. **A compliance graph at the centre.** One data model links systems, data categories, purposes, legal basis, consents, processors, retention rules, risks and evidence. Every module reads and writes it (Postgres 17 with row-level security).
2. **Two layers, one platform.** The Compliance layer turns legal duties into workflows and evidence (data map/RoPA, notices and consent, rights and grievance portal, breach 72h, retention, vendors, DPIA/SDF). The Security layer runs the controls (discovery, Rule 6 control checks, policy, masking, access monitoring, alerts). Every security event is logged as compliance evidence automatically.
3. **Plug in, don't replace.** An agent for data inside the client network, OAuth connectors for SaaS and cloud, an SDK and hosted portal for end users, webhooks and tickets back into the client's tools. See [Client integration](client-integration.md).
4. **Raw data stays in the client.** Our cloud holds metadata, consent records, cases and evidence, never the personal data itself.
5. **V1 = DPDP readiness core:** data map, notices and consent, rights and grievance portal, breach response, readiness dashboard with evidence. Deeper security (access monitoring, masking at scale, DLP) follows in phases.

## At a glance
Data plane in the client, control plane in AWS Mumbai. Client systems connect through one integration layer. The compliance and security layers both write to the same compliance graph, so a security control or event becomes evidence for a DPDP duty. The agent is the only component that touches raw personal data, and it stays inside the client network.

## Child notes
- [DPDP and GDPR duty map](dpdp-gdpr-duty-map.md): the product spec.
- [Layers and tech stack](layers-and-tech-stack.md)
- [Client integration](client-integration.md)
- [Security controls and threat model](security-controls-and-threat-model.md)
- [Scaling roadmap](scaling-roadmap.md)
- [V1 build plan](../plan/v1-build-plan.md)
- [Open questions](../plan/open-questions.md)

Related: [Product vision](../product/product-vision.md), [Modules and phases](../product/modules-and-phases.md)
