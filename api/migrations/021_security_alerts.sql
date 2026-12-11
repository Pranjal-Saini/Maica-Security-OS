-- Security alerts as breach candidates (D76). The client's security tools (SIEM, EDR, cloud alerts)
-- post alerts with an API key whose only power is sending alerts. Each alert waits for a DPO to
-- decide: it's a breach (a breach record opens, its 72-hour clock starting when the alert arrived)
-- or it isn't (dismissed with a written reason, kept as evidence of the triage).
alter table api_keys drop constraint api_keys_role_check;
alter table api_keys add constraint api_keys_role_check
  check (role in ('dpo', 'analyst', 'system_owner', 'auditor', 'alert_sender'));

create table security_alerts (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  source text not null check (length(source) between 1 and 100),
  external_id text check (length(external_id) between 1 and 200),
  title text not null check (length(title) between 1 and 200),
  severity text not null default 'medium' check (severity in ('low', 'medium', 'high')),
  details_enc bytea,                -- may name users or hosts, so field-encrypted
  occurred_at timestamptz,
  received_at timestamptz not null default now(),
  status text not null default 'new' check (status in ('new', 'dismissed', 'breach')),
  breach_id uuid,
  reason text check (length(reason) <= 1000),
  decided_by text,
  decided_at timestamptz,
  check ((status = 'breach') = (breach_id is not null)),
  check (status <> 'dismissed' or reason is not null),
  foreign key (tenant_id, breach_id) references breaches (tenant_id, id),
  unique (tenant_id, source, external_id),
  unique (tenant_id, id)
);
create index on security_alerts (tenant_id, status, received_at);

alter table security_alerts enable row level security;
create policy tenant_isolation on security_alerts using (tenant_id = current_tenant())
  with check (tenant_id = current_tenant());
create trigger audit after insert or update or delete on security_alerts for each row execute function audit_write();
grant select, insert, update on security_alerts to sos_app;
