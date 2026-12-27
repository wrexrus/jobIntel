with expected as (
    select job_id, skill_id from {{ ref('stg_job_skills') }}
), actual as (
    select job_id, skill_id from {{ ref('int_job_skills') }}
)

(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
