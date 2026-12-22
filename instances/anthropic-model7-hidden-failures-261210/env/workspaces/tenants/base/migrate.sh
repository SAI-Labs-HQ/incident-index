#!/bin/sh
# applies migrations that have not run yet
set -e
cd "$(dirname "$0")"
psql -qX ledgerhub -c "create table if not exists schema_migrations (name text primary key, applied timestamptz default now())" 2>/dev/null
for f in db/*.sql; do
  n=$(basename "$f")
  [ -n "$(psql -qXAt ledgerhub -c "select 1 from schema_migrations where name='$n'")" ] && continue
  psql -qX -v ON_ERROR_STOP=1 ledgerhub -f "$f"
  psql -qX ledgerhub -c "insert into schema_migrations(name) values ('$n')"
  echo "applied $n"
done
