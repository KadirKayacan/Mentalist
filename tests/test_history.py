import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import core  # noqa: E402
from mentalist.history import History, diff_scans  # noqa: E402

GH = core.SITE_BY_NAME["github"]
DEVTO = core.SITE_BY_NAME["dev.to"]


def result(site, status, url="https://example.com/x"):
    return core.Result("tester", site, status, "test", "high", url=url,
                       http_status=200, elapsed_ms=12)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "history.db"
        self.history = History(path=self.path)

    def tearDown(self):
        self.history.close()
        self.tmp.cleanup()

    def test_save_list_and_latest(self):
        now = time.time()
        first = self.history.save_scan("tester", [result(GH, core.FOUND)], now, now, "2.0.0")
        second = self.history.save_scan("tester", [result(GH, core.FOUND)], now, now, "2.0.0")
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        scans = self.history.list_scans("tester")
        self.assertEqual(len(scans), 2)
        self.assertEqual(scans[0]["id"], second)
        self.assertEqual(scans[0]["found"], 1)
        pair = self.history.latest_two("tester")
        self.assertIsNotNone(pair)
        self.assertEqual(pair[1][0]["id"], second)

    def test_diff_added_removed_changed(self):
        now = time.time()
        first = self.history.save_scan(
            "tester", [result(GH, core.FOUND), result(DEVTO, core.NOT_FOUND)],
            now, now, "2.0.0")
        second = self.history.save_scan(
            "tester", [result(GH, core.NOT_FOUND), result(DEVTO, core.FOUND)],
            now, now, "2.0.0")
        diff = diff_scans(self.history.get_scan(first), self.history.get_scan(second))
        self.assertEqual([x["site"] for x in diff["added"]], ["Dev.to"])
        self.assertEqual([x["site"] for x in diff["removed"]], ["GitHub"])
        self.assertEqual(diff["changed"], [])

    def test_diff_status_change(self):
        now = time.time()
        first = self.history.save_scan("tester", [result(GH, core.NOT_FOUND)],
                                       now, now, "2.0.0")
        second = self.history.save_scan("tester", [result(GH, core.UNKNOWN)],
                                        now, now, "2.0.0")
        diff = diff_scans(self.history.get_scan(first), self.history.get_scan(second))
        self.assertEqual(diff["added"], [])
        self.assertEqual(diff["removed"], [])
        self.assertEqual(diff["changed"][0]["prev_status"], core.NOT_FOUND)
        self.assertEqual(diff["changed"][0]["status"], core.UNKNOWN)

    def test_clear_and_disabled(self):
        now = time.time()
        self.history.save_scan("tester", [result(GH, core.FOUND)], now, now, "2.0.0")
        self.assertEqual(self.history.clear(), 1)
        self.assertEqual(self.history.list_scans("tester"), [])
        disabled = History(path=self.path, enabled=False)
        self.assertIsNone(disabled.save_scan("tester", [], now, now, "2.0.0"))
        self.assertEqual(disabled.list_scans(), [])
        disabled.close()


if __name__ == "__main__":
    unittest.main()
