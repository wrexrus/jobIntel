{{ config(materialized='view') }}

with skills as (
    select job_id, array_agg(skill_name order by skill_name) as skills
    from {{ ref('int_job_skills') }}
    group by job_id
)

select
    j.job_id,
    j.job_title,
    j.company_name,
    j.location,
    j.posted_date,
    j.is_remote,
    j.is_duplicate,
    coalesce(s.skills, array[]::text[]) as skills,
    left(p.clean_description, 240) as description_preview
from {{ ref('stg_jobs') }} as j
join {{ source('processed', 'jobs') }} as p using (job_id)
left join skills as s using (job_id)
