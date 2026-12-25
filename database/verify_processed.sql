-- Transactional probes for setup_processed.sql. Always roll these writes back.
\set ON_ERROR_STOP on
DO $$
BEGIN
    IF current_database() <> 'jobintel' OR current_user <> 'postgres'
       OR EXISTS (SELECT FROM processed.jobs) OR EXISTS (SELECT FROM processed.skills)
       OR EXISTS (SELECT FROM processed.job_skills) THEN
        RAISE EXCEPTION 'Expected new empty processed tables on jobintel';
    END IF;
    -- Synthetic source IDs avoid advancing ingestion identity sequences.
    INSERT INTO ingestion.jobs (job_id, source, source_job_id, company_name, title,
        description, remote, url, source_created_at, first_seen_at, last_seen_at)
    OVERRIDING SYSTEM VALUE
    SELECT id, 'trial', id::text, 'Example', 'Engineer', 'SQL', false,
           'https://example.org', now(), now(), now()
    FROM (VALUES (-701), (-702)) AS sample(id);
END $$;

SET LOCAL ROLE jobintel_user;
SET CONSTRAINTS ALL IMMEDIATE;
DO $$
DECLARE
    skill bigint;
    probe record;
BEGIN
    IF current_user <> 'jobintel_user' OR NOT has_schema_privilege('processed','USAGE')
       OR has_schema_privilege('processed','CREATE') OR EXISTS (
        SELECT FROM (VALUES ('jobs'), ('skills'), ('job_skills')) AS tables(t)
        CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE',
                                'REFERENCES','TRIGGER','MAINTAIN']) AS permissions(p)
        WHERE has_table_privilege('processed.' || t, p) IS DISTINCT FROM
            (p IN ('SELECT','INSERT') OR (t='jobs' AND p='UPDATE')
                                      OR (t='job_skills' AND p='DELETE'))
    ) THEN RAISE EXCEPTION 'Unexpected application privileges'; END IF;

    INSERT INTO processed.jobs (job_id, standardized_title, company_name, standardized_location,
        clean_description, posted_date, remote, missing_fields, content_group_id)
    VALUES (-701,'Engineer','Example','London','SQL',CURRENT_DATE,false,'{}',-701),
           (-702,'Engineer','Example',NULL,'SQL',CURRENT_DATE,false,'{location}',-702);
    UPDATE processed.jobs SET standardized_title='Data Engineer' WHERE job_id=-701;
    INSERT INTO processed.skills(skill_name) VALUES ('SQL') RETURNING skill_id INTO skill;
    INSERT INTO processed.job_skills VALUES (-701,skill), (-702,skill);
    INSERT INTO processed.skills(skill_name) VALUES ('Python');
    INSERT INTO processed.job_skills SELECT -701, skill_id FROM processed.skills WHERE skill_name='Python';
    IF (SELECT count(*) FROM processed.jobs JOIN processed.job_skills USING(job_id)
        JOIN processed.skills USING(skill_id)) <> 3 THEN
        RAISE EXCEPTION 'Many-to-many check failed';
    END IF;

    -- Each rejected statement must fail for the expected reason.
    FOR probe IN SELECT * FROM (VALUES
        ('23505', 'INSERT INTO processed.skills(skill_name) VALUES (''sql'')'),
        ('23505', 'INSERT INTO processed.job_skills SELECT * FROM processed.job_skills LIMIT 1'),
        ('23505', 'INSERT INTO processed.jobs SELECT * FROM processed.jobs LIMIT 1'),
        ('23503', 'INSERT INTO processed.job_skills VALUES (-701,-999)'),
        ('23503', 'INSERT INTO processed.job_skills SELECT -999, skill_id FROM processed.skills'),
        ('23503', 'UPDATE processed.jobs SET content_group_id=-999'),
        ('23503', 'INSERT INTO processed.jobs SELECT -999, standardized_title, company_name,
                   standardized_location, clean_description, posted_date, remote, missing_fields,
                   content_group_id, processed_at FROM processed.jobs LIMIT 1'),
        ('23514', 'INSERT INTO processed.skills(skill_name) VALUES ('' '')'),
        ('23514', 'UPDATE processed.jobs SET standardized_title='''''),
        ('23514', 'UPDATE processed.jobs SET company_name='''''),
        ('23514', 'UPDATE processed.jobs SET clean_description='''''),
        ('23514', 'UPDATE processed.jobs SET standardized_location='' '' WHERE job_id=-701'),
        ('23514', 'UPDATE processed.jobs SET missing_fields=''{unknown}'' WHERE job_id=-701'),
        ('23514', 'UPDATE processed.jobs SET missing_fields=''{}'' WHERE job_id=-702'),
        ('23502', 'UPDATE processed.jobs SET posted_date=NULL'),
        ('42501', 'DELETE FROM processed.jobs'),
        ('42501', 'DELETE FROM processed.skills'),
        ('42501', 'UPDATE processed.skills SET skill_name=''X'''),
        ('42501', 'CREATE TABLE processed.unwanted(id int)')
    ) AS checks(expected, statement)
    LOOP
        BEGIN
            EXECUTE probe.statement;
            RAISE EXCEPTION 'Unexpected success for %', probe.statement;
        EXCEPTION WHEN OTHERS THEN
            IF SQLSTATE <> probe.expected THEN
                RAISE EXCEPTION 'Probe % yielded %: %', probe.statement, SQLSTATE, SQLERRM;
            END IF;
        END;
    END LOOP;
    DELETE FROM processed.job_skills WHERE job_id=-702;
    IF (SELECT count(*) FROM processed.job_skills) <> 2 THEN
        RAISE EXCEPTION 'Link removal failed';
    END IF;
END $$;
RESET ROLE;
SELECT 'Privileges, relationships and rejection probes passed' AS result;
