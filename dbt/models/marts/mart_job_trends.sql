{{ config(materialized='view') }}

select
    posted_date,
    count(*) as total_jobs,
    count(*) filter (where not is_duplicate) as deduplicated_jobs
from {{ ref('int_job_skill_counts') }}
group by posted_date
