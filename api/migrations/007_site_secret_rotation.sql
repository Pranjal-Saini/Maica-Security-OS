-- Site signing-secret rotation: the previous secret keeps verifying until previous_expires_at, so a
-- client can roll its backends without a gap. Overlap 0 (after a leak) cuts the old secret off at once.
alter table sites
  add column previous_secret_enc bytea,
  add column previous_expires_at timestamptz,
  add check ((previous_secret_enc is null) = (previous_expires_at is null));

drop function site_lookup(uuid);
create function site_lookup(p_site uuid)
returns table (tenant_id uuid, allowed_origins text[], secret_enc bytea, previous_secret_enc bytea)
language sql stable security definer set search_path = public as $$
  select s.tenant_id, s.allowed_origins, s.secret_enc,
         case when s.previous_expires_at > now() then s.previous_secret_enc end  -- expired: gone
  from sites s where s.id = p_site
$$;
revoke execute on function site_lookup(uuid) from public;
grant execute on function site_lookup(uuid) to sos_app;

grant update (secret_enc, previous_secret_enc, previous_expires_at) on sites to sos_app;
