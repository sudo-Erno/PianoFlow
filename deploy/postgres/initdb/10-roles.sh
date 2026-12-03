#!/bin/sh
# Corre UNA vez al crear el volumen (como superuser). Crea roles sin privilegios de superuser:
#  - pianoflow_migrator: dueño del esquema; ejecuta migraciones Alembic.
#  - pianoflow_app: solo DML sobre objetos creados por el migrador (api/worker/purge).
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v mpw="$PIANOFLOW_DB_MIGRATOR_PASSWORD" -v apw="$PIANOFLOW_DB_APP_PASSWORD" -v db="$POSTGRES_DB" <<'SQL'
CREATE ROLE pianoflow_migrator LOGIN PASSWORD :'mpw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE pianoflow_app LOGIN PASSWORD :'apw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER DATABASE :"db" OWNER TO pianoflow_migrator;
ALTER SCHEMA public OWNER TO pianoflow_migrator;
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO pianoflow_app;
GRANT USAGE ON SCHEMA public TO pianoflow_app;
ALTER DEFAULT PRIVILEGES FOR ROLE pianoflow_migrator IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO pianoflow_app;
ALTER DEFAULT PRIVILEGES FOR ROLE pianoflow_migrator IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO pianoflow_app;
SQL
