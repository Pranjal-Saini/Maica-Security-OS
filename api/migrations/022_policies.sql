-- Policy library and staff acknowledgement (D77). A policy is written and published by a DPO or
-- Owner; once published it never changes (a change is a new version). Staff get a one-time link by
-- email and confirm they have read it. Each confirmation is kept as evidence.
create table policies (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  title text not null check (length(title) between 1 and 200),
  body text not null check (length(body) between 1 and 100000),
  version int not null default 1 check (version >= 1),
  replaces uuid,                   -- the earlier version this one updates
  status text not null default 'draft' check (status in ('draft', 'published', 'retired')),
  published_at timestamptz,
  created_by text not null default current_setting('app.actor', true),
  created_at timestamptz not null default now(),
  check ((status = 'draft') = (published_at is null)),
  foreign key (tenant_id, replaces) references policies (tenant_id, id),
  unique (tenant_id, id)
);

create table policy_acks (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  policy_id uuid not null,
  email_enc bytea not null,         -- the staff member's email, field-encrypted
  email_hash bytea not null,        -- keyed hash, so the same person isn't asked twice
  token_hash bytea not null unique, -- only the hash of the link's secret is stored
  sent_at timestamptz not null default now(),
  acknowledged_at timestamptz,
  foreign key (tenant_id, policy_id) references policies (tenant_id, id),
  unique (policy_id, email_hash)
);

do $$
declare t text;
begin
  foreach t in array array['policies', 'policy_acks'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy tenant_isolation on %I using (tenant_id = current_tenant())
                    with check (tenant_id = current_tenant())', t);
    execute format('create trigger audit after insert or update or delete on %I
                    for each row execute function audit_write()', t);
  end loop;
end $$;
grant select, insert, update on policies to sos_app;
grant select, insert, update (acknowledged_at) on policy_acks to sos_app;

-- The acknowledgement link carries no tenant, so finding it must look across tenants: one row, by hash.
create function policy_ack_lookup(p_hash bytea) returns table (tenant_id uuid, ack_id uuid)
language sql stable security definer set search_path = public as $$
  select a.tenant_id, a.id from policy_acks a where a.token_hash = p_hash
$$;
revoke execute on function policy_ack_lookup(bytea) from public;
grant execute on function policy_ack_lookup(bytea) to sos_app;
