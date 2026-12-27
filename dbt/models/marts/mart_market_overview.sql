{{ config(materialized='view') }}

with jobs as (
    select
        count(*) as total_jobs,
        count(*) filter (where not is_duplicate) as deduplicated_jobs,
        count(distinct company_name) as total_companies,
        count(distinct company_name) filter (where not is_duplicate) as deduplicated_companies
    from {{ ref('int_job_skill_counts') }}
), skills as (
    select
        count(distinct skill_id) as total_skills,
        count(distinct skill_id) filter (where not is_duplicate) as deduplicated_skills
    from {{ ref('int_job_skills') }}
)

select jobs.*, skills.*
from jobs cross join skills
