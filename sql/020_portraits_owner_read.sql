-- ============================================================================
-- FOOUND — Migration 020: portraits are read by their owner, served by URL
--
-- Why (seen 2026-12-09 in the Supabase dashboard): migration 015 gave every
-- client a SELECT policy on every object in the 'portraits' bucket. Anyone
-- with the public key could list every portrait and the account id in its
-- path. Supabase flags it: "Clients can list all files in this bucket."
--
-- A public bucket serves its files through the public URL without any SELECT
-- policy, so a Candidate page still shows its portrait to everyone. Listing
-- and reading through the API become the owner's alone. The owner still needs
-- that to replace a portrait (upsert reads before it writes).
--
-- What this changes: one policy. portraits_public_read is dropped, and
-- portraits_owner_read lets a signed in person select only objects under
-- their own <uid>/ folder. Writes (portraits_owner_write, _replace), the
-- bucket (public, 5 MB, JPEG only) and the 'feeds' policies are unchanged.
--
-- Approved by Carlos on 11 December 2026. Rollback: sql/020_rollback.sql.
-- Paste-safe, idempotent.
-- ============================================================================

drop policy if exists portraits_public_read on storage.objects;
drop policy if exists portraits_owner_read on storage.objects;
create policy portraits_owner_read on storage.objects
  for select using (
    bucket_id = 'portraits'
    and (storage.foldername(name))[1] = auth.uid()::text);
