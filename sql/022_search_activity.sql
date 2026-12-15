-- Member read model, alongside 005, 006 and 013. No personal data in the clock.
-- Ship before the worker and member app. All timestamps come from the service.
begin;
create table if not exists public.search_clock (
  singleton boolean primary key default true check (singleton),
  checked_at timestamptz not null,
  enabled boolean not null,
  opens_at timestamptz not null,
  following_at timestamptz not null check (following_at > opens_at)
);
alter table public.search_clock enable row level security;
revoke all on public.search_clock from public, anon, authenticated;
grant select on public.search_clock to authenticated;
grant select, insert, update on public.search_clock to service_role;
drop policy if exists search_clock_read on public.search_clock;
create policy search_clock_read on public.search_clock for select to authenticated using (true);

create or replace function public.record_search_clock(
  p_checked_at timestamptz, p_enabled boolean, p_opens_at timestamptz, p_following_at timestamptz
) returns void language sql security invoker set search_path = '' as '
  insert into public.search_clock (checked_at, enabled, opens_at, following_at)
  values (p_checked_at, p_enabled, p_opens_at, p_following_at)
  on conflict (singleton) do update set checked_at = excluded.checked_at,
    enabled = excluded.enabled, opens_at = excluded.opens_at, following_at = excluded.following_at
  where excluded.checked_at > search_clock.checked_at
';
revoke all on function public.record_search_clock(timestamptz, boolean, timestamptz, timestamptz) from public, anon, authenticated;
grant execute on function public.record_search_clock(timestamptz, boolean, timestamptz, timestamptz) to service_role;

-- One MVCC snapshot. An earlier Brief cannot fail its successor. A completed
-- no-op has no edition and must never masquerade as a completed search.
create or replace function public.search_activity(p_agent uuid)
returns jsonb language sql stable security invoker set search_path = '' as $activity$
  with owner as (
    select id, state from public.agents where id = p_agent and user_id = auth.uid()
  ), brief as (
    select b.version, b.created_at, b.confirmed_at, b.readiness, b.compiled_config->'readiness_reasons' reasons
    from public.briefs b join owner o on b.agent_id=o.id where b.state='active'
  ), history as (
    select e.id, e.edition_date as day, e.brief_version as version,
      e.delivered_at as delivered, e.created_at as created,
      (select coalesce(jsonb_agg(jsonb_build_object('company',left(seat->>'company',120),
        'title',left(seat->>'title',180),
        'url',case when length(seat->>'url')<=4096 then seat->>'url' end,
        'why',left(seat->>'ai_why',1000), 'place',left(seat->>'location',180),
        'fresh',seat->>'new_or_resurfaced'='new') order by pos),'[]'::jsonb)
        from jsonb_array_elements(case when jsonb_typeof(e.payload->'seats')='array'
          then e.payload->'seats' else '[]'::jsonb end) with ordinality as positions(seat,pos)
        where pos<=11 and jsonb_typeof(seat->'company')='string' and jsonb_typeof(seat->'title')='string'
      ) roles,
      e.payload#>'{counts,set_aside,title}' title_skips, e.payload#>'{counts,set_aside,place}' place_skips,
      e.payload#>'{counts,set_aside,twice}' repeats,e.payload#>'{counts,set_aside,unreadable}' unreadable,
      e.payload#>'{counts,seated}' picks, e.payload#>'{counts,market_fetched}' postings,
      e.payload#>'{counts,eligible}' eligible, e.payload#>'{counts,unread}' unread,
      e.payload#>'{counts,sources_interrupted}' interrupted, e.payload#>'{counts,model_reads_failed}' failed
    from public.editions e join owner o on e.agent_id=o.id
    order by e.edition_date desc limit 8
  ), work as (
    select j.id,j.type,j.status,j.requested_at,j.started_at,j.completed_at,
      j.payload->>'brief_version' as version, j.payload->>'retry_after' as retry_after,
      case when j.error in ('no_candidate_context','no_active_brief','market_not_ready',
        'judgment_unavailable','hunt_adapter_failed','edition_persist_failed') then j.error end as problem
    from public.jobs j join owner o on j.agent_id=o.id
    where j.type in ('first_edition','compile_brief','refresh_readiness','propose_brief','synthesize')
      and j.status in ('queued','running','failed')
  )
  select jsonb_build_object(
    'owner',o.id, 'state',o.state, 'now',statement_timestamp(),
    'clock',(select jsonb_build_object('checked',c.checked_at,'enabled',c.enabled,
      'opens',c.opens_at,'following',c.following_at) from public.search_clock c),
    'brief',(select jsonb_build_object('version',b.version,'confirmed',b.confirmed_at is not null,
      'readiness',b.readiness,'needsContext',coalesce(b.reasons ? 'no_candidate_context',false),
      'needsRole',coalesce(b.reasons ? 'no_role_families',false),
      'needsPlace',coalesce(b.reasons ? 'no_accepted_locations',false)) from brief b),
    'proposed',exists(select 1 from public.briefs where agent_id=o.id and state='proposed'),
    'confirmed',exists(select 1 from public.memory where agent_id=o.id and status='active'
      and layer in ('self','model','record') and provenance='confirmed'),
    'updated',exists(select 1 from public.memory m join brief b on m.created_at>b.created_at
      where m.agent_id=o.id and m.status='active' and m.provenance='confirmed' and m.layer in ('self','model','record')),
    'review',exists(select 1 from public.memory where agent_id=o.id and layer in ('self','model','record')
      and (status='tension' or (status='active' and provenance in ('stated','inferred','extracted')))),
    'setup',(select to_jsonb(w) from work w where w.type <> 'first_edition'
      and (w.status <> 'failed' or not exists (
        select 1 from public.jobs successor where successor.agent_id=o.id
        and successor.type=w.type and successor.requested_at>w.requested_at))
      order by (w.status <> 'failed') desc, w.requested_at desc limit 1),
    'job',(select to_jsonb(w) from work w where w.type='first_edition'
      and w.status in ('queued','running') and w.version=(select version::text from brief) order by (w.status='running') desc,w.requested_at desc limit 1),
    'failure',(select to_jsonb(w) from work w join brief b on b.version::text=w.version
      where w.type='first_edition' and w.status='failed'
      and w.requested_at>coalesce((select max(coalesce(h.delivered,h.created)) from history h),'-infinity')
      order by w.requested_at desc limit 1),
    'history',coalesce((select jsonb_agg(to_jsonb(h) order by h.day desc) from history h
      where h.day=(select max(day) from history) or coalesce(h.delivered,h.created) >= statement_timestamp() - interval '7 days'),'[]'::jsonb)
  ) from owner o;
$activity$;
revoke all on function public.search_activity(uuid) from public, anon;
grant execute on function public.search_activity(uuid) to authenticated;
commit;
