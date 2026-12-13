import contextlib
import http.client
import io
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
    ServerConfig, ServerContext, _select_sites, is_loopback, make_server,
    run_server,
)
from types import SimpleNamespace  # noqa: E402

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


class ServerHardeningTests(unittest.TestCase):
    """Token-less loopback servers must resist rebinding and CSRF."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = ServerConfig(host="127.0.0.1", port=0, token=None, no_cache=True,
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

    def _raw(self, method, path, host=None, origin=None, content_type=None,
             body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {}
        if host is not None:
            headers["Host"] = host
        if origin is not None:
            headers["Origin"] = origin
        if content_type is not None:
            headers["Content-Type"] = content_type
        payload = json.dumps(body) if body is not None else None
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        text = resp.read().decode("utf-8")
        conn.close()
        return resp.status, text

    def test_host_header_must_be_loopback(self):
        status, _ = self._raw("GET", "/api/health", host="evil.example")
        self.assertEqual(status, 403)
        status, _ = self._raw("GET", "/api/health",
                              host=f"127.0.0.1:{self.port}")
        self.assertEqual(status, 200)
        status, _ = self._raw("GET", "/api/health", host=f"localhost:{self.port}")
        self.assertEqual(status, 200)

    def test_post_requires_json_content_type(self):
        status, _ = self._raw("POST", "/api/scan", content_type="text/plain",
                              body={"username": "x", "sites": ["github"]})
        self.assertEqual(status, 415)

    def test_cross_origin_post_is_rejected(self):
        status, _ = self._raw("POST", "/api/scan", origin="http://evil.example",
                              content_type="application/json",
                              body={"username": "x", "sites": ["github"]})
        self.assertEqual(status, 403)
        status, _ = self._raw(
            "POST", "/api/scan", origin=f"http://127.0.0.1:{self.port}",
            content_type="application/json",
            body={"username": "tester", "sites": ["github"]})
        self.assertEqual(status, 200)

    def test_non_loopback_requires_token(self):
        self.assertTrue(is_loopback("127.0.0.1"))
        self.assertTrue(is_loopback("localhost"))
        self.assertTrue(is_loopback("::1"))
        self.assertFalse(is_loopback("0.0.0.0"))
        self.assertFalse(is_loopback("192.168.1.10"))
        args = SimpleNamespace(
            host="0.0.0.0", port=0, token=None, threads=4, timeout=5,
            retries=0, delay=0, backend="urllib", proxy=None, cache_path=None,
            cache_ttl=0, no_cache=True, history_path=None, no_history=True,
            adaptive=False, per_host_limit=1, open_browser=False)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = run_server(args, lambda text, _style: text)
        self.assertEqual(code, 2)
        self.assertIn("refusing", err.getvalue())


if __name__ == "__main__":
    unittest.main()
