import unittest

from mentalist.correlate import ProfileMeta, extract_metadata
from mentalist.discover import extract_candidates


class DiscoveryTests(unittest.TestCase):
    def test_candidates_from_mentions_links_and_same_as(self):
        meta = ProfileMeta(
            "GitHub", "https://github.com/root", "Root",
            links={"https://github.com/articles", "https://docs.github.com/en",
                   "https://twitter.com/alice3",
                   "https://youtube.com/@alice4/videos"},
            same_as={"https://github.com/realalice"},
            handles={"alice2", "github"})
        candidates = extract_candidates([meta], "root")
        names = {c.username for c in candidates}
        self.assertIn("alice2", names)
        self.assertIn("alice3", names)
        self.assertIn("alice4", names)
        self.assertIn("realalice", names)
        self.assertNotIn("articles", names)
        self.assertNotIn("en", names)
        self.assertNotIn("github", names)

    def test_root_seen_and_limit(self):
        meta = ProfileMeta("GitHub", "https://github.com/root",
                           handles={"root", "alice", "bob", "carol"})
        candidates = extract_candidates([meta], "root", {"root", "alice"},
                                        limit=1)
        self.assertEqual(len(candidates), 1)
        self.assertIn(candidates[0].username, {"bob", "carol"})

    def test_advanced_metadata(self):
        html = """
        <title>Alice | Example</title>
        <meta property="profile:username" content="alice">
        <script type="application/ld+json">
        {"@type":"Person","name":"Alice Example","description":"Security",
         "image":"https://cdn.example/a.png",
         "address":{"addressLocality":"Berlin"},
         "dateCreated":"2020-01-01",
         "sameAs":["https://github.com/alice"],
         "interactionStatistic":[{"interactionType":"FollowAction",
                                  "userInteractionCount":"123"}]}
        </script>
        <a rel="me" href="https://mastodon.social/@alice">me</a>
        1.2K followers 300 following
        """
        meta = extract_metadata(html, "https://example.com/alice", "Example")
        self.assertEqual(meta.name, "Alice Example")
        self.assertEqual(meta.bio, "Security")
        self.assertEqual(meta.location, "Berlin")
        self.assertEqual(meta.joined, "2020-01-01")
        self.assertEqual(meta.followers, "123")
        self.assertIn("alice", meta.handles)
        self.assertIn("https://github.com/alice", meta.same_as)


if __name__ == "__main__":
    unittest.main()
