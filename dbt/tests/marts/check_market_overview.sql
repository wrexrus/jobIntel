with expected as (
    select
        count(distinct j.job_id),
        count(distinct j.content_group_id),
        count(distinct j.company_name),
        count(distinct j.company_name) filter (where not j.is_duplicate),
        count(distinct l.skill_id),
        count(distinct l.skill_id) filter (where not j.is_duplicate)
    from {{ ref('stg_jobs') }} as j
    left join {{ ref('stg_job_skills') }} as l using (job_id)
), actual as (
    select * from {{ ref('mart_market_overview') }}
)

(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
