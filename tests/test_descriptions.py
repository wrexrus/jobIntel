import pytest

from processing.descriptions import clean_description


@pytest.mark.parametrize("html, expected", [
    ("<h2>Skills</h2><ul><li>Python</li><li>SQL</li></ul>", "Skills\nPython\nSQL"),
    ("<p>Py<strong>thon</strong> and <em>C++</em>.</p>", "Python and C++."),
    ("<p> R&amp;D&nbsp;  team<br/>Berlin </p><p>Remote</p>", "R&D team\nBerlin\nRemote"),
    ("<a href='https://example.org'>Apply</a><!-- ignore -->", "Apply"),
    ("<script>alert(1)</script><style>p{}</style><p>Visible</p>", "Visible"),
    ("<template><div>Hidden</div></template><iframe>Skip</iframe>OK", "OK"),
    ("<p>Développeur &#128187; <b>東京", "Développeur 💻 東京"),
    ("<p>Experience &lt; 5 years &amp; salary &gt; 50k</p>", "Experience < 5 years & salary > 50k"),
    ("<table><tr><td>Role</td><td>Analyst</td></tr></table>", "Role\nAnalyst"),
    ("  Plain text\r\n\n  SQL\t skills ", "Plain text\nSQL skills"),
    ("<div><br>&nbsp;</div>", ""),
    ("<p>&lt;div&gt;One&lt;br&gt;Two&lt;/div&gt;</p>", "One\nTwo"),
    ("&amp;lt;p&amp;gt;Nested&amp;lt;/p&amp;gt;", "Nested"),
    ("", ""),
])
def test_clean_description(html, expected):
    assert clean_description(html) == expected
