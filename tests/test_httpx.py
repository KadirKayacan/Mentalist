import importlib.util
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

HAS_HTTPX = importlib.util.find_spec("httpx") is not None


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/redir":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
            return
        if self.path.startswith("/ok"):
            body = b"<html><title>OK Page</title><body>ok</body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = b"<html><title>Not Found</title><body>missing</body></html>"
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(HAS_HTTPX, "httpx is not installed")
class HttpxBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever,
                                      daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_status_and_title(self):
        from mentalist import core
        from mentalist.http_httpx import HttpXBackend

        site = core.Site(name="Local", url=self.base + "/{u}",
                         nf_status=(404,))
        backend = HttpXBackend(timeout=5, retries=0)
        try:
            ok = backend.request(site, self.base + "/ok")
            self.assertEqual(ok.status, 200)
            self.assertEqual(ok.title, "OK Page")
            missing = backend.request(site, self.base + "/missing")
            self.assertEqual(missing.status, 404)
            redirect = backend.request(site, self.base + "/redir")
            self.assertEqual(redirect.status, 200)
            self.assertGreaterEqual(len(redirect.chain), 2)
        finally:
            backend.close()

    def test_hybrid_detection(self):
        from mentalist import core

        site = core.Site(name="Local", url=self.base + "/{u}",
                         nf_status=(404,))
        client = core.HybridClient(backend="httpx", timeout=5, retries=0)
        try:
            found = core.scan_one("ok", site, client)
            missing = core.scan_one("missing", site, client)
        finally:
            client.close()
        self.assertEqual(found.status, core.FOUND)
        self.assertEqual(missing.status, core.NOT_FOUND)


if __name__ == "__main__":
    unittest.main()
