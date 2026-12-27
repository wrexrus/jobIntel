{% for name in ['jobs', 'skills', 'job_skills'] %}
select '{{ name }}' as mismatched_source
where (select count(*) from {{ source('processed', name) }})
   <> (select count(*) from {{ ref('stg_' ~ name) }})
{% if not loop.last %}union all{% endif %}
{% endfor %}
