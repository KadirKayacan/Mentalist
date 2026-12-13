import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import core  # noqa: E402
from mentalist.notify import (  # noqa: E402
    Notifier, build_message, clip, should_notify,
)

DIFF = {
    "added": [{"site": "GitHub", "url": "https://github.com/x",
               "status": core.FOUND, "prev_status": None}],
    "removed": [{"site": "Keybase", "url": "https://keybase.io/x",
                 "status": core.FOUND, "prev_status": core.FOUND}],
    "changed": [{"site": "Medium", "url": "https://medium.com/@x",
                 "status": core.FOUND, "prev_status": core.UNKNOWN}],
}


class MessageTests(unittest.TestCase):
    def test_build_message_changes(self):
        msg = build_message("tester", DIFF, [], 227, "2026-01-01 12:00")
        self.assertIn("mentalist · tester", msg)
        self.assertIn("1 new · 1 lost · 1 changed", msg)
        self.assertIn("+ GitHub", msg)
        self.assertIn("- Keybase", msg)
        self.assertIn("~ Medium", msg)
        self.assertIn("UNKNOWN → FOUND", msg)
        self.assertIn("2026-01-01 12:00", msg)

    def test_build_message_found(self):
        results = [core.Result("x", core.SITE_BY_NAME["github"], core.FOUND,
                               "", "high", url="https://github.com/x")]
        msg = build_message("x", None, results, 1, "")
        self.assertIn("1 found · 1 site", msg)
        self.assertIn("+ GitHub", msg)

    def test_should_notify(self):
        self.assertFalse(should_notify("changes", None, 5, True))
        self.assertTrue(should_notify("changes", DIFF, 1, False))
        self.assertTrue(should_notify("all", None, 0, False))
        self.assertTrue(should_notify("found", DIFF, 1, False))
        self.assertFalse(should_notify("found", None, 0, True))
        self.assertTrue(should_notify("found", None, 1, True))
        self.assertFalse(should_notify("unknown-mode", DIFF, 1, True))

    def test_clip(self):
        self.assertEqual(clip("abc", 10), "abc")
        out = clip("x" * 100, 30)
        self.assertLessEqual(len(out), 30)
        self.assertIn("truncated", out)


class NotifierTests(unittest.TestCase):
    def test_payloads(self):
        calls = []

        def transport(url, data, headers, timeout):
            calls.append((url, data, headers))
            return 200

        n = Notifier(webhook="https://generic.test/hook",
                     slack="https://slack.test/hook",
                     discord="https://discord.test/hook",
                     telegram_token="TOKEN", telegram_chat="42",
                     transport=transport)
        self.assertEqual(n.names(), ["webhook", "slack", "discord", "telegram"])
        results = n.send("hello world")
        self.assertTrue(all(ok for _, ok, _ in results))
        self.assertEqual(len(calls), 4)
        self.assertIn(b'"text"', calls[0][1])
        self.assertIn(b'"text": "hello world"', calls[1][1])
        self.assertIn(b'"content"', calls[2][1])
        self.assertIn("api.telegram.org/botTOKEN/sendMessage", calls[3][0])
        self.assertIn(b"chat_id=42", calls[3][1])

    def test_failure_is_reported(self):
        def transport(url, data, headers, timeout):
            raise RuntimeError("boom")

        n = Notifier(webhook="https://x.test/hook", transport=transport)
        results = n.send("x")
        self.assertEqual(results[0][0], "webhook")
        self.assertFalse(results[0][1])

    def test_telegram_needs_both(self):
        self.assertFalse(Notifier(telegram_token="T").enabled)
        self.assertFalse(Notifier(telegram_chat="C").enabled)
        self.assertTrue(Notifier(telegram_token="T", telegram_chat="C").enabled)

    def test_test_message(self):
        n = Notifier(webhook="https://x.test/hook", transport=lambda *a: 200)
        self.assertIn("test notification", n.test_message())


if __name__ == "__main__":
    unittest.main()
