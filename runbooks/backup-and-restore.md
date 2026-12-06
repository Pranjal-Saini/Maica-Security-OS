---
title: "Runbook: backup and restore"
date: 2026-12-06
tags: [security-os, runbook, backup, ops]
aliases: [Restore drill, Backups]
---

# Runbook: backup and restore

The compliance graph in Postgres is the only state that matters; everything else can be rebuilt. The audit chain makes a bad restore detectable, because a missing or altered row breaks the hashes.

## Backups
- **Production (planned, AWS Mumbai):** RDS automated backups with point-in-time recovery, encrypted with KMS, plus a nightly logical dump (`pg_dump -Fc`) to an S3 bucket with object lock. Not built yet; see the Terraform item in the [V1 build plan](../plan/v1-build-plan.md).
- **Dev:** `docker compose exec -T postgres pg_dump -U sos_owner -Fc securityos > backup.dump`.
- **Keys:** a dump without `SOS_MASTER_KEY` can't decrypt consent ids, requester identities or secrets. Back the key up separately (KMS in production, a password manager in dev). Losing it loses that data; leaking it alongside a dump exposes it.

## Restore
1. Create an empty database and restore into it, never over the live one: `createdb NEW && pg_restore -d NEW --exit-on-error backup.dump`.
2. The roles are cluster-wide and not in the dump. On a new cluster, create the owner role first, then run `python -m app.cli migrate` against an empty database once; it creates `sos_app`.
3. Verify: run the drill checks below against the restored database. Then point `SOS_APP_DSN` at it and check `GET /audit/verify` for each tenant.
4. Start the API and the outbox worker with the same `SOS_MASTER_KEY`.

## Restore drill
`bash dev/restore-drill.sh [db]` dumps the database, restores it into a fresh one, compares row counts table by table, verifies every tenant's audit chain and head hash, and drops the copy. It exits non-zero on any mismatch.

| Date | Database | Tables | Audit entries | Result | Time |
| --- | --- | --- | --- | --- | --- |
| 6 Dec 2026 | dev `securityos` | 22, all match | 41, chain ok, same head | passed | 7 s |

Run it monthly and after every migration. Record each run in the table above.

Related: [Compliance graph schema](../architecture/compliance-graph-schema.md), [Breach response runbook](breach-response.md), [Dev setup](../build/dev-setup.md)
