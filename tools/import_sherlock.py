"""Import and verify sites from the Sherlock data set.

This is a maintainer tool, not part of the runtime package. It probes each
candidate with a claimed username and two random usernames, derives a
site-specific rule only when the responses are clearly distinguishable, and
writes ``mentalist/extended.py``.

Usage::

    python tools/import_sherlock.py --data /tmp/sherlock-sites.json \
        --output mentalist/extended.py --report /tmp/sherlock-report.json

Sites are skipped when the claimed account is gone, the site blocks automated
requests, both missing users behave differently, or a missing page cannot be
distinguished from a real profile.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mentalist import core  # noqa: E402

MISSING_USERS = ("zzq9nope7t2", "zzq8nope6t1")

# Adult / piracy / torrent sites are deliberately excluded from the catalog.
BLOCK_WORDS = (
    "porn", "sex", "xxx", "adult", "erotic", "nude", "naked", "fetish",
    "bdsm", "escort", "camgirl", "webcam", "onlyfan", "fansly", "fanvue",
    "manyvids", "chaturbate", "bongacams", "stripchat", "xhamster",
    "xvideos", "xnxx", "redtube", "youporn", "pornhub", "motherless",
    "imagefap", "erome", "heavy-r", "tnaflix", "royalcams", "admirer",
    "apclips", "allthingsworn", "lushstories", "fap", "hentai", "rule34",
    "e621", "torrent", "1337x", "nyaa", "rarbg", "pirate", "aniworld",
    "dating", "hookup", "cams", "admireme", "brazzers", "spankbang",
    "eporner", "beeg", "txxx", "sunporno", "livejasmin", "cam4",
)

CATEGORY_WORDS = {
    "security": (
        "hack", "pentest", "cyber", "exploit", "bug", "infosec", "intigriti",
        "cryptohack", "virustotal", "hudsonrock", "breach", "security",
    ),
    "coding": (
        "dev", "code", "git", "program", "stack", "python", "ruby", "php",
        "cpp", "cplusplus", "npm", "pypi", "kaggle", "leetcode", "hackerrank",
        "replit", "codepen", "sourceforge", "launchpad", "weblate", "wakatime",
        "asciinema", "cssbattle", "coderwall", "codersrank", "topcoder",
        "topmate", "hackmd", "notabug", "observable", "jupyter", "jellyfin",
        "ionic", "joplin", "rclone", "sublime", "caddy", "cloudflare",
        "gnome", "fedora", "opensource", "ctan", "replit",
    ),
    "gaming": (
        "game", "xbox", "psn", "steam", "roblox", "runescape", "wow", "warframe",
        "pokemon", "tetr", "osu", "fortnite", "minecraft", "curseforge", "mod",
        "giantbomb", "gamefaqs", "gamespot", "newgrounds", "speedrun", "gog",
        "boardgame", "pychess", "playstrategy", "realmeye", "ninjakiwi",
        "nintendolife", "vrchat", "mmorpg", "vlr",
    ),
    "music": (
        "music", "audio", "sound", "band", "dj", "guitar", "musescore",
        "splice", "reverb", "mixcloud", "freesound", "traktrain", "smule",
        "discogs", "lastfm", "airbit", "soundcloud",
    ),
    "video": (
        "video", "tv", "film", "movie", "stream", "tube", "flix", "anime",
        "odysee", "trovo", "younow", "soop", "periscope", "youtube", "twitch",
        "rumble", "dailymotion", "vimeo", "peertube",
    ),
    "design": (
        "art", "design", "photo", "image", "img", "flickr", "deviant", "behance",
        "dribbble", "figma", "sketch", "3d", "model", "cgtrader", "cults3d",
        "coroflot", "colourlovers", "eyeem", "blipfoto", "houzz", "smugmug",
        "youpic", "carbonmade", "crevado", "carrd", "lottiefiles",
    ),
    "writing": (
        "blog", "write", "book", "read", "story", "fan", "fiction", "poetry",
        "medium", "wattpad", "archive", "library", "goodreads", "storygraph",
        "bookcrossing", "note", "hubpages", "issuu", "slides", "wordnik",
        "ao3", "quote", "dailykos", "lesswrong", "plurk", "myspace",
    ),
    "social": (
        "social", "mastodon", "fediverse", "twitter", "instagram", "facebook",
        "reddit", "tumblr", "vk", "telegram", "discord", "kik", "myspace",
        "spacehey", "tellonym", "minds", "lemmy", "kaskus", "interpals",
        "clubhouse", "flipboard", "7cups", "linktree", "allmylinks", "about.me",
        "aboutme", "bio.link", "lnk.bio", "linktr",
        "chaos.social", "fosstodon", "framapiaf", "mamot", "mstdn", "hive",
        "odyssey", "cohost", "vero", "pixelfed", "misskey", "tiktok",
        "threads", "bluesky", "snapchat",
    ),
}

CATEGORY_OVERRIDES = {
    "GeeksforGeeks": "coding", "Laracast": "coding", "Vjudge": "coding",
    "HackMD": "coding", "LinuxFR.org": "coding", "LOR": "coding",
    "Velog": "coding", "Patched": "coding", "WordPressOrg": "coding",
    "Crowdin": "coding", "Holopin": "coding", "Platzi": "coding",
    "Icons8 Community": "design", "Exposure": "design",
    "ThemeForest": "design", "LottieFiles": "design",
    "Terraria Forums": "gaming", "Star Citizen": "gaming",
    "addons.wago.io": "gaming", "NitroType": "gaming", "Outgress": "gaming",
    "Valorant Forums": "gaming", "Cfx.re Forum": "gaming",
    "exophase": "gaming", "Blitz Tactics": "gaming",
    "PromoDJ": "music", "NICommunityForum": "music", "Tuna": "music",
    "Pronouns.page": "social", "dcinside": "social", "Wykop": "social",
    "Status Cafe": "social", "Trawelling": "social", "Plurk": "social",
    "BuzzFeed": "writing", "CNET": "writing", "Cracked": "writing",
    "Listed": "writing", "Slides": "writing",
    "Cryptomator Forum": "security", "Hackaday": "security",
    "Cyberplace": "social", "Fotolog": "social", "Odnoklassniki": "social",
    "Pixelfed Art": "social", "TILvids": "video", "TechHub Social": "social",
    "Mastodon Online": "social", "Mastodon World": "social",
}
SKIP_NAMES = {"HudsonRock", "Rarible", "Twitter"}
SKIP_URL_PATTERNS = (r"/search/\d+/", r"/api/v4/", r"api/json")

LOGIN_WORDS = ("sign in", "log in", "login", "sign up", "create an account")
GENERIC_PATHS = {"/", "/en", "/de", "/fr", "/es", "/ru", "/tr", "/pt", "/it",
                 "/nl", "/pl", "/ja", "/ko", "/zh", "/home", "/index",
                 "/search", "/explore"}
CANDIDATE_USERS = ("support", "hello", "info", "test", "github", "team", "shop", "news", "admin")

PHRASES = (
    "user not found",
    "profile not found",
    "account not found",
    "page not found",
    "does not exist",
    "doesn't exist",
    "no such user",
    "could not be found",
    "cannot be found",
    "could not find",
    "has not joined",
    "hasn't joined",
    "no longer available",
    "unknown user",
    "nothing here",
    "404 not found",
    "error 404",
    "not found",
    "404",
)


def host_of(url: str) -> str:
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def blocked_site(name: str, url: str) -> bool:
    haystack = f"{name} {url}".lower()
    return any(word in haystack for word in BLOCK_WORDS)


def categorize(name: str, url: str) -> str:
    haystack = f"{name} {url}".lower()
    for category, words in CATEGORY_WORDS.items():
        if any(word in haystack for word in words):
            return category
    return "other"


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def measure(client, site, username: str) -> dict:
    quoted = urllib.parse.quote(username, safe=".@_-")
    url = site.url.format(u=quoted)
    req = site
    if site.data:
        req = core.replace(site, data=site.data.replace("{u}", username))
    resp = client.request(req, url)
    text = normalize(core.visible_text(resp.text))
    return {
        "status": resp.status,
        "url": resp.url or url,
        "chain": list(resp.chain),
        "title": normalize(resp.title),
        "text": text,
        "length": len(text),
        "blocked": core.is_blocked(resp),
        "error": resp.error,
        "username": username,
    }


def path_of(url: str) -> str:
    try:
        path = urllib.parse.urlsplit(url).path
    except ValueError:
        return ""
    return path.rstrip("/") or "/"


def is_login(obs: dict) -> bool:
    title = obs["title"].lower()
    path = path_of(obs["url"]).lower()
    return (any(word in title for word in LOGIN_WORDS)
            or any(word in path for word in ("login", "signin", "sign-in", "sign_in")))


def find_phrase(m1: dict, m2: dict, found: dict) -> str:
    text1 = m1["text"].lower()
    text2 = m2["text"].lower()
    found_text = found["text"].lower()
    for phrase in PHRASES:
        if phrase in text1 and phrase in text2 and phrase not in found_text:
            return phrase
    return ""


def hint_rule(entry: dict, m1: dict, m2: dict,
              found: dict) -> tuple[dict, str] | None:
    messages = entry.get("errorMsg") or []
    if isinstance(messages, str):
        messages = [messages]
    for message in messages:
        text = normalize(core.visible_text(str(message)))
        title = normalize(core._title(str(message)))
        if (title and title.lower() in m1["title"].lower()
                and title.lower() in m2["title"].lower()
                and title.lower() not in found["title"].lower()):
            return {"nf_title": (re.escape(title),), "confidence": "high"}, "hint-title"
        if (len(text) >= 4 and text.lower() in m1["text"].lower()
                and text.lower() in m2["text"].lower()
                and text.lower() not in found["text"].lower()):
            return {"nf_body": (re.escape(text),), "confidence": "high"}, "hint-body"
    urls = entry.get("errorUrl") or []
    if isinstance(urls, str):
        urls = [urls]
    for raw in urls:
        path = path_of(str(raw))
        if len(path) < 4 or path in GENERIC_PATHS:
            continue
        chains = " ".join(u for _, u in m1["chain"] + m2["chain"])
        if path in chains and path not in found["url"]:
            return {"nf_url": (re.escape(path),), "confidence": "high"}, "hint-url"
    return None


def looks_found(candidate: dict, m1: dict, m2: dict) -> bool:
    if not (200 <= candidate["status"] < 300):
        return False
    if candidate["blocked"] or is_login(candidate):
        return False
    same_title = (bool(candidate["title"])
                  and candidate["title"] == m1["title"] == m2["title"])
    same_text = candidate["text"] == m1["text"] == m2["text"]
    same_len = abs(candidate["length"] - m1["length"]) < 40
    return not (same_title and same_text and same_len)


def derive(found: dict, m1: dict, m2: dict) -> tuple[dict, str] | None:
    if found["error"] or m1["error"] or m2["error"]:
        return None
    if not (200 <= found["status"] < 300):
        return None
    if found["blocked"] or is_login(found):
        return None
    if m1["status"] == m2["status"] and m1["blocked"] != m2["blocked"]:
        return None

    # A missing profile that returns 404/410 is a reliable status rule.
    if m1["status"] in (404, 410) and m1["status"] == m2["status"]:
        return {"nf_status": (m1["status"],), "confidence": "medium"}, "status"

    # A stable title on both missing pages is a strong signal.
    title = m1["title"]
    if (m1["status"] == 200 and title and title == m2["title"]
            and title.lower() not in found["title"].lower()
            and m1["username"] not in title and m2["username"] not in title):
        return {"nf_title": (re.escape(title),), "confidence": "high"}, "title"

    # An error phrase that only appears on missing pages.
    phrase = find_phrase(m1, m2, found)
    if phrase:
        return {"nf_body": (re.escape(phrase),), "confidence": "high"}, "body"

    # A missing page that redirects to a stable, non-root path.
    p1, p2 = path_of(m1["url"]), path_of(m2["url"])
    if (m1["status"] == 200 and p1 == p2 and p1 not in GENERIC_PATHS
            and len(p1) >= 4
            and m1["username"] not in p1 and m2["username"] not in p1
            and p1 != path_of(found["url"])):
        return {"nf_url": (re.escape(p1),), "confidence": "high"}, "redirect"

    # A very short missing page (stub / empty shell).
    if (m1["status"] == 200 and m2["length"] < 300
            and m1["length"] < 300
            and found["length"] > max(600, m1["length"] * 4)):
        return {"nf_max_len": max(50, m1["length"] + 80),
                "confidence": "medium"}, "short"

    return None


def build_rule(name: str, url: str, observed: dict, tag: str,
               headers: list, method: str, data: str | None) -> dict:
    rule = {
        "name": name,
        "url": url,
        "category": categorize(name, url),
        "confidence": "medium",
        "note": f"extended catalog; probed {date.today().isoformat()}",
        "test_found": observed["claimed"],
        "test_missing": MISSING_USERS[0],
        "signal": tag,
    }
    rule.update(observed["rule"])
    if headers:
        rule["headers"] = [tuple(h) for h in headers]
    if method and method.upper() != "GET":
        rule["method"] = method.upper()
    if data:
        rule["data"] = data
    return rule


def clean_rules(rules: list[dict]) -> list[dict]:
    out = []
    for rule in rules:
        if rule["name"] in SKIP_NAMES:
            continue
        if any(re.search(pattern, rule["url"])
               for pattern in SKIP_URL_PATTERNS):
            continue
        rule["category"] = CATEGORY_OVERRIDES.get(rule["name"],
                                                  rule["category"])
        out.append(rule)
    return out


def render(rules: list[dict]) -> str:
    out = [
        '"""Extended site catalog (Sherlock data plus maintainer probes).',
        "",
        "Generated by tools/import_sherlock.py. Every rule was derived by",
        "probing a claimed account and two random accounts; sites without a",
        "clear difference were skipped. Do not edit by hand.",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "",
        "def build_sites(S):",
        "    return [",
    ]
    for rule in sorted(rules, key=lambda r: (r["category"], r["name"].lower())):
        args = [repr(rule["name"]), repr(rule["url"]),
                repr(rule["category"])]
        if "nf_status" in rule:
            args.append(f"nf_status={rule['nf_status']!r}")
        if "nf_title" in rule:
            args.append(f"nf_title={rule['nf_title']!r}")
        if "nf_body" in rule:
            args.append(f"nf_body={rule['nf_body']!r}")
        if "nf_url" in rule:
            args.append(f"nf_url={rule['nf_url']!r}")
        if "nf_max_len" in rule:
            args.append(f"nf_max_len={rule['nf_max_len']!r}")
        if "headers" in rule:
            args.append(f"headers={rule['headers']!r}")
        if "method" in rule:
            args.append(f"method={rule['method']!r}")
        if "data" in rule:
            args.append(f"data={rule['data']!r}")
        args.append(f'confidence={rule["confidence"]!r}')
        args.append(f'note={rule["note"]!r}')
        args.append(f'test_found={rule["test_found"]!r}')
        args.append(f'test_missing={rule["test_missing"]!r}')
        out.append("        S(")
        for arg in args:
            out.append(f"            {arg},")
        out.append("        ),")
    out += ["    ]", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="/tmp/sherlock-sites.json")
    parser.add_argument("--output", default="mentalist/extended.py")
    parser.add_argument("--report", default="/tmp/sherlock-report.json")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--render-report",
                        help="re-render the output from an existing report")
    args = parser.parse_args(argv)

    if args.render_report:
        report = json.loads(Path(args.render_report).read_text(encoding="utf-8"))
        rules = clean_rules(report.get("rules", []))
        Path(args.output).write_text(render(rules), encoding="utf-8")
        print(f"wrote {len(rules)} rules to {args.output}")
        return 0

    payload = json.loads(Path(args.data).read_text(encoding="utf-8"))
    ours_hosts = {host_of(s.url) for s in core.SITES}
    ours_names = {s.name.lower() for s in core.SITES}

    candidates = []
    for name, entry in payload.items():
        if not isinstance(entry, dict):
            continue
        url = entry.get("url", "")
        if "{}" not in url or not url.startswith(("http://", "https://")):
            continue
        url = url.replace("{}", "{u}")
        host = host_of(entry.get("urlMain") or url)
        base = host.removeprefix("www.")
        if any(base == h or base.endswith("." + h) or h.endswith("." + base)
               for h in ours_hosts if h):
            continue
        if name.lower() in ours_names or blocked_site(name, url):
            continue
        candidates.append((name, url, entry))
    candidates.sort()
    if args.limit:
        candidates = candidates[: args.limit]

    client = core.HybridClient(timeout=8.0, retries=0, min_host_interval=0.10,
                               circuit_enabled=False, adaptive=False)
    rules, skipped = [], []
    print(f"probing {len(candidates)} candidates with {args.workers} workers")

    def work(item):
        name, url, entry = item
        site = core.S("probe", url, "other",
                      method=entry.get("requestMethod", "GET"),
                      data=(entry.get("requestPayload") or "").replace("{}", "{u}")
                      or None,
                      headers=tuple((str(k), str(v))
                                    for k, v in (entry.get("headers") or {}).items()))
        claimed = entry.get("username_claimed") or ""
        if not claimed:
            return None, (name, "no claimed username")
        m1 = measure(client, site, MISSING_USERS[0])
        m2 = measure(client, site, MISSING_USERS[1])
        found = None
        tried = []
        for username in (claimed, claimed.lower(), *CANDIDATE_USERS):
            if username in tried:
                continue
            tried.append(username)
            candidate = measure(client, site, username)
            if looks_found(candidate, m1, m2):
                found = candidate
                break
        if found is None:
            return None, (name, "no working claimed account", m1, m2)
        derived = derive(found, m1, m2) or hint_rule(entry, m1, m2, found)
        if not derived:
            return None, (name, "no clear distinction", found, m1, m2)
        claimed = found["username"]
        rule_fields, tag = derived
        observed = {"claimed": claimed, "rule": rule_fields}
        return build_rule(name, url, observed, tag,
                          list((entry.get("headers") or {}).items()),
                          entry.get("requestMethod", "GET"),
                          (entry.get("requestPayload") or "").replace("{}", "{u}")
                          or None), None

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(work, item): item for item in candidates}
        for idx, fut in enumerate(as_completed(futures), 1):
            item = futures[fut]
            try:
                rule, failure = fut.result()
            except Exception as exc:  # noqa: BLE001
                rule, failure = None, (item[0], f"probe error: {exc}")
            if rule:
                rules.append(rule)
                print(f"[{idx}/{len(candidates)}] OK   {rule['name']} ({rule['signal']})")
            else:
                name = failure[0]
                reason = failure[1]
                skipped.append({"name": name, "reason": reason})
                print(f"[{idx}/{len(candidates)}] skip {name}: {reason}")

    client.close()
    rules = clean_rules(rules)
    if not rules:
        print("no rules derived", file=sys.stderr)
        return 1
    Path(args.output).write_text(render(rules), encoding="utf-8")
    Path(args.report).write_text(json.dumps(
        {"generated": date.today().isoformat(), "rules": rules,
         "skipped": skipped}, indent=2), encoding="utf-8")
    print(f"wrote {len(rules)} rules to {args.output}")
    print(f"skipped {len(skipped)} candidates; report: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
