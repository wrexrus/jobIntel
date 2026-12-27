{{ config(materialized='view') }}

with mentions as (
    select
        skill_id,
        skill_name,
        count(*) as total_jobs,
        count(*) filter (where not is_duplicate) as deduplicated_jobs
    from {{ ref('int_job_skills') }}
    group by skill_id, skill_name
)

select
    m.*,
    round(100.0 * m.total_jobs / nullif(o.total_jobs, 0), 2) as demand_pct,
    round(100.0 * m.deduplicated_jobs / nullif(o.deduplicated_jobs, 0), 2) as deduplicated_demand_pct
from mentions as m
cross join {{ ref('mart_market_overview') }} as o
