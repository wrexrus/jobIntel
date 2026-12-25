"""Extract explicit technical skill mentions from cleaned job descriptions."""

import re


# Canonical labels are also valid spellings. Keep related tools distinct.
_SKILLS = (
    "Python", "SQL", "Java", "JavaScript", "TypeScript", "C++", "C#", ".NET",
    "Scala", "Kotlin", "PHP", "Ruby", "Bash", "PowerShell", "HTML", "CSS",
    "Django", "FastAPI", "React Native", "Angular", "Spring Boot", "GraphQL",
    "MySQL", "SQLite", "MongoDB", "Redis", "Elasticsearch", "NoSQL",
    "Docker", "Terraform", "Ansible", "Linux", "Git", "GitHub", "GitLab",
    "Jenkins", "GitHub Actions", "Databricks", "Snowflake", "dbt", "PySpark",
    "Pandas", "NumPy", "PyTorch", "TensorFlow", "scikit-learn", "OpenAI",
    "Machine Learning", "Deep Learning", "Data Engineering", "ETL", "ELT",
    "SAP", "Salesforce", "Jira", "Figma",
)

_ALIASES = {
    "Python": ("Python3",),
    "C++": ("C++11", "C++14", "C++17", "C++20", "C++23"),
    "ASP.NET": ("ASP.NET Core",),
    "PostgreSQL": ("Postgres",),
    "SQL Server": ("Microsoft SQL Server", "MS SQL Server", "MSSQL"),
    "Node.js": ("NodeJS", "Node JS"),
    "Vue.js": ("VueJS", "Vue JS"),
    "Next.js": ("NextJS",),
    "React": ("React.js", "ReactJS"),
    "AWS": ("Amazon Web Services",),
    "Azure": ("Microsoft Azure",),
    "Google Cloud": ("GCP", "Google Cloud Platform"),
    "BigQuery": ("Google BigQuery",),
    "Kubernetes": ("K8s",),
    "CI/CD": ("CI CD", "CI-CD"),
    "Apache Spark": ("Spark",),
    "Apache Airflow": ("Airflow",),
    "Apache Kafka": ("Kafka",),
    "Power BI": ("PowerBI", "Microsoft Power BI"),
    "Excel": ("Microsoft Excel", "MS Excel"),
    "Tableau": ("Tableau Desktop",),
    "Natural Language Processing": ("NLP",),
}

# Bare words like "go" and "excel" are common verbs in job descriptions.
_EXACT = {"Spark", "React", "Excel", "Tableau"}
_LABELS = {skill.casefold(): skill for skill in _SKILLS}
_LABELS.update({"golang": "Go", "go language": "Go"})
for label, aliases in _ALIASES.items():
    for spelling in (label, *aliases):
        _LABELS[spelling.casefold()] = label

# Prefer a full phrase over a shorter skill at the same position.
_PATTERN = re.compile(
    r"(?<!\w)(?:" + "|".join(
        re.escape(name) for name in sorted(_LABELS, key=len, reverse=True)
    ) + r")(?!\w)",
    re.IGNORECASE,
)
_AMBIGUOUS = {word.casefold() for word in _EXACT}


def extract_skills(description: str) -> list[str]:
    """Return unique skill labels in first-mention order, without inferring requirements."""
    found = {}
    for match in _PATTERN.finditer(" ".join(description.split())):
        token = match[0]
        key = token.casefold()
        if key in _AMBIGUOUS and token not in _EXACT:
            continue
        if key in _LABELS:
            found[_LABELS[key]] = None
    return list(found)
