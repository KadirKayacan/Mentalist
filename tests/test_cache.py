import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist.cache import Cache  # noqa: E402


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "cache.db"
        self.cache = Cache(path=self.path, ttl=60)

    def tearDown(self):
        self.cache.close()
        self.tmp.cleanup()

    def test_put_get(self):
        self.cache.put("GitHub", "torvalds", {
            "status": "FOUND", "evidence": "HTTP 200",
            "confidence": "high", "url": "https://github.com/torvalds",
            "http_status": 200, "error": "",
        })
        hit = self.cache.get("GitHub", "torvalds")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["status"], "FOUND")
        self.assertTrue(hit["cached"])
        # site/username key is case-insensitive for the username
        self.assertIsNotNone(self.cache.get("GitHub", "TORVALDS"))
        self.assertIsNone(self.cache.get("GitHub", "someone-else"))

    def test_ttl_expiry(self):
        self.cache.put("GitHub", "torvalds", {"status": "FOUND"})
        self.cache.conn.execute(
            "UPDATE cache SET created = ?", (time.time() - 3600,))
        self.cache.conn.commit()
        self.assertIsNone(self.cache.get("GitHub", "torvalds"))

    def test_clear_and_stats(self):
        self.cache.put("GitHub", "a", {"status": "FOUND"})
        self.cache.put("GitHub", "b", {"status": "NOT_FOUND"})
        entries, size = self.cache.stats()
        self.assertEqual(entries, 2)
        self.assertGreaterEqual(size, 0)
        self.assertEqual(self.cache.clear(), 2)
        self.assertEqual(self.cache.stats()[0], 0)

    def test_disabled(self):
        cache = Cache(path=self.path, enabled=False)
        cache.put("GitHub", "x", {"status": "FOUND"})
        self.assertIsNone(cache.get("GitHub", "x"))
        cache.close()


if __name__ == "__main__":
    unittest.main()
