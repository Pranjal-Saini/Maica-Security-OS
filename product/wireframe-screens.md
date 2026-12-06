---
title: Wireframe screens explained
date: 2026-11-24
tags: [security-os, product, wireframe]
aliases: [Wireframe]
---

# Wireframe screens explained

A low-fidelity clickable wireframe of 13 screens was drawn on 23 Nov 2026 ([canvas link](../reference/source-links.md)). 11 screens are live on the canvas; Integrations and Settings are drawn and saved as HTML files in the project's `wireframes/` folder, waiting for Youson's okay to publish. All names and numbers on the screens are sample data.

## Each screen in plain words

**0. Feature map.** One page listing every part of the product, so anyone (investors, clients, the team) sees the whole product at a glance.

**1. Compliance overview (home).** One score out of 100, the biggest problems and upcoming deadlines. Busy bosses get "are we safe, and what do we fix first?" in 10 seconds.

**2. Data map.** A picture of where customer data comes in, where it is stored and who it is sent to. You can't protect data you can't find, and the law expects you to know. Spots risks like data going abroad or to an unchecked vendor.

**3. Data inventory.** Every place personal data sits (Aadhaar, PAN, phone, UPI, children's data) and how sensitive it is. The scanner finds it automatically; each gap gets an owner.

**4. Masking and encryption** (later). Rules that hide or lock sensitive data, such as showing only the last 4 Aadhaar digits. Leaked data is unreadable; staff see only what they need.

**5. Consent.** What each customer said yes or no to. DPDP requires clear permission and proof. When a customer says stop, every connected system stops.

**6. Rights requests.** A to-do board for "show / fix / delete my data" requests, with deadlines. The system finds that person's data in every system.

**7. Breach and incidents.** Log and handle leaks with a countdown clock; the Data Protection Board needs the full report within 72 hours. A step-by-step checklist for the panic moment.

**8. Vendors** (later). Outside companies you share data with and how risky each is. If your vendor leaks your customers' data, you are still responsible.

**9. Policies and notices** (later). Builds the privacy notice from your real data, in English, Hindi, Tamil and more.

**10. Audit and reports.** Ready-made reports and a log of who did what and when: one-click proof for auditors, regulators and the board.

**11. Integrations.** Connect the company's systems. A small agent runs inside the client network, so raw data never leaves.

**12. Settings.** Company details, DPO details, users and roles, and which laws apply.

**Summary:** find the data (2, 3), protect it (4), respect choices and rights (5, 6), handle problems (7), check partners (8), tell people clearly (9), prove it (10), all from one dashboard (1).

## Integrations screen detail
- Connected systems with health status (for example PostgreSQL CRM, AWS S3, MySQL HRMS, Google Workspace, Salesforce).
- Available connectors: MongoDB (V1), SharePoint / OneDrive (V1), Slack / Teams alerts (V1), Zoho CRM (P2), Tally / ERP (P2), Kafka / CDC real-time (P3).
- Agent install: `docker run -d -e SOS_TOKEN=<agent token> securityos/agent:latest` on any server inside the network; the agent connects out over TLS with no inbound ports; credentials stay in the agent.
- Developer: REST API reference, webhooks (consent, DSR, incident events), SDKs for JS, Android, iOS and Python.

## Settings screen detail
- Tabs: Organisation, Users and roles, Single sign-on, Notifications, API keys, Billing.
- Organisation: legal name, industry, Data Protection Officer, grievance officer.
- Regulations in scope: DPDP Act 2023, GDPR, Significant Data Fiduciary duties (DPIA, audits), RBI / SEBI / IRDAI sector rules (P3).
- Roles: Admin (everything), DPO (all privacy modules, reports), Analyst (inventory and DSR, masked data only), Auditor (read-only reports and logs).

Related: [Modules and phases](modules-and-phases.md), [Client integration](../architecture/client-integration.md)
