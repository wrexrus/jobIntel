-- Reconcile each search row with the processed posting and its canonical skill links.
with expected_skills as (
    select l.job_id, array_agg(distinct s.skill_name order by s.skill_name) as skills
    from {{ source('processed', 'job_skills') }} as l
    join {{ source('processed', 'skills') }} as s using (skill_id)
    group by l.job_id
)

select job_id
from {{ source('processed', 'jobs') }} as p
full join {{ ref('mart_job_search') }} as m using (job_id)
left join expected_skills as s using (job_id)
where p.job_id is null or m.job_id is null
   or m.job_title is distinct from p.standardized_title
   or m.company_name is distinct from p.company_name
   or m.location is distinct from p.standardized_location
   or m.posted_date is distinct from p.posted_date
   or m.is_remote is distinct from p.remote
   or m.is_duplicate is distinct from (p.job_id <> p.content_group_id)
   or m.skills is distinct from coalesce(s.skills, array[]::text[])
   or m.description_preview is distinct from substring(p.clean_description from 1 for 240)
   or btrim(m.description_preview) = ''
