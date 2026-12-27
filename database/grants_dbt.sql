-- Included twice by setup_dbt.sql, first in the rollback trial.
CREATE ROLE jobintel_dbt LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT CONNECT ON DATABASE jobintel TO jobintel_dbt;
GRANT USAGE ON SCHEMA processed TO jobintel_dbt;
GRANT SELECT ON processed.jobs, processed.skills, processed.job_skills TO jobintel_dbt;
CREATE SCHEMA analytics AUTHORIZATION postgres;
REVOKE ALL ON SCHEMA analytics FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA analytics TO jobintel_dbt;
