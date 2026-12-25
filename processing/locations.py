"""Conservative reporting labels for Arbeitnow locations."""

import re
import unicodedata


# Match the entire label so hybrid restrictions and multiple cities survive.
_GROUPS = {
    "Remote": ("Remote job", "Homeoffice", "Home office"),
    "United Kingdom": ("UK",),
    "Germany": ("Deutschland", "Allemagne"),
    "Switzerland": ("Schweiz", "Suisse"),
    "Netherlands": ("Nederland",),
    "London": ("London, UK", "UK - London", "UK – London", "London (GB)",
               "London, England", "London, United Kingdom"),
    "Berlin": ("Berlin, Germany", "Berlin, DE", "Berlin, Deutschland",
               "Deutschland | Berlin", "Berlin, Berlin, Allemagne"),
    "Paris": ("Paris, France", "Paris, Île-de-France, France"),
    "Munich": ("München", "Munich, Germany", "Munich, Bavaria",
               "Munich, Bayern, Germany", "München, Bayern, Deutschland"),
    "Zürich": ("Zurich", "Zürich, Switzerland", "Zurich, Switzerland",
               "Zurich, Zürich, Switzerland", "Zürich, Zürich, Switzerland",
               "Zürich, Zürich, Schweiz"),
    "Cologne": ("Köln", "Cologne, Germany"),
    "Amsterdam": ("Amsterdam, Netherlands", "Amsterdam, Noord-Holland, Nederland",
                  "Amsterdam, Noord-Holland, Netherlands"),
}
_ALIASES = {
    label.casefold(): canonical
    for canonical, variants in _GROUPS.items()
    for label in (canonical, *variants)
}


def standardize_location(location: str | None) -> str | None:
    """Return a grouping label without inferring geography from the remote flag."""
    if location is None:
        return None
    text = " ".join(unicodedata.normalize("NFC", location).split())
    text = re.sub(r" *, *", ", ", text).strip()
    key = text.casefold()
    if key in {"", "-", "n/a", "unknown", "not specified"}:
        return None
    return _ALIASES.get(key, text)
