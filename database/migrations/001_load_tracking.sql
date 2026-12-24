-- Apply once as postgres in jobintel, inside a transaction.
-- Existing runs stay pending until database.load --backfill verifies their snapshots.
DO $$
BEGIN
    IF current_database() <> 'jobintel' OR current_user <> 'postgres' THEN
        RAISE EXCEPTION 'Connect to jobintel as postgres';
    END IF;
END $$;

ALTER TABLE ingestion.extraction_runs
    ADD COLUMN load_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (load_status IN ('pending','completed','partial','failed')),
    ADD COLUMN loaded_at TIMESTAMPTZ,
    ADD COLUMN loaded_records INTEGER CHECK (loaded_records >= 0),
    ADD COLUMN duplicate_records INTEGER CHECK (duplicate_records >= 0),
    ADD COLUMN rejected_records INTEGER CHECK (rejected_records >= 0),
    ADD COLUMN conflict_records INTEGER CHECK (conflict_records >= 0),
    ADD COLUMN source_checksum TEXT CHECK (source_checksum ~ '^[0-9a-f]{64}$'),
    ADD CONSTRAINT chk_load_totals CHECK (
        load_status IN ('pending','failed') OR (
            status = 'completed' AND source_checksum IS NOT NULL
            AND num_nulls(total_records, loaded_records, duplicate_records,
                          rejected_records, conflict_records) = 0
            AND total_records = loaded_records + duplicate_records + rejected_records
            AND conflict_records <= loaded_records
            AND (load_status = 'partial') = (rejected_records > 0)
        )
    );
