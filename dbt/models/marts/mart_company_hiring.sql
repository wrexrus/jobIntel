{{ config(materialized='view') }}

select
    company_name,
    count(*) as total_jobs,
    count(*) filter (where not is_duplicate) as deduplicated_jobs
from {{ ref('int_job_skill_counts') }}
group by company_name
