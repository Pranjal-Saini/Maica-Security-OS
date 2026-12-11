-- How the agent erased at each place (D75): 'deleted' the rows, or 'anonymised' them (blanked the
-- personal columns) because other records depend on them. Null for searches and copies.
alter table case_matches add column how text check (how in ('deleted', 'anonymised'));
