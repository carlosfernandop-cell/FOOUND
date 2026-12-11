\set ON_ERROR_STOP on
-- Verification for migration 020 (portraits: owner read, served by URL).
-- Fixtures: two accounts, no agents needed. Never run against the live FOOUND project.

grant usage on schema public, auth, storage to authenticated, anon;
grant select, insert, update on storage.objects to authenticated, anon;
grant select on storage.buckets to authenticated, anon;
grant execute on function auth.uid() to authenticated, anon;

delete from storage.objects where bucket_id = 'portraits';
insert into auth.users (id, email) values
  ('20202020-2020-4202-8202-202020202020','p020a@example.com'),
  ('21212121-2121-4212-8212-212121212121','p020b@example.com')
on conflict (id) do update set email = excluded.email;

-- P0 · the policy set: owner read exists, the public read is gone, writes untouched
do $$ begin
  if exists (select 1 from pg_policies where schemaname = 'storage' and tablename = 'objects' and policyname = 'portraits_public_read') then
    raise exception 'FAIL P0 public read still present'; end if;
  if not exists (select 1 from pg_policies where schemaname = 'storage' and tablename = 'objects' and policyname = 'portraits_owner_read' and cmd = 'SELECT') then
    raise exception 'FAIL P0 owner read missing'; end if;
  if (select count(*) from pg_policies where schemaname = 'storage' and tablename = 'objects' and policyname in ('portraits_owner_write','portraits_owner_replace')) <> 2 then
    raise exception 'FAIL P0 write policies changed'; end if;
end $$;

-- P1 · each owner writes their own portrait, as before
set role authenticated;
select set_config('test.uid','20202020-2020-4202-8202-202020202020', false);
insert into storage.objects (bucket_id, name, owner) values
  ('portraits', '20202020-2020-4202-8202-202020202020/portrait.jpg', '20202020-2020-4202-8202-202020202020');
select set_config('test.uid','21212121-2121-4212-8212-212121212121', false);
insert into storage.objects (bucket_id, name, owner) values
  ('portraits', '21212121-2121-4212-8212-212121212121/portrait.jpg', '21212121-2121-4212-8212-212121212121');

-- P2 · an owner sees only their own portrait, and can still replace it
do $$ declare n int; m int; begin
  select count(*) into n from storage.objects where bucket_id = 'portraits';
  if n <> 1 then raise exception 'FAIL P2 owner sees % portraits, expected 1', n; end if;
  update storage.objects set owner = owner where bucket_id = 'portraits' and name = '21212121-2121-4212-8212-212121212121/portrait.jpg';
  get diagnostics m = row_count;
  if m <> 1 then raise exception 'FAIL P2 owner cannot replace own portrait'; end if;
  update storage.objects set owner = owner where bucket_id = 'portraits' and name = '20202020-2020-4202-8202-202020202020/portrait.jpg';
  get diagnostics m = row_count;
  if m <> 0 then raise exception 'FAIL P2 owner replaced a stranger''s portrait'; end if;
end $$;

-- P3 · nobody signed out can list portraits any more
reset role;
set role anon;
select set_config('test.uid','', false);
do $$ declare n int; b record; begin
  select count(*) into n from storage.objects where bucket_id = 'portraits';
  if n <> 0 then raise exception 'FAIL P3 anon lists % portraits', n; end if;
  select * into b from storage.buckets where id = 'portraits';
  if not b.public then raise exception 'FAIL P3 bucket no longer public: portraits would stop showing'; end if;
end $$;
reset role;

-- cleanup (zero residue)
delete from storage.objects where bucket_id = 'portraits';
delete from auth.users where id in ('20202020-2020-4202-8202-202020202020','21212121-2121-4212-8212-212121212121');

select 'M020 OK' as result;
