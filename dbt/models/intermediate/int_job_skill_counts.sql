{{ config(materialized='view') }}

with counts as (
    select job_id, count(*) as skill_count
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
    j.content_group_id,
    j.is_duplicate,
    coalesce(c.skill_count, 0) as skill_count
from {{ ref('stg_jobs') }} as j
left join counts as c on j.job_id = c.job_id
