-- Match rights requests by mobile number too. The requester's email is proven by a code; a phone number
-- is not, so only an Owner or DPO adds one to a case, after checking the person's identity themselves.
-- The agent then also searches the places where it found mobile numbers.
alter table cases add column phone_enc bytea;
alter table find_jobs add column phone_enc bytea;           -- wiped with identifier_enc when the job ends
alter table find_jobs add check (status in ('pending', 'claimed') or phone_enc is null);
-- Which identifier matched at this location: 'email' or 'phone'.
alter table case_matches add column id_kind text not null default 'email' check (id_kind in ('email', 'phone'));
