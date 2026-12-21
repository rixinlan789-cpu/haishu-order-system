#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v app_password="$APP_PASSWORD" <<'SQL'
CREATE ROLE meals LOGIN PASSWORD :'app_password';
ALTER DATABASE meals OWNER TO meals;
GRANT USAGE,CREATE ON SCHEMA public TO meals;
SQL
