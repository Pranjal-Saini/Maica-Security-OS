---
title: Client integration
date: 2026-11-23
tags: [security-os, architecture, integration]
---

# Client integration

The platform meets each kind of client system where it already is. V1 covers the connections a DPDP readiness project needs first.

| Client system                                               | How we connect                                                                                                  | What flows                                                        | When                              |
| ----------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- | --------------------------------- |
| Internal databases and file shares                          | Scanner agent (Docker or Kubernetes) inside the client network, read-only credentials, outbound-only connection | Findings to us; erasure and masking jobs run locally              | V1                                |
| SaaS apps (Salesforce, Zoho, HubSpot, Freshworks, HRMS)     | OAuth connectors from our cloud with scoped access                                                              | Data inventory, rights-request lookups and deletions              | V1: two or three picked by pilots |
| Websites and mobile apps                                    | Consent SDK and banner, hosted notice and rights portal                                                         | Consent events, notice versions shown, incoming requests          | V1 web; mobile SDKs in Phase 3    |
| Client's own code and workflows                             | REST API, webhooks, event subscriptions                                                                         | Any of the above, automated by the client                         | V1                                |
| Ticketing and chat (Jira, ServiceNow, Slack, Teams)         | Webhooks in V1, native apps later                                                                               | Rights tasks, breach alerts, approvals                            | V1 webhooks, Phase 2 apps         |
| Identity provider (Okta, Entra ID, Google Workspace)        | Admin APIs and SCIM                                                                                             | Who can access systems holding personal data; joiners and leavers | Phase 2                           |
| Cloud accounts (AWS, Azure, GCP)                            | Read-only cross-account role                                                                                    | Storage inventory, encryption status, public exposure, regions    | Phase 2                           |
| Logs and SIEM (CloudTrail, DB audit logs, Splunk, Sentinel) | Log forwarding or API pull; alerts pushed back                                                                  | Access events on personal data stores                             | Phase 2 to 3                      |
| Registered Consent Managers                                 | Their consent API                                                                                               | Consent artefacts kept in sync                                    | Phase 2                           |

The agent install and connector list as drawn on the Integrations screen are in [Wireframe screens explained](../product/wireframe-screens.md#integrations-screen-detail).

Related: [Architecture overview](architecture-overview.md), [Security controls and threat model](security-controls-and-threat-model.md)
