"""Public OpenAPI descriptions and illustrative response examples."""

API_DESCRIPTION = """
Read-only endpoints under `/api/v1`. Try **GET /jobs** with `skill=Python` and
`page_size=5`. Results cover collected postings, including older listings.

* Dates are inclusive UTC posting dates. Missing dates are omitted from trends.
* `deduplicated=true` keeps one representative per matching content group.
  These groups may combine distinct vacancies.
* Demand percentages use all postings in the selected mode, including those
  without recognized skills. Filtering pairs does not change the denominator.
* Keyword searches are literal, case-insensitive substrings. Skills match an exact
  canonical name. Combine filters to narrow results.
* No matches return HTTP 200 with an empty list or empty job page.
* Read errors via `error.code` and `error.message`. For example, reversed dates
  return 422 with `INVALID_DATE_RANGE`. See the README for all error codes.
"""

TAGS = [
    {"name": "Health", "description": "Process liveness and access to seven reporting views."},
    {"name": "Analytics", "description": "Market counts, rankings and posting trends from dbt."},
    {"name": "Jobs", "description": "Search posting previews. Page numbers start at one."},
]

EXAMPLES = {
    "health": {"status": "ok"},
    "ready": {"status": "ready"},
    "overview": dict(total_jobs=100, deduplicated_jobs=90, total_companies=30,
                     deduplicated_companies=30, total_skills=16, deduplicated_skills=16),
    "skills": [dict(skill_id=1, skill_name="Python", jobs=25, demand_pct=25.0)],
    "skill-combinations": [dict(skill_a_id=1, skill_a_name="Python", skill_b_id=2,
                                skill_b_name="SQL", jobs=12, demand_pct=12.0)],
    "companies": [dict(company_name="Example Labs", jobs=8)],
    "locations": [dict(location="London", jobs=20)],
    "trends": [dict(posted_date="2026-12-18", jobs=7)],
    "jobs": dict(items=[dict(job_id=1, job_title="Data Engineer", company_name="Example Labs",
                             location="London", posted_date="2026-12-18", is_remote=True,
                             is_duplicate=False, skills=["Python", "SQL"],
                             description_preview="Build data pipelines with Python and SQL.")],
                 page=1, page_size=20, total_jobs=1, total_pages=1,
                 has_previous=False, has_next=False),
}


def success_example(name: str) -> dict:
    return {200: {"content": {"application/json": {"example": EXAMPLES[name]}}}}
