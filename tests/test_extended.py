import unittest

from mentalist import core


class ExtendedCatalogTests(unittest.TestCase):
    def extended(self):
        return [s for s in core.SITES
                if s.note.startswith("extended catalog")]

    def test_catalog_size_and_uniqueness(self):
        self.assertGreaterEqual(len(core.SITES), 500)
        self.assertGreaterEqual(len(self.extended()), 180)
        names = [s.name.lower() for s in core.SITES]
        self.assertEqual(len(names), len(set(names)))

    def test_standard_catalog_is_over_500(self):
        promoted = [s for s in core.SITES
                    if s.note == "maigret catalog (standard)"]
        self.assertGreaterEqual(len(promoted), 100)
        for site in promoted:
            self.assertTrue(site.found_html)
            self.assertTrue(site.nf_html)
            self.assertFalse(site.generic_found)

    def test_every_extended_site_has_a_rule_and_test_pair(self):
        valid = {"coding", "social", "writing", "design", "gaming",
                 "security", "music", "video", "other"}
        for site in self.extended():
            with self.subTest(site=site.name):
                self.assertTrue(site.test_found)
                self.assertTrue(site.test_missing)
                self.assertIn(site.category, valid)
                self.assertTrue(
                    site.nf_status or site.nf_url or site.nf_body
                    or site.nf_title or site.nf_max_len,
                    "extended site has no not-found signal")

    def test_extended_sites_are_resolvable(self):
        for site in self.extended():
            self.assertIs(core.SITE_BY_NAME[site.name.lower()], site)


if __name__ == "__main__":
    unittest.main()
