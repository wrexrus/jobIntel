with expected as (
    select
        location,
        count(distinct job_id) as total_jobs,
        count(distinct job_id) filter (where not is_duplicate) as deduplicated_jobs
    from {{ ref('stg_jobs') }}
    group by location
), actual as (
    select location, total_jobs, deduplicated_jobs
    from {{ ref('mart_location_demand') }}
)

(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
