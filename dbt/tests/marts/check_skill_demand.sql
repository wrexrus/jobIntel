with expected as (
    select
        skill_id,
        count(distinct job_id) as total_jobs,
        count(distinct job_id) filter (where not is_duplicate) as deduplicated_jobs
    from {{ ref('int_job_skills') }}
    group by skill_id
), actual as (
    select skill_id, total_jobs, deduplicated_jobs
    from {{ ref('mart_skill_demand') }}
)

(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
