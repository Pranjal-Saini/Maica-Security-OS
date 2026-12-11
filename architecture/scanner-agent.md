---
title: Scanner agent
date: 2026-12-06
tags: [security-os, architecture, agent, detection, security]
aliases: [Agent, Discover module, Findings contract]
---

# Scanner agent

The only part of Security OS that touches raw personal data. It runs inside the client network, reads samples from client systems, and sends **counts per location and category**, never values. As built in Week 2 (`agent/`); design principles from [Client integration](client-integration.md) and [Security controls and threat model](security-controls-and-threat-model.md).

## What it does
1. **Connect** to each source in its config file: Postgres or MySQL (SQLAlchemy), S3 (boto3) or a folder of files.
2. **Sample**: the first 200 non-null values of each text or integer column; the first 200 non-empty lines of each text file or S3 object (first 1 MB). System schemas are skipped. Database sessions are set to read-only on top of read-only credentials.
3. **Detect** with Presidio and spaCy (`en_core_web_sm`) plus Indian recognizers (below).
4. **Count**: a category is reported for a location when at least 5% of samples contain it.
5. **Redact** the location itself (a file name like `kyc_<Aadhaar>.txt` becomes `kyc_[IN_AADHAAR].txt`). Anything left that the control plane would refuse (10+ digits, a PAN shape, `@`) becomes `[REDACTED]`, so one odd table or file name can't get the whole scan rejected ([D56](../plan/decision-log.md)).
6. **Send** one signed payload per source. `--dry-run` prints the exact payload instead, so a client's security team can inspect what leaves.

## Detectors
| Code | What | How it's checked |
| --- | --- | --- |
| `IN_AADHAAR` | Aadhaar number | 12 digits, first digit 2 to 9, **Verhoeff checksum** |
| `IN_PAN` | PAN | `AAAAA9999A`, 4th character a valid holder type (P, C, H, F, A, T, B, L, J, G) |
| `IN_GSTIN` | GSTIN | Format, embedded PAN valid, **base-36 check character** |
| `IN_UPI` | UPI ID | `handle@psp` with no dot after the PSP (so email addresses don't match) |
| `IN_MOBILE` | Indian mobile | Optional +91 or 0, then 10 digits starting 6 to 9 |
| `EMAIL_ADDRESS`, `CREDIT_CARD`, `PERSON` | Presidio built-ins | Card numbers use Luhn; names use spaCy NER |

The checksums mean random 12-digit numbers (order ids, invoice numbers) mostly don't count as Aadhaar. Person-name detection with the small spaCy model is the weakest detector; the large model is a config change.

## Registration and authentication
1. A tenant Owner or DPO creates a **one-time registration token** (`POST /agents/tokens`). It's valid for 24 hours, shown once, and stored only as a SHA-256 hash.
2. The agent generates an **Ed25519 key pair** locally and registers with the token and its public key. The token is burned; reusing it gets 401.
3. Every later request is signed: `x-agent-id`, `x-timestamp`, `x-signature` = Ed25519 over `METHOD\nPATH\nTIMESTAMP\nbody`. The server rejects unknown or revoked agents, bad signatures and timestamps more than 5 minutes off. Replays inside the window are harmless because ingest is idempotent.
4. The tenant comes from the agent record, never from the payload. An Owner can revoke an agent (`POST /agents/{id}/revoke`).

This stands in for the mTLS client certificates in the threat model; see [Decision log](../plan/decision-log.md) D14.

## The findings contract (schema allowlist)
The ingest endpoint accepts exactly this shape. Anything else, including any extra field, gets 422.
```json
{"system": {"name": "CRM database", "kind": "database", "country": "IN", "connector": "postgres"},
 "findings": [{"location": "public.customers.pan", "category": "IN_PAN", "matches": 37, "sampled": 200}]}
```
- `connector` (optional, one of postgres, mysql, s3, files) says which connector found the system, for the connector catalogue ([D69](../plan/decision-log.md)). Agents older than this field leave it out.
- `category` must be one of the detector codes above; `matches ≤ sampled`; at most 5,000 findings per payload.
- **Defence in depth:** a `location` containing 10 or more digits in a row, a PAN shape, or `@` is refused even though the agent already redacts.

## What the control plane does with it
- The source becomes a connected system, identified by (agent, source name). `last_scan_at` is updated on every scan.
- Each detector code becomes a data category (reusing a manual category with the same name).
- A scan is the **full picture** for that system: findings no longer present are deleted, changed counts are updated, and unchanged rows are not touched. So the audit log records only real changes, such as "Aadhaar appeared in `hr.employees.notes` on 6 Dec".
- The [data map](compliance-graph-schema.md#data-map-and-ropa) compares discovered categories with declared processing activities.

## Find jobs (auto-find a person)
After a rights request is verified, the agent pulls jobs with `POST /agent/v1/jobs/claim` (signed, like scans), counts rows or lines where the email appears (exact, lowercased; in files and S3 the whole address must match, so `a@x.in` doesn't count `aa@x.in`) in the locations the job names. It also runs its detector over up to 20 of the person's rows or lines there and reports which kinds of data sit with them, as category codes only (for example `IN_PAN`). When a DPO added the requester's mobile number ([D74](../plan/decision-log.md)), the job also carries `phone`, and each location says whether to match the email or the phone (`kind`). A phone matches on its 10 digits, with or without a 0 or 91 prefix and spaces or dashes; in SQL by comparing the digits only. It posts `{matches: [{source, location, kind, count, categories}], error}` to `/agent/v1/jobs/{id}/result`. Table and column names are checked against the live schema before any query; file paths must stay under the source root. Errors carry the exception type only. A long-running agent (`scan --every`) polls for jobs at least every minute; `python -m sos_agent jobs --config agent.toml` runs pending jobs once. See [D70](../plan/decision-log.md).

## Erasing a person's records (opt-in)
The agent is read-only, with one exception ([D72](../plan/decision-log.md)): it can delete a person's records for an erasure request. This happens only if the client turns it on for a database source in `agent.toml`:
```toml
actions = ["erase"]
write_dsn = "${CRM_WRITE_DSN}"   # a separate login that is allowed to delete; scanning still uses the read-only one
```
How it runs:
1. The search finds the person, for example "2 records in crm.customers.email".
2. A DPO or Owner clicks *Approve erasure* on the case.
3. The agent picks up an erase job listing each place and how many records the search found there.
4. For each place, in its own database transaction, it counts again. It deletes only if the number is the same and no more than 100. Otherwise it touches nothing.
5. It reports how many records it deleted. The task closes itself if everything matched.

At each scan the agent tells us whether erasure is switched on (`erase_enabled`, yes or no). The write login never leaves the client's network.

**When a row can't be deleted** because other records point at it (an order pointing at a customer), the agent blanks the personal columns of that row instead. "Personal columns" means the columns of that table where the scan found personal data; the job lists them. It only does this if every one of those columns, including the one that matched, is allowed to be empty. Otherwise it changes nothing. The task stays open so a person can check the rest of the row ([D75](../plan/decision-log.md)).

**Files and S3** can be erased too. The agent removes the person's lines and writes the rest back, keeping no copy. Switch it on with `actions = ["erase"]` and a folder the agent can write (files), or `write_profile = "<AWS profile>"` with a separate profile allowed to write (S3). If the S3 bucket keeps old versions, the client must delete those too.

## Correcting a person's details (opt-in)
For a correction request, the person types their right name, email or mobile number on the request form, and a DPO approves ([D78](../plan/decision-log.md)). The agent then changes the detail, but only on a database where the client turned it on:
```toml
actions = ["correct"]            # or ["erase", "correct"]
write_dsn = "${CRM_WRITE_DSN}"   # the same separate login used for erasure
# and export_dir at the top level: the receipt goes there
```
How it runs:
1. The search finds the person, for example in `crm.customers`.
2. The case shows the plan: which column changes in which table. The column is the one where the scan found that kind of data (for a name, the column with person names). If a table has two (first and last name), that system is left for a person.
3. A DPO clicks *Approve correction*. The agent gets a `correct` job with the new values and the column per table.
4. For each table, in one transaction, it counts again (same number, at most 100), reads the old values, changes them, and saves a receipt `correction-<job id>.json` in `export_dir` with the old and new values and each row's key. The receipt is saved before the change is committed. If it can't be saved, nothing changes.
5. Only the counts and the receipt's fingerprint come back. The task closes itself when the counts match.

At each scan the agent tells us whether correction is switched on (`correct_enabled`, yes or no). Files and S3 can't be corrected yet.

## Copies for access requests
For an access request, a DPO or Owner clicks *Prepare copy* ([D73](../plan/decision-log.md)). The agent gets an `export` job for the places where the search found the person. It reads the whole matching rows (database) or lines (files, S3) with the read-only login and writes them to one file in a folder on the client's own server:
```toml
export_dir = "/srv/sos-exports"   # top level of agent.toml; staff send the file from here to the person
```
The file is `access-<job id>.json`, readable only by the agent's user. Only the counts per place, the file's SHA-256 and its size come back. Without `export_dir` the job fails with that reason and the task stays open; more than 1,000 records in one place is left for a person.

## Running it
See [Dev setup](../build/dev-setup.md#scanner-agent). In production it ships as a Docker image (`agent/Dockerfile`): non-root (uid 10001), read-only filesystem, a state volume for the key, credentials passed as `${ENV}` references in the config, and a scan every 24 hours by default. The Integrations screen prints the `docker run` command and a starter `agent.toml` next to each new registration token; the image was checked running read-only as uid 10001 against a mounted folder.

## Not yet
PDFs and Office files (Apache Tika), images, audio and video (Phase 2), MongoDB and SharePoint connectors, pulling scan jobs from the control plane (find, erase, export and correct jobs exist), random sampling, Cosign-signed images, and key storage in an OS keyring or Vault.

Related: [Compliance graph schema](compliance-graph-schema.md), [PII detection at scale](../research/pii-detection-at-scale.md), [Open-source repos to study](../research/open-source-repos.md), [Build log: Week 2 data map](../build/2026-12-06-week2-data-map.md)
