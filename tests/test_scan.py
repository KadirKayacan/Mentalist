import contextlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import cli, core  # noqa: E402
from mentalist import doctor  # noqa: E402
from mentalist.cache import Cache  # noqa: E402


class HealthVerdictTests(unittest.TestCase):
    def test_verdicts(self):
        site = core.SITE_BY_NAME["github"]
        found = core.Result("u", site, core.FOUND, "ok", "high")
        missing = core.Result("u", site, core.NOT_FOUND, "404", "high")
        blocked = core.Result("u", site, core.UNKNOWN,
                              "blocked / anti-bot (HTTP 403)", "low")
        self.assertEqual(core._health_verdict(found, missing)[0], "PASS")
        self.assertEqual(core._health_verdict(found, blocked)[0], "SKIP")
        self.assertEqual(core._health_verdict(missing, missing)[0], "FAIL")


class DisplayUrlTests(unittest.TestCase):
    def test_lichess_uses_api_canonical_url(self):
        class Client:
            def request(self, site, url):
                return core.Response(
                    status=200, url=url, chain=[(200, url)], title="",
                    text='{"id":"sonerkayacan","username":"Sonerkayacan",'
                         '"url":"https://lichess.org/@/Sonerkayacan"}')

        result = core.scan_one("sonerkayacan",
                               core.SITE_BY_NAME["lichess"], Client())
        self.assertEqual(result.status, core.FOUND)
        self.assertEqual(result.url, "https://lichess.org/@/Sonerkayacan")


class StrictFilterTests(unittest.TestCase):
    def test_unverified_found_is_downgraded(self):
        site = core.SITE_BY_NAME["github"]

        class FakeCache:
            def __init__(self):
                self.deleted = []

            def delete(self, name, username):
                self.deleted.append((name, username))

        good = core.Result("u", site, core.FOUND, "HTTP 200", "high",
                           verified=True)
        bad = core.Result("u", site, core.FOUND, "HTTP 200", "high",
                          verified=False)
        cache = FakeCache()
        cli._strict_filter([good, bad], cache)
        self.assertEqual(good.status, core.FOUND)
        self.assertEqual(bad.status, core.UNKNOWN)
        self.assertIn("strict", bad.evidence)
        self.assertEqual(cache.deleted, [(site.name, "u")])


class JsonlWriterTests(unittest.TestCase):
    def test_streaming_lines(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "out.jsonl"
            writer = core.JsonlWriter(path)
            writer.write(core.Result(
                "tester", core.SITE_BY_NAME["github"], core.FOUND,
                "HTTP 200", "high", url="https://github.com/tester",
                http_status=200, elapsed_ms=12))
            writer.write(core.Result(
                "tester", core.SITE_BY_NAME["dev.to"], core.NOT_FOUND,
                "HTTP 404", "high", url="https://dev.to/tester",
                http_status=404, elapsed_ms=9))
            writer.close()
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            first = json.loads(lines[0])
            self.assertEqual(first["site"], "GitHub")
            self.assertEqual(first["status"], core.FOUND)
            self.assertIn("ts", first)
            second = json.loads(lines[1])
            self.assertEqual(second["status"], core.NOT_FOUND)


class DeadlineTests(unittest.TestCase):
    def test_deadline_cancels_queued_sites(self):
        sites = [core.SITE_BY_NAME["github"], core.SITE_BY_NAME["dev.to"],
                 core.SITE_BY_NAME["keybase"], core.SITE_BY_NAME["telegram"]]
        args = SimpleNamespace(threads=1, quiet=True, deadline=0.1,
                               cancel_event=threading.Event())
        cache = Cache(enabled=False)
        seen = []

        def slow(username, site, client):
            time.sleep(0.3)
            return core.Result(username, site, core.FOUND, "ok", "high",
                               url="https://example.test")

        started = time.monotonic()
        with patch("mentalist.core.scan_one", side_effect=slow):
            results = cli._scan_user("tester", sites, None, cache, args,
                                     tty=False, on_result=seen.append)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 1.5)
        self.assertEqual(len(results), len(sites))
        self.assertEqual(len(seen), len(sites))
        statuses = [r.status for r in results]
        self.assertIn(core.SKIPPED, statuses)
        self.assertIn(core.FOUND, statuses)
        cache.close()


class SchedulerTests(unittest.TestCase):
    def test_group_by_host(self):
        sites = [
            core.Site(name="A", url="https://example.com/a/{u}"),
            core.Site(name="B", url="https://example.com/b/{u}"),
            core.Site(name="C", url="https://other.test/{u}"),
        ]
        groups = cli._group_by_host(sites)
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0][0], "example.com")
        self.assertEqual([s.name for s in groups[0][1]], ["A", "B"])
        self.assertEqual(groups[1][0], "other.test")

    def test_host_jobs_respect_limit(self):
        sites = [core.Site(name=f"S{i}", url="https://same.test/{u}")
                 for i in range(5)]
        jobs = cli._host_jobs(sites, 2)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(sorted(len(j) for j in jobs), [2, 3])
        self.assertEqual(len(cli._host_jobs(sites, 1)), 1)

    def test_adaptive_pacing(self):
        client = core.HttpClient(min_host_interval=0.2, adaptive=True)
        client._note("host", 429, {})
        grown = client._host_interval["host"]
        self.assertGreater(grown, 0.2)
        client._note("host", 200, {})
        self.assertLess(client._host_interval["host"], grown)
        fixed = core.HttpClient(min_host_interval=0.2, adaptive=False)
        fixed._note("host", 429, {})
        self.assertNotIn("host", fixed._host_interval)


class DeepCheckTests(unittest.TestCase):
    def test_sample_is_one_per_category(self):
        sample = doctor._deep_sample()
        categories = [s.category for s in sample]
        self.assertEqual(len(categories), len(set(categories)))
        self.assertTrue(all(s.test_found and s.test_missing for s in sample))

    def test_deep_check_reports_failures(self):
        sample = [core.SITE_BY_NAME["github"]]

        def fake_scan(username, site, client):
            status = core.FOUND if username == site.test_found else core.UNKNOWN
            return core.Result(username, site, status, "x", "high")

        with patch("mentalist.doctor._deep_sample", return_value=sample), \
                patch("mentalist.doctor.core.scan_one", side_effect=fake_scan), \
                contextlib.redirect_stdout(io.StringIO()):
            failures = doctor._deep_check(
                SimpleNamespace(timeout=5, retries=0, proxy=None, delay=0,
                                backend="auto"), core.Palette(False))
        self.assertEqual(failures, 1)


if __name__ == "__main__":
    unittest.main()
