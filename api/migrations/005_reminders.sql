-- Deadline reminders emailed to duty owners (app/reminders.py). One row per (kind, subject) so each
-- reminder is sent once; the row is also the evidence that the owner was told, and when.
create table reminders (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  kind text not null check (kind in ('rights_due_soon', 'rights_overdue', 'breach_due_soon', 'breach_overdue')),
  subject_id uuid not null,  -- a case or a breach, depending on kind
  sent_to text not null,
  created_at timestamptz not null default now(),
  unique (tenant_id, kind, subject_id)
);

alter table reminders enable row level security;
create policy tenant_isolation on reminders using (tenant_id = current_tenant())
  with check (tenant_id = current_tenant());
create trigger audit after insert or update or delete on reminders
  for each row execute function audit_write();

grant select on reminders to sos_app;  -- written only by the worker
