-- ============================================================================
-- FOOUND — Migration 019: an interrupted read never blames the person's files
--
-- Why (verified 2026-12-07): every read since 30 November failed because the
-- reading model was retired (fixed in the runner, PR #50). Each failure went
-- through finalize_synthesis(job, 'failed'), which marks every file it was
-- reading as failed with "FOOUND could not finish reading this. Remove it and
-- try again." The fault was FOOUND's, yet the person was told to remove a
-- good file and upload it again. The same happens when the runner crashes,
-- when the model's answer cannot be validated, when a door refuses mid read,
-- and when the janitor closes a job whose runner died.
--
-- What this changes: finalize_synthesis(uuid, text, text) gains one outcome,
-- 'interrupted', with the same signature, the same service only grant and
-- the same finalizer marker. For 'interrupted':
--
--   FILES     Every row this job was reading goes back to received, with no
--             failure reason. It is held exactly as before the request and
--             is ready to be read again. Nothing is judged, nothing deleted.
--   JOB       The job fails with copy that says the problem was FOOUND's
--             and that nothing was lost. The agent state moves exactly as
--             for 'failed'.
--
-- 'failed', 'mirror_ready' and 'needs_more_evidence' behave exactly as
-- before. 'failed' stays for causes that are about what was shared (the
-- batch is too large to read at once).
--
-- One repair, scoped and recorded: files that 'failed' swept for a job that
-- ended with the default abort copy on or after 30 November 2026 (the
-- retired model) go back to received. These are exactly the rows the old
-- sweep blamed for FOOUND's fault; any other failed row is untouched.
--
-- Paste-safe, idempotent. Rollback: 019_rollback.sql.
-- ============================================================================

create or replace function finalize_synthesis(p_job uuid, p_outcome text, p_error text default null)
returns jsonb
language plpgsql security definer set search_path = public as '
declare j jobs%rowtype; s text; swept int := 0; released int := 0;
begin
  if p_outcome not in (''mirror_ready'',''needs_more_evidence'',''failed'',''interrupted'') then
    raise exception ''invalid_outcome'';
  end if;
  select * into j from jobs where id = p_job for update;
  if j.id is null then raise exception ''no_such_job''; end if;
  if j.type <> ''synthesize'' then raise exception ''not_synthesize''; end if;
  if j.status <> ''running'' then raise exception ''job_not_running''; end if;
  perform 1 from agents where id = j.agent_id for update;

  if p_outcome = ''interrupted'' then
    update evidence_items
       set status = ''received'',
           failure_reason = null
     where submitted_in = j.id and status = ''reading'';
    get diagnostics released = row_count;
  else
    update evidence_items
       set status = ''failed'',
           failure_reason = ''FOOUND could not finish reading this. Remove it and try again.''
     where submitted_in = j.id and status = ''reading'';
    get diagnostics swept = row_count;
  end if;

  perform set_config(''foound.synthesis_finalize'', j.id::text, true);

  if p_outcome = ''mirror_ready'' then
    update jobs set status = ''done'', completed_at = now() where id = j.id;
    update agents set state = ''mirror_ready''
      where id = j.agent_id and state = ''feed_submitted'';
  elsif p_outcome = ''needs_more_evidence'' then
    update jobs set status = ''done'', completed_at = now() where id = j.id;
    update agents set state = ''commissioning''
      where id = j.agent_id and state = ''feed_submitted'';
  elsif p_outcome = ''interrupted'' then
    update jobs set status = ''failed'', completed_at = now(),
        error = coalesce(p_error, ''The problem was mine, not your files. Everything you shared is still here, ready to read again.'')
      where id = j.id;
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
    ''agent_state'', s, ''swept_reading_items'', swept,
    ''released_reading_items'', released);
end';
revoke execute on function finalize_synthesis(uuid, text, text) from public, anon, authenticated;
grant execute on function finalize_synthesis(uuid, text, text) to service_role;

-- The repair: rows the old sweep blamed for the retired model.
update evidence_items ei
   set status = 'received', failure_reason = null
  from jobs j
 where ei.submitted_in = j.id
   and j.type = 'synthesize' and j.status = 'failed'
   and j.error = 'FOOUND could not finish reading. Try again.'
   and j.completed_at >= '2026-11-30T00:00:00Z'
   and ei.status = 'failed'
   and ei.failure_reason = 'FOOUND could not finish reading this. Remove it and try again.';
