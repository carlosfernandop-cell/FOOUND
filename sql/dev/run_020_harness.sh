#!/usr/bin/env bash
# Disposable local/CI harness for migration 020 (portraits owner read). NEVER against production.
#
# Applies: test_harness + 000_harness_base + 005 + 006 + extras + 013 + 015 + 020 + test_020,
# then 020_rollback and 020 again, to prove both directions apply cleanly.
#
# Usage:
#   bash sql/dev/run_020_harness.sh
# Env:
#   PGHOST PGPORT PGUSER PGPASSWORD PGDATABASE
#   FOOUND_020_CREATE_DB=1  create/drop a throwaway database (local default
#                           when PGDATABASE is unset)
#   FOOUND_020_KEEP_DB=1    do not drop the database at the end (CI)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

export PGHOST="${PGHOST:-127.0.0.1}"
export PGPORT="${PGPORT:-5432}"
export PGUSER="${PGUSER:-postgres}"
export PGPASSWORD="${PGPASSWORD:-harness}"

CREATED=0
if [[ -z "${PGDATABASE:-}" ]]; then
  export PGDATABASE="foound_020_$$"
  FOOUND_020_CREATE_DB=1
fi

psql_admin() {
  PGDATABASE=postgres psql -v ON_ERROR_STOP=1 "$@"
}

psql_db() {
  psql -v ON_ERROR_STOP=1 "$@"
}

if [[ "${FOOUND_020_CREATE_DB:-}" == "1" ]]; then
  echo "==> creating disposable database ${PGDATABASE}"
  psql_admin -c "drop database if exists ${PGDATABASE};"
  psql_admin -c "create database ${PGDATABASE};"
  CREATED=1
fi

echo "==> applying harness + 005 + 006 + 013 + 015 + 020 (not production)"
psql_db -f sql/test_harness.sql
psql_db -f sql/dev/000_harness_base.sql
psql_db -f sql/005_multiuser.sql
psql_db -f sql/006_jobs.sql
psql_db -f sql/dev/011_harness_extras.sql
psql_db -f sql/013_brief_doors.sql
psql_db -f sql/015_candidate_doors.sql
psql_db -f sql/020_portraits_owner_read.sql

echo "==> running sql/test_migration_020.sql"
psql_db -f sql/test_migration_020.sql

echo "==> rollback, then 020 again"
psql_db -f sql/020_rollback.sql
test "$(psql_db -tAc "select count(*) from pg_policies where schemaname='storage' and tablename='objects' and policyname='portraits_public_read';")" = "1"
psql_db -f sql/020_portraits_owner_read.sql
psql_db -f sql/test_migration_020.sql

echo "==> residue check (portraits and fixture accounts must be gone)"
leftover="$(psql_db -tAc "select (select count(*) from storage.objects where bucket_id='portraits') + (select count(*) from auth.users where email like 'p020%@example.com');")"
if [[ "${leftover}" != "0" ]]; then
  echo "FAIL: leftover 020 fixtures: ${leftover}"
  exit 1
fi
echo "M020 harness residue: 0"

if [[ "${CREATED}" == "1" && "${FOOUND_020_KEEP_DB:-}" != "1" ]]; then
  echo "==> dropping disposable database ${PGDATABASE}"
  psql_admin -c "drop database if exists ${PGDATABASE};"
fi

echo "M020 HARNESS OK"
