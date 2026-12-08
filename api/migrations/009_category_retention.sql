-- Retention period per data category (wireframe: Data inventory). A processing activity's own
-- retention_days still wins; the category's value is the default for every activity that has none.
alter table data_categories add column retention_days int check (retention_days > 0);
