from backend.documentation import EXAMPLES
from backend.gaps import analyze_gaps
from backend.routes.jobs import JobPreview
from processing.skills import extract_skills


def job(number, *skills):
    return JobPreview(**{**EXAMPLES["jobs"]["items"][0], "job_id":number, "skills":skills})


def test_frequency_counts_jobs_and_breaks_ties_by_rank():
    result = analyze_gaps(["Python"], [
        job(10, "Python", "SQL", "SQL", "Docker"),
        job(4, "Docker", "React"),
    ])
    assert result.items[0].shared_skills == ["Python"]
    assert result.items[0].missing_skills == ["SQL", "Docker"]
    assert [(r.skill, r.job_ids) for r in result.recommendations] == [
        ("Docker", [10,4]), ("SQL", [10]), ("React", [4])]
    assert all(r.practice for r in result.recommendations)


def test_aliases_are_not_gaps():
    result = analyze_gaps(extract_skills("AWS, K8s, Postgres"), [
        job(1, "AWS", "Kubernetes", "PostgreSQL")])
    assert not result.recommendations
    assert not result.items[0].missing_skills


def test_no_skills_or_jobs():
    assert not analyze_gaps([], []).recommendations
    assert not analyze_gaps(["SQL"], [job(1)]).recommendations


def test_limit_only_applies_to_learning_plan():
    result = analyze_gaps([], [job(1,"Python","SQL","Docker","Git","React","Linux")])
    assert len(result.items[0].missing_skills) == 6
    assert len(result.recommendations) == 5
