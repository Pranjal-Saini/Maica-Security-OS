-- Optional AI writing help (D79, open question 22). Off unless an Owner saves the company's own Claude
-- API key, so the company is billed for its own use. The key is encrypted like the Slack/Teams links and
-- is never returned. Only metadata is sent (request type, dates, system names and outcomes).
alter table org_settings add column ai_key_enc bytea;
