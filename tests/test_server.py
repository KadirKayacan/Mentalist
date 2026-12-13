import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import core  # noqa: E402
from mentalist.server import (  # noqa: E402
    ServerConfig, ServerContext, _select_sites, make_server,
)

TOKEN = "test-token"


def fake_scanner(username, sites, category, verify, control):
    return {
        "username": username,
        "scan_id": 7,
        "site_count": 2,
        "elapsed": 0.1,
        "summary": {"FOUND": 1, "NOT_FOUND": 1, "UNKNOWN": 0,
                    "ERROR": 0, "SKIPPED": 0},
        "results": [
            {"site": "GitHub", "category": "coding", "status": core.FOUND,
             "url": f"https://github.com/{username}", "http_status": 200,
             "confidence": "high", "evidence": "HTTP 200",
             "elapsed_ms": 12, "cached": False},
            {"site": "Dev.to", "category": "coding", "status": core.NOT_FOUND,
             "url": f"https://dev.to/{username}", "http_status": 404,
             "confidence": "high", "evidence": "HTTP 404",
             "elapsed_ms": 10, "cached": False},
        ],
        "diff": None,
    }


class SelectSitesTests(unittest.TestCase):
    def test_filter_and_unknown(self):
        sites = _select_sites(["github", "devto"], None)
        self.assertEqual([s.name for s in sites], ["GitHub", "Dev.to"])
        with self.assertRaises(ValueError):
            _select_sites(["nosuchsite"], None)
        security = _select_sites(None, "security")
        self.assertTrue(security)
        self.assertTrue(all(s.category == "security" for s in security))


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = ServerConfig(host="127.0.0.1", port=0, token=TOKEN,
                           no_cache=True,
                           history_path=str(Path(self.tmp.name) / "hist.db"))
        self.ctx = ServerContext(cfg, scanner=fake_scanner)
        self.httpd = make_server(self.ctx, "127.0.0.1", 0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever,
                                       daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.ctx.close()
        self.tmp.cleanup()

    def _request(self, path, method="GET", body=None, token=TOKEN):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
            headers={"Content-Type": "application/json"})
        if token:
            req.add_header("X-API-Key", token)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8")
            finally:
                exc.close()
            return exc.code, body

    def test_auth_and_health(self):
        status, _ = self._request("/api/health", token=None)
        self.assertEqual(status, 401)
        status, body = self._request("/api/health")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["status"], "ok")
        self.assertGreater(payload["sites"], 200)

    def test_index_and_meta(self):
        status, body = self._request("/", token=None)
        self.assertEqual(status, 200)
        self.assertIn("mentalist web", body)
        status, body = self._request("/api/categories")
        self.assertEqual(status, 200)
        self.assertIn("security", json.loads(body)["categories"])
        status, body = self._request("/api/sites")
        self.assertEqual(len(json.loads(body)["sites"]), len(core.SITES))

    def test_scan(self):
        status, body = self._request("/api/scan", method="POST",
                                     body={"username": "tester",
                                           "sites": ["github", "devto"]})
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["username"], "tester")
        self.assertEqual(payload["summary"]["FOUND"], 1)
        self.assertEqual(len(payload["results"]), 2)

    def test_scan_rejects_bad_username(self):
        status, body = self._request("/api/scan", method="POST",
                                     body={"username": "bad user"})
        self.assertEqual(status, 400)
        self.assertIn("invalid username", json.loads(body)["error"])

    def test_history_diff_and_report(self):
        now = time.time()
        gh = core.Result("tester", core.SITE_BY_NAME["github"], core.FOUND,
                         "HTTP 200", "high", url="https://github.com/tester",
                         http_status=200, elapsed_ms=10)
        dev = core.Result("tester", core.SITE_BY_NAME["dev.to"], core.FOUND,
                          "HTTP 200", "high", url="https://dev.to/tester",
                          http_status=200, elapsed_ms=10)
        first = self.ctx.history.save_scan("tester", [gh], now, now, "2.3.0")
        second = self.ctx.history.save_scan("tester", [gh, dev], now, now, "2.3.0")

        status, body = self._request("/api/history?username=tester")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["scans"]), 2)

        status, body = self._request(f"/api/history/{second}")
        self.assertEqual(status, 200)
        results = json.loads(body)["results"]
        self.assertEqual(len(results), 2)
        self.assertTrue(all("category" in r for r in results))

        status, body = self._request("/api/diff?username=tester")
        self.assertEqual(status, 200)
        diff = json.loads(body)["diff"]
        self.assertEqual([x["site"] for x in diff["added"]], ["Dev.to"])

        status, body = self._request(f"/api/report/{first}")
        self.assertEqual(status, 200)
        self.assertIn("tester", body)


if __name__ == "__main__":
    unittest.main()
