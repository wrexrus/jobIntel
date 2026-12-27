{{ config(materialized='view') }}

select
    skill_a_id,
    skill_a_name,
    skill_b_id,
    skill_b_name,
    count(*) as total_jobs,
    count(*) filter (where not is_duplicate) as deduplicated_jobs
from {{ ref('int_skill_pairs') }}
group by skill_a_id, skill_a_name, skill_b_id, skill_b_name
