"""Offline tests for the detection engine.

These use synthetic HTTP responses captured from the real behaviour that was
observed while building the site rules (existing profile vs. random name).
Run with:  python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mentalist as u  # noqa: E402


def resp(status=200, body="", title="", url="https://example.com", chain=None):
    return u.Response(
        status=status,
        url=url,
        chain=chain or [(status, url)],
        headers={},
        text=body,
        title=title,
    )


def site(name):
    return u.SITE_BY_NAME[name]


class StatusRules(unittest.TestCase):
    def test_github_missing(self):
        st, ev, _ = u.detect(site("github"), resp(
            404, "<h1>Page not found</h1>", "Page not found · GitHub · GitHub",
            "https://github.com/zzq9nope7t2"))
        self.assertEqual(st, u.NOT_FOUND)
        self.assertIn("404", ev)

    def test_github_found(self):
        st, _, _ = u.detect(site("github"), resp(
            200, "<title>torvalds (Linus Torvalds) · GitHub</title>",
            "torvalds (Linus Torvalds) · GitHub",
            "https://github.com/torvalds"))
        self.assertEqual(st, u.FOUND)

    def test_404_body_does_not_override_status(self):
        # a 200 page that merely mentions "not found" must not become NOT_FOUND
        st, _, _ = u.detect(site("github"), resp(
            200, "Your search did not find anything", "GitHub",
            "https://github.com/someuser"))
        self.assertEqual(st, u.FOUND)

    def test_http_error(self):
        r = u.Response(error="URLError: timed out")
        self.assertEqual(u.detect(site("github"), r)[0], u.ERROR)


class HtmlSignalTests(unittest.TestCase):
    def test_telegram_user_and_missing(self):
        real = resp(
            200, '<div class="tgme_page_title"><span>Durov</span></div>'
            "<p>If you have Telegram, you can contact Durov right away.</p>",
            "Telegram: Contact @durov", "https://t.me/durov")
        missing = resp(
            200, "<p>If you have Telegram, you can contact @zzq9nope7t2 "
            "right away.</p>", "Telegram: Contact @zzq9nope7t2",
            "https://t.me/zzq9nope7t2")
        self.assertEqual(u.detect(site("telegram"), real)[0], u.FOUND)
        self.assertEqual(u.detect(site("telegram"), missing)[0], u.NOT_FOUND)


class RecheckTests(unittest.TestCase):
    def test_title_not_found_is_rechecked(self):
        calls = []

        class Client:
            def request(self, site, url):
                calls.append(url)
                if len(calls) == 1:
                    return resp(200, "", "Twitch", url)
                return resp(200, "", "kadirkayacan - Twitch", url)

        result = u.scan_one("kadirkayacan", site("twitch"), Client())
        self.assertEqual(result.status, u.FOUND)
        self.assertIn("[recheck]", result.evidence)
        self.assertEqual(len(calls), 2)


class UnknownRecheckTests(unittest.TestCase):
    def test_third_party_unknown_is_rechecked(self):
        calls = []

        class Client:
            def request(self, site, url):
                calls.append(url)
                if len(calls) == 1:
                    return resp(200, "", "Log into Facebook", url)
                return resp(200, "Title: Kadir Kayacan", "", url)

        result = u.scan_one("kadirkayacan", site("facebook"), Client())
        self.assertEqual(result.status, u.FOUND)
        self.assertIn("[recheck]", result.evidence)
        self.assertGreaterEqual(len(calls), 2)


class AntiBot(unittest.TestCase):
    def test_cloudflare_403_is_unknown(self):
        st, _, _ = u.detect(site("github"), resp(
            403, "<title>Just a moment...</title>",
            "Just a moment...", "https://github.com/someuser"))
        self.assertEqual(st, u.UNKNOWN)

    def test_redirect_beats_bot_wall(self):
        # GitLab sends missing/private users to /users/sign_in; that page is
        # itself Cloudflare-protected.  The URL rule must win over the 403.
        st, ev, conf = u.detect(site("gitlab"), resp(
            403, "<title>Just a moment...</title>", "Just a moment...",
            "https://gitlab.com/users/sign_in",
            chain=[(302, "https://gitlab.com/zzq9nope7t2"),
                   (403, "https://gitlab.com/users/sign_in")]))
        self.assertEqual(st, u.NOT_FOUND)
        self.assertEqual(conf, "medium")

    def test_rate_limit_is_unknown(self):
        st, _, _ = u.detect(site("github"), resp(
            429, "Too many requests", "Too Many Requests",
            "https://github.com/someuser"))
        self.assertEqual(st, u.UNKNOWN)


class MarkerRules(unittest.TestCase):
    def test_telegram_found_and_missing(self):
        found = resp(
            200, '<div class="tgme_page_title">Pavel Durov</div>'
            " You can view and join Pavel Durov right away.",
            "Telegram: View @durov", "https://t.me/durov")
        missing = resp(200, "If you have Telegram, you can contact @x right away.",
                       "Telegram: Contact @zzq9nope7t2", "https://t.me/zzq9nope7t2")
        self.assertEqual(u.detect(site("telegram"), found)[0], u.FOUND)
        self.assertEqual(u.detect(site("telegram"), missing)[0], u.NOT_FOUND)

    def test_telegram_group_page_is_not_guessed(self):
        st, _, _ = u.detect(site("telegram"), resp(
            200, "Join Group Chat", "Telegram: Join Group Chat", "https://t.me/foo"))
        self.assertEqual(st, u.UNKNOWN)

    def test_steam(self):
        ok = resp(200, "Steam Community", "Steam Community :: Gaben",
                  "https://steamcommunity.com/id/gaben")
        bad = resp(200, "The specified profile could not be found.",
                   "Steam Community :: Error",
                   "https://steamcommunity.com/id/zzq9nope7t2")
        self.assertEqual(u.detect(site("steam"), ok)[0], u.FOUND)
        self.assertEqual(u.detect(site("steam"), bad)[0], u.NOT_FOUND)

    def test_hacker_news_stub(self):
        stub = resp(200, "No such user.", "", "https://news.ycombinator.com/user?id=x")
        real = resp(200, "user: pg created: October 9, 2006 karma: 157316 "
                    "about: Bug fixer. submissions comments favorites "
                    "Hacker News new | past | comments | ask | show | jobs",
                    "Profile: pg | Hacker News",
                    "https://news.ycombinator.com/user?id=pg")
        self.assertEqual(u.detect(site("hacker news"), stub)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("hacker news"), real)[0], u.FOUND)

    def test_medium_soft_404(self):
        soft = resp(200, "PAGE NOT FOUND 404 Out of nothing, something.",
                    "Medium", "https://medium.com/@x")
        real = resp(200, "1.5M followers Home Reposts Activity About",
                    "Medium", "https://medium.com/@medium")
        self.assertEqual(u.detect(site("medium"), soft)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("medium"), real)[0], u.FOUND)

    def test_twitch_titles(self):
        live = resp(200, "", "shroud - Live on Twitch", "https://www.twitch.tv/shroud")
        off = resp(200, "", "shroud - Twitch", "https://www.twitch.tv/shroud")
        none = resp(200, "", "Twitch", "https://www.twitch.tv/zzq9nope7t2")
        self.assertEqual(u.detect(site("twitch"), live)[0], u.FOUND)
        self.assertEqual(u.detect(site("twitch"), off)[0], u.FOUND)
        self.assertEqual(u.detect(site("twitch"), none)[0], u.NOT_FOUND)

    def test_duolingo_json(self):
        none = resp(200, '{"users":[]}', "", "https://www.duolingo.com/x")
        real = resp(200, '{"users":[{"username":"duolingo"}]}', "",
                    "https://www.duolingo.com/x")
        self.assertEqual(u.detect(site("duolingo"), none)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("duolingo"), real)[0], u.FOUND)

    def test_speedrun_empty_data(self):
        none = resp(200, '{"data":[],"pagination":{"size":0}}', "",
                    "https://www.speedrun.com/api/v1/users?lookup=x")
        real = resp(200, '{"data":[{"id":"abc"}],"pagination":{"size":1}}', "",
                    "https://www.speedrun.com/api/v1/users?lookup=werster")
        self.assertEqual(u.detect(site("speedrun.com"), none)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("speedrun.com"), real)[0], u.FOUND)

    def test_slideshare_title(self):
        soft = resp(200, "Page no longer exists Slideshare", "Page no longer exists",
                    "https://www.slideshare.net/x")
        real = resp(200, "Slideshare Download", "Slideshare",
                    "https://www.slideshare.net/slideshare")
        self.assertEqual(u.detect(site("slideshare"), soft)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("slideshare"), real)[0], u.FOUND)

    def test_storygraph_title(self):
        soft = resp(200, "Go back Explore", "Not Found | The StoryGraph",
                    "https://app.thestorygraph.com/profile/x")
        real = resp(200, "Go back Explore", "thestorygraph | The StoryGraph",
                    "https://app.thestorygraph.com/profile/thestorygraph")
        self.assertEqual(u.detect(site("storygraph"), soft)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("storygraph"), real)[0], u.FOUND)

    def test_login_redirect_is_unknown(self):
        # StoryGraph sends non-public profiles to /users/sign_in; the page may
        # be a 200 login form.  That must never count as FOUND.
        r = resp(200, "Sign in to continue", "Sign In | The StoryGraph",
                 "https://app.thestorygraph.com/users/sign_in",
                 chain=[(302, "https://app.thestorygraph.com/profile/torvalds"),
                        (200, "https://app.thestorygraph.com/users/sign_in")])
        self.assertEqual(u.detect(site("storygraph"), r)[0], u.UNKNOWN)

    def test_pinterest_oembed(self):
        soft = resp(400, '{"error":"Url was not found: '
                    'https://www.pinterest.com/x/"}', "",
                    "https://www.pinterest.com/oembed.json?url="
                    "https://www.pinterest.com/x/")
        real = resp(200, '{"version":"1.0","type":"rich",'
                    '"provider_name":"Pinterest","author_name":"Kadir",'
                    '"author_url":"https://www.pinterest.com/kadirkayacan/"}',
                    "", "https://www.pinterest.com/oembed.json?url="
                    "https://www.pinterest.com/kadirkayacan/")
        self.assertEqual(u.detect(site("pinterest"), soft)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("pinterest"), real)[0], u.FOUND)

    def test_picsart_api(self):
        soft = resp(200, '{"status":"error","reason":"user_not_found",'
                    '"message":"User not found"}', "",
                    "https://api.picsart.com/users/show/x.json")
        real = resp(200, '{"status":"success","id":1,"username":"adam"}', "",
                    "https://api.picsart.com/users/show/adam.json")
        self.assertEqual(u.detect(site("picsart"), soft)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("picsart"), real)[0], u.FOUND)

    def test_gist_and_twitchtracker_status(self):
        self.assertEqual(u.detect(site("github gist"), resp(
            404, "Not Found", "", "https://gist.github.com/x"))[0],
            u.NOT_FOUND)
        self.assertEqual(u.detect(site("github gist"), resp(
            200, "{}", "", "https://gist.github.com/torvalds"))[0], u.FOUND)
        self.assertEqual(u.detect(site("twitchtracker"), resp(
            404, "404 Page Not Found", "", "https://twitchtracker.com/x"))[0],
            u.NOT_FOUND)
        self.assertEqual(u.detect(site("twitchtracker"), resp(
            200, "stats", "x - Streamer Overview",
            "https://twitchtracker.com/x"))[0], u.FOUND)

    def test_smule_and_academia_readers(self):
        smule = site("smule")
        self.assertEqual(u.detect(smule, resp(
            200, "", "smule's on Smule | Smule Social Singing Karaoke app",
            "https://r.jina.ai/https://www.smule.com/smule"))[0], u.FOUND)
        self.assertEqual(u.detect(smule, resp(
            200, "", "Smule | Page Not Found (404)",
            "https://r.jina.ai/https://www.smule.com/x"))[0], u.NOT_FOUND)
        academia = site("academia.edu")
        self.assertEqual(u.detect(academia, resp(
            200, "", "Aca Demia - Profile on Academia.edu",
            "https://r.jina.ai/https://independent.academia.edu/academia"))[0],
            u.FOUND)
        self.assertEqual(u.detect(academia, resp(
            200, "", "Oops! It looks like you're in the wrong aisle.",
            "https://r.jina.ai/https://independent.academia.edu/x"))[0],
            u.NOT_FOUND)
        self.assertEqual(u.detect(academia, resp(
            200, "", "Just a moment...",
            "https://r.jina.ai/https://independent.academia.edu/x"))[0],
            u.UNKNOWN)

    def test_reader_title_is_extracted(self):
        from mentalist.core import _title
        self.assertEqual(_title("Title: Hello | Site\n\nBody"), "Hello | Site")
        self.assertEqual(_title("<title>HTML</title>"), "HTML")

    def test_younow_api(self):
        none = resp(200, '{"errorCode":102,"errorMsg":"No users found"}', "",
                    "https://api.younow.com/php/api/broadcast/info/user=x/")
        real = resp(200, '{"errorCode":206,"userId":23838844,"errorMsg":'
                    '"Broadcaster is unable to receive gifts at this time"}', "",
                    "https://api.younow.com/php/api/broadcast/info/"
                    "user=kadirkayacan/")
        self.assertEqual(u.detect(site("younow"), none)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("younow"), real)[0], u.FOUND)

    def test_challenge_pages_are_unknown(self):
        for title, body in (("Client Challenge", ""),
                            ("Let's confirm you are human", ""),
                            ("", "Enable JavaScript and cookies to continue")):
            with self.subTest(title=title, body=body):
                st, _, _ = u.detect(site("github"), resp(
                    200, body, title, "https://github.com/someuser"))
                self.assertEqual(st, u.UNKNOWN)

    def test_minecraft_api(self):
        none = resp(404, '{"path":"/users/profiles/minecraft/x"}', "",
                    "https://api.mojang.com/users/profiles/minecraft/x")
        real = resp(200, '{"id":"069a79f444e94726a5befca90e38aaf5","name":"Notch"}',
                    "", "https://api.mojang.com/users/profiles/minecraft/Notch")
        self.assertEqual(u.detect(site("minecraft"), none)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("minecraft"), real)[0], u.FOUND)

    def test_wikipedia_api(self):
        none = resp(200, '{"query":{"users":[{"name":"X","missing":""}]}}', "",
                    "https://en.wikipedia.org/w/api.php?action=query&list=users&ususers=X&format=json")
        real = resp(200, '{"query":{"users":[{"userid":24,"name":"Jimbo Wales"}]}}', "",
                    "https://en.wikipedia.org/w/api.php?action=query&list=users&ususers=Jimbo_Wales&format=json")
        self.assertEqual(u.detect(site("wikipedia"), none)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("wikipedia"), real)[0], u.FOUND)

    def test_anilist_graphql(self):
        none = resp(404, '{"errors":[{"message":"Not Found.","status":404}],'
                    '"data":{"User":null}}', "", "https://graphql.anilist.co")
        real = resp(200, '{"data":{"User":{"id":6933956,"name":"AniList"}}}', "",
                    "https://graphql.anilist.co")
        self.assertEqual(u.detect(site("anilist"), none)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("anilist"), real)[0], u.FOUND)

    def test_kitsu_api(self):
        none = resp(200, '{"data":[],"meta":{"count":0}}', "",
                    "https://kitsu.io/api/edge/users?filter%5Bname%5D=x")
        real = resp(200, '{"data":[{"id":"133960","type":"users"}]}', "",
                    "https://kitsu.io/api/edge/users?filter%5Bname%5D=kitsu")
        self.assertEqual(u.detect(site("kitsu"), none)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("kitsu"), real)[0], u.FOUND)

    def test_letterboxd_rss(self):
        none = resp(404, "<title>Letterboxd - Not Found</title>", "Letterboxd - Not Found",
                    "https://letterboxd.com/x/rss/")
        real = resp(200, "<?xml version='1.0'?><rss version='2.0'></rss>", "",
                    "https://letterboxd.com/dave/rss/")
        self.assertEqual(u.detect(site("letterboxd"), none)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("letterboxd"), real)[0], u.FOUND)

    def test_discourse_profile(self):
        none = resp(404, "Page Not Found", "Page Not Found - Python Community",
                    "https://discuss.python.org/u/zzq9nope7t2")
        real = resp(200, "Profile - system", "Profile - system - Python Community",
                    "https://discuss.python.org/u/system")
        self.assertEqual(u.detect(site("python community"), none)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("python community"), real)[0], u.FOUND)

    def test_tryhackme_not_found_redirect(self):
        r = resp(200, "Not found", "TryHackMe | Cyber Security Training",
                 "https://tryhackme.com/not-found",
                 chain=[(302, "https://tryhackme.com/p/zzq9nope7t2"),
                        (200, "https://tryhackme.com/not-found")])
        self.assertEqual(u.detect(site("tryhackme"), r)[0], u.NOT_FOUND)


class PopularSites(unittest.TestCase):
    def test_linkedin(self):
        ok = resp(200, "<title>Bill Gates - Chair, Gates Foundation</title>",
                  "Bill Gates - Chair, Gates Foundation",
                  "https://www.linkedin.com/in/williamhgates/")
        gone = resp(999, "blocked", "", "https://www.linkedin.com/in/x/")
        none = resp(404, "Not Found", "", "https://www.linkedin.com/in/x/")
        self.assertEqual(u.detect(site("linkedin"), ok)[0], u.FOUND)
        self.assertEqual(u.detect(site("linkedin"), gone)[0], u.UNKNOWN)
        self.assertEqual(u.detect(site("linkedin"), none)[0], u.NOT_FOUND)

    def test_vimeo_api(self):
        ok = resp(200, '{"id":152184,"display_name":"Vimeo"}', "",
                  "https://vimeo.com/api/v2/staff/info.json")
        none = resp(404, "Vimeo not found.", "",
                    "https://vimeo.com/api/v2/x/info.json")
        self.assertEqual(u.detect(site("vimeo"), ok)[0], u.FOUND)
        self.assertEqual(u.detect(site("vimeo"), none)[0], u.NOT_FOUND)

    def test_reader_sites(self):
        # r.jina.ai returns markdown whose first line is "Title: ..."
        tiktok_ok = resp(200, "Title: TikTok (@tiktok) | TikTok\nURL Source: ...", "",
                         "https://r.jina.ai/https://www.tiktok.com/@tiktok")
        tiktok_no = resp(200, "Title: Couldn’t find this account. Visit TikTok...", "",
                         "https://r.jina.ai/https://www.tiktok.com/@x")
        self.assertEqual(u.detect(site("tiktok"), tiktok_ok)[0], u.FOUND)
        self.assertEqual(u.detect(site("tiktok"), tiktok_no)[0], u.NOT_FOUND)

        fb_no = resp(200, "Title: Log into Facebook\nURL Source: ...", "",
                     "https://r.jina.ai/https://www.facebook.com/x")
        # A login wall is not proof that the profile is missing.
        self.assertEqual(u.detect(site("facebook"), fb_no)[0], u.UNKNOWN)
        fb_ok = resp(200, "Title: Mark Zuckerberg\nURL Source: ...", "",
                     "https://r.jina.ai/https://www.facebook.com/zuck")
        self.assertEqual(u.detect(site("facebook"), fb_ok)[0], u.FOUND)

        sp_no = resp(200, "Title: Spotify – Web Player\nURL Source: ...", "",
                     "https://r.jina.ai/https://open.spotify.com/user/x")
        self.assertEqual(u.detect(site("spotify"), sp_no)[0], u.NOT_FOUND)

        be_no = resp(200, "Title: Oops! We can’t find that page. :: Behance\nURL Source: ...", "",
                     "https://r.jina.ai/https://www.behance.net/x")
        self.assertEqual(u.detect(site("behance"), be_no)[0], u.NOT_FOUND)

    def test_reader_challenge_is_unknown(self):
        r = resp(200, "Title: Just a moment...\nURL Source: ...", "",
                 "https://r.jina.ai/https://www.example.com/x")
        self.assertEqual(u.detect(site("tiktok"), r)[0], u.UNKNOWN)

    def test_404_with_cloudflare_script_is_not_blocked(self):
        # Regression: a legitimate 404 page may embed Cloudflare's JS; that must
        # not turn into UNKNOWN (Hardcover behaves this way).
        body = ('<html><script src="/cdn-cgi/challenge-platform/h/b/orchestrate/'
                'jsd/main.js"></script><h1>Page Not Found</h1></html>')
        r = resp(404, body, "Page Not Found | Hardcover",
                 "https://hardcover.app/zzq9nope7t2")
        self.assertEqual(u.detect(site("hardcover"), r)[0], u.NOT_FOUND)


class RedirectRules(unittest.TestCase):
    def test_wordpress_typo_redirect(self):
        r = resp(200, "WordPress.com", "WordPress.com",
                 "https://wordpress.com/typo/?subdomain=zzq9nope7t2",
                 chain=[(302, "https://zzq9nope7t2.wordpress.com"),
                        (200, "https://wordpress.com/typo/?subdomain=zzq9nope7t2")])
        self.assertEqual(u.detect(site("wordpress"), r)[0], u.NOT_FOUND)

    def test_hackerrank_profile_redirect(self):
        missing = resp(200, "Programming Problems", "HackerRank",
                       "https://www.hackerrank.com/zzq9nope7t2",
                       chain=[(302, "https://www.hackerrank.com/profile/zzq9nope7t2"),
                              (200, "https://www.hackerrank.com/zzq9nope7t2")])
        real = resp(200, "HackerRank", "HackerRank",
                    "https://www.hackerrank.com/profile/hackerrank",
                    chain=[(200, "https://www.hackerrank.com/profile/hackerrank")])
        self.assertEqual(u.detect(site("hackerrank"), missing)[0], u.NOT_FOUND)
        self.assertEqual(u.detect(site("hackerrank"), real)[0], u.FOUND)

    def test_codechef_home_redirect(self):
        r = resp(200, "CodeChef - Learn and Practice Coding", "CodeChef",
                 "https://www.codechef.com/",
                 chain=[(302, "https://www.codechef.com/users/zzq9nope7t2"),
                        (200, "https://www.codechef.com/")])
        self.assertEqual(u.detect(site("codechef"), r)[0], u.NOT_FOUND)

    def test_tumblr_blog_auth(self):
        r = resp(200, "Tumblr", "Tumblr",
                 "https://www.tumblr.com/blog_auth/torvalds",
                 chain=[(302, "https://torvalds.tumblr.com"),
                        (200, "https://www.tumblr.com/blog_auth/torvalds")])
        self.assertEqual(u.detect(site("tumblr"), r)[0], u.NOT_FOUND)

    def test_patreon_search_redirect(self):
        r = resp(200, "Patreon", "Patreon",
                 "https://www.patreon.com/profile/creators?u=108868390")
        self.assertEqual(u.detect(site("patreon"), r)[0], u.NOT_FOUND)

    def test_osu_numeric_profile(self):
        r = resp(200, "peppy · player info", "peppy · player info",
                 "https://osu.ppy.sh/users/2",
                 chain=[(302, "https://osu.ppy.sh/users/peppy"),
                        (200, "https://osu.ppy.sh/users/2")])
        self.assertEqual(u.detect(site("osu!"), r)[0], u.FOUND)


class UsernameValidation(unittest.TestCase):
    def test_subdomain_sites_reject_dots(self):
        import re
        self.assertFalse(re.match(site("tumblr").user_pattern, "a.b"))
        self.assertTrue(re.match(site("tumblr").user_pattern, "a-b"))
        self.assertFalse(re.match(site("github").user_pattern, ".starts-with-dot"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
