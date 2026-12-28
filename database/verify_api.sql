-- Run inside a transaction as jobintel_api. All probes are non-destructive.
DO $$
DECLARE
    mart text;
    allowed text[] := ARRAY['mart_market_overview','mart_skill_demand',
        'mart_skill_combinations','mart_company_hiring','mart_location_demand','mart_job_trends',
        'mart_job_search'];
BEGIN
    IF current_database() <> 'jobintel' OR current_user <> 'jobintel_api'
       OR NOT has_database_privilege('jobintel','CONNECT')
       OR has_database_privilege('jobintel','CREATE,TEMP')
       OR NOT has_schema_privilege('analytics','USAGE')
       OR has_schema_privilege('processed','USAGE')
       OR has_schema_privilege('ingestion','USAGE')
       OR EXISTS (SELECT FROM pg_namespace WHERE has_schema_privilege(oid,'CREATE'))
       OR EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND
           (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
       OR EXISTS (SELECT FROM pg_auth_members WHERE member=current_user::regrole)
       OR EXISTS (
           SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
           WHERE n.nspname IN ('analytics','ingestion','processed','public')
             AND c.relkind IN ('r','p','v','m','f')
             AND (c.relowner=current_user::regrole
                  OR has_table_privilege(c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
                  OR has_any_column_privilege(c.oid,'INSERT,UPDATE,REFERENCES')
                  OR (has_any_column_privilege(c.oid,'SELECT')
                      AND NOT (n.nspname='analytics' AND c.relkind='v'
                               AND c.relname::text=ANY(allowed))))
       ) THEN RAISE EXCEPTION 'Unexpected API privileges'; END IF;

    FOREACH mart IN ARRAY allowed LOOP
        EXECUTE format('SELECT * FROM analytics.%I LIMIT 1', mart);
    END LOOP;
    IF (SELECT array_agg(attname::text ORDER BY attnum)
        FROM pg_attribute WHERE attrelid='analytics.mart_job_search'::regclass
        AND attnum > 0 AND NOT attisdropped) IS DISTINCT FROM
        ARRAY['job_id','job_title','company_name','location','posted_date',
              'is_remote','is_duplicate','skills','description_preview'] THEN
        RAISE EXCEPTION 'Unexpected job search columns';
    END IF;
    FOREACH mart IN ARRAY ARRAY['ingestion.jobs','processed.jobs',
                                'analytics.stg_jobs','analytics.int_job_skills'] LOOP
        BEGIN
            EXECUTE 'SELECT 1 FROM ' || mart || ' LIMIT 1';
            RAISE EXCEPTION 'Unexpected read of %', mart;
        EXCEPTION WHEN insufficient_privilege THEN NULL;
        END;
    END LOOP;
    BEGIN
        UPDATE processed.jobs SET remote=remote WHERE false;
        RAISE EXCEPTION 'Unexpected update access';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    BEGIN
        CREATE TABLE analytics.api_permission_probe (id integer);
        RAISE EXCEPTION 'Unexpected DDL access';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END $$;
