-- Weekly leadership digest (app/digest.py) and new-breach alerts. The digest runs as sos_app, one
-- tenant at a time under RLS; it only needs to know which tenants want one.
alter table reminders drop constraint reminders_kind_check,
  add check (kind in ('rights_due_soon', 'rights_overdue', 'breach_due_soon', 'breach_overdue',
                      'weekly_digest', 'breach_opened'));
grant insert (kind, subject_id, sent_to) on reminders to sos_app;

create function digest_tenants() returns table (tenant_id uuid)
language sql stable security definer set search_path = public as $$
  select s.tenant_id from org_settings s where s.digest_enabled and s.dpo_email is not null
$$;
revoke execute on function digest_tenants() from public;
grant execute on function digest_tenants() to sos_app;
