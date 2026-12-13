import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import core  # noqa: E402
from mentalist.plugins import PluginError, load_plugins  # noqa: E402

VALID = """
[[site]]
name = "Plugin Test"
url = "https://plugin.test/{u}"
category = "other"
nf_status = [404]
nf_body = ["No user"]
display_url = "https://plugin.test/@{u}"
test_found = "someone"
test_missing = "zzq9nope7t2"
"""


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        core.SITES[:] = [s for s in core.SITES if s.name != "Plugin Test"]
        core.SITE_BY_NAME.pop("plugin test", None)
        core.DISPLAY_URLS.pop("Plugin Test", None)
        self.tmp.cleanup()

    def write(self, name, content):
        path = self.dir / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_load_valid_plugin(self):
        self.write("example.toml", VALID)
        added = load_plugins(str(self.dir))
        self.assertEqual(added, ["Plugin Test"])
        site = core.SITE_BY_NAME["plugin test"]
        self.assertEqual(site.nf_body, ("No user",))
        self.assertEqual(site.nf_status, (404,))
        self.assertEqual(site.test_found, "someone")
        self.assertEqual(core.DISPLAY_URLS["Plugin Test"],
                         "https://plugin.test/@{u}")

    def test_invalid_plugins(self):
        cases = {
            "unknown.toml": VALID.replace('category = "other"',
                                          'category = "other"\nbogus = 1'),
            "url.toml": VALID.replace("https://plugin.test/{u}",
                                      "https://plugin.test/x"),
            "regex.toml": VALID.replace('nf_body = ["No user"]',
                                        'nf_body = ["("]'),
            "method.toml": VALID.replace('category = "other"',
                                         'category = "other"\nmethod = "PUT"'),
        }
        for name, content in cases.items():
            self.write(name, content)
            with self.assertRaises(PluginError):
                load_plugins(str(self.dir))
            (self.dir / name).unlink()

    def test_duplicate_and_disabled(self):
        self.write("dupe.toml", VALID.replace('name = "Plugin Test"',
                                              'name = "GitHub"'))
        self.assertEqual(load_plugins(str(self.dir)), [])
        self.assertEqual(load_plugins(str(self.dir), no_plugins=True), [])
        with self.assertRaises(PluginError):
            load_plugins(str(self.dir / "missing"))


if __name__ == "__main__":
    unittest.main()
