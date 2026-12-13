import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import core  # noqa: E402
from mentalist import tui  # noqa: E402


def row(site, status, url="https://example.com/x", category="coding"):
    return {"site": site, "status": status, "url": url,
            "category": category, "evidence": "HTTP 200",
            "http_status": 200, "elapsed_ms": 12, "confidence": "high"}


class TuiModelTests(unittest.TestCase):
    def test_visible_results(self):
        rows = [row("GitHub", core.FOUND), row("Dev.to", core.NOT_FOUND),
                row("Medium", core.UNKNOWN)]
        self.assertEqual([r["site"] for r in tui.visible_results(rows, False)],
                         ["GitHub"])
        self.assertEqual(len(tui.visible_results(rows, True)), 3)

    def test_summary_counts(self):
        rows = [row("a", core.FOUND), row("b", core.FOUND),
                row("c", core.UNKNOWN), row("d", core.ERROR)]
        counts = tui.summary_counts(rows)
        self.assertEqual(counts[core.FOUND], 2)
        self.assertEqual(counts[core.UNKNOWN], 1)
        self.assertEqual(counts[core.ERROR], 1)
        self.assertEqual(counts[core.NOT_FOUND], 0)

    def test_result_and_history_lines(self):
        line = tui.result_line(row("GitHub", core.FOUND), 60)
        self.assertIn("GitHub", line)
        self.assertLessEqual(len(line), 60)
        scan = {"id": 12, "username": "tester", "found": 58,
                "site_count": 227, "finished_at": 1700000000}
        self.assertIn("#12", tui.history_line(scan))
        self.assertIn("tester", tui.history_line(scan))

    def test_detail_lines(self):
        lines = tui.detail_lines(row("GitHub", core.FOUND), 40)
        self.assertIn("GitHub · FOUND", lines[0])
        self.assertTrue(any("https://example.com" in x for x in lines))
        self.assertEqual(tui.detail_lines(None, 40), ["No selection."])

    def test_diff_lines(self):
        diff = {
            "prev": {"id": 3, "finished_at": 1700000000},
            "added": [{"site": "GitHub", "url": "https://github.com/x"}],
            "removed": [{"site": "Keybase", "url": "https://keybase.io/x"}],
            "changed": [{"site": "Medium", "prev_status": core.UNKNOWN,
                         "status": core.FOUND}],
        }
        lines = tui.diff_lines(diff, 60)
        text = "\n".join(lines)
        self.assertIn("NEW (1)", text)
        self.assertIn("LOST (1)", text)
        self.assertIn("CHANGED (1)", text)
        self.assertIn("GitHub", text)

    def test_rows_payload(self):
        scan = {"username": "tester"}
        rows = {"GitHub": {"site": "GitHub", "status": core.FOUND,
                           "url": "https://github.com/x", "evidence": "ok"}}
        payload = tui.rows_payload(scan, rows)
        self.assertEqual(payload[0]["site"], "GitHub")
        self.assertEqual(payload[0]["category"], "coding")

    def test_non_tty_is_rejected(self):
        import io
        from unittest.mock import patch

        out = io.StringIO()
        with patch.object(sys, "stdin", io.StringIO()), \
                patch.object(sys.stderr, "write", out.write):
            code = tui.run_tui(object())
        self.assertEqual(code, 2)
        self.assertTrue("interactive terminal" in out.getvalue()
                        or "curses" in out.getvalue())


if __name__ == "__main__":
    unittest.main()
