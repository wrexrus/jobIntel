"""Prepare copies of current job rows for missing-value and duplicate review."""

from collections.abc import Iterable, Iterator, Mapping

from processing.descriptions import clean_description
from processing.locations import standardize_location
from processing.titles import standardize_title

_TEXT_FIELDS = ("company_name", "title", "description", "location")
_MATCH_FIELDS = {*_TEXT_FIELDS, "remote"}


def _labels(values: list[str] | None) -> list[str]:
    """Treat empty arrays as unreported, preserving the supplied labels."""
    return [value.strip() for value in values or [] if value and value.strip()]


def review_jobs(jobs: Iterable[Mapping]) -> Iterator[dict]:
    """Yield every posting with missing fields and a stable content group ID.

    Input is one current row per job_id. The lowest ID represents each group.
    A match indicates identical normalized content, not a confirmed vacancy.
    """
    groups = {}
    for job in sorted(jobs, key=lambda row: row["job_id"]):
        row = dict(job)
        row["location"] = standardize_location(job.get("location"))
        row["tags"] = _labels(job.get("tags"))
        row["job_types"] = _labels(job.get("job_types"))
        row["company_name"] = " ".join((job.get("company_name") or "").split())
        row["title"] = standardize_title(job.get("title") or "")
        row["description"] = clean_description(job.get("description") or "")
        missing = [field for field in (*_TEXT_FIELDS, "tags", "job_types") if not row[field]]
        if job.get("remote") is None:
            missing.append("remote")
        row["missing_fields"] = tuple(missing)

        group_id = row["job_id"]
        if _MATCH_FIELDS.isdisjoint(missing):
            key = (
                row["company_name"].casefold(), row["title"], row["location"],
                row["remote"], row["description"], tuple(sorted(row["job_types"])),
            )
            group_id = groups.setdefault(key, group_id)
        row["content_group_id"] = group_id
        yield row


def distinct_content(reviewed: Iterable[Mapping]) -> Iterator[Mapping]:
    """Select one representative per content group for optional text analysis."""
    for row in reviewed:
        if row["job_id"] == row["content_group_id"]:
            yield row
