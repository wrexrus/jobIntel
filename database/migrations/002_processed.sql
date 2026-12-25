-- Apply through database/setup_processed.sql inside a transaction.
DO $$
BEGIN
    IF current_database() <> 'jobintel' OR current_user <> 'postgres' THEN
        RAISE EXCEPTION 'Expected postgres on jobintel';
    END IF;
END $$;

CREATE SCHEMA processed AUTHORIZATION postgres;
REVOKE ALL ON SCHEMA processed FROM PUBLIC;

CREATE TABLE processed.jobs (
    job_id bigint PRIMARY KEY REFERENCES ingestion.jobs(job_id) ON DELETE RESTRICT,
    standardized_title text NOT NULL CHECK (standardized_title ~ '[^[:space:]]'),
    company_name text NOT NULL CHECK (company_name ~ '[^[:space:]]'),
    standardized_location text CHECK (standardized_location ~ '[^[:space:]]'),
    clean_description text NOT NULL CHECK (clean_description ~ '[^[:space:]]'),
    posted_date date NOT NULL,
    remote boolean NOT NULL,
    missing_fields text[] NOT NULL DEFAULT '{}',
    content_group_id bigint NOT NULL REFERENCES processed.jobs(job_id)
        DEFERRABLE INITIALLY DEFERRED,
    processed_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (missing_fields <@ ARRAY['location', 'tags', 'job_types']),
    CHECK ((standardized_location IS NULL) = ('location' = ANY(missing_fields)))
);

CREATE TABLE processed.skills (
    skill_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    skill_name text NOT NULL CHECK (skill_name ~ '[^[:space:]]' AND skill_name = btrim(skill_name))
);
CREATE UNIQUE INDEX uq_skills_name ON processed.skills (lower(skill_name));

CREATE TABLE processed.job_skills (
    job_id bigint REFERENCES processed.jobs(job_id) ON DELETE RESTRICT,
    skill_id bigint REFERENCES processed.skills(skill_id) ON DELETE RESTRICT,
    PRIMARY KEY (job_id, skill_id)
);
CREATE INDEX idx_job_skills_skill ON processed.job_skills (skill_id, job_id);
CREATE INDEX idx_jobs_group ON processed.jobs (content_group_id);
CREATE INDEX idx_jobs_posted ON processed.jobs (posted_date);

REVOKE ALL ON ALL TABLES IN SCHEMA processed FROM PUBLIC;
GRANT USAGE ON SCHEMA processed TO jobintel_user;
GRANT SELECT, INSERT, UPDATE ON processed.jobs TO jobintel_user;
GRANT SELECT, INSERT ON processed.skills TO jobintel_user;
GRANT SELECT, INSERT, DELETE ON processed.job_skills TO jobintel_user;
