#!/bin/sh
# Make root-mounted read-only Docker secrets readable only by Postgres in tmpfs.
set -eu
for key in postgres.password owner.password db.password; do
  cp "/run/secrets/$key" "/run/postgresql/$key"
  chown postgres:postgres "/run/postgresql/$key"
  chmod 600 "/run/postgresql/$key"
done
exec docker-entrypoint.sh postgres -c log_statement=none -c log_min_error_statement=panic -c log_parameter_max_length_on_error=0
