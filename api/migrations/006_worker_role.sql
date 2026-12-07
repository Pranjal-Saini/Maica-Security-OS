-- The outbox worker gets its own login (sos_worker, created by app.cli migrate) instead of the owner
-- role (D27, replaced by D57). It must see every tenant's queue, so these policies apply only TO
-- sos_worker; the app role stays bound by tenant_isolation. Grants are column-level where the
-- worker needs only part of a row: it never sees requester identities or other personal data.

-- Deliver: read and update the queue; enqueue reminder emails.
grant select, insert, update on outbox to sos_worker;
create policy worker_all on outbox to sos_worker using (true) with check (true);

grant select (id, url, secret_enc) on webhooks to sos_worker;
create policy worker_read on webhooks for select to sos_worker using (true);

-- Reminders (app/reminders.py): deadlines and owners only.
grant select (tenant_id, id, kind, status, due_at) on cases to sos_worker;
create policy worker_read on cases for select to sos_worker using (true);

grant select (tenant_id, id, title, status, is_drill, aware_at, board_reported_at) on breaches to sos_worker;
create policy worker_read on breaches for select to sos_worker using (true);

grant select (tenant_id, duty, owner_email) on duty_owners to sos_worker;
create policy worker_read on duty_owners for select to sos_worker using (true);

grant select, insert on reminders to sos_worker;
create policy worker_all on reminders to sos_worker using (true) with check (true);
