select j.job_id, j.content_group_id
from {{ ref('stg_jobs') }} as j
left join {{ ref('stg_jobs') }} as representative
    on j.content_group_id = representative.job_id
where representative.job_id is null
   or representative.content_group_id <> representative.job_id
   or j.is_duplicate is distinct from (j.job_id <> j.content_group_id)
