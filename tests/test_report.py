import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import core  # noqa: E402
from mentalist.report import render_html, write_html  # noqa: E402


def result(site, status, url):
    return core.Result("tester", site, status, "evidence", "high", url=url,
                       http_status=200, elapsed_ms=5)


class ReportTests(unittest.TestCase):
    def test_render_contains_results(self):
        results = [
            result(core.SITE_BY_NAME["github"], core.FOUND,
                   "https://github.com/tester"),
            result(core.SITE_BY_NAME["dev.to"], core.NOT_FOUND,
                   "https://dev.to/tester"),
        ]
        html = render_html("tester", results, 1.25, "2.1.0")
        self.assertIn("<title>mentalist · tester</title>", html)
        self.assertIn("https://github.com/tester", html)
        self.assertIn("NOT FOUND", html)
        self.assertIn("Categories", html)
        self.assertIn("mentalist 2.1.0", html)

    def test_html_escaping(self):
        evil = core.Site(name="<script>alert(1)</script>", url="")
        results = [core.Result("x", evil, core.FOUND, "<b>bad</b>", "high",
                               url="https://example.com/?a=1&b=2")]
        html = render_html("x", results, 0.1, "2.1.0")
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("&lt;b&gt;bad&lt;/b&gt;", html)
        self.assertIn("?a=1&amp;b=2", html)

    def test_diff_section(self):
        results = [result(core.SITE_BY_NAME["github"], core.FOUND,
                          "https://github.com/tester")]
        diff = {
            "prev": {"id": 4, "finished_at": 1700000000, "username": "tester"},
            "curr": {"id": 5, "finished_at": 1700000100, "username": "tester"},
            "added": [{"site": "Keybase", "url": "https://keybase.io/tester",
                       "status": core.FOUND, "prev_status": None}],
            "removed": [],
            "changed": [{"site": "Medium", "url": "https://medium.com/@tester",
                         "status": core.FOUND, "prev_status": core.UNKNOWN}],
        }
        html = render_html("tester", results, 0.5, "2.1.0", diff=diff)
        self.assertIn("Changes since scan #4", html)
        self.assertIn("New accounts (1)", html)
        self.assertIn("Status changes (1)", html)
        self.assertIn("Keybase", html)

    def test_write_html(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "out" / "report.html"
            results = [result(core.SITE_BY_NAME["github"], core.FOUND,
                              "https://github.com/tester")]
            used = write_html(path, "tester", results, 0.2, "2.1.0")
            self.assertEqual(used, path)
            self.assertTrue(path.is_file())
            self.assertIn("tester", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
