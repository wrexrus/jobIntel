import pytest

from processing.titles import standardize_title


@pytest.mark.parametrize("source, expected", [
    ("DATA ENGINEER", "Data Engineer"),
    (" data\t engineer (M / F / D) ", "Data Engineer"),
    ("Software Entwickler (m/w/d) C# / C++", "Software Entwickler C# / C++"),
    ("Sr Talent Acquisition Manager (f/m/d)", "Senior Talent Acquisition Manager"),
    ("Jr. Marketing Development Representative (MDR)", "Junior Marketing Development Representative (MDR)"),
    ("AI platform engineer (all genders)", "AI Platform Engineer"),
    ("Senior product manager (m|w|d)", "Senior Product Manager"),
    ("Développeur (H/F)", "Développeur"),
    ("Senior Field Support Manager - (m/f/d)", "Senior Field Support Manager"),
    ("Backend Engineer (80-100%), (m/w/d)", "Backend Engineer (80-100%)"),
    ("Account Director (f/m/d), 80-100%", "Account Director, 80-100%"),
    ("(Senior) iOS Developer (w/m/d)", "(Senior) iOS Developer"),
    ("Data Engineer(AI) - 6 to 12 Months Contract", "Data Engineer(AI) - 6 to 12 Months Contract"),
    ("Lead DevOps Engineer (100% remote)", "Lead DevOps Engineer (100% remote)"),
    ("React.js / .NET Developer (UK)", "React.js / .NET Developer (UK)"),
    ("(m/f/d)", "(m/f/d)"),
    ("", ""),
])
def test_standardize_title(source, expected):
    assert standardize_title(source) == expected
    assert standardize_title(expected) == expected


def test_levels_remain_distinct():
    levels = ["", "Jr. ", "Sr. ", "Lead ", "Staff ", "Principal ", "(Senior) "]
    assert len({standardize_title(level + "Data Engineer") for level in levels}) == len(levels)
