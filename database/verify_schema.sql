-- Run with psql -X -U jobintel_user -d jobintel -f database/verify_schema.sql
-- When run as postgres, also test restricted parent deletes and switch to
-- the application role for the remaining checks. No DDL is performed.
-- Explicit negative test IDs avoid advancing the production identity sequences.
\set ON_ERROR_STOP on
\pset pager off
SELECT current_database(), current_user;
SELECT tablename, tableowner FROM pg_tables
WHERE schemaname = 'ingestion' ORDER BY tablename;

BEGIN ISOLATION LEVEL REPEATABLE READ;
SET LOCAL search_path = pg_catalog, ingestion;
SET LOCAL lock_timeout = '5s';
SELECT current_user = 'postgres' AS is_admin \gset
\if :is_admin
SET LOCAL ROLE jobintel_user;
\endif

SELECT table_name, string_agg(column_name || ':' || udt_name ||
       CASE WHEN is_nullable = 'NO' THEN '!' ELSE '?' END ||
       CASE WHEN is_identity = 'YES' THEN identity_generation ELSE '' END,
       ', ' ORDER BY ordinal_position) AS columns
FROM information_schema.columns WHERE table_schema = 'ingestion'
GROUP BY table_name ORDER BY table_name;

SELECT indexname, indexdef FROM pg_indexes
WHERE schemaname = 'ingestion' ORDER BY indexname;
SELECT conrelid::regclass, pg_get_constraintdef(oid) FROM pg_constraint
WHERE connamespace = 'ingestion'::regnamespace AND contype IN ('p','u','c','f')
ORDER BY conrelid, conname;

DO $$
DECLARE
    t text;
    priv text;
    expected boolean;
    test record;
BEGIN
    IF current_user <> 'jobintel_user' OR current_database() <> 'jobintel' THEN
        RAISE EXCEPTION 'Use jobintel_user in jobintel';
    END IF;
    FOREACH t IN ARRAY ARRAY['jobs','extraction_runs','job_observations'] LOOP
        IF (SELECT relowner FROM pg_class WHERE oid = t::regclass) <> 'postgres'::regrole THEN
            RAISE EXCEPTION 'Unexpected owner for %', t;
        END IF;
        FOREACH priv IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE',
                                     'REFERENCES','TRIGGER','MAINTAIN'] LOOP
            expected := priv IN ('SELECT','INSERT') OR
                        (priv = 'UPDATE' AND t <> 'job_observations');
            IF has_table_privilege(t, priv) IS DISTINCT FROM expected
               OR has_table_privilege(t, priv || ' WITH GRANT OPTION') THEN
                RAISE EXCEPTION 'Unexpected % permission on %', priv, t;
            END IF;
        END LOOP;
    END LOOP;

    INSERT INTO extraction_runs (run_id, source, source_run_id, started_at, status, raw_directory)
        OVERRIDING SYSTEM VALUE VALUES (-901, 'verify', 'run1', now(), 'running', 'test');
    INSERT INTO jobs (job_id, source, source_job_id, company_name, title, description,
                      remote, url, source_created_at, first_seen_at, last_seen_at)
        OVERRIDING SYSTEM VALUE VALUES (-901,'verify','job1','demo','test','old',
                                        false,'https://example.invalid',now(),now(),now());
    INSERT INTO job_observations (observation_id, job_id, run_id, observed_at,
                                  raw_data, page_number, record_position)
        OVERRIDING SYSTEM VALUE VALUES (-901,-901,-901,now(),'{"description":"old"}',1,1);
    UPDATE jobs SET description = 'new' WHERE job_id = -901;
    UPDATE extraction_runs SET status = 'completed', total_records = 1 WHERE run_id = -901;
    IF NOT EXISTS (
        SELECT FROM jobs j JOIN job_observations o USING (job_id)
        JOIN extraction_runs r USING (run_id)
        WHERE o.observation_id = -901 AND j.description = 'new'
          AND o.raw_data->>'description' = 'old' AND NOT o.has_conflict
          AND r.status = 'completed' AND j.tags = '{}' AND j.job_types = '{}'
    ) THEN RAISE EXCEPTION 'Snapshot or defaults check failed'; END IF;

    INSERT INTO extraction_runs OVERRIDING SYSTEM VALUE SELECT -902,source,'run2',started_at,completed_at,status,stop_reason,total_pages,total_records,raw_directory FROM extraction_runs WHERE run_id=-901;
    -- Each expected error is caught in its own subtransaction.
    FOR test IN SELECT * FROM (VALUES
        ('23514', $q$UPDATE jobs SET source_job_id='  ' WHERE job_id=-901$q$),
        ('23514', $q$UPDATE jobs SET last_seen_at=now()-interval '1 day' WHERE job_id=-901$q$),
        ('42501', $q$DELETE FROM jobs WHERE job_id=-901$q$),
        ('23514', $q$UPDATE extraction_runs SET status='invalid' WHERE run_id=-901$q$),
        ('23514', $q$UPDATE extraction_runs SET total_pages=-1 WHERE run_id=-901$q$),
        ('23514', $q$UPDATE extraction_runs SET total_records=-1 WHERE run_id=-901$q$),
        ('23514', $q$UPDATE extraction_runs SET completed_at=now()-interval '1 day' WHERE run_id=-901$q$),
        ('42501', $q$DELETE FROM extraction_runs WHERE run_id=-901$q$),
        ('23502', $q$UPDATE jobs SET title=NULL WHERE job_id=-901$q$),
        ('23505', $q$INSERT INTO jobs OVERRIDING SYSTEM VALUE SELECT -901,source,'other',company_name,title,description,location,remote,url,tags,job_types,source_created_at,first_seen_at,last_seen_at FROM jobs WHERE job_id=-901$q$),
        ('23505', $q$INSERT INTO extraction_runs OVERRIDING SYSTEM VALUE SELECT -901,source,'other',started_at,completed_at,status,stop_reason,total_pages,total_records,raw_directory FROM extraction_runs WHERE run_id=-901$q$),
        ('23505', $q$INSERT INTO jobs OVERRIDING SYSTEM VALUE SELECT -902,source,source_job_id,company_name,title,description,location,remote,url,tags,job_types,source_created_at,first_seen_at,last_seen_at FROM jobs WHERE job_id=-901$q$),
        ('23505', $q$INSERT INTO extraction_runs OVERRIDING SYSTEM VALUE SELECT -902,source,source_run_id,started_at,completed_at,status,stop_reason,total_pages,total_records,raw_directory FROM extraction_runs WHERE run_id=-901$q$),
        ('23505', $q$INSERT INTO job_observations OVERRIDING SYSTEM VALUE VALUES (-901,-901,-902,now(),'{}',1,1,false)$q$),
        ('23505', $q$INSERT INTO job_observations OVERRIDING SYSTEM VALUE VALUES (-902,-901,-901,now(),'{}',1,1,false)$q$),
        ('23503', $q$INSERT INTO job_observations OVERRIDING SYSTEM VALUE VALUES (-902,-903,-901,now(),'{}',1,1,false)$q$),
        ('23503', $q$INSERT INTO job_observations OVERRIDING SYSTEM VALUE VALUES (-902,-901,-903,now(),'{}',1,1,false)$q$),
        ('23514', $q$INSERT INTO job_observations OVERRIDING SYSTEM VALUE VALUES (-902,-901,-902,now(),'[]',1,1,false)$q$),
        ('23514', $q$INSERT INTO job_observations OVERRIDING SYSTEM VALUE VALUES (-902,-901,-902,now(),'{}',0,1,false)$q$),
        ('23514', $q$INSERT INTO job_observations OVERRIDING SYSTEM VALUE VALUES (-902,-901,-902,now(),'{}',1,0,false)$q$),
        ('42501', $q$UPDATE job_observations SET has_conflict=true WHERE observation_id=-901$q$),
        ('42501', $q$DELETE FROM job_observations WHERE observation_id=-901$q$)
    ) AS cases(code, statement) LOOP
        BEGIN
            EXECUTE test.statement;
            RAISE EXCEPTION 'Unexpected success: %', test.statement;
        EXCEPTION WHEN OTHERS THEN
            IF SQLSTATE <> test.code THEN RAISE; END IF;
        END;
    END LOOP;
END $$;
SELECT 'Permission, snapshot and constraint checks passed' AS result;
\if :is_admin
RESET ROLE;
DO $$
BEGIN
    BEGIN
        DELETE FROM ingestion.jobs WHERE job_id = -901;
        RAISE EXCEPTION 'Unexpected delete of referenced job';
    EXCEPTION WHEN restrict_violation OR foreign_key_violation THEN NULL;
    END;
    BEGIN
        DELETE FROM ingestion.extraction_runs WHERE run_id = -901;
        RAISE EXCEPTION 'Unexpected delete of referenced run';
    EXCEPTION WHEN restrict_violation OR foreign_key_violation THEN NULL;
    END;
END $$;
SELECT 'Parent delete restrictions passed' AS result;
\endif
SET LOCAL ROLE jobintel_user;
DO $$
BEGIN
    UPDATE ingestion.extraction_runs
       SET load_status='completed', loaded_records=1, duplicate_records=0,
           rejected_records=0, conflict_records=0, source_checksum=repeat('a',64)
     WHERE run_id=-901;
    BEGIN
        UPDATE ingestion.extraction_runs SET duplicate_records=1 WHERE run_id=-901;
        RAISE EXCEPTION 'Inconsistent load counts accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        UPDATE ingestion.extraction_runs SET source_checksum='invalid' WHERE run_id=-901;
        RAISE EXCEPTION 'Invalid checksum accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;
ROLLBACK;
SELECT (SELECT count(*) FROM ingestion.jobs) AS jobs,
       (SELECT count(*) FROM ingestion.extraction_runs) AS runs,
       (SELECT count(*) FROM ingestion.job_observations) AS observations;
