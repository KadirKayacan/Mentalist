import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist.homebrew import (  # noqa: E402
    FormulaError, build_formula, build_github_formula, github_asset_url, main,
    render_formula, select_sdist, sha256_file,
)


class HomebrewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.sdist = self.dir / "mentalist-2.6.0.tar.gz"
        self.sdist.write_bytes(b"fake sdist content\n")
        self.digest = sha256_file(self.sdist)
        self.payload = {
            "info": {"version": "2.6.0"},
            "urls": [{
                "packagetype": "sdist",
                "url": "https://files.pythonhosted.org/x/mentalist-2.6.0.tar.gz",
                "upload_time_iso_8601": "2026-12-13T00:00:00Z",
                "digests": {"sha256": self.digest},
            }],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_select_sdist(self):
        chosen = select_sdist(self.payload)
        self.assertEqual(chosen["packagetype"], "sdist")
        with self.assertRaises(FormulaError):
            select_sdist({"urls": []})

    def test_render_formula(self):
        formula = render_formula("2.6.0", self.payload["urls"][0]["url"],
                                 self.digest)
        self.assertIn("class Mentalist < Formula", formula)
        self.assertIn('version "2.6.0"', formula)
        self.assertIn(self.digest, formula)
        self.assertNotIn("{{", formula)
        with self.assertRaises(FormulaError):
            render_formula("bad", self.payload["urls"][0]["url"], self.digest)

    def test_build_formula_offline(self):
        meta = self.dir / "pypi.json"
        meta.write_text(json.dumps(self.payload), encoding="utf-8")
        formula, version = build_formula("2.6.0", str(meta), str(self.sdist))
        self.assertEqual(version, "2.6.0")
        self.assertIn("mentalist-2.6.0.tar.gz", formula)

    def test_checksum_mismatch(self):
        bad = dict(self.payload)
        bad["urls"] = [dict(self.payload["urls"][0])]
        bad["urls"][0]["digests"] = {"sha256": "0" * 64}
        meta = self.dir / "bad.json"
        meta.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(FormulaError):
            build_formula("2.6.0", str(meta), str(self.sdist))

    def test_github_asset_url(self):
        url = github_asset_url("2.6.0")
        self.assertEqual(
            url,
            "https://github.com/KadirKayacan/Mentalist/releases/download/"
            "v2.6.0/mentalist-2.6.0.tar.gz")
        with self.assertRaises(FormulaError):
            github_asset_url("../evil")
        with self.assertRaises(FormulaError):
            github_asset_url("2.6.0", repo="../evil")

    def test_build_github_formula_offline(self):
        formula = build_github_formula("2.6.0", sdist_file=str(self.sdist))
        self.assertIn("class Mentalist < Formula", formula)
        self.assertIn(self.digest, formula)
        self.assertIn("releases/download/v2.6.0/", formula)
        self.assertIn('homepage "https://github.com/KadirKayacan/Mentalist"',
                      formula)

    def test_main_github_release(self):
        out = self.dir / "mentalist.rb"
        code = main(["2.6.0", "--github-release",
                     "--sdist-file", str(self.sdist), "--output", str(out)])
        self.assertEqual(code, 0)
        self.assertIn("releases/download/v2.6.0/",
                      out.read_text(encoding="utf-8"))
        self.assertEqual(main(["--github-release"]), 2)

    def test_main_writes_formula(self):
        meta = self.dir / "pypi.json"
        meta.write_text(json.dumps(self.payload), encoding="utf-8")
        out = self.dir / "Formula" / "mentalist.rb"
        code = main(["2.6.0", "--pypi-json", str(meta),
                     "--sdist-file", str(self.sdist), "--output", str(out)])
        self.assertEqual(code, 0)
        self.assertTrue(out.is_file())
        self.assertIn("mentalist", out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
