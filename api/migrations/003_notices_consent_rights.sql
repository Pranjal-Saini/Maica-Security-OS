-- Week 3: notices, consent collection sites, consent ledger, webhooks + outbox, rights and grievance cases.
-- Personal data (principal ids, requester emails, request details, outbox payloads) is stored
-- AES-GCM encrypted with a per-tenant key (app/crypto.py); *_hash columns are HMAC lookup keys.

create function append_only() returns trigger language plpgsql as $$
begin
  raise exception '% is append-only', tg_table_name;
end $$;

-- One row per notice version; all languages in one jsonb ({"en": {"title", "body"}, "hi": {...}}).
create table notices (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  version int not null check (version > 0),
  content jsonb not null check (jsonb_typeof(content) = 'object' and content ? 'en'),
  created_by text not null,
  created_at timestamptz not null default now(),
  published_at timestamptz,
  unique (tenant_id, version),
  unique (tenant_id, id)
);

create function notice_immutable() returns trigger language plpgsql as $$
begin
  if old.published_at is not null then
    raise exception 'published notices cannot be changed; create a new version' using errcode = '23514';
  end if;
  return case when tg_op = 'DELETE' then old else new end;
end $$;
create trigger notice_immutable before update or delete on notices
  for each row execute function notice_immutable();

-- A consent collection point (website or app). id is the public site key used by the SDK and portal.
create table sites (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  name text not null check (name <> ''),
  allowed_origins text[] not null default '{}',
  secret_enc bytea not null,  -- signs principal tokens; encrypted, shown to the client once
  created_at timestamptz not null default now(),
  unique (tenant_id, id)
);

-- Consent ledger: append-only events; current state = latest event per principal and purpose.
create table consents (
  id bigint generated always as identity primary key,
  tenant_id uuid not null default current_tenant() references tenants(id),
  principal_hash bytea not null,
  principal_enc bytea not null,
  purpose_id uuid not null,
  granted boolean not null,
  notice_id uuid not null,   -- which notice version the person saw (DPDP s.5 proof)
  language text not null,
  site_id uuid,
  source text not null check (source in ('banner', 'portal', 'api')),
  at timestamptz not null default now(),
  foreign key (tenant_id, purpose_id) references purposes (tenant_id, id),
  foreign key (tenant_id, notice_id) references notices (tenant_id, id),
  foreign key (tenant_id, site_id) references sites (tenant_id, id)
);
create index on consents (tenant_id, principal_hash, purpose_id, id desc);
create trigger consents_append_only before update or delete on consents
  for each row execute function append_only();
create trigger consents_no_truncate before truncate on consents
  for each statement execute function append_only();

create table webhooks (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  url text not null check (url ~ '^https?://' and length(url) <= 2000),
  events text[] not null check (cardinality(events) > 0 and events <@ array['consent.granted', 'consent.withdrawn',
    'rights_request.verified', 'rights_request.completed']),
  secret_enc bytea not null,
  created_at timestamptz not null default now(),
  unique (tenant_id, id)
);

-- Transactional outbox for webhooks and emails, drained by `python -m app.outbox`.
create table outbox (
  id bigint generated always as identity primary key,
  tenant_id uuid not null default current_tenant() references tenants(id),
  kind text not null check (kind in ('webhook', 'email')),
  webhook_id uuid,
  payload_enc bytea not null,
  attempts int not null default 0,
  next_at timestamptz not null default now(),
  done_at timestamptz,
  last_error text,
  created_at timestamptz not null default now(),
  foreign key (tenant_id, webhook_id) references webhooks (tenant_id, id) on delete cascade
);
create index on outbox (next_at) where done_at is null;

-- Rights requests and grievances.
create table cases (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  kind text not null check (kind in ('access', 'correction', 'erasure', 'nomination', 'grievance')),
  status text not null default 'unverified' check (status in ('unverified', 'open', 'completed', 'rejected')),
  requester_hash bytea not null,
  requester_enc bytea not null,
  details_enc bytea,
  site_id uuid,
  code_hash bytea,
  code_expires_at timestamptz,
  code_attempts int not null default 0,
  status_token_hash bytea not null,
  verified_at timestamptz,
  due_at timestamptz,
  closed_at timestamptz,
  response_enc bytea,
  created_at timestamptz not null default now(),
  foreign key (tenant_id, site_id) references sites (tenant_id, id),
  unique (tenant_id, id)
);

create table case_tasks (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  case_id uuid not null,
  system_id uuid not null,
  status text not null default 'open' check (status in ('open', 'done', 'not_found')),
  note text,
  done_by text,
  done_at timestamptz,
  created_at timestamptz not null default now(),
  foreign key (tenant_id, case_id) references cases (tenant_id, id) on delete cascade,
  foreign key (tenant_id, system_id) references systems (tenant_id, id),
  unique (case_id, system_id)
);

do $$
declare t text;
begin
  foreach t in array array['notices', 'sites', 'consents', 'webhooks', 'outbox', 'cases', 'case_tasks'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy tenant_isolation on %I using (tenant_id = current_tenant())
                    with check (tenant_id = current_tenant())', t);
  end loop;
  -- consents (the ledger is its own evidence, and high volume) and outbox (transport) are not audited.
  foreach t in array array['notices', 'sites', 'webhooks', 'cases', 'case_tasks'] loop
    execute format('create trigger audit after insert or update or delete on %I
                    for each row execute function audit_write()', t);
  end loop;
end $$;

grant select, insert, update on notices to sos_app;
grant select, insert on sites, consents, outbox to sos_app;
grant select, insert, delete on webhooks to sos_app;
grant select, insert, update on cases, case_tasks to sos_app;

-- Public endpoints know only the site key; this returns the tenant and what the request needs.
create function site_lookup(p_site uuid) returns table (tenant_id uuid, allowed_origins text[], secret_enc bytea)
language sql stable security definer set search_path = public as $$
  select s.tenant_id, s.allowed_origins, s.secret_enc from sites s where s.id = p_site
$$;
revoke execute on function site_lookup(uuid) from public;
grant execute on function site_lookup(uuid) to sos_app;
