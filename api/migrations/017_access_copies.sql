-- Access copies (D73). For an access request a DPO asks the agent for a copy: it writes the person's
-- records to a file in the client's own export folder and returns only counts, the file's SHA-256 and
-- its size. The file name is fixed (access-<job id>.json), so it carries no personal data.
alter table find_jobs drop constraint find_jobs_action_check;
alter table find_jobs add constraint find_jobs_action_check check (action in ('find', 'erase', 'export'));
alter table find_jobs add column file_sha256 text check (file_sha256 ~ '^[0-9a-f]{64}$');
alter table find_jobs add column file_bytes bigint check (file_bytes between 1 and 10000000000);
alter table find_jobs add check (action = 'export' or (file_sha256 is null and file_bytes is null));
