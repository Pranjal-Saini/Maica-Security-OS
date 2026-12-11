-- Correction requests by the agent (D78, open question 21). The person says on the request form which
-- detail is wrong (name, email address or mobile number) and types the right value. A DPO approves; then
-- the agent changes that detail where the search found the person, on databases where the client switched
-- correction on. The agent keeps a receipt with the old values on the client's server; only its
-- fingerprint comes here.
alter table cases add column corrections_enc bytea;          -- {"PERSON": "...", ...}, encrypted
alter table cases add constraint cases_corrections_kind check (kind = 'correction' or corrections_enc is null);
alter table find_jobs add column changes_enc bytea;          -- the new values, wiped when the job ends
alter table find_jobs add constraint find_jobs_changes_wiped check (status in ('pending', 'claimed') or changes_enc is null);
alter table find_jobs drop constraint find_jobs_action_check;
alter table find_jobs add constraint find_jobs_action_check check (action in ('find', 'erase', 'export', 'correct'));
alter table find_jobs drop constraint find_jobs_check1;      -- from 017: only an access copy had a file
alter table find_jobs add constraint find_jobs_file_check
  check (action in ('export', 'correct') or (file_sha256 is null and file_bytes is null));
alter table systems add column correct_enabled boolean not null default false;
