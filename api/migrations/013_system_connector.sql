-- Which agent connector found a system (postgres, mysql, s3, files), for the connector catalogue.
-- Null for systems added by hand or by agents older than this field.
alter table systems add column connector text check (connector in ('postgres', 'mysql', 's3', 'files'));
