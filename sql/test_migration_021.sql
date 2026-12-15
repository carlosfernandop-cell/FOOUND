-- Disposable local fixtures only. Exercise the authenticated role and the real triggers.
\set ON_ERROR_STOP on
begin;
insert into auth.users (id,email) values
('89000000-0000-4000-8000-000000000001','memory-one@example.invalid'),
('89000000-0000-4000-8000-000000000002','memory-two@example.invalid');
insert into agents (id, user_id, agent_no, state) values
('89000000-0000-4000-8000-000000000011','89000000-0000-4000-8000-000000000001',8901,'at_work'),
('89000000-0000-4000-8000-000000000012','89000000-0000-4000-8000-000000000002',8902,'invited');
insert into memory (agent_id,id,layer,provenance,status,statement,source,handle)
values ('89000000-0000-4000-8000-000000000011','89000000-0000-4000-8000-000000000021','record','extracted','active','Designer','CV','Designer'),
('89000000-0000-4000-8000-000000000011','89000000-0000-4000-8000-000000000022','model','inferred','tension','Two possible locations','synthesis',null),
('89000000-0000-4000-8000-000000000012','89000000-0000-4000-8000-000000000023','self','confirmed','active','Elsewhere','conversation',null);
grant usage on schema public,auth to authenticated;
grant select on agents, memory to authenticated;
create policy agents_021_test_read on agents for select using (user_id=auth.uid());
set local role authenticated;
do $test$
declare a uuid := '89000000-0000-4000-8000-000000000011';
 b uuid := '89000000-0000-4000-8000-000000000012';
 original uuid := '89000000-0000-4000-8000-000000000021';
 first_id uuid := gen_random_uuid(); next_id uuid := gen_random_uuid(); last_id uuid := gen_random_uuid();
begin
  assert not has_function_privilege('anon','public.save_memory_entry(uuid,uuid,uuid,text)','execute');
  begin perform save_memory_entry(a,first_id,null,'Example'); raise exception 'missing owner check';
    exception when others then assert sqlerrm='invalid_entry'; end;
  perform set_config('test.uid','89000000-0000-4000-8000-000000000001',true);
  begin perform save_memory_entry(b,first_id,null,'Example'); raise exception 'foreign agent';
    exception when others then assert sqlerrm='unavailable'; end;
  begin perform save_memory_entry(a,first_id,'89000000-0000-4000-8000-000000000023','Example'); raise exception 'foreign entry';
    exception when others then assert sqlerrm='entry_changed'; end;
  begin perform save_memory_entry(a,first_id,'89000000-0000-4000-8000-000000000022','Example'); raise exception 'conflict hidden';
    exception when others then assert sqlerrm='entry_changed'; end;
  begin perform save_memory_entry(a,first_id,original,E' \n\t'); raise exception 'blank';
    exception when others then assert sqlerrm='invalid_entry'; end;
  begin perform save_memory_entry(a,first_id,original,repeat('a',1001)); raise exception 'length';
    exception when others then assert sqlerrm='invalid_entry'; end;
  perform save_memory_entry(a,first_id,null,'  Remote work ');
  perform save_memory_entry(a,first_id,null,'Remote work');
  begin perform save_memory_entry(a,gen_random_uuid(),original,'remote   WORK'); raise exception 'duplicate';
    exception when others then assert sqlerrm='already_remembered'; end;
  assert (select count(*) = 1 from memory where agent_id=a and source='Member entry');
  perform save_memory_entry(a,next_id,original,'Art director');
  perform save_memory_entry(a,next_id,original,'Art director');
  begin perform save_memory_entry(a,gen_random_uuid(),original,'Stale'); raise exception 'stale';
    exception when others then assert sqlerrm='entry_changed'; end;
  assert (select status='superseded' and statement='Designer' and source='CV' from memory where id=original);
  assert (select layer='record' and supersedes=original and status='active' and handle is null
   and not can_affect_search and not can_appear_publicly and evidence='[]' and provenance='confirmed'
   from memory where id=next_id);
  perform save_memory_entry(a,last_id,next_id,'Designer');
  assert (select supersedes=next_id and statement='Designer' and status='active' from memory where id=last_id);
  assert (select count(*)=2 from memory where agent_id=a and status='active');
  assert (select state='at_work' from agents where id=a);
end $test$;
reset role;
do $test$ begin
  assert not exists (select from jobs where agent_id='89000000-0000-4000-8000-000000000011');
  assert not exists (select from briefs where agent_id='89000000-0000-4000-8000-000000000011');
  assert (select statement='Elsewhere' and status='active' from memory where id='89000000-0000-4000-8000-000000000023');
end $test$;
rollback;
