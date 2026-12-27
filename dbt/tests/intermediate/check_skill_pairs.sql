select p.job_id, p.skill_a_id, p.skill_b_id
from {{ ref('int_skill_pairs') }} as p
left join {{ ref('stg_job_skills') }} as a
    on p.job_id = a.job_id and p.skill_a_id = a.skill_id
left join {{ ref('stg_job_skills') }} as b
    on p.job_id = b.job_id and p.skill_b_id = b.skill_id
group by p.job_id, p.skill_a_id, p.skill_b_id
having p.skill_a_id >= p.skill_b_id or count(*) <> 1
    or count(a.skill_id) = 0 or count(b.skill_id) = 0
