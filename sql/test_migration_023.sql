-- Disposable fixture database only. No actual members or live connections.
begin;
grant usage on schema public to service_role;
grant select,insert,update on public.jobs,public.editions to service_role;
insert into agents(id,user_id,agent_no,state) values
  ('00000000-0000-4000-8000-000000000101','00000000-0000-4000-8000-000000000201',1101,'at_work');
insert into briefs(agent_id,version,state,content,confirmed_at,readiness)
  values ('00000000-0000-4000-8000-000000000101',2,'active','{}',now(),'ready');
insert into jobs(id,agent_id,type,status,started_at,payload)
  select ('00000000-0000-4000-8000-00000000030'||n)::uuid,
  '00000000-0000-4000-8000-000000000101',case when n=5 then 'compile_brief' else 'first_edition' end,
  'running',now()-case when n=4 then interval '90 minutes' else interval '3 hours' end,
  jsonb_build_object('brief_version',2,'edition_date',current_date-case when n=2 then 1 else 0 end)
  from generate_series(1,5) n;
set local role service_role;
do $tests$
declare
  a uuid:='00000000-0000-4000-8000-000000000101';
  prefix text:='00000000-0000-4000-8000-00000000030';
begin
  if has_function_privilege('authenticated','recover_searches()','execute')
     or has_function_privilege('anon','recover_searches()','execute') then raise exception 'unsafe grants'; end if;
  insert into editions(agent_id,brief_version,edition_date,delivered_at,html,payload) values
    (a,2,current_date,now(),'won',jsonb_build_object('search_job_id',prefix||'1')),
    (a,2,current_date-1,now()-interval '1 hour','legacy','{}');
  if (select status from jobs where id=(prefix||'1')::uuid) <> 'done' then raise exception 'delivery missed'; end if;
  if recover_searches()<>2 then raise exception 'wrong stale set'; end if;
  if recover_searches()<>0 then raise exception 'second pass wrote twice'; end if;
  if (select status from jobs where id=(prefix||'2')::uuid)<>'done' then raise exception 'lost old delivery'; end if;
  if (select error from jobs where id=(prefix||'3')::uuid) is distinct from 'search_interrupted' then raise exception 'stuck job'; end if;
  if (select count(*) from jobs where agent_id=a and status='running')<>2 then raise exception 'young or unrelated job changed'; end if;
  begin
    update editions set html='late',payload=jsonb_build_object('search_job_id',prefix||'3')
      where agent_id=a and edition_date=current_date;
    raise exception 'late update accepted';
  exception when raise_exception then
    if sqlerrm<>'search_claim_expired' then raise; end if;
  end;
  if (select html from editions where agent_id=a and edition_date=current_date)<>'won' then raise exception 'stale overwrite'; end if;
end;
$tests$;
rollback;
