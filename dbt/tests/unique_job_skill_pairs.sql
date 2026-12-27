select job_id, skill_id
from {{ ref('stg_job_skills') }}
group by job_id, skill_id
having count(*) > 1
