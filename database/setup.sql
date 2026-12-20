-- Run once from the repository root using psql as postgres, connected to postgres.
-- Use psql -X -h localhost -U postgres -d postgres -f database/setup.sql
-- CREATE DATABASE must run outside a transaction. Inspect partial installs before retrying.
\set ON_ERROR_STOP on
DO $$
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres' THEN
        RAISE EXCEPTION 'Connect to postgres as postgres before setup';
    END IF;
    IF EXISTS (SELECT FROM pg_database WHERE datname = 'jobintel')
       OR EXISTS (SELECT FROM pg_roles WHERE rolname = 'jobintel_user') THEN
        RAISE EXCEPTION 'Database or role already exists. Inspect before proceeding';
    END IF;
END
$$;

CREATE DATABASE jobintel OWNER postgres;
REVOKE ALL PRIVILEGES ON DATABASE jobintel FROM PUBLIC;
\connect jobintel

BEGIN;
CREATE ROLE jobintel_user WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
\echo Choose a new password for jobintel_user and confirm it.
\password jobintel_user
GRANT CONNECT ON DATABASE jobintel TO jobintel_user;
CREATE SCHEMA ingestion AUTHORIZATION postgres;
GRANT USAGE ON SCHEMA ingestion TO jobintel_user;
COMMIT;

\echo Sign in with the new jobintel_user password to verify access.
\connect jobintel jobintel_user
\ir verify.sql
