{{ config(materialized='view') }}

select
    job_id,
    standardized_title as job_title,
    company_name,
    standardized_location as location,
    posted_date,
    remote as is_remote,
    content_group_id,
    job_id <> content_group_id as is_duplicate
from {{ source('processed', 'jobs') }}
