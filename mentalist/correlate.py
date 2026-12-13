"""Best-effort public-profile correlation.

This module compares only public metadata that was already visible on the
profiles: display title, description, avatar URL and external links. Results
are *possible* correlations, never identity proof.
"""

from __future__ import annotations

import html as html_lib
import json
import re
import urllib.parse
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor

from . import core

META_RE = re.compile(r"<meta\b[^>]*>", re.I)
ATTR_RE = re.compile(r'([\w:-]+)\s*=\s*["\']([^"\']*)["\']', re.I)
LINK_RE = re.compile(r'<a\b[^>]*\bhref\s*=\s*["\']([^"\']+)["\']', re.I)
LINK_TAG_RE = re.compile(r"<a\b[^>]*>", re.I)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)

SKIP_LINK_HOSTS = {
    "facebook.com", "twitter.com", "x.com", "instagram.com", "linkedin.com",
    "youtube.com", "youtu.be", "tiktok.com", "pinterest.com", "reddit.com",
    "t.me", "telegram.me", "discord.gg", "discord.com", "twitch.tv",
}
COMMON_WORDS = {
    "the", "and", "for", "with", "from", "this", "that", "your", "you",
    "profile", "user", "official", "account", "home", "page", "site",
    "about", "contact", "login", "sign", "welcome", "view", "join",
}


@dataclass
class ProfileMeta:
    site: str
    url: str
    title: str = ""
    description: str = ""
    avatar: str = ""
    links: set[str] = field(default_factory=set)
    same_as: set[str] = field(default_factory=set)
    name: str = ""
    bio: str = ""
    location: str = ""
    website: str = ""
    joined: str = ""
    followers: str = ""
    following: str = ""
    handles: set[str] = field(default_factory=set)


@dataclass
class Correlation:
    left: str
    right: str
    score: int
    signals: list[str]


def _attrs(tag: str) -> dict[str, str]:
    return {k.lower(): v for k, v in ATTR_RE.findall(tag)}


def _clean(value: str | None) -> str:
    value = html_lib.unescape(value or "")
    return re.sub(r"\s+", " ", value).strip()


def _norm_url(value: str) -> str:
    try:
        parts = urllib.parse.urlsplit(value)
    except ValueError:
        return ""
    host = (parts.hostname or "").lower().removeprefix("www.")
    path = parts.path.rstrip("/")
    return f"https://{host}{path}" if host else ""


HANDLE_RE = re.compile(r"(?<![\w.])@([A-Za-z0-9][A-Za-z0-9._-]{1,63})")
FOLLOWERS_RE = re.compile(r"([\d][\d.,]*\s*[KMB]?)\s+follower", re.I)
FOLLOWING_RE = re.compile(r"([\d][\d.,]*\s*[KMB]?)\s+following", re.I)
JOINED_RE = re.compile(r"\b(?:joined|member since|since)\b[^\n]{0,40}?"
                       r"(\d{4}|[A-Z][a-z]+\s+\d{4})", re.I)
JSONLD_RE = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>'
                       r"(.*?)</script>", re.I | re.S)


def _json_ld(text: str) -> dict:
    for raw in JSONLD_RE.findall(text or ""):
        try:
            payload = json.loads(raw)
        except (ValueError, TypeError):
            continue
        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            if not isinstance(item, dict):
                continue
            if "@graph" in item and isinstance(item["@graph"], list):
                for graph in item["@graph"]:
                    if isinstance(graph, dict) and graph.get("@type") in (
                            "Person", "ProfilePage", "Organization"):
                        return graph
            if item.get("@type") in ("Person", "ProfilePage", "Organization"):
                return item
    return {}


def _stat(ld: dict, action: str) -> str:
    for item in ld.get("interactionStatistic") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("interactionType") or "").lower()
        if action in name:
            return str(item.get("userInteractionCount") or "")
    return ""


def extract_metadata(text: str, base_url: str, site_name: str = "") -> ProfileMeta:
    meta = ProfileMeta(site=site_name or base_url, url=base_url)
    fields: dict[str, str] = {}
    for tag in META_RE.findall(text or ""):
        attrs = _attrs(tag)
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        if key:
            fields[key] = attrs.get("content") or ""
    title = TITLE_RE.search(text or "")
    ld = _json_ld(text)
    meta.title = _clean(ld.get("name") or fields.get("og:title")
                        or fields.get("twitter:title")
                        or (title.group(1) if title else ""))
    meta.name = meta.title
    meta.description = _clean(ld.get("description")
                              or fields.get("og:description")
                              or fields.get("description")
                              or fields.get("twitter:description"))
    meta.bio = meta.description
    meta.avatar = _norm_url(ld.get("image") or fields.get("og:image")
                            or fields.get("twitter:image") or "")
    meta.website = _norm_url(fields.get("profile:website")
                             or fields.get("og:see_also") or "")
    address = ld.get("address")
    if isinstance(address, dict):
        meta.location = _clean(address.get("addressLocality")
                               or address.get("name") or "")
    meta.location = _clean(meta.location or fields.get("profile:location")
                           or fields.get("og:locality"))
    meta.joined = _clean(str(ld.get("dateCreated") or "")
                         or fields.get("profile:joined") or "")
    meta.followers = _clean(_stat(ld, "follow") or
                            fields.get("profile:followers") or "")
    meta.following = _clean(_stat(ld, "subscribe") or
                            fields.get("profile:following") or "")

    visible = core.visible_text(text or "")
    if not meta.followers:
        match = FOLLOWERS_RE.search(visible)
        if match:
            meta.followers = _clean(match.group(1))
    if not meta.following:
        match = FOLLOWING_RE.search(visible)
        if match:
            meta.following = _clean(match.group(1))
    if not meta.joined:
        match = JOINED_RE.search(visible)
        if match:
            meta.joined = _clean(match.group(1))
    username = fields.get("profile:username")
    if username:
        meta.handles.add(username.lstrip("@"))

    own_host = (urllib.parse.urlsplit(base_url).hostname or "").lower()
    for raw in LINK_RE.findall(text or ""):
        link = _norm_url(urllib.parse.urljoin(base_url, raw))
        if not link:
            continue
        host = (urllib.parse.urlsplit(link).hostname or "").lower()
        if not host or host == own_host:
            continue
        if any(host == h or host.endswith("." + h) for h in SKIP_LINK_HOSTS):
            continue
        meta.links.add(link)
    for raw in ld.get("sameAs") or []:
        link = _norm_url(urllib.parse.urljoin(base_url, str(raw)))
        if link:
            meta.links.add(link)
            meta.same_as.add(link)
    for tag in LINK_TAG_RE.findall(text or ""):
        attrs = _attrs(tag)
        if "me" not in (attrs.get("rel") or "").lower().split():
            continue
        link = _norm_url(urllib.parse.urljoin(base_url,
                                              attrs.get("href") or ""))
        if link:
            meta.links.add(link)
            meta.same_as.add(link)
    for value in (meta.title, meta.bio, meta.description):
        for handle in HANDLE_RE.findall(value or ""):
            if len(handle) <= 64:
                meta.handles.add(handle)
    return meta


def fetch_metadata(client, result: core.Result) -> ProfileMeta | None:
    """Fetch one public profile page and extract correlation metadata."""
    if result.status != core.FOUND or not result.url:
        return None
    site = core.Site(result.site.name, result.url, headers=result.site.headers)
    resp = client.request(site, result.url)
    if resp.error or not (200 <= resp.status < 300) or core.is_blocked(resp):
        return None
    return extract_metadata(resp.text, result.url, result.site.name)


def collect_metadata(client, results: list[core.Result],
                     workers: int = 8) -> list[ProfileMeta]:
    found = [r for r in results if r.status == core.FOUND]
    if not found:
        return []
    out = []
    with ThreadPoolExecutor(max_workers=min(workers, len(found))) as pool:
        for meta in pool.map(lambda r: fetch_metadata(client, r), found):
            if meta is not None:
                out.append(meta)
    return out


def _tokens(value: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{3,}", (value or "").lower())
    return {w for w in words if w not in COMMON_WORDS}


def correlate_profiles(metas: list[ProfileMeta]) -> list[Correlation]:
    pairs = []
    for i, left in enumerate(metas):
        for right in metas[i + 1:]:
            signals = []
            score = 0
            if left.avatar and left.avatar == right.avatar:
                signals.append("same avatar")
                score += 3
            shared = left.links & right.links
            if shared:
                signals.append(f"{len(shared)} shared link(s)")
                score += 2
            lt, rt = _tokens(left.title + " " + left.description), \
                _tokens(right.title + " " + right.description)
            if len(lt) >= 4 and len(rt) >= 4:
                overlap = len(lt & rt) / len(lt | rt)
                if overlap >= 0.6:
                    signals.append(f"similar bio ({overlap:.0%})")
                    score += 1
            if score:
                pairs.append(Correlation(left.site, right.site, score, signals))
    return sorted(pairs, key=lambda p: (-p.score, p.left, p.right))


def render_correlations(pairs: list[Correlation]) -> str:
    if not pairs:
        return "  no public correlations found"
    lines = []
    for pair in pairs:
        level = ("strong" if pair.score >= 3 else
                 "medium" if pair.score >= 2 else "weak")
        lines.append(f"  {pair.left} ↔ {pair.right}  [{level}] "
                     f"{', '.join(pair.signals)}")
    return "\n".join(lines)
