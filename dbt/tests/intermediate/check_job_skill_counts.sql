with expected as (
    select j.job_id, count(distinct l.skill_id) as skill_count
    from {{ ref('stg_jobs') }} as j
    left join {{ ref('stg_job_skills') }} as l using (job_id)
    group by j.job_id
)

select job_id
from expected as e
full join {{ ref('int_job_skill_counts') }} as c using (job_id)
where e.skill_count is distinct from c.skill_count
