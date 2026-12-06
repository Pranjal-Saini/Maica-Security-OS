---
title: Modules and phases
date: 2026-11-24
tags: [security-os, product, roadmap]
---

# Modules and phases

The product is grouped into modules, each with its own screen in the [wireframe](wireframe-screens.md). Phases line up with the [scaling roadmap](../architecture/scaling-roadmap.md). Status: draft, awaiting Youson's confirmation.

| Module | Group | Phase |
| --- | --- | --- |
| Compliance overview (readiness score, top risks, deadlines) | Monitor | V1 |
| Data map (where data is collected, stored, shared; cross-border flags) | Data | V1 |
| Data inventory and sensitivity (Aadhaar, PAN, UPI, children's data; owner, retention) | Data | V1 |
| Consent (ledger by purpose, banner preview, withdrawal sync) | Privacy ops | V1 |
| Rights requests / DSR (queue, SLA timers, find-and-erase) | Privacy ops | V1 |
| Breach register with 72-hour timer | Privacy ops | V1 |
| Audit and reports (DPDP control checklist, RoPA, tamper-proof log) | Governance | V1 |
| Integrations | Platform | V1 |
| Settings | Platform | V1 |
| Masking and encryption | Data | Phase 2 (Jan to Feb 2027) |
| Automated security alerts (breach and incidents) | Privacy ops | Phase 2 |
| Policies and notices (multi-language) | Governance | Phase 2 |
| Vendors and due diligence (partner portal) | Governance | Phase 3 (Mar to Apr 2027) |
| Real-time CDC connectors | Platform | Phase 3 |
| Sector rules (RBI, SEBI, IRDAI) | Governance | Phase 3 to 4 |

> [!NOTE]
> The first wireframe tagged Breach and incidents as Phase 2. Architecture v0.2 moved a breach register with a 72-hour timer into V1, so the register is V1 and automated alerts stay in Phase 2.

The lawyer's wish list from the [customer interviews](../research/2026-11-12-customer-interviews.md) (inventories, retention tracking, vendor visibility, audit reports, consent mapping, data-flow alerts) is covered across these modules.

Related: [Product vision](product-vision.md), [DPDP and GDPR duty map](../architecture/dpdp-gdpr-duty-map.md), [V1 build plan](../plan/v1-build-plan.md)
