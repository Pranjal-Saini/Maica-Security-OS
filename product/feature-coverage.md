---
title: Feature coverage against the wireframe
date: 2026-12-08
tags: [security-os, product, wireframe, status]
aliases: [Feature coverage, Wireframe coverage]
---

# Feature coverage against the wireframe

Every bullet on the wireframe's feature map ([Wireframe screens explained](wireframe-screens.md)), what is built, and where. **Built** means working with tests; **Partial** says what is missing; **Not built** says why. Phase tags are the wireframe's: V1 is the launch, P2 is Jan–Feb 2027, P3 is Mar–Apr 2027 ([Modules and phases](modules-and-phases.md)).

## Compliance overview (V1)
| Feature | Status | Where |
| --- | --- | --- |
| DPDP + GDPR readiness score | Built | Overview screen; assessment plus live evidence per duty ([Breach, dashboard and evidence pack](../architecture/breach-and-dashboard.md)) |
| Open risks and deadlines | Built | Overview: top risks, rights and breach deadlines |
| Module health at a glance | Built | Overview: one row per duty with status and owner |
| Weekly digest for leadership | Built | `python -m app.digest --every 3600` keeps itself running and sends once a week, after Monday 09:00 IST: readiness score, biggest gaps, rights and breach counts, deadlines; to the DPO and chat ([D66](../plan/decision-log.md)) |

## Data discovery & map (V1)
| Feature | Status | Where |
| --- | --- | --- |
| Scanner agent for DBs, files, SaaS | Partial | Postgres, MySQL, files and S3 ([Scanner agent](../architecture/scanner-agent.md)). SaaS connectors wait for pilots to choose ([open question 11](../plan/open-questions.md)); SaaS systems can be added by hand |
| Indian PII: Aadhaar, PAN, UPI, phone | Built | Plus GSTIN, email, card, person name; checksums for Aadhaar, PAN and GSTIN |
| Systems → data flow map | Built | Data map: flow picture plus per-system cards ([build log](../build/2026-12-08-wireframe-gaps.md)) |
| Cross-border transfer flags | Built | Systems and processors outside India, processors without a contract |

## Data inventory & sensitivity (V1)
| Feature | Status | Where |
| --- | --- | --- |
| Every finding with location and owner | Built | Inventory screen |
| High / medium / low sensitivity | Built | Inventory screen, per category |
| Children's data flag | Built | Inventory screen, per category (DPDP s.9) |
| Retention period per category | Built | Inventory screen; a purpose's own retention overrides it ([D63](../plan/decision-log.md)) |

## Consent management (V1)
| Feature | Status | Where |
| --- | --- | --- |
| Consent ledger by purpose | Built | Append-only ledger; summary on the overview ([Consent and rights](../architecture/consent-and-rights.md)) |
| Embeddable consent banner / SDK | Built | `sdk/` plain-JS banner, signed principals |
| Withdrawals sync to systems | Built | Signed webhooks through the outbox |
| Consent Manager ready | Not yet decided | See the note below |

## Rights requests (DSR) (V1)
| Feature | Status | Where |
| --- | --- | --- |
| Access, correction, erasure, nomination | Built | Hosted portal and API |
| SLA timers and identity check | Built | Email code verification; 30-day clock ([D32](../plan/decision-log.md)) |
| Auto-find a person's data | Built, milestones 6 and 8 | The agent searches every place holding email addresses and the case shows where the person was found ([D70](../plan/decision-log.md)). Systems where they aren't found close themselves; erasure requests can be carried out by the agent after a DPO approves, where the client switched it on; the case is then marked ready with a drafted reply ([D72](../plan/decision-log.md)). Still to come: access copies, matching by phone, correction |
| Grievance redressal log | Built | `grievance` request kind with the same queue and timer |

## Breach & incidents (wireframe P2; register moved to V1)
| Feature | Status | Where |
| --- | --- | --- |
| Security alerts from connected tools | Built (11 Dec) | Tools post alerts with an alert-only API key; a DPO marks each a breach (clock from arrival) or not, with a reason ([D76](../plan/decision-log.md)). Pulling alerts from IdP, cloud and SIEM connectors is still deferred |
| Incident workflow and owners | Built | Breach register, checklist with who and when |
| 72-hour Board report timer | Built | Countdown from `aware_at` |
| Affected-person notices | Built | Drafted notices, drill-marked during drills |

## Audit & reports (V1)
| Feature | Status | Where |
| --- | --- | --- |
| One-click DPDP / GDPR reports | Built | Audit & reports screen: evidence pack (zip with manifest and hashes) and RoPA |
| Records of processing (RoPA) | Built | CSV export, audited |
| Evidence locker | Built | Audit & reports: upload, tie to a duty, download, delete (Owner); files are in the evidence pack ([D68](../plan/decision-log.md)) |
| Tamper-proof activity log | Built | Audit & reports: filter by table, page back, verify the chain |

## Integrations (V1)
| Feature | Status | Where |
| --- | --- | --- |
| Connector catalogue and status | Built | Integrations: every connected system with health (healthy, stale, manual) and the catalogue with what is available and what comes later ([D69](../plan/decision-log.md)) |
| REST API, webhooks, SDK | Built | OpenAPI at `/docs`, signed webhooks, JS SDK. Android, iOS and Python SDKs deferred |
| Docker scanner agent setup | Built | Integrations prints `docker run` and a starter `agent.toml` with each registration token; image built and run read-only, non-root. Publishing a signed image waits on production infra |
| Real-time sync (P3) | Not built (P3) | CDC connectors |

## Settings & admin (V1)
| Feature | Status | Where |
| --- | --- | --- |
| Users, roles, SSO | Built | Settings: role matrix, your roles, link to Keycloak for users and SSO ([D65](../plan/decision-log.md)) |
| Data Protection Officer details | Built | Settings: DPO and grievance officer; the notice draft names them |
| Regulations in scope | Built | Settings: DPDP, GDPR, SDF duties, sector rules (stored; sector rules themselves are P3) |
| Billing and API keys | Partial | API keys built ([D64](../plan/decision-log.md)); billing waits on pricing ([open question 19](../plan/open-questions.md)) |

## Later phases (not in V1)
| Card | Phase | Status |
| --- | --- | --- |
| Masking & encryption | P2 | Not built: needs a decision because the agent is read-only ([open question 20](../plan/open-questions.md)) |
| Breach: security alerts from tools | P2 | Built: alerts become breach candidates ([D76](../plan/decision-log.md)) |
| Policies & notices | P2 | Notice builder and multilingual notices (V1); policy library with versions and staff acknowledgement by email link (11 Dec, [D77](../plan/decision-log.md)) |
| Vendors & due diligence | P3 | Built, milestone 7: vendor register, security questionnaire, explainable risk tiers, DPA renewal reminders ([D71](../plan/decision-log.md)). DPA templates (legal review) and a vendor self-service portal are not built |

## Built into every module
| Feature | Status |
| --- | --- |
| Role-based access | Built: five roles enforced in the API and the screens |
| Multi-tenant, data in India | Built: Postgres RLS per tenant; hosting in AWS Mumbai is planned with production infra |
| Raw PII stays in client environment | Built: the agent sends counts only; canary check |
| Audit trail on every action | Built: hash-chained, append-only |
| Email / Slack / Teams alerts | Built: deadline reminders, new breaches, verified rights requests and the digest go to email and to Slack / Teams channels set in Settings ([D67](../plan/decision-log.md)) |
| Tasks and owners | Built: duty owners, rights tasks per system, breach checklist |
| DPDP + GDPR rulebook | Built: the duty map drives the assessment and evidence ([duty map](../architecture/dpdp-gdpr-duty-map.md)) |
| Optional AI assistant | Not built: deferred (DPO assistant); LLM calls stay opt-in |

## Consent Manager note
Under DPDP s.6(7)–(9) (section numbers unverified, needs legal check) a Data Principal may give or withdraw consent through a registered Consent Manager. The Rules leave the technical interface to the Board, and no interface is published yet. "Ready" could mean accepting consent events from a Consent Manager into the ledger with `source = 'consent_manager'`. That needs the interface spec and legal review, so it is logged as [open question 18](../plan/open-questions.md) rather than built.

Related: [Wireframe screens explained](wireframe-screens.md), [Modules and phases](modules-and-phases.md), [Build log: wireframe feature gaps](../build/2026-12-08-wireframe-gaps.md), [DPDP and GDPR duty map](../architecture/dpdp-gdpr-duty-map.md)
