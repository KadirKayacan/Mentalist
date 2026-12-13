import hashlib
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import core, packs  # noqa: E402
from mentalist.plugins import load_plugins  # noqa: E402


def payload(name="Pack Test"):
    return {
        "schema": 1,
        "name": "test pack",
        "version": "1.0.0",
        "sites": [{
            "name": name,
            "url": "https://pack.test/{u}",
            "category": "other",
            "nf_status": [404],
            "test_found": "someone",
            "test_missing": "zzq9nope7t2",
        }],
    }


def cleanup(name="Pack Test"):
    core.SITES[:] = [s for s in core.SITES if s.name != name]
    core.SITE_BY_NAME.pop(name.lower(), None)
    core.PLUGIN_SITES.discard(name)
    core.DISPLAY_URLS.pop(name, None)


class PackPayloadTests(unittest.TestCase):
    def tearDown(self):
        cleanup()

    def test_export_and_validate(self):
        exported = packs.export_payload(name="all")
        self.assertEqual(exported["schema"], 1)
        self.assertGreaterEqual(len(exported["sites"]), 200)
        validated = packs.validate_payload(exported)
        self.assertGreaterEqual(len(validated), 200)

    def test_invalid_payloads(self):
        with self.assertRaises(packs.PackError):
            packs.validate_payload({"schema": 99, "sites": []})
        with self.assertRaises(packs.PackError):
            packs.validate_payload({"schema": 1, "sites": []})
        bad = payload()
        bad["sites"].append(bad["sites"][0])
        with self.assertRaises(packs.PackError):
            packs.validate_payload(bad)
        broken = payload()
        broken["sites"][0]["url"] = "https://pack.test/no-placeholder"
        with self.assertRaises(packs.PackError):
            packs.validate_payload(broken)

    def test_install_plugin_and_remove(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "sites.d"
            sites, path = packs.install_payload(
                payload(), dest, "https://example.test/pack.json", "a" * 64)
            self.assertEqual(len(sites), 1)
            self.assertTrue((dest / "remote.json").is_file())
            info = packs.read_info(dest)
            self.assertEqual(info["sites"], 1)
            self.assertEqual(info["version"], "1.0.0")
            added = load_plugins(str(dest))
            self.assertIn("Pack Test", added)
            self.assertIn("pack test", core.SITE_BY_NAME)
            self.assertTrue(packs.remove_pack(dest))
            self.assertIsNone(packs.read_info(dest))

    def test_export_file(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "pack.json"
            used, count = packs.export_file(path)
            self.assertEqual(used, path)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], 1)
            self.assertEqual(len(data["sites"]), count)


class _Handler(BaseHTTPRequestHandler):
    body = b""

    def do_GET(self):  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(self.body)))
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *args):
        pass


class FetchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.body = json.dumps(payload()).encode("utf-8")
        _Handler.body = cls.body
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever,
                                      daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.port}/pack.json"
        cls.sha = hashlib.sha256(cls.body).hexdigest()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def tearDown(self):
        cleanup()

    def test_fetch_checksum(self):
        data, digest = packs.fetch_pack(self.url, self.sha)
        self.assertEqual(data["schema"], 1)
        self.assertEqual(digest, self.sha)
        with self.assertRaises(packs.PackError):
            packs.fetch_pack(self.url, "0" * 64)
        with self.assertRaises(packs.PackError):
            packs.fetch_pack(self.url)
        data, _ = packs.fetch_pack(self.url, allow_unsigned=True)
        self.assertEqual(data["name"], "test pack")

    def test_update_from_url(self):
        with tempfile.TemporaryDirectory() as td:
            sites, path, digest = packs.update_from_url(
                self.url, td, self.sha)
            self.assertEqual(len(sites), 1)
            self.assertEqual(digest, self.sha)
            self.assertTrue((Path(td) / "remote.json").is_file())
            added = load_plugins(td)
            self.assertIn("Pack Test", added)


if __name__ == "__main__":
    unittest.main()
