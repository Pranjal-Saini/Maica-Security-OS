-- Week 1: tenants, core compliance graph, hash-chained audit log, readiness assessments.
-- Runs as the owner role. The API connects as sos_app (created by app.cli migrate), which
-- is not the table owner, so RLS always applies to it.

-- Tenant comes from the token via a transaction-local setting, never from the request body.
create function current_tenant() returns uuid language sql stable as $$
  select nullif(current_setting('app.tenant_id', true), '')::uuid
$$;

create table tenants (
  id uuid primary key default gen_random_uuid(),
  name text not null check (name <> ''),
  created_at timestamptz not null default now()
);

-- Compliance graph. Every row carries tenant_id (filled from the session), and
-- (tenant_id, id) is unique so edges can use composite FKs: a row can never point at
-- another tenant's row, even though FK checks bypass RLS.
create table systems (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  name text not null check (name <> ''),
  kind text not null check (kind in ('database', 'saas', 'file_store', 'website', 'app', 'other')),
  owner_email text,
  country text check (country ~ '^[A-Z]{2}$'),   -- ISO 3166 alpha-2, for cross-border flags
  connected boolean not null default false,      -- false = manual inventory entry
  created_at timestamptz not null default now(),
  unique (tenant_id, id)
);

create table data_categories (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  name text not null check (name <> ''),          -- e.g. Aadhaar, PAN, UPI ID, phone
  sensitivity text not null default 'medium' check (sensitivity in ('low', 'medium', 'high')),
  children boolean not null default false,        -- DPDP s.9
  created_at timestamptz not null default now(),
  unique (tenant_id, id),
  unique (tenant_id, name)
);

create table purposes (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  name text not null check (name <> ''),
  description text,
  -- DPDP: consent, legitimate_use. GDPR adds the other four.
  legal_basis text not null check (legal_basis in ('consent', 'legitimate_use', 'contract',
    'legal_obligation', 'vital_interests', 'public_task', 'legitimate_interests')),
  created_at timestamptz not null default now(),
  unique (tenant_id, id),
  unique (tenant_id, name)
);

create table processors (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  name text not null check (name <> ''),
  country text check (country ~ '^[A-Z]{2}$'),
  contract_signed boolean not null default false,  -- DPDP s.8(2)
  created_at timestamptz not null default now(),
  unique (tenant_id, id)
);

-- The edges: this system holds this data category for this purpose (optionally shared with a processor).
create table processing_activities (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  system_id uuid not null,
  data_category_id uuid not null,
  purpose_id uuid not null,
  processor_id uuid,
  retention_days int check (retention_days > 0),
  created_at timestamptz not null default now(),
  foreign key (tenant_id, system_id) references systems (tenant_id, id),
  foreign key (tenant_id, data_category_id) references data_categories (tenant_id, id),
  foreign key (tenant_id, purpose_id) references purposes (tenant_id, id),
  foreign key (tenant_id, processor_id) references processors (tenant_id, id),
  unique (tenant_id, system_id, data_category_id, purpose_id)
);

create table assessments (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  answers jsonb not null,
  score int not null check (score between 0 and 100),
  created_by text not null,
  created_at timestamptz not null default now()
);

-- Audit log: append-only, one hash chain per tenant. hash = sha256(prev_hash || entry).
-- entry is stored as the exact text that was hashed, so anyone can re-verify it.
-- It holds the full new row, so it doubles as row version history.
create table audit_log (
  id bigint generated always as identity primary key,
  tenant_id uuid not null references tenants(id),
  at timestamptz not null default now(),
  entry text not null,
  prev_hash bytea,
  hash bytea not null
);
create index on audit_log (tenant_id, id);

create function audit_write() returns trigger language plpgsql security definer
set search_path = public as $$
declare
  r jsonb := to_jsonb(case when tg_op = 'DELETE' then old else new end);
  t uuid := coalesce((r->>'tenant_id')::uuid, (r->>'id')::uuid);  -- tenants rows: id is the tenant
  prev bytea;
  e text;
begin
  -- Serialise writers per tenant so the chain never forks. Needs READ COMMITTED (the default).
  perform pg_advisory_xact_lock(hashtextextended(t::text, 0));
  select hash into prev from audit_log where tenant_id = t order by id desc limit 1;
  e := jsonb_build_object(
    'at', now(), 'op', tg_op, 'table', tg_table_name, 'row', r,
    'actor', current_setting('app.actor', true), 'ip', current_setting('app.ip', true))::text;
  insert into audit_log (tenant_id, entry, prev_hash, hash)
  values (t, e, prev, sha256(coalesce(prev, ''::bytea) || convert_to(e, 'UTF8')));
  return null;
end $$;

create function audit_immutable() returns trigger language plpgsql as $$
begin
  raise exception 'audit_log is append-only';
end $$;
create trigger audit_log_immutable before update or delete on audit_log
  for each row execute function audit_immutable();
create trigger audit_log_no_truncate before truncate on audit_log
  for each statement execute function audit_immutable();

-- RLS, audit trigger and grants for every tenant table.
do $$
declare t text;
begin
  foreach t in array array['systems', 'data_categories', 'purposes', 'processors',
                           'processing_activities', 'assessments'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy tenant_isolation on %I using (tenant_id = current_tenant())
                    with check (tenant_id = current_tenant())', t);
    execute format('create trigger audit after insert or update or delete on %I
                    for each row execute function audit_write()', t);
  end loop;
end $$;

alter table tenants enable row level security;
create policy tenant_isolation on tenants using (id = current_tenant());
create trigger audit after insert or update or delete on tenants
  for each row execute function audit_write();

alter table audit_log enable row level security;
create policy tenant_isolation on audit_log using (tenant_id = current_tenant());

grant select, insert, update, delete on systems, data_categories, purposes, processors,
  processing_activities to sos_app;
grant select, insert on assessments to sos_app;
grant select on tenants, audit_log to sos_app;  -- audit rows are written only by the trigger
