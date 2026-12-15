import json
import tempfile
import unittest
from pathlib import Path

from mentalist import core


class EvidenceTests(unittest.TestCase):
    def test_manifest_hash_and_fields(self):
        site = core.SITE_BY_NAME["github"]
        result = core.Result(
            "alice", site, core.FOUND, "HTTP 200", "high",
            url="https://github.com/alice", http_status=200,
            page_title="alice - GitHub", final_url="https://github.com/alice",
            body_sha256="a" * 64, checked_at="2026-01-01T00:00:00Z",
            verified=True)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "evidence.json"
            created, digest = core.write_evidence_manifest(
                str(path), "alice", [result], 1.2, quiet=True)
            payload = json.loads(Path(created).read_text(encoding="utf-8"))
            self.assertEqual(len(digest), 64)
            self.assertEqual(payload["manifest_sha256"], digest)
            self.assertEqual(payload["results"][0]["body_sha256"], "a" * 64)
            self.assertEqual(payload["results"][0]["page_title"],
                             "alice - GitHub")
            self.assertTrue(payload["results"][0]["verified"])


class DeveloperCreditTests(unittest.TestCase):
    def test_json_includes_developer(self):
        site = core.SITE_BY_NAME["github"]
        result = core.Result("alice", site, core.FOUND, "HTTP 200", "high",
                             url="https://github.com/alice", verified=True)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "out.json"
            core.write_json(str(path), [result], 0.5, quiet=True)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["developer"], "@kadirkayacan")


class BadgeTests(unittest.TestCase):
    def test_benchmark_badge_json(self):
        root = Path(__file__).resolve().parents[1]
        payload = json.loads(
            (root / "docs" / "assets" / "benchmark.json").read_text(
                encoding="utf-8"))
        self.assertEqual(payload["schemaVersion"], 1)
        self.assertIn("message", payload)


if __name__ == "__main__":
    unittest.main()
