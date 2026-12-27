-- Run with psql -X -h localhost -U postgres -d jobintel -f database/setup_api.sql
\set ON_ERROR_STOP on
DO $$
BEGIN
    IF current_database() <> 'jobintel' OR current_user <> 'postgres'
       OR to_regrole('jobintel_api') IS NOT NULL THEN
        RAISE EXCEPTION 'Check administrator, database and existing API role';
    END IF;
END $$;
BEGIN;
\ir grants_api.sql
SET LOCAL ROLE jobintel_api;
\ir verify_api.sql
ROLLBACK;
DO $$
BEGIN
    IF to_regrole('jobintel_api') IS NOT NULL THEN
        RAISE EXCEPTION 'Trial role survived rollback';
    END IF;
END $$;
\echo Rollback confirmed. Choose and confirm a new jobintel_api password.
BEGIN;
\ir grants_api.sql
\password jobintel_api
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_authid WHERE rolname='jobintel_api' AND rolpassword IS NOT NULL)
        THEN RAISE EXCEPTION 'API password missing'; END IF;
END $$;
SET LOCAL ROLE jobintel_api;
\ir verify_api.sql
COMMIT;
