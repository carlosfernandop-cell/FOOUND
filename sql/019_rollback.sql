-- ============================================================================
-- FOOUND — Migration 019 ROLLBACK (interrupted reads)
--
-- Restores finalize_synthesis(uuid, text, text) exactly as migration 007
-- defines it (verbatim below, matching production as read on 2026-12-07).
-- After this, the outcome 'interrupted' is refused with invalid_outcome and
-- the runner falls back to 'failed' on its own (it retries the door with the
-- old outcome), so files are blamed again as before 019.
--
-- The 019 repair is not undone: files it returned to received stay held and
-- readable. Marking a good file as failed again would repeat the defect.
--
-- Paste-safe, idempotent.
-- ============================================================================

create or replace function finalize_synthesis(p_job uuid, p_outcome text, p_error text default null)
returns jsonb
language plpgsql security definer set search_path = public as '
declare j jobs%rowtype; s text; swept int;
begin
  if p_outcome not in (''mirror_ready'',''needs_more_evidence'',''failed'') then
    raise exception ''invalid_outcome'';
  end if;
  select * into j from jobs where id = p_job for update;
  if j.id is null then raise exception ''no_such_job''; end if;
  if j.type <> ''synthesize'' then raise exception ''not_synthesize''; end if;
  if j.status <> ''running'' then raise exception ''job_not_running''; end if;
  perform 1 from agents where id = j.agent_id for update;

  update evidence_items
     set status = ''failed'',
         failure_reason = ''FOOUND could not finish reading this. Remove it and try again.''
   where submitted_in = j.id and status = ''reading'';
  get diagnostics swept = row_count;

  perform set_config(''foound.synthesis_finalize'', j.id::text, true);

  if p_outcome = ''mirror_ready'' then
    update jobs set status = ''done'', completed_at = now() where id = j.id;
    update agents set state = ''mirror_ready''
      where id = j.agent_id and state = ''feed_submitted'';
  elsif p_outcome = ''needs_more_evidence'' then
    update jobs set status = ''done'', completed_at = now() where id = j.id;
    update agents set state = ''commissioning''
      where id = j.agent_id and state = ''feed_submitted'';
  else
    update jobs set status = ''failed'', completed_at = now(),
        error = coalesce(p_error, ''FOOUND could not finish reading. Try again.'')
      where id = j.id;
    update agents set state = ''commissioning''
      where id = j.agent_id and state = ''feed_submitted'';
  end if;

  select state into s from agents where id = j.agent_id;
  return jsonb_build_object(''status'',''finalized'', ''outcome'', p_outcome,
    ''agent_state'', s, ''swept_reading_items'', swept);
end';
revoke execute on function finalize_synthesis(uuid, text, text) from public, anon, authenticated;
grant execute on function finalize_synthesis(uuid, text, text) to service_role;
