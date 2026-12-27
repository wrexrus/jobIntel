select s.skill_id
from {{ ref('mart_skill_demand') }} as s
cross join {{ ref('mart_market_overview') }} as o
where s.demand_pct not between 0 and 100
   or s.deduplicated_demand_pct not between 0 and 100
   or s.demand_pct is distinct from round(100.0 * s.total_jobs / nullif(o.total_jobs, 0), 2)
   or s.deduplicated_demand_pct is distinct from
      round(100.0 * s.deduplicated_jobs / nullif(o.deduplicated_jobs, 0), 2)
