---
title: Security controls and threat model
date: 2026-11-23
tags: [security-os, architecture, security]
aliases: [Threat model, STRIDE]
---

# Security controls and threat model

A privacy product that leaks data ends the company, so these controls ship in V1 even where features wait. Each maps to a DPDP duty (reasonable security safeguards, breach notification) and GDPR Art. 32.

## Controls built into V1
| Control                | How it is built                                                                                                                                                                                                  |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Zero trust             | Every call authenticated and authorised: OIDC tokens for users, Ed25519-signed requests for agents ([D14](../plan/decision-log.md)), hashed single-role API keys for scripts ([D64](../plan/decision-log.md)), short-lived service tokens between workers. No network location trusted, even inside the VPC.                      |
| Metadata-only egress   | Agent sends findings, never raw values. A schema allowlist on the ingest endpoint rejects any field outside the findings contract. Sample fingerprints are HMAC-SHA256 with a per-tenant key held in the client. |
| Outbound-only agent    | TLS 1.3 outward; no inbound ports. Images signed (Cosign) and verified on start; non-root with read-only DB credentials.                                                                                         |
| Encryption             | At rest: AWS KMS envelope encryption for RDS, S3, backups, a data key per tenant. In transit: TLS 1.3. Sensitive columns (DSR requester identity, consent records) get field-level encryption.                   |
| Tenant isolation       | `tenant_id` on every row; Postgres RLS enforced by a session variable set from the token, never the request body. Per-tenant S3 prefixes with IAM conditions. Cross-tenant tests in CI.                          |
| Secrets                | AWS Secrets Manager (V1) or Vault (later); no secrets in env files or images. Client DB credentials stay in the agent's local vault.                                                                             |
| Audit logs             | Append-only, hash-chained table, exported daily to S3 Object Lock. Covers logins, config changes, scans, exports, DSR actions.                                                                                   |
| Least privilege        | Keycloak roles mapped to API scopes; DPO and Auditor read-only by default; break-glass admin with alerting. Roles: Owner, DPO, Analyst, System owner, Auditor.                                                   |
| Secure SDLC            | Semgrep, Trivy, Gitleaks, Dependabot in CI; signed releases; SBOM per build; branch protection.                                                                                                                  |
| Detection and response | OpenTelemetry, CloudTrail, GuardDuty, alert on anomalous export volume; breach runbook for DPDP Board and GDPR 72-hour notification.                                                                             |

## Threat model (STRIDE, top risks)
| Threat | Example | Mitigation |
| --- | --- | --- |
| Spoofing | Fake agent registers and pulls jobs | One-time registration token, Ed25519 key pinned to tenant, every request signed; revoke and re-register to rotate ([D14](../plan/decision-log.md)) |
| Tampering | Attacker edits findings or audit log | Signed agent payloads, hash-chained log, Object Lock |
| Repudiation | Admin denies deleting a DSR | Every mutation logged with actor, IP, timestamp |
| Information disclosure | Raw PII leaks to SaaS logs or LLM prompts | Egress allowlist, log scrubbing, canary-value tests, LLM calls metadata-only and opt-in |
| Denial of service | Huge scan floods the control plane | Per-tenant rate limits and queue quotas, agent backpressure |
| Elevation of privilege | Tenant A reads tenant B via API bug | RLS as a second wall, CI cross-tenant tests, pen test before launch |
| Supply chain | Compromised agent image or dependency | Signed images, pinned dependencies, SBOM, Trivy scans |

Related: [Layers and tech stack](layers-and-tech-stack.md), [Client integration](client-integration.md), [DPDP and GDPR duty map](dpdp-gdpr-duty-map.md)
