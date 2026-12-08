-- Settings screen (wireframe 12): organisation and officer details, regulations in scope, chat alert
-- channels, and API keys for machine access to the REST API.

create table org_settings (
  tenant_id uuid primary key default current_tenant() references tenants(id),
  legal_name text check (length(legal_name) <= 200),
  industry text check (length(industry) <= 100),
  dpo_name text check (length(dpo_name) <= 200),
  dpo_email text check (dpo_email ~ '^[^@\s]+@[^@\s]+$'),
  grievance_name text check (length(grievance_name) <= 200),
  grievance_email text check (grievance_email ~ '^[^@\s]+@[^@\s]+$'),
  regulations text[] not null default '{dpdp}'
    check (regulations <@ array['dpdp', 'gdpr', 'sdf', 'sector']::text[]),
  slack_url_enc bytea,   -- incoming-webhook URLs carry a secret: encrypted, never returned by the API
  teams_url_enc bytea,
  digest_enabled boolean not null default true,
  updated_at timestamptz not null default now()
);

-- API keys: the key is shown once; only its SHA-256 is stored. A key carries one role and can never
-- be an Owner, so a key cannot mint keys or change settings.
create table api_keys (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  name text not null check (name <> '' and length(name) <= 100),
  role text not null check (role in ('dpo', 'analyst', 'system_owner', 'auditor')),
  key_hash bytea not null unique,
  prefix text not null,
  created_by text not null default current_setting('app.actor', true),
  created_at timestamptz not null default now(),
  last_used_at timestamptz,
  revoked_at timestamptz,
  unique (tenant_id, id)
);

do $$
declare t text;
begin
  foreach t in array array['org_settings', 'api_keys'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy tenant_isolation on %I using (tenant_id = current_tenant())
                    with check (tenant_id = current_tenant())', t);
    execute format('create trigger audit after insert or update or delete on %I
                    for each row execute function audit_write()', t);
  end loop;
end $$;

grant select, insert, update on org_settings to sos_app;
grant select (id, tenant_id, name, role, prefix, created_by, created_at, last_used_at, revoked_at),
      insert (name, role, key_hash, prefix), update (revoked_at) on api_keys to sos_app;

-- Called before the tenant is known, so it must see across tenants: security definer, one key only.
-- last_used_at is written at most hourly so routine calls don't flood the audit chain.
create function api_key_auth(p_hash bytea) returns table (id uuid, tenant_id uuid, role text)
language plpgsql volatile security definer set search_path = public as $$
begin
  return query select k.id, k.tenant_id, k.role from api_keys k where k.key_hash = p_hash and k.revoked_at is null;
  update api_keys k set last_used_at = now() where k.key_hash = p_hash and k.revoked_at is null
    and (k.last_used_at is null or k.last_used_at < now() - interval '1 hour');
end $$;
revoke execute on function api_key_auth(bytea) from public;
grant execute on function api_key_auth(bytea) to sos_app;

-- Chat alerts (Slack / Teams) go through the outbox like email; the URL travels inside the encrypted payload.
alter table outbox drop constraint outbox_kind_check, add check (kind in ('webhook', 'email', 'chat'));

-- The worker sends the weekly digest and chat copies of reminders.
grant select (tenant_id, legal_name, dpo_email, slack_url_enc, teams_url_enc, digest_enabled) on org_settings to sos_worker;
create policy worker_read on org_settings for select to sos_worker using (true);
