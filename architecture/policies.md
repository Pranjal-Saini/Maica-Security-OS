---
title: Policies and staff acknowledgement
date: 2026-12-11
tags: [security-os, architecture, governance]
aliases: [Policy library, Staff acknowledgement]
---

# Policies and staff acknowledgement

**What it's for.** A company should show that its staff know the rules for handling personal data. This module keeps the company's policies (for example "Acceptable use" or "Handling customer data") and a record of which staff have read each version. That record is evidence for the "Security safeguards" and "Accountability" rows of the [duty map](dpdp-gdpr-duty-map.md). Decision: [D77](../plan/decision-log.md).

## How it works
1. **Write.** A DPO or Owner writes a policy on the Policies page. It starts as a draft, which can be edited.
2. **Publish.** Once published, the text can't change. That way "Ravi read version 2" always means the same words.
3. **Ask staff.** Paste staff emails, one per line. Each person gets an email with their own link. Someone already asked about that version is skipped.
4. **Read and confirm.** The link opens a plain page with the policy and one button: "I have read and understood this policy". The time is recorded. Staff don't need a Security OS login.
5. **Change it.** Click *Make a new version*: a draft copy appears to edit. Publishing it retires the old version, and old links that were never confirmed stop working. Ask staff again for the new version.

The page shows, for each version, who confirmed and when, and who hasn't yet.

## Safety
- Staff emails are personal data, so they're stored encrypted. Only Owners and DPOs see them in full; other roles see them masked.
- The link's secret is stored only as a hash, so a database leak doesn't reveal working links.
- The confirmation page shows the policy as plain text (no formatting or scripts can run), allows no scripts at all, and can't be put inside another site's frame.
- Every change is in the audit log, like everything else.

## Not built yet
Reminder emails to people who haven't confirmed, formatting (headings, lists) in policy text, uploading a PDF policy, and adding the confirmation numbers to the evidence pack.

Code: `api/app/policies.py`, `web/src/app/policies/page.tsx`, migration `022_policies.sql`.

Related: [Duty map](dpdp-gdpr-duty-map.md), [Breach and dashboard](breach-and-dashboard.md), [Feature coverage](../product/feature-coverage.md), [Decision log](../plan/decision-log.md)
