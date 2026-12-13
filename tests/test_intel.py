import json
import tempfile
import unittest
from pathlib import Path

from mentalist import core
from mentalist.correlate import Correlation, ProfileMeta
from mentalist.intel import (
    CaseData, write_bundle, write_graph, write_maltego, write_obsidian,
)


class IntelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        site = core.SITE_BY_NAME["github"]
        self.results = [
            core.Result("alice", site, core.FOUND, "HTTP 200", "high",
                        url="https://github.com/alice", verified=True),
        ]
        self.metas = [ProfileMeta("GitHub", "https://github.com/alice",
                                  "Alice", "Security researcher",
                                  "https://cdn.example/alice.png",
                                  {"https://alice.example"})]
        self.correlations = [Correlation("GitHub", "Keybase", 5,
                                         ["same avatar", "1 shared link(s)"])]
        self.data = CaseData(username="alice", results=self.results,
                             metas=self.metas,
                             correlations=self.correlations,
                             case="case-1", note="manual note",
                             strict=True, generated="2026-01-01T00:00:00Z")

    def tearDown(self):
        self.tmp.cleanup()

    def test_graph_is_self_contained(self):
        path = write_graph(self.dir / "graph.html", self.data)
        text = path.read_text(encoding="utf-8")
        self.assertIn("<svg", text)
        self.assertIn("GitHub", text)
        self.assertIn("not identity proof", text)
        self.assertNotIn("<script", text.lower())
        self.assertNotIn("<link", text.lower())

    def test_obsidian_note(self):
        path = write_obsidian(self.dir / "alice.md", self.data)
        text = path.read_text(encoding="utf-8")
        self.assertIn("case: case-1", text)
        self.assertIn("manual note", text)
        self.assertIn("GitHub ↔ Keybase", text)
        self.assertIn("not identity proof", text)

    def test_maltego_entities_and_links(self):
        entities, links = write_maltego(self.dir / "alice.csv", self.data)
        self.assertIn("Entity Type", entities.read_text(encoding="utf-8"))
        self.assertIn("maltego.Person", entities.read_text(encoding="utf-8"))
        self.assertIn("possible_relation", links.read_text(encoding="utf-8"))

    def test_bundle_manifest(self):
        paths = write_bundle(self.dir / "bundle", self.data)
        names = {p.name for p in paths}
        self.assertIn("alice-graph.html", names)
        self.assertIn("alice.md", names)
        self.assertIn("alice-intel.json", names)
        manifest = json.loads(
            (self.dir / "bundle" / "alice-intel.json").read_text(
                encoding="utf-8"))
        self.assertEqual(manifest["case"], "case-1")
        self.assertEqual(manifest["correlations"][0]["score"], 5)
        self.assertTrue(manifest["strict_verification"])


if __name__ == "__main__":
    unittest.main()
