-- Week 4: breach register (DPDP s.8(6), Rule 7; GDPR Art. 33-34) and readiness duty owners.

create table breaches (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  title text not null check (title <> ''),
  description text not null default '',
  severity text not null default 'medium' check (severity in ('low', 'medium', 'high')),
  status text not null default 'open' check (status in ('open', 'contained', 'closed')),
  is_drill boolean not null default false,
  aware_at timestamptz not null default now(),   -- the 72-hour Board clock starts here
  affected_count int check (affected_count >= 0),
  cause text,
  measures text,
  checklist jsonb not null default '{}',         -- {item: {"at": ..., "by": ...}}
  board_intimated_at timestamptz,
  people_notified_at timestamptz,
  board_reported_at timestamptz,
  closed_at timestamptz,
  created_by text not null,
  created_at timestamptz not null default now(),
  check (aware_at <= created_at + interval '5 minutes'),
  unique (tenant_id, id)
);

create table breach_systems (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  breach_id uuid not null,
  system_id uuid not null,
  foreign key (tenant_id, breach_id) references breaches (tenant_id, id) on delete cascade,
  foreign key (tenant_id, system_id) references systems (tenant_id, id),
  unique (breach_id, system_id)
);

create table duty_owners (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  duty text not null,
  owner_email text not null check (owner_email ~ '^[^@\s]+@[^@\s]+$'),
  unique (tenant_id, duty)
);

do $$
declare t text;
begin
  foreach t in array array['breaches', 'breach_systems', 'duty_owners'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy tenant_isolation on %I using (tenant_id = current_tenant())
                    with check (tenant_id = current_tenant())', t);
    execute format('create trigger audit after insert or update or delete on %I
                    for each row execute function audit_write()', t);
  end loop;
end $$;

grant select, insert, update on breaches to sos_app;
grant select, insert, delete on breach_systems to sos_app;
grant select, insert, update, delete on duty_owners to sos_app;
