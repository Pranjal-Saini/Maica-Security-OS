-- Vendor hub (DPDP s.8(2), GDPR Art. 28): processors gain contact, services, a DPA expiry date and a
-- security questionnaire. Risk is computed in app/vendors.py, never stored, so it can't go stale.
alter table processors
  add column services text check (length(services) <= 500),
  add column contact_email text check (contact_email ~ '^[^@\s]+@[^@\s]+$'),
  add column dpa_expires_on date,
  add column questionnaire jsonb not null default '{}' check (jsonb_typeof(questionnaire) = 'object'),
  add column reviewed_at timestamptz;

-- DPA renewal reminders to the owner of the `processors` duty, sent by the worker like the others.
alter table reminders drop constraint reminders_kind_check,
  add check (kind in ('rights_due_soon', 'rights_overdue', 'breach_due_soon', 'breach_overdue',
                      'weekly_digest', 'breach_opened', 'dpa_expiring', 'dpa_expired'));
grant select (tenant_id, id, name, dpa_expires_on) on processors to sos_worker;
create policy worker_read on processors for select to sos_worker using (true);
