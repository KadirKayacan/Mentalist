import unittest

from mentalist import core
from mentalist.catalog import load_full_catalog, unload_full_catalog


class FullCatalogTests(unittest.TestCase):
    def tearDown(self):
        unload_full_catalog()

    def test_full_catalog_loads_and_is_unique(self):
        before = len(core.SITES)
        added = load_full_catalog()
        self.assertGreaterEqual(added, 10000)
        self.assertGreaterEqual(len(core.SITES), 11000)
        self.assertGreater(len(core.SITES), 11071)  # Maigret's raw entry count
        self.assertEqual(len(core.SITES),
                         len({s.name.lower() for s in core.SITES}))
        self.assertEqual(len(core.SITES), before + added)

    def test_full_catalog_sites_are_scannable(self):
        load_full_catalog()
        site = core.SITE_BY_NAME["coddy"]
        self.assertIn("{u}", site.url)
        self.assertTrue(site.nf_html or site.nf_body or site.nf_status)
        api_site = core.SITE_BY_NAME["juejin"]
        self.assertIn("{u}", api_site.url)
        self.assertTrue(api_site.display_url)
        self.assertTrue(api_site.found_html or api_site.nf_html
                        or api_site.nf_status)

    def test_load_is_idempotent(self):
        load_full_catalog()
        count = len(core.SITES)
        self.assertEqual(load_full_catalog(), 0)
        self.assertEqual(len(core.SITES), count)


if __name__ == "__main__":
    unittest.main()
