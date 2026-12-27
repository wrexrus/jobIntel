-- Run once using psql -X as postgres on jobintel.
\set ON_ERROR_STOP on
DO $$
BEGIN
    IF current_database() <> 'jobintel' OR current_user <> 'postgres'
       OR to_regrole('jobintel_dbt') IS NOT NULL OR to_regnamespace('analytics') IS NOT NULL
    THEN RAISE EXCEPTION 'Check database, administrator and existing dbt objects'; END IF;
END $$;
BEGIN;
\ir grants_dbt.sql
SET LOCAL ROLE jobintel_dbt;
\ir verify_dbt.sql
ROLLBACK;
DO $$
BEGIN
    IF to_regrole('jobintel_dbt') IS NOT NULL OR to_regnamespace('analytics') IS NOT NULL
    THEN RAISE EXCEPTION 'Trial objects survived rollback'; END IF;
END $$;
SELECT 'Trial passed and rolled back' AS result;
BEGIN;
\ir grants_dbt.sql
\echo Choose a new password for jobintel_dbt and enter it twice.
\password jobintel_dbt
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_authid WHERE rolname='jobintel_dbt' AND rolpassword IS NOT NULL)
    THEN RAISE EXCEPTION 'dbt password was not set'; END IF;
END $$;
COMMIT;
SELECT 'Committed empty analytics schema and dbt grants' AS result;
