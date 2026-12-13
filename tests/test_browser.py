import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from mentalist import core
from mentalist.http_browser import load_cookies


class CookieTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_json_cookies(self):
        path = self.dir / "cookies.json"
        path.write_text(json.dumps([
            {"name": "sessionid", "value": "abc", "domain": ".instagram.com",
             "path": "/", "secure": True},
        ]), encoding="utf-8")
        cookies = load_cookies(path)
        self.assertEqual(cookies[0]["name"], "sessionid")
        self.assertEqual(cookies[0]["domain"], ".instagram.com")

    def test_netscape_cookies(self):
        path = self.dir / "cookies.txt"
        path.write_text(
            "# Netscape HTTP Cookie File\n"
            ".example.com\tTRUE\t/\tTRUE\t0\tsession\tvalue\n",
            encoding="utf-8")
        cookies = load_cookies(path)
        self.assertEqual(cookies[0]["name"], "session")
        self.assertTrue(cookies[0]["secure"])

    def test_invalid_cookie_file(self):
        path = self.dir / "bad.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_cookies(path)


class InstagramRuleTests(unittest.TestCase):
    def test_rule_is_a_tuple_and_detects_profiles(self):
        site = core.SITE_BY_NAME["instagram"]
        self.assertIsInstance(site.nf_body, tuple)
        real = core.Response(
            status=200, url="https://www.instagram.com/x/",
            chain=[(200, "https://www.instagram.com/x/")],
            title="Name (@x) • Instagram photos and videos",
            text="<html><title>Name (@x) • Instagram photos and videos</title>")
        missing = core.Response(
            status=200, url="https://www.instagram.com/zzq9nope7t2/",
            chain=[(200, "https://www.instagram.com/zzq9nope7t2/")],
            title="Profile isn't available • Instagram",
            text="<html><title>Profile isn't available • Instagram</title>"
                 "<p>Profile isn't available</p></html>")
        self.assertEqual(core.detect(site, real)[0], core.FOUND)
        self.assertEqual(core.detect(site, missing)[0], core.NOT_FOUND)


class BrowserSelectionTests(unittest.TestCase):
    def args(self, browser, sites="instagram"):
        return SimpleNamespace(experimental=False, sites=sites,
                               category=None, exclude=None, browser=browser)

    def test_browser_only_sites_need_flag(self):
        with self.assertRaises(SystemExit):
            core.select_sites(self.args(False))
        selected = core.select_sites(self.args(True))
        self.assertEqual([s.name for s in selected], ["Instagram"])

    def test_default_catalog_excludes_browser_only(self):
        args = SimpleNamespace(experimental=False, sites=None, category=None,
                               exclude=None, browser=False)
        names = {s.name for s in core.select_sites(args)}
        self.assertNotIn("Instagram", names)
        self.assertNotIn("Trakt", names)


if __name__ == "__main__":
    unittest.main()
