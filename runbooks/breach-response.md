---
title: "Runbook: breach response"
date: 2026-12-06
tags: [security-os, runbook, breach]
aliases: [Breach runbook, Incident response]
---

# Runbook: breach response

Use this when personal data may have been exposed: at a client (they run it in Security OS) or in our own platform (we run it, and tell affected tenants). Deadlines are unverified until legal review ([Open questions](../plan/open-questions.md)).

> [!IMPORTANT]
> Start the clock first and fill in details later. The 72-hour Board deadline runs from when you **became aware**, not from when you finished investigating.

## If it started as a security alert
Alerts from your security tools appear at the top of the Breaches page. Decide on each one quickly. If you click *It's a breach*, the 72-hour clock counts from when the alert arrived, so time spent waiting already counts. If it isn't a breach, write down why. That note is your proof the alert was checked.

## First hour
1. **Record it.** Dashboard → Breaches → Report a breach. Give a short title and tick the affected systems; tick "This is a drill" only for drills. If you learned of it earlier, set `aware_at` through the API to that time.
2. **Contain.** Revoke access, rotate exposed credentials, isolate the system. If an agent is involved, follow [Agent compromise and key rotation](agent-compromise-and-key-rotation.md). Tick *Contain* when done.
3. **Name a lead** (Owner or DPO). Only they can edit the assessment and draft notices. The Breach duty owner gets an email when under 24 hours remain and again if the deadline passes.

## Within 24 hours
4. **Assess.** The breach page lists affected data categories from the data map (sensitivity, children). Estimate how many people are affected and record the cause. Tick *Assess*.
5. **Intimate the Board** with a short notice that a breach happened. Tick the step; the timestamp is your evidence.
6. **Check CERT-In.** If it is a cyber security incident, CERT-In may need a report on a much shorter deadline. Confirm with counsel and tick the step.

## Before 72 hours
7. **Draft notices.** Use *Draft notices* to get the affected-person notice and the Board report. Have counsel review, then send them through your own channels. Tick *Tell affected people* and *Report to the Board*; the second stops the clock.
8. **Mark contained** once the leak is stopped.

## After
9. **Review:** record the root cause, fixes and lessons in *Measures*, tick *Review*, then mark the breach closed.
10. **Evidence:** download the evidence pack. `breaches.json` and the audit log show who did what and when.

## Drills
Run one per pilot as part of the launch gate, and at least yearly after that. Tick "This is a drill" and run every step. A drill reported within 72 hours turns the dashboard's Breach duty green.

## If the breach is in Security OS itself
Check the canary test results and the audit chain first (`GET /audit/verify`). Raw personal data should never be in our cloud, so the usual exposure is metadata, consent identities or requester identities (encrypted at rest). If the master key may be exposed, rotate it ([Agent compromise and key rotation](agent-compromise-and-key-rotation.md#rotating-the-master-key)). Tell each affected tenant's DPO so they can run this runbook for their own customers.

Related: [Breach register, readiness dashboard and evidence pack](../architecture/breach-and-dashboard.md), [Security controls and threat model](../architecture/security-controls-and-threat-model.md), [DPDP and GDPR duty map](../architecture/dpdp-gdpr-duty-map.md)
