---
title: "Runbook: agent compromise and key rotation"
date: 2026-12-06
tags: [security-os, runbook, agent, keys]
aliases: [Key rotation, Agent compromise]
---

# Runbook: agent compromise and key rotation

The agent is the only part of Security OS that touches raw personal data, and it runs inside the client's network ([Scanner agent](../architecture/scanner-agent.md)). It holds three secrets: its Ed25519 private key, the read-only database or storage credentials in its config, and nothing of ours beyond that.

## Signs of compromise
- Findings from a system the agent was never pointed at, or a sudden jump in findings.
- `last_seen_at` changing while the client says the agent is stopped.
- Its host was breached, or the config file or key leaked.

## Respond
1. **Revoke the agent** (Owner only): `POST /agents/{id}/revoke`. Its signed requests are refused from that moment; the revocation is audited. Existing findings stay as evidence.
2. **Rotate the source credentials** the agent used (database users, S3 keys) at the client. They are read-only (except a write login given for agent erasure, which must be rotated too), but they can still read personal data.
3. **Open a breach** if the host or credentials could have exposed personal data ([Breach response](breach-response.md)). Decide whether it is reportable during the assessment step.
4. **Re-register:** the Owner or DPO creates a new one-time token (`POST /agents/tokens`, 24 h expiry). On a clean host, run `python -m sos_agent register`; it makes a new key pair, and only the public key is sent.
5. **Rescan:** each scan replaces that system's findings, so the map corrects itself.

## Routine rotation
| Secret | How to rotate | Status |
| --- | --- | --- |
| Agent key pair | Revoke and re-register (above). Do it yearly or when staff with host access leave | Works today |
| Agent source credentials | Change at the source, update the agent config | Client-side |
| Webhook signing secret | Delete the webhook and create it again (Owner); update the client's receiver | Works today; no overlap window |
| Site signing secret | Notice & consent → site → *Rotate signing secret*. Enter the hours the old secret keeps working (168 is typical; 0 if it leaked), then update the client's backends with the new secret before then | Works today |
| `SOS_MASTER_KEY` | See *Rotating the master key* below | Works today |
| Keycloak signing keys | Keycloak admin console → realm keys → add a new key, then retire the old one after token lifetime | Works today |

## Rotating the master key
Do it when the key may have leaked, when someone who held it leaves, or yearly.
1. Take a backup and run the [restore drill](backup-and-restore.md). Keep the old key until step 6.
2. Generate the new key: `python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"`. Store it where the old one lives (KMS or Secrets Manager in production).
3. Stop the API and the outbox worker; they cache the old key.
4. `SOS_MASTER_KEY=<old> SOS_NEW_MASTER_KEY=<new> python -m app.cli rotate-master-key` as the owner role. Keys go in the environment, never on the command line. It re-encrypts every encrypted field (consents, rights requests, site and webhook secrets, the outbox, Slack and Teams URLs, evidence files) and recomputes every keyed lookup hash in one transaction. A wrong old key changes nothing.
5. Start the API and worker with `SOS_MASTER_KEY=<new>`. Check `GET /audit/verify`, open a rights request, and look up a consent.
6. Destroy the old key, and any backup taken under it that you don't need.

Known limits:
- Email codes pending during the rotation stop working; the requester asks for a new one.
- Audit entries written before migration 008 (7 Dec 2026) keep copies of the old ciphertext, because the chain is append-only. If the *old* key leaked, those copies stay readable to whoever has it and the database. Later entries hold only fingerprints ([D61](../plan/decision-log.md)).

Related: [Scanner agent](../architecture/scanner-agent.md), [Security controls and threat model](../architecture/security-controls-and-threat-model.md), [Decision log](../plan/decision-log.md)
