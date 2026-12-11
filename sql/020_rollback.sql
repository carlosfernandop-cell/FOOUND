-- ============================================================================
-- FOOUND — Migration 020 ROLLBACK (portraits owner read)
--
-- Restores the select policy exactly as migration 015 defines it: anyone may
-- select (and so list) every object in 'portraits'. Only for an emergency in
-- which the owner read breaks a portrait upload; the listing it reopens is
-- the reason 020 exists.
--
-- Paste-safe, idempotent.
-- ============================================================================

drop policy if exists portraits_owner_read on storage.objects;
drop policy if exists portraits_public_read on storage.objects;
create policy portraits_public_read on storage.objects
  for select using (bucket_id = 'portraits');
