import unittest

from mentalist.correlate import (
    ProfileMeta, correlate_profiles, extract_metadata, render_correlations,
)


class CorrelateTests(unittest.TestCase):
    def test_extract_metadata(self):
        html = """
        <html><head>
        <title>Alice Example</title>
        <meta property="og:title" content="Alice Example">
        <meta property="og:description" content="Security researcher and writer">
        <meta property="og:image" content="https://cdn.example/avatars/alice.png">
        <meta name="description" content="Backup description">
        </head><body>
        <a href="https://alice.example/">personal site</a>
        <a href="https://twitter.com/alice">twitter</a>
        </body></html>
        """
        meta = extract_metadata(html, "https://site.example/alice", "Site")
        self.assertEqual(meta.title, "Alice Example")
        self.assertIn("Security researcher", meta.description)
        self.assertIn("alice.png", meta.avatar)
        self.assertEqual(meta.links, {"https://alice.example"})

    def test_correlate_avatar_and_links(self):
        left = ProfileMeta("GitHub", "https://github.com/a",
                           "Alice Example", "Security researcher",
                           "https://cdn.example/alice.png",
                           {"https://alice.example"})
        right = ProfileMeta("Keybase", "https://keybase.io/a",
                            "Alice E", "Security researcher and writer",
                            "https://cdn.example/alice.png",
                            {"https://alice.example"})
        pairs = correlate_profiles([left, right])
        self.assertEqual(len(pairs), 1)
        self.assertGreaterEqual(pairs[0].score, 5)
        self.assertIn("same avatar", pairs[0].signals)
        self.assertIn("shared link", " ".join(pairs[0].signals).lower())
        self.assertIn("strong", render_correlations(pairs))

    def test_unrelated_profiles_do_not_match(self):
        left = ProfileMeta("GitHub", "https://github.com/a", "Alice",
                           "chess", "https://cdn.example/a.png")
        right = ProfileMeta("GitLab", "https://gitlab.com/b", "Bob",
                            "gardening", "https://cdn.example/b.png")
        self.assertEqual(correlate_profiles([left, right]), [])


if __name__ == "__main__":
    unittest.main()
