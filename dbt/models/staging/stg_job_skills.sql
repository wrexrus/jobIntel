{{ config(materialized='view') }}

select job_id, skill_id
from {{ source('processed', 'job_skills') }}
