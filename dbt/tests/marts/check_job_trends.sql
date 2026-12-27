with expected as (
    select
        posted_date,
        count(distinct job_id) as total_jobs,
        count(distinct job_id) filter (where not is_duplicate) as deduplicated_jobs
    from {{ ref('stg_jobs') }}
    group by posted_date
), actual as (
    select posted_date, total_jobs, deduplicated_jobs
    from {{ ref('mart_job_trends') }}
)

(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
