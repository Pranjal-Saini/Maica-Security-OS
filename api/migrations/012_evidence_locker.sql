-- Evidence locker (wireframe: Audit & reports): contracts, policies, training records, certificates,
-- each optionally tied to a readiness duty. Files are encrypted at rest (base64 then AES-GCM, so the
-- master key rotation handles them like any other field) and immutable: replace by upload + delete.
create table evidence_files (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null default current_tenant() references tenants(id),
  duty text check (length(duty) <= 50),
  title text not null check (title <> '' and length(title) <= 200),
  filename text not null check (length(filename) between 1 and 255),
  size int not null check (size between 1 and 10485760),   -- 10 MiB
  sha256 bytea not null check (length(sha256) = 32),
  content_enc bytea not null,
  uploaded_by text not null default current_setting('app.actor', true),
  created_at timestamptz not null default now(),
  unique (tenant_id, id)
);
alter table evidence_files enable row level security;
create policy tenant_isolation on evidence_files using (tenant_id = current_tenant())
  with check (tenant_id = current_tenant());
create trigger audit after insert or update or delete on evidence_files   -- content appears only as a fingerprint (008)
  for each row execute function audit_write();
grant select, insert, delete on evidence_files to sos_app;
