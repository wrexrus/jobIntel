{{ config(materialized='view') }}

select
    a.job_id,
    a.content_group_id,
    a.is_duplicate,
    a.skill_id as skill_a_id,
    a.skill_name as skill_a_name,
    b.skill_id as skill_b_id,
    b.skill_name as skill_b_name
from {{ ref('int_job_skills') }} as a
join {{ ref('int_job_skills') }} as b
    on a.job_id = b.job_id
    -- Keep one orientation and exclude a skill paired with itself.
    and a.skill_id < b.skill_id
