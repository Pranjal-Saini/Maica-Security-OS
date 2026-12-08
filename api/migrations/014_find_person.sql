-- Auto-find a person's data for a rights request (wireframe: Rights requests). The agent receives the
-- requester's email over its signed channel, searches only the locations where it found email
-- addresses, and returns counts per location. The email is wiped from the job when it finishes.
create table find_jobs (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  case_id uuid not null,
  agent_id uuid not null,
  identifier_enc bytea,            -- the requester's email; null once the job is done or expired
  locations jsonb not null,        -- [{"source": ..., "location": ...}] from the agent's own findings
  status text not null default 'pending' check (status in ('pending', 'claimed', 'done', 'expired')),
  error text check (length(error) <= 200),
  created_at timestamptz not null default now(),
  claimed_at timestamptz,
  done_at timestamptz,
  expires_at timestamptz not null default now() + interval '7 days',
  check (status in ('pending', 'claimed') or identifier_enc is null),
  foreign key (tenant_id, case_id) references cases (tenant_id, id) on delete cascade,
  foreign key (tenant_id, agent_id) references agents (tenant_id, id),
  unique (tenant_id, id)
);
create index on find_jobs (agent_id) where status in ('pending', 'claimed');

create table case_matches (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  case_id uuid not null,
  job_id uuid not null,
  system_id uuid not null,
  location text not null check (length(location) between 1 and 500),
  matches int not null check (matches between 0 and 100000000),
  found_at timestamptz not null default now(),
  foreign key (tenant_id, case_id) references cases (tenant_id, id) on delete cascade,
  foreign key (tenant_id, job_id) references find_jobs (tenant_id, id) on delete cascade,
  foreign key (tenant_id, system_id) references systems (tenant_id, id) on delete cascade
);

do $$
declare t text;
begin
  foreach t in array array['find_jobs', 'case_matches'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy tenant_isolation on %I using (tenant_id = current_tenant())
                    with check (tenant_id = current_tenant())', t);
    execute format('create trigger audit after insert or update or delete on %I
                    for each row execute function audit_write()', t);
  end loop;
end $$;
grant select, insert, update on find_jobs to sos_app;
grant select, insert on case_matches to sos_app;
