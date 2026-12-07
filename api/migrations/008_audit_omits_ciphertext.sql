-- Audit snapshots no longer copy encrypted columns (open question 17, D61). Each *_enc value is
-- replaced by a SHA-256 fingerprint of its ciphertext: the entry still shows that the field was set
-- and when it changed, but holds nothing a leaked master key could open, and a key rotation leaves
-- nothing behind under the old key. Entries written before this migration are unchanged (append-only).
create or replace function audit_write() returns trigger language plpgsql security definer
set search_path = public as $$
declare r jsonb := to_jsonb(case when tg_op = 'DELETE' then old else new end);
begin
  select jsonb_object_agg(key, case
           when key like '%\_enc' and jsonb_typeof(value) = 'string'
             then to_jsonb('sha256:' || encode(sha256(convert_to(value #>> '{}', 'UTF8')), 'hex'))
           else value end)
    into r from jsonb_each(r);
  perform audit_append(coalesce((r->>'tenant_id')::uuid, (r->>'id')::uuid), tg_op, tg_table_name, r);
  return null;
end $$;
