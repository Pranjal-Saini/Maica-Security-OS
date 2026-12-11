-- Automatic rights requests (D72). Find results now close tasks on their own, and an erasure request can
-- be carried out by the agent: only where the client has switched erasure on for that source (by giving
-- the agent a separate write login, which never leaves their network), and only after a DPO approves.

-- Which kind of job: 'find' counts the person's records, 'erase' deletes them.
alter table find_jobs add column action text not null default 'find' check (action in ('find', 'erase'));

-- The agent says, at each scan, whether erasure is switched on for the source. Yes/no only.
alter table systems add column erase_enabled boolean not null default false;

-- Set when every task on the case is closed, so the DPO knows it is ready to review and send.
alter table cases add column ready_at timestamptz;
