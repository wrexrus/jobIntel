-- Run with psql -1 as jobintel_dbt or after SET LOCAL ROLE inside a transaction.
\set ON_ERROR_STOP on
SAVEPOINT dbt_checks;
DO $$
BEGIN
    IF current_user <> 'jobintel_dbt' OR current_database() <> 'jobintel'
       OR has_database_privilege('jobintel', 'CREATE,TEMP')
       OR has_schema_privilege('ingestion', 'USAGE,CREATE')
       OR has_schema_privilege('processed', 'CREATE')
       OR has_schema_privilege('public', 'CREATE')
       OR has_schema_privilege('jobintel_user','analytics','CREATE')
       OR EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND
                  (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
       OR EXISTS (SELECT FROM pg_auth_members WHERE member=current_user::regrole)
       OR EXISTS (
           SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
           WHERE n.nspname IN ('ingestion','processed') AND c.relkind IN ('r','p','v','m')
           AND (has_table_privilege(c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
                OR (n.nspname='ingestion' AND has_table_privilege(c.oid,'SELECT')))
       ) THEN RAISE EXCEPTION 'Unexpected dbt privileges'; END IF;
    BEGIN
        PERFORM 1 FROM ingestion.jobs LIMIT 1;
        RAISE EXCEPTION 'Unexpected ingestion read';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    BEGIN
        UPDATE processed.jobs SET remote=remote WHERE false;
        RAISE EXCEPTION 'Unexpected processed update';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END $$;
CREATE VIEW analytics.dbt_probe_view AS
    SELECT j.job_id, s.skill_name FROM processed.jobs j
    JOIN processed.job_skills js USING (job_id)
    JOIN processed.skills s USING (skill_id);
CREATE TABLE analytics.dbt_probe_table AS SELECT count(*) AS links FROM analytics.dbt_probe_view;
SELECT current_user, links FROM analytics.dbt_probe_table;
ROLLBACK TO dbt_checks;
RELEASE dbt_checks;
