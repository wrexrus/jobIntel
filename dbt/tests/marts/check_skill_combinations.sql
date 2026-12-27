with expected as (
    select
        skill_a_id, skill_b_id,
        count(distinct job_id) as total_jobs,
        count(distinct job_id) filter (where not is_duplicate) as deduplicated_jobs
    from {{ ref('int_skill_pairs') }}
    group by skill_a_id, skill_b_id
), actual as (
    select skill_a_id, skill_b_id, total_jobs, deduplicated_jobs
    from {{ ref('mart_skill_combinations') }}
)

(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
