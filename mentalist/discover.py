"""Recursive username discovery from public profile metadata.

Candidates come only from explicit @mentions and profile URLs on known
platforms. Arbitrary link paths are ignored to avoid guessing.
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field

from .correlate import ProfileMeta

USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$")
PLATFORM_HOSTS = {
    "github.com": ("",),
    "gitlab.com": ("",),
    "bitbucket.org": ("",),
    "codeberg.org": ("",),
    "twitter.com": ("",),
    "x.com": ("",),
    "instagram.com": ("",),
    "tiktok.com": ("@",),
    "youtube.com": ("@", "c/", "user/"),
    "twitch.tv": ("",),
    "keybase.io": ("",),
    "medium.com": ("@",),
    "dev.to": ("",),
    "reddit.com": ("user/", "u/"),
    "t.me": ("",),
    "telegram.me": ("",),
    "bsky.app": ("profile/",),
    "linkedin.com": ("in/",),
    "pinterest.com": ("",),
    "soundcloud.com": ("",),
    "vimeo.com": ("",),
    "letterboxd.com": ("",),
    "trakt.tv": ("users/",),
    "steamcommunity.com": ("id/",),
    "mastodon.social": ("@",),
    "hachyderm.io": ("@",),
    "infosec.exchange": ("@",),
}
# Hosts where a one-segment URL is normally a profile, even without @/prefix.
SAFE_ONE_SEGMENT = {
    "twitter.com", "x.com", "instagram.com", "twitch.tv", "keybase.io",
    "dev.to", "pinterest.com", "soundcloud.com", "vimeo.com",
    "letterboxd.com", "t.me", "telegram.me", "bsky.app", "linkedin.com",
    "trakt.tv", "steamcommunity.com", "mastodon.social", "hachyderm.io",
    "infosec.exchange", "reddit.com", "youtube.com", "tiktok.com",
}
SKIP_NAMES = {
    "about", "login", "signin", "signup", "register", "explore", "search",
    "settings", "privacy", "terms", "help", "blog", "support", "contact",
    "pricing", "download", "features", "docs", "api", "status", "jobs",
    "careers", "press", "legal", "home", "index", "profile", "account",
    "instagram", "facebook", "twitter", "github", "youtube", "tiktok",
    "admin", "moderator", "official",
}
BAD_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".pdf",
                ".html", ".json", ".xml", ".zip")


@dataclass
class Discovered:
    username: str
    sources: list[str] = field(default_factory=list)


def _valid(value: str) -> bool:
    value = value.strip().lstrip("@~")
    if not USERNAME_RE.match(value) or value.lower() in SKIP_NAMES:
        return False
    if value.lower().endswith(BAD_SUFFIXES):
        return False
    return True


def _from_url(url: str, allow_one_segment: bool = False) -> str:
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return ""
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = urllib.parse.unquote(parsed.path).strip("/")
    if not path:
        return ""
    prefixes: tuple[str, ...] = ()
    for known, known_prefixes in PLATFORM_HOSTS.items():
        if host == known or host.endswith("." + known):
            prefixes = known_prefixes
            break
    segments = [s for s in path.split("/") if s]
    if not segments:
        return ""
    candidate = ""
    if prefixes:
        for prefix in prefixes:
            if not prefix:
                if allow_one_segment or host in SAFE_ONE_SEGMENT:
                    candidate = segments[0]
                break
            clean = prefix.rstrip("/")
            if prefix.startswith("@"):
                if segments[0].startswith("@"):
                    candidate = segments[0][1:]
                    break
            elif len(segments) > 1 and segments[0].lower() == clean.lower():
                candidate = segments[1]
                break
    if not candidate:
        for segment in segments:
            if segment.startswith("@"):
                candidate = segment[1:]
                break
    candidate = candidate.lstrip("@~")
    return candidate if _valid(candidate) else ""


def extract_candidates(metas: list[ProfileMeta], root: str,
                       seen: set[str] | None = None,
                       limit: int = 10) -> list[Discovered]:
    seen = {s.lower() for s in (seen or {root})}
    found: dict[str, Discovered] = {}
    for meta in metas:
        for handle in meta.handles:
            handle = handle.strip().lstrip("@~")
            key = handle.lower()
            if not _valid(handle) or key in seen:
                continue
            item = found.setdefault(key, Discovered(handle))
            source = f"{meta.site} @mention"
            if source not in item.sources:
                item.sources.append(source)
        for link in (meta.links | meta.same_as):
            handle = _from_url(link, allow_one_segment=link in meta.same_as)
            key = handle.lower()
            if not handle or key in seen:
                continue
            item = found.setdefault(key, Discovered(handle))
            host = (urllib.parse.urlsplit(link).hostname or "").lower()
            source = f"{meta.site} → {host}"
            if source not in item.sources:
                item.sources.append(source)
    ordered = sorted(found.values(),
                     key=lambda d: (-len(d.sources), d.username.lower()))
    return ordered[:limit]
