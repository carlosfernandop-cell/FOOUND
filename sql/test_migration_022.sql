-- Local synthetic database only. Assumes 005, 006, 011 harness extras, 013 and 015.
begin;
insert into agents(id,user_id,agent_no,state) values
('00000000-0000-4000-8000-000000000101','00000000-0000-4000-8000-000000000201',1101,'at_work'),
('00000000-0000-4000-8000-000000000102','00000000-0000-4000-8000-000000000202',1102,'invited');
insert into briefs(agent_id,version,state,content,confirmed_at,readiness,compiled_config) values
('00000000-0000-4000-8000-000000000101',3,'active','{"private":"hidden"}',now(),'ready','{}');
insert into jobs(agent_id,type,status,requested_at,started_at,payload,error) values
('00000000-0000-4000-8000-000000000101','first_edition','running',now(),now(),'{"brief_version":3}',null),
('00000000-0000-4000-8000-000000000101','first_edition','running',now()+interval '2 minutes',now(),'{"brief_version":1}',null),
('00000000-0000-4000-8000-000000000101','first_edition','failed',now()-interval '1 hour',null,'{"brief_version":2}','no_candidate_context'),
('00000000-0000-4000-8000-000000000101','first_edition','failed',now()-interval '2 hours',null,'{"brief_version":3}','hidden');
insert into editions(agent_id,edition_date,brief_version,html,delivered_at,payload)
  select '00000000-0000-4000-8000-000000000101',current_date - n,3,'hidden',now() - n*interval '1 day' - interval '8 hours',
  '{"counts":{"seated":0,"market_fetched":70,"eligible":0,"unread":0},"extra":"hidden"}'
  from generate_series(0,9) n;
update editions set brief_version=2, payload='{"counts":{"seated":1,"market_fetched":85,"eligible":2,"unread":0},"seats":[{"company":"Example","title":"Designer","url":"https://example.invalid/work","ai_why":"Relevant","new_or_resurfaced":"new","research":"hidden"}]}'
 where edition_date=current_date-1 and agent_id='00000000-0000-4000-8000-000000000101';
set local role service_role;
select record_search_clock(now(),true,now()+interval '1 hour',now()+interval '25 hours');
select record_search_clock(now()-interval '2 hours',false,now(),now()+interval '1 day');
reset role;
set local role authenticated;
set local test.uid='00000000-0000-4000-8000-000000000201';
do $test$
declare a uuid := '00000000-0000-4000-8000-000000000101'; v jsonb := search_activity(a);
begin
  if v is null or v::text like '%hidden%' or (v#>>'{clock,enabled}') is distinct from 'true'
    or v#>>'{job,status}' is distinct from 'running' or v#>>'{job,version}' is distinct from '3' or v#>>'{failure,version}' is distinct from '3'
    or v#>>'{history,1,roles,0,url}' is distinct from 'https://example.invalid/work'
    or v#>>'{history,1,roles,0,fresh}' is distinct from 'true'
    or v#>>'{history,1,version}' is distinct from '2'
    or v#>>'{history,0,postings}' is distinct from '70' or jsonb_array_length(v->'history') <> 7
    then raise exception 'bad search receipt'; end if;
  if search_activity('00000000-0000-4000-8000-000000000102') is not null then raise exception 'other owner'; end if;
  if has_function_privilege('anon','search_activity(uuid)','execute') or
    has_function_privilege(current_user,'record_search_clock(timestamptz,boolean,timestamptz,timestamptz)','execute') or
    has_table_privilege(current_user,'search_clock','update') then raise exception 'unsafe grants'; end if;
  perform pause_agent();
  if (search_activity(a)->>'state') is distinct from 'paused' then raise exception 'pause'; end if;
  perform resume_agent();
  if (search_activity(a)->>'state') is distinct from 'at_work' then raise exception 'resume'; end if;
end;
$test$;
reset role;
update jobs set status='done' where status='running' and agent_id='00000000-0000-4000-8000-000000000101';
update editions set delivered_at=now() where edition_date=current_date and agent_id='00000000-0000-4000-8000-000000000101';
set local role authenticated;
do $test$
declare v jsonb := search_activity('00000000-0000-4000-8000-000000000101');
begin
  if v is null or v->>'failure' is not null or v->>'job' is not null then raise exception 'stale failure or active job'; end if;
end;
$test$;
reset role;
update briefs set readiness='not_ready',compiled_config='{"readiness_reasons":["no_accepted_locations"]}' where agent_id='00000000-0000-4000-8000-000000000101';
set local role authenticated;
do $test$
declare v jsonb := search_activity('00000000-0000-4000-8000-000000000101');
begin
  if v#>>'{brief,needsPlace}' is distinct from 'true' or v#>>'{brief,needsRole}' is distinct from 'false' then raise exception 'setup gap'; end if;
end;
$test$;
set local test.uid='00000000-0000-4000-8000-000000000202';
do $test$
declare v jsonb := search_activity('00000000-0000-4000-8000-000000000102');
begin
  if v is null or v->'history' is distinct from '[]'::jsonb or v->>'brief' is not null then raise exception 'unexpected account data'; end if;
end;
$test$;
rollback;
