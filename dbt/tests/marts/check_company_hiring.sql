with expected as (
    select
        company_name,
        count(distinct job_id) as total_jobs,
        count(distinct job_id) filter (where not is_duplicate) as deduplicated_jobs
    from {{ ref('stg_jobs') }}
    group by company_name
), actual as (
    select company_name, total_jobs, deduplicated_jobs
    from {{ ref('mart_company_hiring') }}
)

(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
