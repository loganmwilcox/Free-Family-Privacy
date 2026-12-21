#!/bin/sh
set -eu
export APP_PASSWORD="$(cat /run/postgresql/db.password)"
export OWNER_PASSWORD="$(cat /run/postgresql/owner.password)"
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v ON_ERROR_STOP=1 <<'SQL'
\getenv app_password APP_PASSWORD
\getenv owner_password OWNER_PASSWORD
CREATE ROLE privacy_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE privacy LOGIN PASSWORD :'app_password';
REVOKE ALL ON DATABASE privacy FROM PUBLIC;
GRANT CONNECT ON DATABASE privacy TO privacy, privacy_owner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CREATE, USAGE ON SCHEMA public TO privacy_owner;
GRANT USAGE ON SCHEMA public TO privacy;
ALTER DEFAULT PRIVILEGES FOR ROLE privacy_owner IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO privacy;
ALTER DEFAULT PRIVILEGES FOR ROLE privacy_owner IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO privacy;
SQL
unset APP_PASSWORD OWNER_PASSWORD
