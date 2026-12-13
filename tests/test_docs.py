import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DocsTests(unittest.TestCase):
    def test_nav_pages_exist(self):
        config = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
        pages = re.findall(r"^\s*-\s+[^:]+:\s*(\S+\.md)\s*$", config, re.M)
        self.assertGreaterEqual(len(pages), 8)
        for page in pages:
            path = ROOT / "docs" / page
            self.assertTrue(path.is_file(), f"missing docs page: {page}")
            self.assertGreater(path.stat().st_size, 100,
                               f"docs page is empty: {page}")

    def test_index_links_and_features(self):
        index = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
        self.assertIn("# Mentalist", index)
        self.assertIn("github.com/KadirKayacan/Mentalist", index)
        self.assertIn("UNKNOWN", index)
        for link in ("install.md", "usage.md", "api.md", "mcp.md", "tui.md"):
            self.assertIn(link, index)

    def test_faq_explains_instagram(self):
        faq = (ROOT / "docs" / "faq.md").read_text(encoding="utf-8")
        self.assertIn("Why is Instagram not included?", faq)
        self.assertIn("same login page", faq)

    def test_docs_extra_declared(self):
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("mkdocs-material", pyproject)


if __name__ == "__main__":
    unittest.main()
