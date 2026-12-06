---
title: Product vision
date: 2026-11-24
tags: [security-os, product]
aliases: [Vision, What is Security OS]
---

# Product vision

## What it is
Security OS is a **compliance-and-security operating system** for companies. It connects to the software a company already runs, keeps a live record of what personal data the company holds and why, runs the DPDP and GDPR workflows (consent, notices, rights requests, breaches, vendors, audits), and enforces security controls on that data.

It sits at two intersections:
1. **Make the company DPDP (and GDPR) compliant** and keep it that way.
2. **Protect the company** with security controls, so that every security event also becomes compliance evidence.

## Who it is for
- Indian businesses, and companies setting up in India, that must comply once DPDP obligations apply on 13 May 2027.
- The strongest market signal so far: **Global Capability Centres (GCCs) entering India** that need full DPDP compliance (see [Customer interviews](../research/2026-11-12-customer-interviews.md)).
- Still open: mid-size companies doing DPDP readiness, or large firms likely to be named Significant Data Fiduciaries (see [Open questions](../plan/open-questions.md)).

## How the idea evolved
- **19 Nov 2026:** first framed as a multi-purpose hub for personal data discovery, sensitivity highlighting, masking, encryption, data movement, partner communication and due diligence. V1 to launch within about a month and integrate into client systems.
- **20 Nov 2026:** architecture v0.1 was scanner-centric: an agent scans client systems and sends only findings to the cloud.
- **23 Nov 2026:** Youson reframed it: not just a data-discovery scanner, but a security OS that talks to the software inside a company and keeps it compliant and secure. The PII scanner became one module (Discover) feeding a central compliance graph. Architecture v0.2 was rewritten for this.

## Core principles
- Raw personal data stays inside the client network; our cloud holds only metadata, consent records, cases and evidence.
- Plug in, don't replace: connect to existing databases, SaaS, websites and ticketing tools.
- Every feature maps to a DPDP or GDPR clause so reports work as evidence.
- Aim for SOC 2 and ISO 27001 early.

Related: [Architecture overview](../architecture/architecture-overview.md), [Modules and phases](modules-and-phases.md), [Key dates](../reference/key-dates.md)
