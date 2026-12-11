---
title: Open questions
date: 2026-11-24
updated: 2026-12-11
tags: [security-os, plan, decisions]
---

# Open questions

Logged from a full read of the vault on 6 Dec 2026. Each item needs a decision (most need Youson's confirmation) before build work depends on it.

## Contradictions between notes
1. **Roles.** The Settings wireframe has Admin, DPO, Analyst, Auditor. The [V1 build plan](v1-build-plan.md) and [threat model](../architecture/security-controls-and-threat-model.md) have Owner, DPO, Analyst, System owner, Auditor. *Resolved 7 Dec 2026*: the five-role set is approved ([D1](decision-log.md)); the wireframe is out of date.
2. **Vendor hub phase.** [Modules and phases](../product/modules-and-phases.md) says Phase 3; [Scaling roadmap](../architecture/scaling-roadmap.md) says Phase 2.
3. **V1 connectors.** The Integrations screen ([wireframe](../product/wireframe-screens.md#integrations-screen-detail)) lists MongoDB and SharePoint / OneDrive as V1; the build plan's week 2 lists Postgres, MySQL, S3, files plus two SaaS connectors. *Resolved 7 Dec 2026*: the build plan's set is approved ([D13](decision-log.md)); MongoDB and SharePoint come later.
10. **Agent authentication.** The threat model specifies mTLS client certificates; Week 2 built one-time tokens plus Ed25519-signed requests instead ([D14](decision-log.md)). *Resolved 7 Dec 2026*: signed requests approved, and the [threat model](../architecture/security-controls-and-threat-model.md) now says so.
11. **Which two SaaS connectors?** Waiting for pilots (Zoho, Salesforce, HubSpot, Freshworks or an HRMS).
12. **Rights SLA.** Built as 30 days from verification ([D32](decision-log.md), approved 7 Dec 2026). Still to confirm against DPDP Rule 14 and each client's GDPR exposure.
13. **Portal and banner languages.** Notices are multilingual, but the portal and banner buttons are English only. Which languages first (Hindi, Tamil …)? *Resolved 7 Dec 2026*: English first, which is what is built ([D62](decision-log.md)); other languages come when a pilot asks for them.
14. **External pen test.** Week 4 ran automated scans and auth tests only ([D50](decision-log.md)). Who runs the external test of the agent channel and API, and when, before production?
15. **Key rotation gaps.** *Resolved 7 Dec 2026*: site signing secrets rotate with an overlap window ([D58](decision-log.md)), and `python -m app.cli rotate-master-key` re-encrypts everything under a new master key ([D59](decision-log.md)). Moving the key behind AWS KMS stays with the production infra item. See [Agent compromise and key rotation](../runbooks/agent-compromise-and-key-rotation.md).
16. **Breach deadlines and steps.** Built as 72 hours from awareness to the detailed Board report, with an immediate intimation step and a CERT-In check ([D45](decision-log.md), approved 7 Dec 2026). Still to confirm Rule 7's exact steps and the CERT-In window with counsel.
17. **Encrypted columns in audit entries.** The audit trigger snapshots whole rows, so entries hold copies of `*_enc` ciphertext (requester identities, secrets). After a master key rotation those copies stay under the old key and can't be rewritten (append-only chain). *Resolved 7 Dec 2026*: since migration 008 each `*_enc` value is stored as a SHA-256 fingerprint of the ciphertext, which shows that the field was set or changed without copying it ([D61](decision-log.md)). Entries written before that keep their copies.

18. **Consent Manager ready.** The wireframe's Consent card asks for it. DPDP lets people give or withdraw consent through a registered Consent Manager, but no interface for Consent Managers is published yet. Build an intake (`source = 'consent_manager'`) once a spec exists, or treat "ready" as a sales claim only after legal review? See [Feature coverage](../product/feature-coverage.md#consent-manager-note).
19. **Billing.** The Settings card lists billing, but pricing isn't decided. The screen says billing isn't set up during the pilot. Needs a pricing model before anything is built.
20. **Masking and encryption (P2 card).** Masking or tokenising data in client systems means the agent writes to them, but the agent is read-only by design (CLAUDE.md non-negotiable, [scanner agent](../architecture/scanner-agent.md)). Options: reuse the opt-in agent write switch built for erasure ([D72](decision-log.md)), recommendations only (what to mask, where), or leave it to the client's database tools. Needs a decision before building.
21. **Correction requests by the agent (design, 11 Dec 2026).** Today a correction request is done by hand. Proposed way for the agent to do it, in plain words:
    - The person's request says what's wrong in free text. The agent can't safely guess which field that means, so **a DPO decides**. On the case, for each place where the search found the person, the DPO picks the column to fix and types the right value.
    - It's switched on separately from erasure, with `actions = ["correct"]` and the same separate write login (`write_dsn`). Databases only at first.
    - The agent checks again before changing anything (same number of rows as the search, no more than 100). It changes that one column and reports how many rows it changed.
    - The new value is personal data, so it travels encrypted on the job and is wiped from our side once the job ends, like the requester's email (D70).
    - **The old value never comes to us.** The agent writes a small receipt (old value, new value, time) to `export_dir` on the client's server, the same way as access copies (D73). We keep only its fingerprint. That gives the client proof and a way to undo a mistake.

    *Resolved 11 Dec 2026*: the requester types the right values on the form and the DPO approves; then the agent may change them ([D78](decision-log.md)). The agent picks the column from what the scan found, and leaves a table with two possible columns to a person.
22. **Optional AI writing help (to-do item).** CLAUDE.md allows Claude API calls only if switched on, off by default, and sending descriptions only. Before building: which tasks first (drafting the reply to a rights request, a breach notice, a policy), who pays for the API usage during the pilot, and whose API key is used (ours or the client's). *Resolved 11 Dec 2026*: each company uses its own key and pays for its own use ([D79](decision-log.md)). First task built: the draft reply to a rights request. Breach notices and policies can follow when asked.

## Strategy
4. **Unstructured discovery.** The strongest customer signal ([interviews](../research/2026-11-12-customer-interviews.md)) is that finding PII in images and video is the hardest part, yet OCR and video detection are Phase 2. Does any pilot make it a launch blocker?
5. **Target customer.** GCCs entering India, mid-size companies doing DPDP readiness, or large firms likely to be named Significant Data Fiduciaries? (See [Product vision](../product/product-vision.md).)

## Timeline
6. **V1 is behind.** The 4-week plan is dated 23 Nov 2026 and Phase 2 starts Jan 2027, but no code existed until 6 Dec 2026 (Week 1 done that day: [build log](../build/2026-12-06-week1-platform-base.md)). Re-baseline the weeks, or cut scope (the plan already says breach response moves to week 5 with fewer than 4 engineers).
7. **Phase 2 and Phase 4 scope.** The [Scaling roadmap](../architecture/scaling-roadmap.md) gives them headings only; the "what goes later" table is the only detail.

## Needs legal review before product copy
8. Retention specifics (Rule 8 inactivity erasure, 48-hour notice), penalty amounts, GDPR article numbers and the CERT-In directions are marked unverified in the [duty map](../architecture/dpdp-gdpr-duty-map.md).

## Missing source material
9. `DPDP Compliance Product Monthly Update.pdf`, `wireframes/Integrations.dc.html` and `wireframes/Settings.dc.html` are referenced in [Source links](../reference/source-links.md) but are not in the repo.

Related: [Decision log](decision-log.md), [V1 build plan](v1-build-plan.md), [Modules and phases](../product/modules-and-phases.md), [Architecture overview](../architecture/architecture-overview.md)
