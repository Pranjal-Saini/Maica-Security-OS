-- Which kinds of data the agent found with the person at each matched location (detector codes such as
-- IN_PAN; never values). Lets the DPO see "PAN and mobile number in crm.customers" on a rights request.
alter table case_matches add column categories text[] not null default '{}'
  check (cardinality(categories) <= 20 and categories <@ array['IN_AADHAAR', 'IN_PAN', 'IN_GSTIN', 'IN_UPI',
         'IN_MOBILE', 'EMAIL_ADDRESS', 'CREDIT_CARD', 'PERSON']);
