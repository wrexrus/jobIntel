{{ config(materialized='view') }}

select
    j.job_id,
    j.job_title,
    j.company_name,
    j.location,
    j.posted_date,
    j.is_remote,
    j.content_group_id,
    j.is_duplicate,
    s.skill_id,
    s.skill_name
from {{ ref('stg_job_skills') }} as link
join {{ ref('stg_jobs') }} as j on link.job_id = j.job_id
join {{ ref('stg_skills') }} as s on link.skill_id = s.skill_id
