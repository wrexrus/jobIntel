"""Explain gaps across the current AI-ranked job shortlist."""
from collections import defaultdict

from pydantic import BaseModel

from backend.routes.jobs import JobPreview


class JobMatch(JobPreview):
    shared_skills: list[str]
    missing_skills: list[str]


class Recommendation(BaseModel):
    skill: str
    job_ids: list[int]
    practice: str


class Matches(BaseModel):
    skills: list[str]
    items: list[JobMatch]
    recommendations: list[Recommendation]


EXERCISES = {
    "SQL": "Join jobs to skills and rank the five most common skills per city using a window function.",
    "Python": "Parse a jobs JSON file, remove duplicates by ID and test the result with pytest.",
    "Docker": "Package a small API in a Dockerfile and verify its health endpoint from a fresh container.",
    "Kubernetes": "Run a local deployment with two replicas and test its readiness probe during a rollout.",
    "CI/CD": "Build a workflow that runs tests on a pull request and blocks packaging when a test fails.",
    "Terraform": "Define a local Docker container as code and review the plan before applying a change.",
    "Apache Kafka": "Stream job events to a topic and build a consumer that handles replayed IDs.",
    "Apache Airflow": "Schedule a two-task DAG and verify recovery after a simulated task failure.",
    "dbt": "Build a skill demand model and add uniqueness and relationship tests.",
    "Git": "Create a feature branch, resolve a merge conflict and revert a test commit.",
    "Linux": "Use shell tools to summarize API errors by status and schedule the script locally.",
    "React": "Build a searchable jobs list with loading, empty and error states.",
    "TypeScript": "Type a job API response and handle missing fields without using any.",
    "JavaScript": "Fetch a jobs feed and render a list with search and sorting.",
    "Excel": "Clean a jobs export and build a pivot table comparing hiring by city.",
    "Figma": "Prototype a responsive search screen and test its empty and error states.",
    "Machine Learning": "Train a job category classifier and compare precision and recall on held-out titles.",
}
GROUPS = [
    ({"AWS", "Azure", "Google Cloud"}, "Diagram a job ingestion pipeline on {} and identify storage, compute and least-privilege permissions."),
    ({"PostgreSQL", "MySQL", "SQL Server", "BigQuery", "Snowflake"}, "Load sample jobs in {} and compare query plans for two ways of joining skills."),
    ({"Apache Spark", "PySpark", "Databricks", "Pandas", "NumPy"}, "Use {} to group a sample of job records by date and check the totals against a manual count."),
    ({"Power BI", "Tableau"}, "Build a {} dashboard with a city filter and a weekly hiring trend."),
    ({"Jenkins", "GitHub Actions", "GitLab", "GitHub"}, "Use {} to automate a test run and inspect the logs for a failing build."),
    ({"ETL", "ELT", "Data Engineering"}, "Design a small {} pipeline for job listings and verify a second run creates no duplicates."),
    ({"Django", "FastAPI", "Spring Boot", "Node.js", "ASP.NET"}, "Build a paginated job search endpoint in {} and test invalid filters."),
]


def exercise(skill):
    if skill in EXERCISES:
        return EXERCISES[skill]
    for names, template in GROUPS:
        if skill in names:
            return template.format(skill)
    return f"Pick a task mentioning {skill} in a matched listing. Complete a small example and document how you verified it."


def analyze_gaps(skills, jobs):
    known = set(skills)
    mentions = defaultdict(list)
    items = []
    for job in jobs:
        labels = list(dict.fromkeys(job.skills))
        shared = [s for s in labels if s in known]
        missing = [s for s in labels if s not in known]
        items.append(JobMatch(**job.model_dump(), shared_skills=shared, missing_skills=missing))
        for skill in missing:
            mentions[skill].append(job.job_id)

    # Stable sorting breaks frequency ties by first appearance in the ranked jobs.
    priorities = sorted(mentions, key=lambda s: -len(mentions[s]))[:5]
    return Matches(skills=skills, items=items, recommendations=[
        Recommendation(skill=s, job_ids=mentions[s], practice=exercise(s)) for s in priorities
    ])
