---
title: "Build log: later-phase cards, 8 Dec 2026"
date: 2026-12-08
tags: [security-os, build, post-v1, wireframe, phase-2]
aliases: [Later phases build]
---

# Build log: later-phase cards, 8 Dec 2026

Building the wireframe's Phase 2 and 3 cards, which [CLAUDE.md](../CLAUDE.md) defers unless asked. Pranjal asked on 8 Dec 2026. Order: vendor hub, policy library and staff acknowledgement, security alerts intake, opt-in AI assistant. Blocked on decisions: SaaS connectors ([open question 11](../plan/open-questions.md)), Consent Manager (18), billing (19), masking (20). One section per milestone, each committed separately.

## 7. Vendors & due diligence
Card: *Vendors & due diligence* (P3). Duty-map row: processors and vendors, DPDP s.8(2), GDPR Art. 28. Migration 015.
- **Vendor register** (`/vendors`): every processor with its services, privacy contact, the data categories and systems it handles (from the data map), contract and DPA end date.
- **Security questionnaire:** 8 yes / partly / no questions (encryption, access, breach notice, sub-processors, deletion, certification, location, training), answered by an Owner or DPO; the review date is kept.
- **Risk tier** ([D71](../plan/decision-log.md)): computed on read from points with reasons (no contract, DPA expired or ending, abroad or unknown country, high-sensitivity or children's data, questionnaire missing or answered no). High at 5, medium at 2. Never stored, so it can't go stale.
- **DPA renewals:** the owner of the processors duty is emailed (and Slack / Teams) 30 days before a DPA ends and again when it expires. A renewed DPA is a new reminder.
- **Readiness:** an expired DPA makes the processors duty partial. The evidence pack gains `vendors.json`.
- **Not built:** DPA templates (legal copy, needs review), a portal where vendors fill the questionnaire themselves, and notifying partners of a breach.

**Verified:**
- API 83 of 83 pass (3 new: risk follows contract, location, data and answers; questionnaire validation, roles and tenant scope; DPA reminders once per date, renewed dates reminded again, own tenant only). The evidence pack test expects `vendors.json`.
- Mutation checks: dropping the unknown-question check, or keying reminders by processor instead of processor and date, each fails a test.
- Playwright 8 of 8 pass (1 new: a vendor's risk reasons change after details and the questionnaire).

Related: [Build log: wireframe feature gaps](2026-12-08-wireframe-gaps.md), [Feature coverage](../product/feature-coverage.md), [DPDP and GDPR duty map](../architecture/dpdp-gdpr-duty-map.md), [Compliance graph schema](../architecture/compliance-graph-schema.md)
