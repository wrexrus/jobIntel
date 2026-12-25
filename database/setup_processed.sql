-- Run once from the repository root with psql -X -U postgres -d jobintel -f database/setup_processed.sql
\set ON_ERROR_STOP on
SET lock_timeout = '5s';
BEGIN;
\ir migrations/002_processed.sql
\ir verify_processed.sql
ROLLBACK;

DO $$
BEGIN
    IF to_regnamespace('processed') IS NOT NULL THEN
        RAISE EXCEPTION 'Trial did not roll back';
    END IF;
END $$;
SELECT 'Trial rolled back' AS result;

BEGIN;
\ir migrations/002_processed.sql
-- Keep synthetic writes and sequence usage entirely in the trial.
DO $$
BEGIN
    IF EXISTS (SELECT FROM processed.jobs) OR EXISTS (SELECT FROM processed.skills)
       OR EXISTS (SELECT FROM processed.job_skills) THEN
        RAISE EXCEPTION 'Probe rows survived rollback';
    END IF;
END $$;
\set ON_ERROR_STOP off
COMMIT;
\if :ERROR
    \qecho Commit failed :LAST_ERROR_MESSAGE
    \set ON_ERROR_STOP on
    DO $$ BEGIN RAISE EXCEPTION 'Commit failed'; END $$;
\endif
\set ON_ERROR_STOP on
SELECT 'Committed empty processed tables' AS result;
