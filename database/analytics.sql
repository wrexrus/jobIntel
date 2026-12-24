-- 1. Companies with the most distinct postings seen across all runs.
SELECT company_name, COUNT(*) AS postings
FROM ingestion.jobs
GROUP BY company_name
ORDER BY postings DESC, company_name
LIMIT 5;

-- 2. Most common known locations.
SELECT location, COUNT(*) AS postings
FROM ingestion.jobs
WHERE location IS NOT NULL
GROUP BY location
ORDER BY postings DESC, location
LIMIT 5;

-- 3. Most common titles, using exact source labels.
SELECT title, COUNT(*) AS postings
FROM ingestion.jobs
GROUP BY title
ORDER BY postings DESC, title
LIMIT 5;

-- 4. Remote share of all distinct postings.
SELECT remote, COUNT(*) AS postings,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS percentage
FROM ingestion.jobs
GROUP BY remote
ORDER BY remote DESC;

-- 5. First sightings versus all observations per run.
SELECT r.source_run_id, COUNT(*) AS observed,
       COUNT(*) FILTER (WHERE j.first_seen_at = o.observed_at) AS new_postings
FROM ingestion.job_observations o
JOIN ingestion.jobs j USING (job_id)
JOIN ingestion.extraction_runs r USING (run_id)
GROUP BY r.source_run_id
ORDER BY r.source_run_id;

-- 6. Compare consecutive raw descriptions, including HTML changes.
WITH history AS (
    SELECT job_id, raw_data->>'description' AS description,
           LAG(raw_data->>'description') OVER (
               PARTITION BY job_id ORDER BY observed_at, run_id
           ) AS previous
    FROM ingestion.job_observations
)
SELECT COUNT(DISTINCT job_id) AS changed_jobs, COUNT(*) AS description_changes
FROM history
WHERE previous IS NOT NULL AND description <> previous;
