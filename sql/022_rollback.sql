-- Remove the reader after reverting the member app and worker.
begin;
drop function if exists public.search_activity(uuid);
drop function if exists public.record_search_clock(timestamptz, boolean, timestamptz, timestamptz);
drop table if exists public.search_clock;
commit;
