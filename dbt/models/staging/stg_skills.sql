{{ config(materialized='view') }}

select skill_id, skill_name
from {{ source('processed', 'skills') }}
