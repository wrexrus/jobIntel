"""Convert job description HTML to plain text for downstream processing."""

import re
from html.parser import HTMLParser


_BREAKS = set(
    "article blockquote br div figure figcaption footer h1 h2 h3 h4 h5 h6 header "
    "hr li main ol p pre section table td th tr ul".split()
)
_SKIP = {"script", "style", "template", "iframe", "head"}
_ENCODED_MARKUP = re.compile(
    r"(?:<|&lt;)/?(?:p|div|span|strong|b|i|em|a|ul|ol|li|br|h[1-6]|table|script|style|img)"
    r"(?=[\s/>]|&gt;)",
    re.IGNORECASE,
)


class _DescriptionParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.hidden.append(tag)
        elif not self.hidden and tag in _BREAKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag in _BREAKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean_description(html: str) -> str:
    """Keep text and line boundaries while removing markup and extra whitespace."""
    # Some sources embed entity-encoded HTML inside the outer page markup.
    for _ in range(3):
        parser = _DescriptionParser()
        parser.feed(html)
        parser.close()
        html = "".join(parser.parts)
        if not _ENCODED_MARKUP.search(html):
            break
    lines = html.splitlines()
    return "\n".join(" ".join(line.split()) for line in lines if line.strip())
