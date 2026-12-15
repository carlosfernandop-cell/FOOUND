begin;
drop trigger if exists finish_search_delivery on public.editions;
drop function if exists public.finish_search_on_delivery();
drop function if exists public.recover_searches();
commit;
