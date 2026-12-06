-- Week 2: scanner agents, one-time registration tokens, discovered findings, audit events.

-- Audit chain refactor: one appender used by the trigger and by log_event() for non-write
-- events (exports). Entry shape is unchanged, so existing chains still verify.
create function audit_append(t uuid, op text, tbl text, r jsonb) returns void
language plpgsql security definer set search_path = public as $$
declare prev bytea; e text;
begin
  perform pg_advisory_xact_lock(hashtextextended(t::text, 0));
  select hash into prev from audit_log where tenant_id = t order by id desc limit 1;
  e := jsonb_build_object(
    'at', now(), 'op', op, 'table', tbl, 'row', r,
    'actor', current_setting('app.actor', true), 'ip', current_setting('app.ip', true))::text;
  insert into audit_log (tenant_id, entry, prev_hash, hash)
  values (t, e, prev, sha256(coalesce(prev, ''::bytea) || convert_to(e, 'UTF8')));
end $$;
revoke execute on function audit_append(uuid, text, text, jsonb) from public;

create or replace function audit_write() returns trigger language plpgsql security definer
set search_path = public as $$
declare r jsonb := to_jsonb(case when tg_op = 'DELETE' then old else new end);
begin
  perform audit_append(coalesce((r->>'tenant_id')::uuid, (r->>'id')::uuid), tg_op, tg_table_name, r);
  return null;
end $$;

-- Callable by the API, always into the caller's own tenant chain.
create function log_event(op text, detail jsonb) returns void
language plpgsql security definer set search_path = public as $$
begin
  if current_tenant() is null then raise exception 'no tenant in session'; end if;
  perform audit_append(current_tenant(), op, null, detail);
end $$;
revoke execute on function log_event(text, jsonb) from public;
grant execute on function log_event(text, jsonb) to sos_app;

-- Agents authenticate with an Ed25519 key generated on the agent; we store only the public key.
create table agents (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  name text not null check (name <> ''),
  public_key bytea not null check (length(public_key) = 32),
  created_at timestamptz not null default now(),
  last_seen_at timestamptz,
  revoked_at timestamptz,
  unique (tenant_id, id)
);

create table agent_tokens (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  token_hash bytea not null unique,   -- sha256 of the token; the token itself is shown once
  created_by text not null,
  expires_at timestamptz not null,
  used_at timestamptz
);

-- A discovered system is identified by (agent, source name); manual systems leave these null.
alter table systems add column agent_id uuid, add column source text, add column last_scan_at timestamptz,
  add foreign key (tenant_id, agent_id) references agents (tenant_id, id),
  add unique (tenant_id, agent_id, source);

alter table data_categories add column code text, add unique (tenant_id, code);  -- detector code, e.g. IN_PAN

create table findings (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  system_id uuid not null,
  data_category_id uuid not null,
  location text not null check (length(location) between 1 and 500),  -- schema.table.column or file path
  matches int not null check (matches > 0),
  sampled int not null check (sampled >= matches),
  first_seen timestamptz not null default now(),
  foreign key (tenant_id, system_id) references systems (tenant_id, id) on delete cascade,
  foreign key (tenant_id, data_category_id) references data_categories (tenant_id, id),
  unique (tenant_id, system_id, location, data_category_id)
);

do $$
declare t text;
begin
  foreach t in array array['agents', 'agent_tokens', 'findings'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy tenant_isolation on %I using (tenant_id = current_tenant())
                    with check (tenant_id = current_tenant())', t);
  end loop;
  foreach t in array array['agent_tokens', 'findings'] loop
    execute format('create trigger audit after insert or update or delete on %I
                    for each row execute function audit_write()', t);
  end loop;
end $$;
-- Heartbeats (last_seen_at) are not compliance events; everything else on agents is audited.
create trigger audit after insert or delete or update of name, public_key, revoked_at on agents
  for each row execute function audit_write();

grant select, insert, update, delete on findings to sos_app;
grant select, update (revoked_at, last_seen_at) on agents to sos_app;
grant select, insert on agent_tokens to sos_app;

-- Pre-auth lookups. The caller has no tenant yet, so these run as owner and reveal only what
-- the step needs.
create function agent_register(p_token_hash bytea, p_name text, p_public_key bytea)
returns table (agent_id uuid, tenant_id uuid)
language plpgsql security definer set search_path = public as $$
declare t uuid; a uuid;
begin
  update agent_tokens k set used_at = now()
   where k.token_hash = p_token_hash and k.used_at is null and k.expires_at > now()
  returning k.tenant_id into t;
  if t is null then
    raise exception 'invalid or used registration token' using errcode = '28000';
  end if;
  perform set_config('app.tenant_id', t::text, true);
  perform set_config('app.actor', 'agent-registration', true);
  insert into agents (tenant_id, name, public_key) values (t, p_name, p_public_key) returning id into a;
  return query select a, t;
end $$;

-- Read-only: the heartbeat is written only after the signature checks out.
create function agent_auth(p_agent_id uuid) returns table (tenant_id uuid, public_key bytea)
language sql stable security definer set search_path = public as $$
  select a.tenant_id, a.public_key from agents a where a.id = p_agent_id and a.revoked_at is null
$$;

revoke execute on function agent_register(bytea, text, bytea), agent_auth(uuid) from public;
grant execute on function agent_register(bytea, text, bytea), agent_auth(uuid) to sos_app;
