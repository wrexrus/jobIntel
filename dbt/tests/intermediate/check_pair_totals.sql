select c.job_id
from {{ ref('int_job_skill_counts') }} as c
left join {{ ref('int_skill_pairs') }} as p using (job_id)
group by c.job_id, c.skill_count
having count(p.job_id) <> c.skill_count * (c.skill_count - 1) / 2
