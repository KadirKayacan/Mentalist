import multiprocessing as mp
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import core  # noqa: E402
from mentalist.multiproc import scan_groups  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        body = b"<html><title>OK</title><body>ok</body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(
    {"fork", "forkserver", "spawn"} & set(mp.get_all_start_methods()),
    "multiprocessing is not available")
class MultiprocessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = []
        for _ in range(2):
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            cls.servers.append((httpd, thread))

    @classmethod
    def tearDownClass(cls):
        for httpd, _ in cls.servers:
            httpd.shutdown()
            httpd.server_close()

    def config(self, **kw):
        base = {
            "timeout": 5, "retries": 0, "proxy": None, "delay": 0,
            "backend": "urllib", "circuit_breaker": False, "adaptive": False,
            "cache_path": None, "cache_ttl": 0, "no_cache": True,
            "deadline": 30,
        }
        base.update(kw)
        return base

    def test_scan_groups(self):
        groups = []
        for httpd, _ in self.servers:
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            site = core.Site(name=f"Local{len(groups)}", url=base + "/{u}",
                             nf_status=(404,))
            groups.append([site])
        batches = list(scan_groups("ok", groups, self.config(), processes=2))
        results = [r for batch in batches for r in batch]
        self.assertEqual(len(results), 2)
        self.assertTrue(all(r.status == core.FOUND for r in results))

    def test_deadline_marks_skipped(self):
        httpd, _ = self.servers[0]
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        site = core.Site(name="Local", url=base + "/{u}", nf_status=(404,))
        batches = list(scan_groups("ok", [[site]], self.config(deadline=-1),
                                   processes=1))
        results = [r for batch in batches for r in batch]
        self.assertEqual(results[0].status, core.SKIPPED)


if __name__ == "__main__":
    unittest.main()
