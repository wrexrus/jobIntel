"""Standardize display titles without inferring a job's level or specialty."""

import re


# Only strip known recruiting markers. Other parentheses may carry role details.
_MARKER = re.compile(
    r"\(\s*(?:all\s+genders|h\s*/\s*f|f\s*/\s*h|"
    r"(?:m\s*[/|]\s*[wf]|[wf]\s*[/|]\s*m)(?:\s*[/|]\s*[dx]){0,2}|"
    r"[dx]\s*/\s*(?:f\s*/\s*m|m\s*/\s*f))\s*\)",
    re.IGNORECASE,
)
_LEVEL = re.compile(r"(?<![\w./])(?P<level>sr|jr)\.?(?=\s|[),]|$)", re.IGNORECASE)
_LEVEL_NAMES = {"sr": "Senior", "jr": "Junior"}

# Limit case changes to known words so names such as iOS and DevOps survive.
_WORDS = {
    word.lower(): word for word in (
        "Junior Senior Lead Principal Staff Manager Director Engineer Engineering "
        "Data Developer Software Analyst Scientist Product Platform Designer AI ML"
    ).split()
}
_TOKEN = re.compile(r"\b\w+\b")


def standardize_title(title: str) -> str:
    """Return a readable label. Keep the source title for audit and replay."""
    text, removed = _MARKER.subn(" ", title)
    if removed:
        text = re.sub(r"\s+([,;:])", r"\1", text)
        text = re.sub(r"(?:\s+[-–—/|]|[,;:])\s*$", "", text)
    text = " ".join(text.split())
    if not text:
        return " ".join(title.split())
    text = _LEVEL.sub(lambda m: _LEVEL_NAMES[m["level"].lower()], text)
    return _TOKEN.sub(lambda m: _WORDS.get(m[0].lower(), m[0]), text)
