import os
import tempfile
import unittest
from pathlib import Path

from mentalist import cases


class CaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("MENTALIST_CASES_DB")
        os.environ["MENTALIST_CASES_DB"] = str(
            Path(self.tmp.name) / "cases.db")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("MENTALIST_CASES_DB", None)
        else:
            os.environ["MENTALIST_CASES_DB"] = self.old
        self.tmp.cleanup()

    def test_case_lifecycle(self):
        cases.ensure_case("case-1", note="first")
        self.assertTrue(cases.add_target("case-1", "alice"))
        self.assertFalse(cases.add_target("case-1", "alice"))
        cases.attach_scan("case-1", "alice", 42, 514, 7)
        cases.add_note("case-1", "manual note")
        rows = cases.list_cases()
        self.assertEqual(rows[0]["name"], "case-1")
        self.assertEqual(rows[0]["targets"], 1)
        self.assertEqual(rows[0]["scans"], 1)
        data = cases.show_case("case-1")
        self.assertEqual(data["case"]["note"], "first")
        self.assertEqual(data["targets"][0]["username"], "alice")
        self.assertEqual(data["scans"][0]["scan_id"], 42)
        self.assertEqual(data["notes"][0]["body"], "manual note")
        self.assertTrue(cases.remove_case("case-1"))
        self.assertIsNone(cases.show_case("case-1"))

    def test_database_permissions(self):
        cases.ensure_case("case-2")
        path = Path(os.environ["MENTALIST_CASES_DB"])
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
