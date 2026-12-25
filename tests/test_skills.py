import pytest

from processing.descriptions import clean_description
from processing.skills import extract_skills


@pytest.mark.parametrize("text, expected", [
    ("Python, SQL, AWS and Apache Spark.", ["Python", "SQL", "AWS", "Apache Spark"]),
    ("postgres, POSTGRESQL, Postgres", ["PostgreSQL"]),
    ("Amazon Web Services (AWS), GCP / Google Cloud Platform", ["AWS", "Google Cloud"]),
    ("K8S, NodeJS, Kubernetes and node.js", ["Kubernetes", "Node.js"]),
    ("PowerBI, Microsoft Power BI, Power\nBI", ["Power BI"]),
    ("SQL Server, MySQL, NoSQL, SQLite, SQL", ["SQL Server", "MySQL", "NoSQL", "SQLite", "SQL"]),
    ("JavaScript, TypeScript, Java", ["JavaScript", "TypeScript", "Java"]),
    ("C++/C#, .NET, CI/CD", ["C++", "C#", ".NET", "CI/CD"]),
    ("GitHub Actions, GitLab", ["GitHub Actions", "GitLab"]),
    ("React Native, React.js, ReactJS", ["React Native", "React"]),
    ("Airflow, Apache Kafka, Spark and PySpark", ["Apache Airflow", "Apache Kafka", "Apache Spark", "PySpark"]),
    ("We react to change, spark creativity and excel at what we do.", []),
    ("Ready to go? Go ahead. Golang required.", ["Go"]),
    ("SQLAlchemy, JavaScriptCore, NoSQLish, Pythonic", []),
    ("PYTHON, sql, Python, SQL", ["Python", "SQL"]),
    ("MS Excel / Microsoft Azure", ["Excel", "Azure"]),
    ("Python3, C++17, C++20, ASP.NET Core", ["Python", "C++", "ASP.NET"]),
    ("", []),
])
def test_skill_mentions(text, expected):
    assert extract_skills(text) == expected


def test_extract_from_cleaned_html():
    html = "<p>Py<b>thon</b> &amp; C++</p><script>SQL</script><li>Postgres</li>"
    assert extract_skills(clean_description(html)) == ["Python", "C++", "PostgreSQL"]
