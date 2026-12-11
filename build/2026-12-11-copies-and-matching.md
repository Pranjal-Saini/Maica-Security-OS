---
title: "Build log: test account, access copies and better matching, 11 Dec 2026"
date: 2026-12-11
tags: [security-os, build, rights, scanner-agent]
aliases: [Access copies build, Phone matching build]
---

# Build log: test account, access copies and better matching, 11 Dec 2026

The first three items on the [to-do list](../plan/todo.md). Decisions: [D73](../plan/decision-log.md) (access copies) and [D74](../plan/decision-log.md) (phone matching). Migrations 017 to 019.

## 1. A separate account for automated tests
**The problem.** Browser tests and the canary wrote made-up rows ("Payroll SaaS…", "Ledger…", "Find e2e CRM…") into the demo account. Every real rights request there then got dozens of fake tasks.

**What changed:**
- The dev sign-in setup has two new users, `owner@e2e.test` and `auditor@e2e.test`, in their own tenant (`…00e2`). The browser tests and the canary sign in as them.
- CI and [Dev setup](dev-setup.md) create that tenant. After pulling, run `docker compose up -d --force-recreate keycloak` to load the new users.
- New command: `python -m app.cli purge-tenant-data <tenant id> --yes`. It deletes all of one tenant's rows, children before parents. It keeps the tenant itself and its audit log, which records each delete.

**Not done yet:** clearing the demo account. On 11 Dec it held 36 systems (31 of them test leftovers), 23 breaches and 49 tasks. A purge also removes its assessment, notices, sites, settings and agents, so it waits for Pranjal's go-ahead.

## 2. Copies of a person's data for access requests
**The problem.** For an access request, staff collected the person's records by hand.

**What changes for the user:**
1. The agent's search finds the person, as before.
2. A DPO or Owner clicks *Prepare copy*.
3. The agent reads the person's whole rows (or lines, in files and S3) and writes them to `access-<job id>.json` in a folder on the client's own server (`export_dir` in `agent.toml`).
4. Only the counts, the file's SHA-256 fingerprint and its size come back to us. The task closes itself when the counts match the search.
5. Staff check the file and send it to the person. The drafted reply already says "your records are included in the copy we are sending you".

No switch is needed beyond `export_dir`, because the agent only reads. More than 1,000 records in one place is left for a person. The Integrations screen's starter `agent.toml` mentions `export_dir` and the Docker folder mount it needs.

## 3. More accurate matching
- **Whole email in files and S3.** `a@x.in` no longer counts `aa@x.in`, `first.a@x.in` or `a@x.in.co`. Databases already compared whole values.
- **Which kinds of data sit with the person.** The agent runs its detector over up to 20 of the person's own rows or lines and returns category codes only. The task reads, for example, "Found 2 records … Data held with them: Mobile number, PAN."
- **Matching by mobile number.** An Owner or DPO clicks *Match by phone too* and enters the number after checking the person's identity. The email code doesn't prove the phone, and a phone typed into the public form would let anyone get another person's records. Searches then also cover places where the agent found mobile numbers. A phone matches on its 10 digits, with or without a 0 or 91 prefix and spaces or dashes. Works in Postgres, MySQL, files and S3, for search, erasure and copies.

**Fixed on the way:** master-key rotation did not re-encrypt the email held on pending search jobs (`find_jobs.identifier_enc`, since D70). After a rotation, those jobs would have failed. It's covered now, along with the new phone columns, and a test fails if any `*_enc` column is ever left out.

## Checked
- **API tests:** 92 of 92 pass, 7 more than before:
  - the purge clears one tenant, keeps the other and the audit chain valid;
  - the access-copy round trip, with roles, tenants and the strict file contract;
  - a copy without a file, or with short counts, leaves the task open;
  - category codes only, never values;
  - phone added only by an Owner or DPO, searched by kind, masked for Analysts and wiped from jobs;
  - rotation covers every encrypted column.
- **Agent tests:** 19 of 19 pass, 4 more than before:
  - the copy is written locally, and only counts and a hash are returned;
  - copying needs an `export_dir` and skips wide matches;
  - the kinds of data found with the person;
  - phone matching in SQL and files, including erasure by phone.

  Phone matching was also run once against the real MySQL.
- **Mutation checks** (break a rule on purpose and confirm a test fails). Each of these made a test fail:
  - the purge's delete order or its tenant filter;
  - the copy's "file required" rule;
  - the access-only rule;
  - whole-email matching;
  - searching phone places without a phone;
  - wiping the phone from finished jobs.

  One mutant survived: removing the API's "only copies carry a file" check. The database's own check constraint still refuses it, so both layers would have to break.
- **Real run on the dev stack:**
  1. A throwaway database held 2 records for the requester and 40 for other people.
  2. The real agent found 2. After *Prepare copy* it wrote both rows to the export folder, the hash we stored matched the file, and the task closed itself.
  3. None of the requester's email, name or city appeared in our database dump or API log.
- **Browser tests:** 8 of 8 pass, now in the e2e account.

**Not run:** the canary. It covers scans only, and the scan payload didn't change. Job results gained only allowlisted fields (category codes, `kind`, a hash and a size).

Related: [To-do list](../plan/todo.md), [Scanner agent](../architecture/scanner-agent.md), [Consent and rights](../architecture/consent-and-rights.md), [Build log: rights requests that run themselves](2026-12-11-automatic-rights.md), [Dev setup](dev-setup.md)
