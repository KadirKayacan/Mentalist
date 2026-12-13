import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist.config import (  # noqa: E402
    DEFAULTS, ConfigError, load_config, write_example,
)


class ConfigTests(unittest.TestCase):
    def test_env_notification_override(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "mentalist.toml"
            path.write_text('slack_webhook = "https://file.test/hook"\n')
            old = os.environ.get("MENTALIST_SLACK_WEBHOOK")
            os.environ["MENTALIST_SLACK_WEBHOOK"] = "https://env.test/hook"
            try:
                cfg, _ = load_config(str(path))
            finally:
                if old is None:
                    os.environ.pop("MENTALIST_SLACK_WEBHOOK", None)
                else:
                    os.environ["MENTALIST_SLACK_WEBHOOK"] = old
            self.assertEqual(cfg["slack_webhook"], "https://env.test/hook")

    def test_defaults_are_complete(self):
        for key in ("threads", "timeout", "backend", "control", "cache",
                    "log_level", "color", "hyperlinks"):
            self.assertIn(key, DEFAULTS)
        self.assertEqual(DEFAULTS["backend"], "auto")
        self.assertEqual(DEFAULTS["control"], "auto")
        self.assertTrue(DEFAULTS["strict"])
        self.assertFalse(DEFAULTS["full"])
        self.assertFalse(DEFAULTS["correlate"])

    def test_load_and_merge(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "mentalist.toml"
            path.write_text('threads = 4\ntimeout = 5\nall = true\n')
            cfg, used = load_config(str(path))
            self.assertEqual(used, path)
            self.assertEqual(cfg["threads"], 4)
            self.assertEqual(cfg["timeout"], 5.0)
            self.assertTrue(cfg["all"])
            self.assertEqual(cfg["backend"], "auto")  # default preserved

    def test_unknown_key(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "mentalist.toml"
            path.write_text('nonsense = 1\n')
            with self.assertRaises(ConfigError):
                load_config(str(path))

    def test_invalid_choice(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "mentalist.toml"
            path.write_text('backend = "magic"\n')
            with self.assertRaises(ConfigError):
                load_config(str(path))

    def test_example_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.toml"
            write_example(path)
            self.assertTrue(path.is_file())
            cfg, used = load_config(str(path))
            self.assertEqual(used, path)
            self.assertEqual(cfg["threads"], DEFAULTS["threads"])
            with self.assertRaises(ConfigError):
                write_example(path)  # refuse overwrite
            write_example(path, force=True)


if __name__ == "__main__":
    unittest.main()
