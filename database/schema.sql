-- Run once with psql -X -U postgres -d jobintel -f database/schema.sql
\set ON_ERROR_STOP on
BEGIN;
DO $$
BEGIN
    IF current_database() <> 'jobintel' OR current_user <> 'postgres' THEN
        RAISE EXCEPTION 'Connect to jobintel as postgres';
    END IF;
END $$;

CREATE TABLE ingestion.extraction_runs (
    run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source TEXT NOT NULL,
    source_run_id TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed', 'unknown')),
    stop_reason TEXT,
    total_pages INTEGER CHECK (total_pages >= 0),
    total_records INTEGER CHECK (total_records >= 0),
    raw_directory TEXT NOT NULL,
    CONSTRAINT uq_extraction_run UNIQUE (source, source_run_id),
    CONSTRAINT chk_run_time CHECK (completed_at >= started_at)
);

CREATE TABLE ingestion.jobs (
    job_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source TEXT NOT NULL,
    source_job_id TEXT NOT NULL,
    company_name TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    location TEXT,
    remote BOOLEAN NOT NULL,
    url TEXT NOT NULL,
    tags TEXT[] NOT NULL DEFAULT '{}',
    job_types TEXT[] NOT NULL DEFAULT '{}',
    source_created_at TIMESTAMPTZ NOT NULL,
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_source_job UNIQUE (source, source_job_id),
    CONSTRAINT chk_source_job_id CHECK (BTRIM(source_job_id) <> ''),
    CONSTRAINT chk_job_seen_time CHECK (last_seen_at >= first_seen_at)
);

CREATE TABLE ingestion.job_observations (
    observation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id BIGINT NOT NULL REFERENCES ingestion.jobs(job_id) ON DELETE RESTRICT,
    run_id BIGINT NOT NULL REFERENCES ingestion.extraction_runs(run_id) ON DELETE RESTRICT,
    observed_at TIMESTAMPTZ NOT NULL,
    raw_data JSONB NOT NULL,
    page_number INTEGER NOT NULL CHECK (page_number > 0),
    record_position INTEGER NOT NULL CHECK (record_position > 0),
    has_conflict BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_job_observation UNIQUE (job_id, run_id),
    CONSTRAINT chk_raw_data CHECK (jsonb_typeof(raw_data) = 'object')
);

CREATE INDEX idx_jobs_company_name ON ingestion.jobs (company_name);
CREATE INDEX idx_jobs_last_seen_at ON ingestion.jobs (last_seen_at);
CREATE INDEX idx_observations_run_id ON ingestion.job_observations (run_id);

GRANT SELECT, INSERT, UPDATE ON ingestion.jobs, ingestion.extraction_runs TO jobintel_user;
GRANT SELECT, INSERT ON ingestion.job_observations TO jobintel_user;
COMMIT;
