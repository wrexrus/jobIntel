from copy import deepcopy

import pytest

from processing.quality import distinct_content, review_jobs


@pytest.fixture
def job():
    return dict(job_id=10, company_name="Example", title="Data Engineer",
                description="<p>Build pipelines</p>", location="London",
                tags=["Python"], job_types=["Permanent"], remote=False)


def test_missing_values_no_guessing_or_mutation(job):
    job.update(location="  ", tags=None, job_types=[" ", ""])
    original = deepcopy(job)
    row, = review_jobs([job])
    assert job == original
    assert row["missing_fields"] == ("location", "tags", "job_types")
    assert row["location"] is None
    assert row["tags"] == row["job_types"] == []
    assert row["remote"] is False


def test_optional_labels_are_independent(job):
    row, = review_jobs([job])
    row["tags"].append("SQL")
    assert job["tags"] == ["Python"]
    assert row["missing_fields"] == ()


def test_equivalent_content_preserves_both_postings(job):
    second = dict(job, job_id=20, location="London, UK", title="DATA ENGINEER (m/f/d)",
                  description="Build  pipelines", company_name="EXAMPLE", tags=[])
    rows = list(review_jobs([second, job]))
    assert [r["job_id"] for r in rows] == [10, 20]
    assert [r["content_group_id"] for r in rows] == [10, 10]
    assert list(distinct_content(rows)) == [rows[0]]
    assert rows == list(review_jobs([job, second]))


@pytest.mark.parametrize("field, value", [
    ("title", "Senior Data Engineer"), ("location", "Paris"),
    ("description", "Build dashboards"), ("remote", True),
    ("company_name", "Other"), ("job_types", ["Contract"]),
])
def test_meaningful_differences_stay_separate(job, field, value):
    other = {**job, "job_id": 11, field: value}
    assert len(list(distinct_content(review_jobs([job, other])))) == 2


@pytest.mark.parametrize("field, value", [
    ("location", None), ("company_name", " "), ("title", ""),
    ("description", "<p></p>"), ("remote", None),
])
def test_missing_match_fields_do_not_group(job, field, value):
    job[field] = value
    rows = list(review_jobs([job, dict(job, job_id=20)]))
    assert all(field in row["missing_fields"] for row in rows)
    assert list(distinct_content(rows)) == rows


def test_empty_input():
    assert list(distinct_content(review_jobs([]))) == []
