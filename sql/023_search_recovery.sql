-- The worker has a 40 minute hard timeout. Give it two hours, then release
-- the claim so a dead process can no longer block every following day.
-- Never enqueue work here. Only the normal scheduler owns retries.
begin;
create or replace function public.recover_searches()
returns integer language plpgsql security invoker set search_path = '' as $body$
declare
  item record;
  delivered timestamptz;
  settled integer := 0;
begin
  for item in
    select j.id,j.agent_id,j.payload,j.started_at
    from public.jobs j where j.type='first_edition' and j.status='running'
      and coalesce(j.started_at,j.requested_at)<statement_timestamp()-interval '2 hours'
    order by j.requested_at limit 100 for update skip locked
  loop
    -- Older workers saved the edition in one transaction and closed its
    -- job in a second. Recover a lost acknowledgement from that real row.
    select e.delivered_at into delivered from public.editions e
      where e.agent_id=item.agent_id
        and e.edition_date::text=item.payload->>'edition_date'
        and e.brief_version::text=item.payload->>'brief_version'
        and e.delivered_at>=item.started_at
        and (e.payload->>'search_job_id' is null or e.payload->>'search_job_id'=item.id::text)
      limit 1;
    update public.jobs set status=case when delivered is null then 'failed' else 'done' end,
      completed_at=coalesce(delivered,statement_timestamp()),
      error=case when delivered is null then 'search_interrupted' else null end
      where id=item.id and status='running';
    if found then settled:=settled+1; end if;
  end loop;
  return settled;
end;
$body$;
revoke all on function public.recover_searches() from public, anon, authenticated;
grant execute on function public.recover_searches() to service_role;

-- A late worker and recovery compete for the same still-running job. Only
-- one can finish. Raising here rolls back the entire attempted edition write,
-- including replacement of an older Brief. Keep the 017 authority guard.
create or replace function public.finish_search_on_delivery()
returns trigger language plpgsql security invoker set search_path = '' as $body$
begin
  if new.payload->>'search_job_id' is null then return new; end if;
  update public.jobs set status='done',completed_at=statement_timestamp(),error=null
    where id=(new.payload->>'search_job_id')::uuid and agent_id=new.agent_id
      and type='first_edition' and status='running'
      and payload->>'edition_date'=new.edition_date::text
      and payload->>'brief_version'=new.brief_version::text;
  if not found then raise exception 'search_claim_expired'; end if;
  return new;
end;
$body$;
revoke all on function public.finish_search_on_delivery() from public, anon, authenticated;
grant execute on function public.finish_search_on_delivery() to service_role;
drop trigger if exists finish_search_delivery on public.editions;
create trigger finish_search_delivery after insert or update of payload on public.editions
  for each row execute function public.finish_search_on_delivery();
commit;
