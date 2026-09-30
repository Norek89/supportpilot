#!/bin/sh
# Runs once on first container start (docker-entrypoint-initdb.d).
# Creates the runtime roles. Tables are owned by $POSTGRES_USER, which only migrations use.
#   app_user     – application runtime, subject to Row-Level Security
#   app_platform – superadmin area only, BYPASSRLS
set -eu

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  -v db="$POSTGRES_DB" \
  -v app_pw="$APP_DB_PASSWORD" \
  -v platform_pw="$PLATFORM_DB_PASSWORD" <<'SQL'
CREATE ROLE app_user LOGIN PASSWORD :'app_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE app_platform LOGIN PASSWORD :'platform_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;

REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO app_user, app_platform;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO app_user, app_platform;
SQL
