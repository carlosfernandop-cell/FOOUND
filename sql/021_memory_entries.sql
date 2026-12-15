-- 021. Explicit member input is its own source. A new version never
-- attributes the member’s words to a CV or changes an old statement.
begin;
create function public.save_memory_entry(p_agent uuid, p_id uuid, p_previous uuid, p_text text)
returns uuid language plpgsql security definer set search_path = ''
as $body$
declare
  prior public.memory%rowtype;
  words text := regexp_replace(p_text, '^[[:space:]]+|[[:space:]]+$', '', 'g');
  who uuid := auth.uid();
begin
  if who is null or p_id is null or words is null or char_length(words) not between 1 and 1000 then
    raise exception 'invalid_entry';
  end if;
  -- Serialize changes for the owner, including retries from other tabs.
  perform 1 from public.agents where id = p_agent and user_id = who and state <> 'archived' for update;
  if not found then raise exception 'unavailable'; end if;
  if exists (select 1 from public.memory where agent_id = p_agent and id = p_id
      and supersedes is not distinct from p_previous and statement = words
      and source = 'Member entry' and provenance = 'confirmed' and status = 'active')
    then return p_id; end if;
  if p_previous is not null then
    select * into prior from public.memory
      where agent_id = p_agent and id = p_previous and status = 'active'
        and layer in ('self', 'record', 'model')
        and provenance in ('confirmed', 'stated', 'inferred', 'extracted') for update;
    if not found then raise exception 'entry_changed'; end if;
    if prior.statement = words then raise exception 'unchanged'; end if;
  end if;
  if exists (select 1 from public.memory where agent_id = p_agent and status = 'active'
    and id is distinct from p_previous and layer in ('self', 'record', 'model')
    and lower(btrim(regexp_replace(statement, '[[:space:]]+', ' ', 'g'))) =
        lower(regexp_replace(words, '[[:space:]]+', ' ', 'g'))) then
    raise exception 'already_remembered';
  end if;
  insert into public.memory
    (agent_id, id, layer, statement, provenance, source, status, supersedes, can_affect_search, can_appear_publicly)
    values (p_agent, p_id, case when prior.layer = 'record' then 'record' else 'self' end,
      words, 'confirmed', 'Member entry', 'active', p_previous, false, false);
  if p_previous is not null then
    update public.memory set status = 'superseded' where id = p_previous and agent_id = p_agent;
  end if;
  return p_id;
end
$body$;
revoke all on function public.save_memory_entry(uuid, uuid, uuid, text) from public, anon, authenticated;
grant execute on function public.save_memory_entry(uuid, uuid, uuid, text) to authenticated;
commit;
