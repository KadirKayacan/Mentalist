#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mentalist — verified username availability checker (single file, stdlib only)

Unlike Sherlock-style tools that guess from HTTP status alone, mentalist carries
an empirically verified rule set per site: the exact signal that separates an
existing profile from a non-existing one (real existing user vs. two random
non-existing users were probed).  When a site cannot be judged reliably
(Cloudflare, rate limit, JS wall) the result is UNKNOWN — never a guess.

Usage:
    ./mentalist.py torvalds
    ./mentalist.py torvalds linus -c coding -v
    ./mentalist.py torvalds --json out.json --csv out.csv
    ./mentalist.py --list-sites
    ./mentalist.py --selftest
"""

from __future__ import annotations

import collections
import csv
import datetime as _dt
import gzip
import hashlib
import json
import os
import random
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
import logging
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace

from .extended import build_sites as _build_extended_sites
from .standard_plus import build_sites as _build_standard_plus

from . import __version__ as VERSION

DEVELOPER = "@kadirkayacan"
CREDIT = f"Developed by {DEVELOPER}"
MAX_BODY = 1_500_000
REDIRECT_CODES = (301, 302, 303, 307, 308)
RETRY_STATUSES = (429, 500, 502, 503, 504)
log = logging.getLogger("mentalist.http")

DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

FOUND = "FOUND"
NOT_FOUND = "NOT_FOUND"
UNKNOWN = "UNKNOWN"
ERROR = "ERROR"
SKIPPED = "SKIPPED"

CHALLENGE_TITLES = (
    "just a moment",
    "attention required",
    "checking your browser",
    "verifying your browser",
    "one moment, please",
    "making sure you're not a bot",
    "access denied",
    "security check",
    "ddos-guard",
    "one more step",
    "too many requests",
    "rate limit",
    "rate-limit",
    "client challenge",
    "confirm you are human",
    "verify you are human",
    "security verification",
    "connection is secure",
)
CHALLENGE_TEXT = (
    "enable javascript and cookies to continue",
    "checking if the site connection is secure",
    "performing security verification",
    "verify you are human",
    "confirm you are human",
    "checking your browser before accessing",
)
BLOCK_STATUSES = (202, 401, 403, 429, 451, 503, 999)
LOGIN_URL_RE = (r"/(?:sign_in|signin|log_in|login|log-in|users/sign_in)"
                r"(?:[/?#]|$)")


# --------------------------------------------------------------------------
# Site definitions
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Site:
    name: str
    url: str
    display_url: str | None = None
    display_json: str | None = None  # JSON field holding the canonical URL
    category: str = "other"
    # "not found" signals
    nf_status: tuple = (404, 410)
    nf_url: tuple = ()          # regex matched against every URL in the chain
    nf_body: tuple = ()         # regex matched against the visible text
    nf_title: tuple = ()        # regex matched against <title>
    nf_html: tuple = ()         # regex matched against raw HTML
    nf_max_len: int = 0         # text shorter than this => not found
    # "found" signals (checked after every not-found signal)
    found_status: tuple = (200,)
    found_url: tuple = ()
    found_body: tuple = ()
    found_title: tuple = ()
    found_html: tuple = ()      # regex matched against raw HTML
    # behaviour
    method: str = "GET"
    headers: tuple = ()         # ((name, value), ...)
    data: str | None = None
    user_pattern: str = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
    lowercase: bool = False
    confidence: str = "high"
    timeout: float | None = None
    generic_found: bool = True  # 2xx without an explicit found rule => FOUND
    recheck_title: bool = False  # retry a title-based NOT_FOUND once
    recheck_unknown: bool = False  # retry a third-party UNKNOWN a few times
    third_party: bool = False
    browser: bool = False       # prefer the optional Playwright backend
    browser_only: bool = False  # exclude unless --browser is enabled
    experimental: bool = False
    note: str = ""
    test_found: str | None = None
    test_missing: str | None = None


def S(name, url, category, **kw):
    return Site(name=name, url=url, category=category, **kw)


SITES = [
    # ---------------------------------------------------------------- coding
    S("GitHub", "https://github.com/{u}", "coding",
      test_found="torvalds", test_missing="zzq9nope7t2"),
    S("GitHub Gist", "https://gist.github.com/{u}", "coding",
      nf_status=(404,), confidence="high",
      note="gist pages return 404 for missing users",
      test_found="torvalds", test_missing="zzq9nope7t2"),
    S("GitLab", "https://gitlab.com/{u}", "coding",
      nf_url=(r"/users/sign_in",), confidence="medium",
      note="private profiles redirect to sign-in",
      test_found="gitlab-org", test_missing="zzq9nope7t2"),
    S("Bitbucket", "https://bitbucket.org/{u}/", "coding",
      found_url=(r"/[^/]+/workspace/",),
      test_found="tutorials", test_missing="zzq9nope7t2"),
    S("Codeforces", "https://codeforces.com/api/user.info?handles={u}", "coding",
      nf_status=(400,), nf_body=(r'"status"\s*:\s*"FAILED"',),
      headers=(("Accept", "application/json"),),
      test_found="tourist", test_missing="zzq9nope7t2"),
    S("CodeWars", "https://www.codewars.com/users/{u}", "coding",
      test_found="codewars", test_missing="zzq9nope7t2"),
    S("Exercism", "https://exercism.org/profiles/{u}", "coding",
      test_found="iHiD", test_missing="zzq9nope7t2"),
    S("AtCoder", "https://atcoder.jp/users/{u}", "coding",
      test_found="tourist", test_missing="zzq9nope7t2"),
    S("CodeChef", "https://www.codechef.com/users/{u}", "coding",
      nf_url=(r"^https?://(?:www\.)?codechef\.com/?$",),
      found_url=(r"/users/[^/?#]+",),
      test_found="tourist", test_missing="zzq9nope7t2"),
    S("Codeberg", "https://codeberg.org/{u}", "coding",
      headers=(("User-Agent", "curl/8.5.0"), ("Accept", "*/*")),
      test_found="codeberg", test_missing="zzq9nope7t2"),
    S("HackerOne", "https://hackerone.com/{u}", "security",
      headers=(("User-Agent", "curl/8.5.0"), ("Accept", "*/*")),
      test_found="hackerone", test_missing="zzq9nope7t2"),
    S("NuGet", "https://www.nuget.org/profiles/{u}", "coding",
      headers=(("User-Agent", "curl/8.5.0"), ("Accept", "*/*")),
      test_found="nuget", test_missing="zzq9nope7t2"),
    S("Sourcehut", "https://sr.ht/~{u}/", "coding",
      headers=(("User-Agent", "curl/8.5.0"), ("Accept", "*/*")),
      test_found="sircmpwn", test_missing="zzq9nope7t2"),
    S("StackBlitz", "https://stackblitz.com/@{u}", "coding",
      headers=(("User-Agent", "curl/8.5.0"), ("Accept", "*/*")),
      test_found="stackblitz", test_missing="zzq9nope7t2"),
    S("Scratch", "https://scratch.mit.edu/users/{u}/", "coding",
      test_found="griffpatch", test_missing="zzq9nope7t2"),
    S("Dev.to", "https://dev.to/{u}", "coding",
      test_found="ben", test_missing="zzq9nope7t2"),
    S("Docker Hub", "https://hub.docker.com/u/{u}", "coding",
      test_found="docker", test_missing="zzq9nope7t2"),
    S("Hacker News", "https://news.ycombinator.com/user?id={u}", "coding",
      nf_body=(r"No such user",), nf_max_len=50,
      test_found="pg", test_missing="zzq9nope7t2"),
    S("HackerRank", "https://www.hackerrank.com/profile/{u}", "coding",
      nf_url=(r"^https?://(?:www\.)?hackerrank\.com/[^/?#]+/?$",),
      found_url=(r"/profile/[^/?#]+",),
      test_found="hackerrank", test_missing="zzq9nope7t2"),
    S("Hashnode", "https://hashnode.com/@{u}", "coding",
      nf_body=(r"User not found",),
      test_found="hashnode", test_missing="zzq9nope7t2"),
    S("Hugging Face", "https://huggingface.co/{u}", "coding",
      test_found="huggingface", test_missing="zzq9nope7t2"),
    S("Keybase", "https://keybase.io/{u}", "coding",
      test_found="chris", test_missing="zzq9nope7t2"),
    S("Packagist", "https://packagist.org/users/{u}/", "coding",
      test_found="seldaek", test_missing="zzq9nope7t2"),
    S("RubyGems", "https://rubygems.org/profiles/{u}", "coding",
      test_found="tenderlove", test_missing="zzq9nope7t2"),

    # ---------------------------------------------------------------- social
    S("Bluesky", "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={u}",
      "social", nf_status=(400, 404),
      headers=(("Accept", "application/json"),),
      test_found="bsky.app", test_missing="zzq9nope7t2.bsky.social"),
    S("Telegram", "https://t.me/{u}", "social",
      nf_body=(r"you can contact\s+@\w+\s+right away",),
      found_html=(r'class="tgme_page_title"',), generic_found=False,
      test_found="durov", test_missing="zzq9nope7t2"),
    S("Mastodon", "https://mastodon.social/@{u}", "social",
      test_found="Gargron", test_missing="zzq9nope7t2"),
    S("Tumblr", "https://{u}.tumblr.com", "social",
      nf_status=(404, 410), nf_url=(r"/blog_auth/", r"/login", r"/register"),
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="staff", test_missing="zzq9nope7t2"),
    S("VK", "https://vk.com/{u}", "social",
      test_found="durov", test_missing="zzq9nope7t2"),
    S("X (Twitter)", "https://api.vxtwitter.com/{u}", "social",
      headers=(("Accept", "application/json"), ("User-Agent", "curl/8.5.0")),
      third_party=True,
      note="via api.vxtwitter.com (third-party)",
      test_found="elonmusk", test_missing="zzq9nope7t2"),
    S("Reddit", "https://www.reddit.com/user/{u}/about.json", "social",
      headers=(("Accept", "application/json"),),
      note="this host is often blocked; 403 => unknown",
      test_found="spez", test_missing="zzq9nope7t2"),

    # ---------------------------------------------------------------- video
    S("YouTube", "https://www.youtube.com/@{u}", "video",
      test_found="MrBeast", test_missing="zzq9nope7t2"),
    S("Twitch", "https://www.twitch.tv/{u}", "video",
      nf_title=(r"^Twitch$",), recheck_title=True,
      found_title=(r".+\s-\s(?:Live on\s)?Twitch$",), generic_found=False,
      test_found="shroud", test_missing="zzq9nope7t2"),
    S("TwitchTracker", "https://twitchtracker.com/{u}", "video",
      nf_status=(404,), confidence="high",
      note="Twitch statistics site; 404 for missing streamers",
      test_found="twitch", test_missing="zzq9nope7t2"),
    S("Rumble", "https://rumble.com/user/{u}", "video",
      test_found="Rumble", test_missing="zzq9nope7t2"),
    S("Dailymotion", "https://www.dailymotion.com/{u}", "video",
      headers=(("User-Agent", "curl/8.5.0"),),
      test_found="dailymotion", test_missing="zzq9nope7t2"),

    # ---------------------------------------------------------------- music
    S("Bandcamp", "https://bandcamp.com/{u}", "music",
      test_found="chriszabriskie", test_missing="zzq9nope7t2"),
    S("Genius", "https://genius.com/{u}", "music",
      found_url=(r"/artists/",),
      test_found="genius", test_missing="zzq9nope7t2"),
    S("Last.fm", "https://www.last.fm/user/{u}", "music",
      test_found="RJ", test_missing="zzq9nope7t2"),
    S("SoundCloud", "https://soundcloud.com/{u}", "music",
      test_found="soundcloud", test_missing="zzq9nope7t2"),
    S("Smule", "https://r.jina.ai/https://www.smule.com/{u}", "music",
      found_title=(r"'s on Smule",), nf_title=(r"Page Not Found",),
      generic_found=False, confidence="medium", third_party=True,
      recheck_unknown=True,
      note="via r.jina.ai reader (Cloudflare); may return UNKNOWN",
      test_found="smule", test_missing="zzq9nope7t2"),

    # ---------------------------------------------------------------- gaming
    S("Chess.com", "https://www.chess.com/member/{u}", "gaming",
      test_found="hikaru", test_missing="zzq9nope7t2"),
    S("Kick", "https://kick.com/{u}", "gaming",
      test_found="kick", test_missing="zzq9nope7t2"),
    S("Lichess", "https://lichess.org/api/user/{u}", "gaming",
      headers=(("Accept", "application/json"),), display_json="url",
      test_found="thibault", test_missing="zzq9nope7t2"),
    S("osu!", "https://osu.ppy.sh/users/{u}", "gaming",
      found_url=(r"/users/\d+",),
      test_found="peppy", test_missing="zzq9nope7t2"),
    S("Speedrun.com", "https://www.speedrun.com/api/v1/users?lookup={u}", "gaming",
      nf_body=(r'"data"\s*:\s*\[\s*\]',),
      headers=(("Accept", "application/json"),),
      test_found="werster", test_missing="zzq9nope7t2"),
    S("Steam", "https://steamcommunity.com/id/{u}", "gaming",
      nf_body=(r"Steam Community :: Error", r"profile could not be found"),
      nf_title=(r"^Steam Community :: Error$",),
      test_found="gaben", test_missing="zzq9nope7t2"),

    # ---------------------------------------------------------------- design
    S("DeviantArt", "https://www.deviantart.com/{u}", "design",
      test_found="spyed", test_missing="zzq9nope7t2"),
    S("Picsart", "https://api.picsart.com/users/show/{u}.json", "design",
      nf_body=(r'"reason"\s*:\s*"user_not_found"',),
      found_body=(r'"status"\s*:\s*"success"',), generic_found=False,
      headers=(("Accept", "application/json"),),
      confidence="high",
      note="API: status=success vs reason=user_not_found",
      test_found="adam", test_missing="zzq9nope7t2"),
    S("Dribbble", "https://dribbble.com/{u}", "design",
      test_found="dribbble", test_missing="zzq9nope7t2"),
    S("Flickr", "https://www.flickr.com/people/{u}", "design",
      test_found="flickr", test_missing="zzq9nope7t2"),
    S("Pexels", "https://www.pexels.com/@{u}/", "design",
      test_found="pexels", test_missing="zzq9nope7t2"),
    S("Gravatar", "https://gravatar.com/{u}", "design",
      test_found="gravatar", test_missing="zzq9nope7t2"),

    # ---------------------------------------------------------------- writing
    S("Blogspot", "https://{u}.blogspot.com", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="googleblog", test_missing="zzq9nope7t2"),
    S("Goodreads", "https://www.goodreads.com/{u}", "writing",
      found_url=(r"/user/show/\d+",),
      test_found="goodreads", test_missing="zzq9nope7t2"),
    S("Medium", "https://medium.com/@{u}", "writing",
      nf_body=(r"PAGE NOT FOUND\s*404",),
      confidence="medium", note="sometimes behind Cloudflare",
      test_found="medium", test_missing="zzq9nope7t2"),
    S("Substack", "https://substack.com/@{u}", "writing",
      nf_url=(r"substack\.com/search/",),
      test_found="substack", test_missing="zzq9nope7t2"),
    S("WordPress", "https://{u}.wordpress.com", "writing",
      nf_url=(r"wordpress\.com/typo/",),
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="wordpress", test_missing="zzq9nope7t2"),

    # ---------------------------------------------------------------- other
    S("About.me", "https://about.me/{u}", "other",
      test_found="AJ.Akintujoye", test_missing="zzq9nope7t2"),
    S("Linktree", "https://linktr.ee/{u}", "other",
      headers=(("User-Agent", "curl/8.5.0"),),
      test_found="linktree", test_missing="zzq9nope7t2"),
    S("Udemy", "https://www.udemy.com/user/{u}/", "other",
      headers=(("User-Agent", "curl/8.5.0"), ("Accept", "*/*")),
      test_found="udemy", test_missing="zzq9nope7t2"),
    S("MyAnimeList", "https://myanimelist.net/profile/{u}", "other",
      headers=(("User-Agent", "curl/8.5.0"), ("Accept", "*/*")),
      test_found="Xinil", test_missing="zzq9nope7t2"),
    S("Duolingo", "https://www.duolingo.com/2017-06-30/users?username={u}", "other",
      nf_body=(r'"users"\s*:\s*\[\s*\]',),
      headers=(("Accept", "application/json"),),
      test_found="duolingo", test_missing="zzq9nope7t2"),
    S("Patreon", "https://www.patreon.com/{u}", "other",
      nf_url=(r"/profile/creators", r"/search"),
      test_found="patreon", test_missing="zzq9nope7t2"),
    S("Gumroad", "https://{u}.gumroad.com", "other",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="gumroad", test_missing="zzq9nope7t2"),
    S("Strava", "https://www.strava.com/athletes/{u}", "other",
      timeout=20.0, test_found="strava", test_missing="zzq9nope7t2"),

    # ---------------------------------------------------------- extended set
    # Each of these was probed the same way: a known existing account vs. two
    # random non-existing names. Only unambiguous signals are encoded here.
    S("Wikipedia",
      "https://en.wikipedia.org/w/api.php?action=query&list=users&ususers={u}&format=json",
      "other", nf_body=(r'"missing"\s*:', r'"invalid"\s*:'),
      headers=(("Accept", "application/json"),),
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("Wikivoyage",
      "https://en.wikivoyage.org/w/api.php?action=query&list=users&ususers={u}&format=json",
      "other", nf_body=(r'"missing"\s*:', r'"invalid"\s*:'),
      headers=(("Accept", "application/json"),),
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("Wikimedia Commons",
      "https://commons.wikimedia.org/w/api.php?action=query&list=users&ususers={u}&format=json",
      "other", nf_body=(r'"missing"\s*:', r'"invalid"\s*:'),
      headers=(("Accept", "application/json"),),
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("OpenStreetMap", "https://www.openstreetmap.org/user/{u}", "other",
      test_found="steve", test_missing="zzq9nope7t2"),
    S("MyDramaList", "https://mydramalist.com/profile/{u}", "other",
      test_found="mydramalist", test_missing="zzq9nope7t2"),
    S("Kickstarter", "https://www.kickstarter.com/profile/{u}", "other",
      test_found="kickstarter", test_missing="zzq9nope7t2"),
    S("Couchsurfing", "https://www.couchsurfing.com/people/{u}", "social",
      test_found="couchsurfing", test_missing="zzq9nope7t2"),
    S("Pinterest",
      "https://www.pinterest.com/oembed.json?url=https://www.pinterest.com/{u}/",
      "social",
      nf_status=(400,), nf_body=(r"Url was not found",),
      headers=(("Accept", "application/json"),),
      confidence="high", generic_found=True,
      note="oEmbed API: 200 with author data, 400 when the profile is missing",
      test_found="pinterest", test_missing="zzq9nope7t2"),
    S("9GAG", "https://9gag.com/u/{u}", "social",
      test_found="9gag", test_missing="zzq9nope7t2"),
    S("Disqus", "https://disqus.com/by/{u}/", "social",
      test_found="disqus", test_missing="zzq9nope7t2"),
    S("VSCO", "https://vsco.co/{u}/gallery", "design",
      test_found="vsco", test_missing="zzq9nope7t2"),
    S("Figma", "https://www.figma.com/@{u}", "design",
      test_found="figma", test_missing="zzq9nope7t2"),
    S("Sketchfab", "https://sketchfab.com/{u}", "design",
      test_found="sketchfab", test_missing="zzq9nope7t2"),
    S("Society6", "https://society6.com/{u}", "design",
      test_found="society6", test_missing="zzq9nope7t2"),
    S("MyMiniFactory", "https://www.myminifactory.com/users/{u}", "design",
      test_found="myminifactory", test_missing="zzq9nope7t2"),
    S("Tenor", "https://tenor.com/users/{u}", "video",
      test_found="tenor", test_missing="zzq9nope7t2"),
    S("itch.io", "https://{u}.itch.io", "gaming",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="kenney", test_missing="zzq9nope7t2"),
    S("Kongregate", "https://www.kongregate.com/accounts/{u}", "gaming",
      test_found="kongregate", test_missing="zzq9nope7t2"),
    S("Xbox Gamertag", "https://xboxgamertag.com/search/{u}", "gaming",
      test_found="MajorNelson", test_missing="zzq9nope7t2"),
    S("Minecraft", "https://api.mojang.com/users/profiles/minecraft/{u}", "gaming",
      nf_status=(204, 404), headers=(("Accept", "application/json"),),
      test_found="Notch", test_missing="zzq9nope7t2"),
    S("Lobsters", "https://lobste.rs/~{u}", "coding",
      test_found="jcs", test_missing="zzq9nope7t2"),
    S("Kattis", "https://open.kattis.com/users/{u}", "coding",
      test_found="kattis", test_missing="zzq9nope7t2"),
    S("Hex.pm", "https://hex.pm/users/{u}", "coding",
      test_found="hex", test_missing="zzq9nope7t2"),
    S("Bugcrowd", "https://bugcrowd.com/{u}", "security",
      test_found="bugcrowd", test_missing="zzq9nope7t2"),
    S("HackerNoon", "https://hackernoon.com/u/{u}", "writing",
      test_found="hackernoon", test_missing="zzq9nope7t2"),
    S("Indie Hackers", "https://www.indiehackers.com/{u}", "other",
      test_found="csallen", test_missing="zzq9nope7t2"),
    S("LiveJournal", "https://{u}.livejournal.com", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="news", test_missing="zzq9nope7t2"),
    S("Weebly", "https://{u}.weebly.com", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="weebly", test_missing="zzq9nope7t2"),
    S("StoryGraph", "https://app.thestorygraph.com/profile/{u}", "writing",
      nf_title=(r"^Not Found\b",),
      test_found="thestorygraph", test_missing="zzq9nope7t2"),
    S("Hardcover", "https://hardcover.app/@{u}", "writing",
      test_found="hardcover", test_missing="zzq9nope7t2"),
    S("Scribd", "https://www.scribd.com/{u}", "writing",
      test_found="scribd", test_missing="zzq9nope7t2"),
    S("SlideShare", "https://www.slideshare.net/{u}", "writing",
      nf_title=(r"^Page no longer exists",),
      test_found="slideshare", test_missing="zzq9nope7t2"),
    S("Redbubble", "https://www.redbubble.com/people/{u}/shop", "other",
      test_found="redbubble", test_missing="zzq9nope7t2"),
    S("Poshmark", "https://poshmark.com/closet/{u}", "other",
      test_found="poshmark", test_missing="zzq9nope7t2"),
    S("Depop", "https://www.depop.com/{u}/", "other",
      test_found="depop", test_missing="zzq9nope7t2"),
    S("Big Cartel", "https://{u}.bigcartel.com", "other",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="bigcartel", test_missing="zzq9nope7t2"),
    S("Bio.link", "https://bio.link/{u}", "other",
      test_found="biolink", test_missing="zzq9nope7t2"),
    S("Calendly", "https://calendly.com/{u}", "other",
      test_found="calendly", test_missing="zzq9nope7t2"),
    S("TMDB", "https://www.themoviedb.org/u/{u}", "other",
      test_found="tmdb", test_missing="zzq9nope7t2"),
    S("Hearthis", "https://hearthis.at/{u}/", "music",
      test_found="hearthis", test_missing="zzq9nope7t2"),

    # ------------------------------------------------------- security / CTF
    S("TryHackMe", "https://tryhackme.com/p/{u}", "security",
      nf_url=(r"/not-found",), confidence="medium", timeout=20.0,
      note="Vercel challenge on datacenter IPs => UNKNOWN",
      test_found="tryhackme", test_missing="zzq9nope7t2"),
    S("HackThisSite", "https://www.hackthissite.org/user/view/{u}/", "security",
      nf_title=(r"^Hack This Site$",),
      found_title=(r"^Hack This Site :: View User:",), generic_found=False,
      test_found="hackthissite", test_missing="zzq9nope7t2"),

    # ------------------------------------------- extended set II (2026-12)
    S("HackerEarth", "https://www.hackerearth.com/@{u}/", "coding",
      test_found="hackerearth", test_missing="zzq9nope7t2"),
    S("Gitea", "https://gitea.com/{u}", "coding",
      test_found="gitea", test_missing="zzq9nope7t2"),
    S("Cal.com", "https://cal.com/{u}", "other",
      test_found="cal", test_missing="zzq9nope7t2"),
    S("Open Collective", "https://opencollective.com/{u}", "other",
      test_found="opencollective", test_missing="zzq9nope7t2"),
    S("Freelancer", "https://www.freelancer.com/u/{u}", "other",
      nf_title=(r"^Join .+ Professionals",),
      test_found="freelancer", test_missing="zzq9nope7t2"),
    S("Guru", "https://www.guru.com/freelancers/{u}", "other",
      nf_title=(r"Page Not Found",), confidence="high",
      test_found="guru", test_missing="zzq9nope7t2"),
    S("Workana", "https://www.workana.com/freelancer/{u}", "other",
      test_found="workana", test_missing="zzq9nope7t2"),
    S("Contra", "https://contra.com/{u}", "other",
      test_found="contra", test_missing="zzq9nope7t2"),
    S("Runkeeper", "https://runkeeper.com/user/{u}", "other",
      test_found="runkeeper", test_missing="zzq9nope7t2"),
    S("Teachable", "https://{u}.teachable.com", "other",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="teachable", test_missing="zzq9nope7t2"),
    S("Podbean", "https://{u}.podbean.com", "music",
      nf_title=(r"^Login to your Podbean Account",), confidence="medium",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="podbean", test_missing="zzq9nope7t2"),
    S("Audiomack", "https://audiomack.com/{u}", "music",
      nf_body=(r"Page Not Found",),
      test_found="audiomack", test_missing="zzq9nope7t2"),
    S("Mixcloud", "https://www.mixcloud.com/{u}/", "music",
      nf_title=(r"^Mixcloud - This is Audio Culture$",), confidence="medium",
      test_found="mixcloud", test_missing="zzq9nope7t2"),
    S("Cargo", "https://{u}.cargo.site", "design",
      confidence="medium", note="private sites still count as existing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="cargo", test_missing="zzq9nope7t2"),
    S("Carbonmade", "https://{u}.carbonmade.com", "design",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="carbonmade", test_missing="zzq9nope7t2"),
    S("Open Library", "https://openlibrary.org/people/{u}", "writing",
      test_found="openlibrary", test_missing="zzq9nope7t2"),
    S("Tapas", "https://tapas.io/{u}", "writing",
      test_found="tapas", test_missing="zzq9nope7t2"),
    S("Inkitt", "https://www.inkitt.com/{u}", "writing",
      test_found="inkitt", test_missing="zzq9nope7t2"),
    S("Overblog", "https://{u}.over-blog.com", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="overblog", test_missing="zzq9nope7t2"),
    S("Canalblog", "https://{u}.canalblog.com", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="canalblog", test_missing="zzq9nope7t2"),
    S("Eklablog", "https://{u}.eklablog.com", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="eklablog", test_missing="zzq9nope7t2"),
    S("WebStarts", "https://{u}.webstarts.com", "other",
      confidence="medium", note="parked/offline sites still count as existing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="webstarts", test_missing="zzq9nope7t2"),
    S("Podomatic", "https://{u}.podomatic.com", "music",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="podomatic", test_missing="zzq9nope7t2"),
    S("Lnk.bio", "https://lnk.bio/{u}", "other",
      nf_title=(r"^Not Found - Lnk\.Bio$",),
      test_found="lnkbio", test_missing="zzq9nope7t2"),
    S("Stan", "https://stan.store/{u}", "other",
      test_found="stan", test_missing="zzq9nope7t2"),
    S("AniList", "https://graphql.anilist.co", "other",
      method="POST",
      data='{"query":"query($name:String){User(name:$name){id name}}",'
           '"variables":{"name":"{u}"}}',
      headers=(("Content-Type", "application/json"),
               ("Accept", "application/json")),
      nf_status=(404,), nf_body=(r'"User"\s*:\s*null',),
      test_found="AniList", test_missing="zzq9nope7t2"),
    S("Kitsu", "https://kitsu.io/api/edge/users?filter%5Bname%5D={u}", "other",
      nf_body=(r'"data"\s*:\s*\[\s*\]',),
      headers=(("Accept", "application/vnd.api+json"),),
      test_found="kitsu", test_missing="zzq9nope7t2"),
    S("Letterboxd", "https://letterboxd.com/{u}/rss/", "other",
      note="via public RSS; bypasses the Cloudflare HTML wall",
      test_found="dave", test_missing="zzq9nope7t2"),
    S("Vero", "https://vero.co/{u}", "social",
      test_found="vero", test_missing="zzq9nope7t2"),
    S("Scrimba", "https://scrimba.com/@{u}", "coding",
      test_found="scrimba", test_missing="zzq9nope7t2"),
    S("YouPic", "https://youpic.com/photographer/{u}/", "design",
      confidence="medium",
      test_found="youpic", test_missing="zzq9nope7t2"),
    S("Academia.edu",
      "https://r.jina.ai/https://independent.academia.edu/{u}", "writing",
      found_title=(r"Profile on Academia\.edu",),
      nf_title=(r"wrong aisle|Page Not Found",),
      nf_body=(r"Error:\s*404",), generic_found=False,
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      confidence="high", third_party=True, recheck_unknown=True,
      note="via r.jina.ai reader (Cloudflare); may return UNKNOWN",
      test_found="academia", test_missing="zzq9nope7t2"),
    S("Infosec Exchange", "https://infosec.exchange/@{u}", "security",
      test_found="GossiTheDog", test_missing="zzq9nope7t2"),
    S("CyberDefenders", "https://cyberdefenders.org/profile/{u}", "security",
      test_found="cyberdefenders", test_missing="zzq9nope7t2"),
    S("Pixelfed", "https://pixelfed.social/{u}", "social",
      test_found="pixelfed", test_missing="zzq9nope7t2"),
    S("Misskey", "https://misskey.io/@{u}", "social",
      nf_title=(r"^Misskey\.io$",), confidence="medium",
      test_found="misskey", test_missing="zzq9nope7t2"),
    S("Hachyderm", "https://hachyderm.io/@{u}", "social",
      test_found="hachyderm", test_missing="zzq9nope7t2"),
    S("mstdn.social", "https://mstdn.social/@{u}", "social",
      test_found="stux", test_missing="zzq9nope7t2"),
    S("Fandom", "https://community.fandom.com/wiki/User:{u}", "other",
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("ImageShack", "https://imageshack.com/user/{u}", "design",
      test_found="imageshack", test_missing="zzq9nope7t2"),
    S("PeerTube", "https://framatube.org/a/{u}", "video",
      test_found="framasoft", test_missing="zzq9nope7t2"),
    S("GitBook", "https://{u}.gitbook.io", "writing",
      confidence="medium",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="gitbook", test_missing="zzq9nope7t2"),
    S("Clapper", "https://clapperapp.com/{u}", "social",
      nf_status=(400, 404),
      test_found="clapper", test_missing="zzq9nope7t2"),
    S("GOG", "https://www.gog.com/u/{u}", "gaming",
      test_found="GOGcom", test_missing="zzq9nope7t2"),
    S("Twine", "https://www.twine.net/{u}", "other",
      nf_title=(r"^Twine: Hire quality freelancers",),
      test_found="twine", test_missing="zzq9nope7t2"),
    S("Arc.dev", "https://arc.dev/@{u}", "other",
      nf_title=(r"^Hire the Top 2%",),
      test_found="arc", test_missing="zzq9nope7t2"),
    S("DMOJ", "https://dmoj.ca/api/v2/user/{u}", "coding",
      headers=(("Accept", "application/json"),),
      test_found="dmoj", test_missing="zzq9nope7t2"),
    S("Gitdab", "https://gitdab.com/{u}", "coding",
      test_found="gitdab", test_missing="zzq9nope7t2"),
    S("Wellfound", "https://wellfound.com/u/{u}", "other",
      test_found="ryan-hoover", test_missing="zzq9nope7t2"),
    S("Wiktionary",
      "https://en.wiktionary.org/w/api.php?action=query&list=users&ususers={u}&format=json",
      "other", nf_body=(r'"missing"\s*:', r'"invalid"\s*:'),
      headers=(("Accept", "application/json"),),
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("Wikibooks",
      "https://en.wikibooks.org/w/api.php?action=query&list=users&ususers={u}&format=json",
      "other", nf_body=(r'"missing"\s*:', r'"invalid"\s*:'),
      headers=(("Accept", "application/json"),),
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("Wikinews",
      "https://en.wikinews.org/w/api.php?action=query&list=users&ususers={u}&format=json",
      "other", nf_body=(r'"missing"\s*:', r'"invalid"\s*:'),
      headers=(("Accept", "application/json"),),
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("Wikiquote",
      "https://en.wikiquote.org/w/api.php?action=query&list=users&ususers={u}&format=json",
      "other", nf_body=(r'"missing"\s*:', r'"invalid"\s*:'),
      headers=(("Accept", "application/json"),),
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("Wikisource",
      "https://en.wikisource.org/w/api.php?action=query&list=users&ususers={u}&format=json",
      "other", nf_body=(r'"missing"\s*:', r'"invalid"\s*:'),
      headers=(("Accept", "application/json"),),
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("Wikiversity",
      "https://en.wikiversity.org/w/api.php?action=query&list=users&ususers={u}&format=json",
      "other", nf_body=(r'"missing"\s*:', r'"invalid"\s*:'),
      headers=(("Accept", "application/json"),),
      test_found="Jimbo_Wales", test_missing="Zzq9nope7t2"),
    S("mas.to", "https://mas.to/@{u}", "social",
      test_found="mas", test_missing="zzq9nope7t2"),
    S("mstdn.jp", "https://mstdn.jp/@{u}", "social",
      test_found="mstdn", test_missing="zzq9nope7t2"),
    S("Pawoo", "https://pawoo.net/@{u}", "social",
      test_found="pawoo", test_missing="zzq9nope7t2"),
    S("Universeodon", "https://universeodon.com/@{u}", "social",
      test_found="universeodon", test_missing="zzq9nope7t2"),
    S("mstdn.party", "https://mstdn.party/@{u}", "social",
      test_found="party", test_missing="zzq9nope7t2"),
    S("Vivaldi Social", "https://social.vivaldi.net/@{u}", "social",
      test_found="Vivaldi", test_missing="zzq9nope7t2"),
    S("ohai.social", "https://ohai.social/@{u}", "social",
      test_found="ohai", test_missing="zzq9nope7t2"),
    S("Buttondown", "https://buttondown.email/{u}", "writing",
      test_found="buttondown", test_missing="zzq9nope7t2"),
    S("ConvertKit", "https://{u}.ck.page", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="kit", test_missing="zzq9nope7t2"),
    S("Paragraph", "https://paragraph.xyz/@{u}", "writing",
      test_found="paragraph", test_missing="zzq9nope7t2"),
    S("Speaker Deck", "https://speakerdeck.com/{u}", "writing",
      test_found="speakerdeck", test_missing="zzq9nope7t2"),
    S("Devpost", "https://devpost.com/{u}", "coding",
      test_found="devpost", test_missing="zzq9nope7t2"),
    S("Devfolio", "https://devfolio.co/@{u}", "coding",
      test_found="devfolio", test_missing="zzq9nope7t2"),
    # --- Discourse communities (verified with the built-in "system" user) ---
    S("Privacy Guides", "https://discuss.privacyguides.net/u/{u}", "security",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Bitwarden Community", "https://community.bitwarden.com/u/{u}", "security",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Signal Community", "https://community.signalusers.org/u/{u}", "security",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Let's Encrypt Community", "https://community.letsencrypt.org/u/{u}", "security",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Python Community", "https://discuss.python.org/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("GitLab Forum", "https://forum.gitlab.com/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Docker Forums", "https://forums.docker.com/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Elastic Discuss", "https://discuss.elastic.co/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("HashiCorp Discuss", "https://discuss.hashicorp.com/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Grafana Community", "https://community.grafana.com/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Traefik Community", "https://community.traefik.io/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Grok Forum", "https://forum.cursor.com/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Discourse Meta", "https://meta.discourse.org/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Obsidian Forum", "https://forum.obsidian.md/u/{u}", "other",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Fedora Discussion", "https://discussion.fedoraproject.org/u/{u}", "other",
      test_found="system", test_missing="zzq9nope7t2"),
    S("KDE Discuss", "https://discuss.kde.org/u/{u}", "other",
      test_found="system", test_missing="zzq9nope7t2"),
    S("ArduPilot Discourse", "https://discuss.ardupilot.org/u/{u}", "other",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Rust Forum", "https://users.rust-lang.org/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Julia Discourse", "https://discourse.julialang.org/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("freeCodeCamp Forum", "https://forum.freecodecamp.org/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("PyTorch Forums", "https://discuss.pytorch.org/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Kotlin Discussions", "https://discuss.kotlinlang.org/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Gradle Forums", "https://discuss.gradle.org/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Arduino Forum", "https://forum.arduino.cc/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("PlatformIO Community", "https://community.platformio.org/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("n8n Community", "https://community.n8n.io/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Netlify Support", "https://community.netlify.com/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Auth0 Community", "https://community.auth0.com/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("Posit Community", "https://community.rstudio.com/u/{u}", "coding",
      test_found="system", test_missing="zzq9nope7t2"),
    S("openHAB Community", "https://community.openhab.org/u/{u}", "other",
      test_found="system", test_missing="zzq9nope7t2"),
    S("iNaturalist Forum", "https://forum.inaturalist.org/u/{u}", "other",
      test_found="system", test_missing="zzq9nope7t2"),

    # ------------------------------------------------- popular / big names
    S("LinkedIn", "https://www.linkedin.com/in/{u}/", "other",
      nf_status=(404,), confidence="medium",
      note="999 = no public profile or throttled => UNKNOWN",
      test_found="williamhgates", test_missing="zzq9nope7t2xyz"),
    S("YouNow",
      "https://api.younow.com/php/api/broadcast/info/user={u}/", "video",
      nf_body=(r"No users found",),
      headers=(("Accept", "application/json"),),
      confidence="high",
      note="API probe: missing users return errorMsg 'No users found'",
      test_found="blue", test_missing="zzq9nope7t2"),
    S("Vimeo", "https://vimeo.com/api/v2/{u}/info.json", "video",
      headers=(("Accept", "application/json"),),
      test_found="staff", test_missing="zzq9nope7t2"),
    S("TikTok", "https://r.jina.ai/https://www.tiktok.com/@{u}", "social",
      nf_body=(r"Title:\s*Couldn.t find this account",),
      found_body=(r"Title:.*\(@[^)]+\).*TikTok",), generic_found=False,
      third_party=True,
      confidence="medium", timeout=35.0, note="via r.jina.ai reader",
      test_found="tiktok", test_missing="zzq9nope7t2xyz"),
    S("Threads", "https://r.jina.ai/https://www.threads.net/@{u}", "social",
      nf_body=(r"Title:\s*Threads • Log in",),
      found_body=(r"Title:.*\(@[^)]+\).*Threads",), generic_found=False,
      third_party=True,
      confidence="medium", timeout=35.0, note="via r.jina.ai reader",
      test_found="zuck", test_missing="zzq9nope7t2xyz"),
    S("Instagram", "https://www.instagram.com/{u}/", "social",
      browser=True, browser_only=True,
      found_title=(r"Instagram photos and videos",),
      nf_title=(r"Page not found|Page Not Found|Profile isn't available",),
      nf_body=(r"Sorry, this page isn't available|"
               r"Profile isn't available|The link may be broken",),
      generic_found=False, confidence="medium",
      note="requires --browser + authenticated cookies; login wall => UNKNOWN",
      test_found="instagram", test_missing="zzq9nope7t2"),
    S("Trakt", "https://trakt.tv/users/{u}", "video",
      browser=True, browser_only=True,
      nf_status=(404,), nf_title=(r"Page Not Found|Not Found",),
      confidence="medium",
      note="requires --browser + cookies (Cloudflare); challenge => UNKNOWN",
      test_found="justin", test_missing="zzq9nope7t2"),
    S("Facebook", "https://r.jina.ai/https://www.facebook.com/{u}", "social",
      found_body=(r"Title:\s*(?!\s*(?:Log into Facebook|Just a moment|"
                   r"Attention Required|Page Not Found|Oops|404))[^\n]{2,}",),
      generic_found=False, third_party=True, recheck_unknown=True,
      confidence="medium", timeout=35.0,
      note="via r.jina.ai; login walls => UNKNOWN",
      test_found="zuck", test_missing="zzq9nope7t2xyz"),
    S("Spotify", "https://r.jina.ai/https://open.spotify.com/user/{u}", "music",
      nf_body=(r"Title:\s*Spotify – Web Player",), third_party=True,
      confidence="medium", timeout=35.0, note="via r.jina.ai reader",
      test_found="spotify", test_missing="zzq9nope7t2xyz"),
    S("Behance", "https://r.jina.ai/https://www.behance.net/{u}", "design",
      nf_body=(r"Title:\s*Oops! We can.t find that page",), third_party=True,
      confidence="medium", timeout=35.0, note="via r.jina.ai reader",
      test_found="adobe", test_missing="zzq9nope7t2xyz"),
    S("Instructables", "https://www.instructables.com/member/{u}/", "other",
      test_found="instructables", test_missing="zzq9nope7t2"),
    S("Hackster", "https://www.hackster.io/{u}", "other",
      test_found="hackster", test_missing="zzq9nope7t2"),
    S("Ameba", "https://ameblo.jp/{u}/", "writing",
      test_found="ameba", test_missing="zzq9nope7t2"),
    S("FC2 Blog", "https://{u}.blog.fc2.com", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="fc2", test_missing="zzq9nope7t2"),
    S("Ekşi Sözlük", "https://eksisozluk.com/biri/{u}", "social",
      test_found="ssg", test_missing="zzq9nope7t2"),
    S("DonanımHaber", "https://forum.donanimhaber.com/profil/{u}", "social",
      nf_max_len=200, confidence="medium",
      test_found="donanimhaber", test_missing="zzq9nope7t2"),
    S("V2EX", "https://www.v2ex.com/member/{u}", "coding",
      test_found="livid", test_missing="zzq9nope7t2"),
    S("Cnblogs", "https://www.cnblogs.com/{u}/", "coding",
      test_found="cnblogs", test_missing="zzq9nope7t2"),
    S("Ruby China", "https://ruby-china.org/{u}", "coding",
      test_found="ruby", test_missing="zzq9nope7t2"),
    S("Habr", "https://habr.com/ru/users/{u}/", "coding",
      test_found="habr", test_missing="zzq9nope7t2"),
    S("Pikabu", "https://pikabu.ru/@{u}", "social",
      test_found="pikabu", test_missing="zzq9nope7t2"),
    S("Seesaa Blog", "https://{u}.seesaa.net", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="seesaa", test_missing="zzq9nope7t2"),
    S("Circle", "https://{u}.circle.so", "other",
      nf_title=(r"^Circle \| The complete community platform$",),
      confidence="medium",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="circle", test_missing="zzq9nope7t2"),
    S("Naver Blog", "https://blog.naver.com/{u}", "writing",
      test_found="naver_diary", test_missing="zzq9nope7t2"),
    S("Tistory", "https://{u}.tistory.com", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="notice", test_missing="zzq9nope7t2"),
    S("Hatena Blog", "https://{u}.hatenablog.com", "writing",
      user_pattern=r"^[a-z0-9][a-z0-9-]{0,62}$", lowercase=True,
      test_found="staff", test_missing="zzq9nope7t2"),
    S("Weibo", "https://r.jina.ai/https://weibo.com/{u}", "social",
      nf_body=(r"Title:\s*微博 – 随时随地发现新鲜事",),
      found_body=(r"Title:.*的个人主页",), generic_found=False,
      third_party=True, confidence="medium", timeout=35.0,
      note="via r.jina.ai reader",
      test_found="weibo", test_missing="zzq9nope7t2xyz"),
]

SITES.extend(_build_extended_sites(S))
SITES.extend(_build_standard_plus(S))

SITE_BY_NAME = {s.name.lower(): s for s in SITES}
PLUGIN_SITES: set[str] = set()

# Canonical profile URLs for sites queried through an API/reader, so the table
# shows the human-facing profile instead of the transport endpoint.
DISPLAY_URLS = {
    "X (Twitter)": "https://x.com/{u}",
    "Reddit": "https://www.reddit.com/user/{u}",
    "Wikipedia": "https://en.wikipedia.org/wiki/User:{u}",
    "Wikivoyage": "https://en.wikivoyage.org/wiki/User:{u}",
    "Wikimedia Commons": "https://commons.wikimedia.org/wiki/User:{u}",
    "Wiktionary": "https://en.wiktionary.org/wiki/User:{u}",
    "Wikibooks": "https://en.wikibooks.org/wiki/User:{u}",
    "Wikinews": "https://en.wikinews.org/wiki/User:{u}",
    "Wikiquote": "https://en.wikiquote.org/wiki/User:{u}",
    "Wikisource": "https://en.wikisource.org/wiki/User:{u}",
    "Wikiversity": "https://en.wikiversity.org/wiki/User:{u}",
    "AniList": "https://anilist.co/user/{u}/",
    "Kitsu": "https://kitsu.io/users/{u}",
    "DMOJ": "https://dmoj.ca/user/{u}",
    "Letterboxd": "https://letterboxd.com/{u}/",
    "Codeforces": "https://codeforces.com/profile/{u}",
    "Lichess": "https://lichess.org/@/{u}",
    "Duolingo": "https://www.duolingo.com/profile/{u}",
    "Speedrun.com": "https://www.speedrun.com/user/{u}",
    "Bluesky": "https://bsky.app/profile/{u}",
    "Vimeo": "https://vimeo.com/{u}",
    "TikTok": "https://www.tiktok.com/@{u}",
    "Threads": "https://www.threads.net/@{u}",
    "Facebook": "https://www.facebook.com/{u}",
    "Spotify": "https://open.spotify.com/user/{u}",
    "Behance": "https://www.behance.net/{u}",
    "Pinterest": "https://www.pinterest.com/{u}/",
    "YouNow": "https://www.younow.com/{u}/",
    "Picsart": "https://picsart.com/u/{u}",
    "Smule": "https://www.smule.com/{u}",
    "Academia.edu": "https://independent.academia.edu/{u}",
    "GitHub Gist": "https://gist.github.com/{u}",
    "TwitchTracker": "https://twitchtracker.com/{u}",
}
# aliases users may type
ALIASES = {
    "twitter": "x (twitter)", "x": "x (twitter)", "x.com": "x (twitter)",
    "hn": "hacker news", "hackernews": "hacker news",    "docker": "docker hub", "dockerhub": "docker hub",
    "huggingface": "hugging face",
    "keybase.io": "keybase", "osu": "osu!", "lastfm": "last.fm",
    "chess": "chess.com", "wp": "wordpress", "bsky": "bluesky",
    "speedrun": "speedrun.com", "srcom": "speedrun.com",
    "atcoder": "atcoder", "codechef": "codechef", "exercism": "exercism",
    "devto": "dev.to", "dev": "dev.to", "mal": "myanimelist",
    "srht": "sourcehut", "h1": "hackerone", "tg": "telegram",
    "wiki": "wikipedia", "wikipedia.org": "wikipedia",
    "osm": "openstreetmap", "mc": "minecraft",
    "pin": "pinterest", "itch": "itch.io", "9gag.com": "9gag",
    "tmdb.org": "tmdb", "myanimelist": "myanimelist",
}


# --------------------------------------------------------------------------
# HTTP layer
# --------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass
class Response:
    status: int = 0
    url: str = ""
    chain: list = field(default_factory=list)   # [(status, url), ...]
    headers: dict = field(default_factory=dict)
    text: str = ""
    title: str = ""
    elapsed: float = 0.0
    error: str = ""


class HttpClient:
    def __init__(self, timeout=12.0, retries=1, proxy=None, ua=DEFAULT_UA,
                 min_host_interval=0.30, adaptive=True):
        self.timeout = timeout
        self.retries = retries
        self.ua = ua
        self.min_host_interval = min_host_interval
        self.adaptive = adaptive
        handlers = [urllib.request.HTTPCookieProcessor(), _NoRedirect()]
        if proxy:
            handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        self.opener = urllib.request.build_opener(*handlers)
        self._host_lock = threading.Lock()
        self._host_last = {}
        self._host_interval = {}

    # -- politeness: minimum delay between two hits on the same host -------
    def _pace(self, host):
        if self.min_host_interval <= 0 and not self.adaptive:
            return
        with self._host_lock:
            interval = self._host_interval.get(host, self.min_host_interval)
            if interval <= 0:
                interval = self.min_host_interval
            last = self._host_last.get(host, 0.0)
            wait = interval - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
            self._host_last[host] = time.monotonic()

    def _note(self, host, status, headers):
        if not self.adaptive or not host:
            return
        with self._host_lock:
            current = self._host_interval.get(host, self.min_host_interval)
            retry_after = None
            try:
                retry_after = float(headers.get("retry-after"))
            except (TypeError, ValueError):
                retry_after = None
            if status in (202, 403, 429, 503) or status >= 500:
                baseline = current if current > 0 else 0.5
                target = max(baseline * 2.0, retry_after or 0.0,
                             self.min_host_interval)
                current = min(30.0, target)
            elif 200 <= status < 300:
                current = max(self.min_host_interval, current * 0.9)
            self._host_interval[host] = current

    def _once(self, method, url, headers, data, timeout):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            r = self.opener.open(req, timeout=timeout)
            return r.status, r.headers, r.read(MAX_BODY), r.geturl()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read(MAX_BODY), e.geturl()

    def request(self, site: Site, url: str) -> Response:
        host = urllib.parse.urlsplit(url).hostname or ""
        headers = {
            "User-Agent": self.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        }
        headers.update(dict(site.headers))
        timeout = site.timeout or self.timeout
        data = site.data.encode() if site.data else None
        started = time.monotonic()
        last_error = ""
        for attempt in range(self.retries + 1):
            try:
                resp = self._request_chain(site, url, headers, data, timeout, started)
            except (urllib.error.URLError, socket.timeout, TimeoutError,
                    ssl.SSLError, ConnectionError, OSError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                resp = None
            if resp is not None:
                self._note(host, resp.status, resp.headers)
                if resp.status in RETRY_STATUSES and attempt < self.retries:
                    last_error = f"HTTP {resp.status}"
                    delay = 1.0 * (attempt + 1) + random.random() * 0.5
                    retry_after = resp.headers.get("retry-after")
                    if retry_after:
                        try:
                            delay = min(30.0, max(delay, float(retry_after)))
                        except ValueError:
                            pass
                    time.sleep(delay)
                    continue
                return resp
            if attempt < self.retries:
                time.sleep(0.7 * (attempt + 1) + random.random() * 0.3)
        return Response(error=last_error, elapsed=time.monotonic() - started)

    def _request_chain(self, site, url, headers, data, timeout, started):
        host = urllib.parse.urlsplit(url).hostname or ""
        cur = url
        chain = []
        resp = Response()
        for _ in range(7):
            self._pace(host)
            status, hdrs, raw, effective = self._once(site.method, cur, headers, data, timeout)
            chain.append((status, cur))
            if status in REDIRECT_CODES and hdrs.get("Location"):
                nxt = urllib.parse.urljoin(cur, hdrs["Location"])
                if nxt != cur:
                    cur = nxt
                    continue
            resp.status = status
            resp.headers = {k.lower(): v for k, v in hdrs.items()}
            resp.url = effective or cur
            resp.chain = chain
            resp.text = _decode(raw, resp.headers)
            resp.title = _title(resp.text)
            resp.elapsed = time.monotonic() - started
            return resp
        resp.status = 0
        resp.error = "too many redirects"
        resp.chain = chain
        resp.elapsed = time.monotonic() - started
        return resp


def _decode(raw: bytes, headers: dict) -> str:
    enc = (headers.get("content-encoding") or "").lower()
    try:
        if "gzip" in enc:
            raw = gzip.decompress(raw)
        elif "deflate" in enc:
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                raw = zlib.decompress(raw, -15)
    except Exception:
        pass
    charset = "utf-8"
    ctype = headers.get("content-type") or ""
    m = re.search(r"charset=([\w-]+)", ctype, re.I)
    if m:
        charset = m.group(1)
    else:
        head = raw[:2048].decode("ascii", "ignore")
        m = re.search(r'charset=["\']?([\w-]+)', head, re.I)
        if m:
            charset = m.group(1)
    try:
        return raw.decode(charset, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def _title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    # Jina/reader responses are Markdown and start with "Title: ...".
    m = re.search(r"^Title:\s*(.+?)\s*$", html, re.M)
    return m.group(1).strip() if m else ""


def visible_text(html: str) -> str:
    t = re.sub(r"<!--.*?-->", " ", html, flags=re.S)
    t = re.sub(r"<script.*?</script>", " ", t, flags=re.I | re.S)
    t = re.sub(r"<style.*?</style>", " ", t, flags=re.I | re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    t = (t.replace("&amp;", "&").replace("&quot;", '"')
          .replace("&#x27;", "'").replace("&#39;", "'").replace("&nbsp;", " "))
    return re.sub(r"\s+", " ", t).strip()


class CurlBackend:
    """curl fallback: different TLS/HTTP2 fingerprint, gets past some
    Cloudflare challenges that reject Python's urllib outright."""

    def __init__(self, timeout=12.0, ua=DEFAULT_UA, proxy=None):
        self.timeout = timeout
        self.ua = ua
        self.proxy = proxy

    def request(self, site: Site, url: str) -> Response:
        timeout = site.timeout or self.timeout
        hdrs = {
            "User-Agent": self.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        hdrs.update(dict(site.headers))
        started = time.monotonic()
        fd, path = tempfile.mkstemp(prefix="mentalist-")
        os.close(fd)
        try:
            cmd = ["curl", "-sS", "-L", "--max-redirs", "6",
                   "--max-time", f"{timeout:.1f}", "--compressed", "-b", "",
                   "-o", path,
                   "-w", "%{http_code}\t%{content_type}\t%{url_effective}"]
            for k, v in hdrs.items():
                cmd += ["-H", f"{k}: {v}"]
            if self.proxy:
                cmd += ["--proxy", self.proxy]
            cmd.append(url)
            try:
                proc = subprocess.run(cmd, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE,
                                      timeout=timeout + 5)
            except subprocess.TimeoutExpired:
                return Response(error="curl: timeout",
                                elapsed=time.monotonic() - started)
            meta = proc.stdout.decode("utf-8", "replace").strip().rsplit("\t", 2)
            if proc.returncode != 0 or len(meta) != 3 or not meta[0].isdigit():
                err = proc.stderr.decode("utf-8", "replace").strip()[:200]
                return Response(error=f"curl exit {proc.returncode}: {err}",
                                elapsed=time.monotonic() - started)
            status = int(meta[0])
            ctype = meta[1]
            effective = meta[2]
            with open(path, "rb") as f:
                raw = f.read(MAX_BODY)
            head = {"content-type": ctype}
            if (ctype or "").lower().startswith(("text/", "application/json",
                                                "application/xml", "application/xhtml")):
                text = _decode(raw, head)
            else:
                text = raw.decode("utf-8", "replace")
            return Response(status=status, url=effective,
                            chain=[(status, effective)], headers=head,
                            text=text, title=_title(text),
                            elapsed=time.monotonic() - started)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass


class HybridClient:
    """urllib first; fall back to curl when the host blocks Python."""

    def __init__(self, timeout=12.0, retries=1, proxy=None,
                 min_host_interval=0.30, backend="auto",
                 circuit_threshold=4, circuit_enabled=True, adaptive=True,
                 browser=False, cookies=None, headed=False):
        self.backend = backend
        self.primary = HttpClient(timeout=timeout, retries=retries, proxy=proxy,
                                  min_host_interval=min_host_interval,
                                  adaptive=adaptive)
        self.curl = None
        if backend in ("auto", "curl", "httpx") and shutil.which("curl"):
            self.curl = CurlBackend(timeout=timeout, proxy=proxy)
        self.httpx = None
        if backend == "httpx":
            try:
                from .http_httpx import HttpXBackend
                self.httpx = HttpXBackend(timeout=timeout, proxy=proxy,
                                          retries=retries)
            except ImportError as exc:
                raise RuntimeError(
                    "the httpx backend requires: pip install 'httpx[http2]'"
                ) from exc
        self.browser_backend = None
        if browser:
            from .http_browser import BrowserBackend
            self.browser_backend = BrowserBackend(
                timeout=timeout, proxy=proxy, cookies_path=cookies,
                headed=headed)
        self.circuit_threshold = circuit_threshold
        self.circuit_enabled = circuit_enabled
        self._lock = threading.Lock()
        self._fails: dict[str, int] = {}
        self._open: set[str] = set()

    def _host(self, url: str) -> str:
        try:
            return urllib.parse.urlsplit(url).hostname or ""
        except ValueError:
            return ""

    def _record(self, host: str, blocked: bool):
        if not self.circuit_enabled or not host:
            return
        with self._lock:
            if not blocked:
                self._fails.pop(host, None)
                return
            n = self._fails.get(host, 0) + 1
            self._fails[host] = n
            if n >= self.circuit_threshold and host not in self._open:
                self._open.add(host)
                log.warning("circuit open for %s after %d blocked responses", host, n)

    def request(self, site: Site, url: str) -> Response:
        host = self._host(url)
        if site.browser and self.browser_backend is not None:
            browsed = self.browser_backend.request(site, url)
            if not browsed.error:
                return browsed
            if site.browser_only:
                return browsed
        if self.circuit_enabled and host in self._open:
            return Response(error=f"circuit open for {host}",
                            elapsed=0.0)
        if self.backend == "curl" and self.curl:
            resp = self.curl.request(site, url)
            self._record(host, is_blocked(resp) or bool(resp.error))
            return resp
        if self.backend == "httpx" and self.httpx is not None:
            self.primary._pace(host)
            resp = self.httpx.request(site, url)
            self.primary._note(host, resp.status, resp.headers)
            if resp.error:
                alt = self.primary.request(site, url)
                if not alt.error:
                    resp = alt
            if self.curl is not None and is_blocked(resp):
                alt = self.curl.request(site, url)
                if not alt.error and not is_blocked(alt):
                    resp = alt
            self._record(host, is_blocked(resp) or bool(resp.error))
            return resp
        resp = self.primary.request(site, url)
        if self.curl is not None:
            weak = (resp.error or resp.status in (202, 403, 429, 503, 999)
                    or is_blocked(resp))
            if weak:
                alt = self.curl.request(site, url)
                if not alt.error:
                    if resp.error:
                        resp = alt
                    elif is_blocked(resp) and not is_blocked(alt):
                        resp = alt
                    elif (resp.status in (202, 403, 429, 503, 999)
                          and alt.status not in (202, 403, 429, 503, 999)):
                        resp = alt
        self._record(host, is_blocked(resp) or bool(resp.error))
        return resp

    def close(self):
        if self.httpx is not None:
            self.httpx.close()
        if self.browser_backend is not None:
            self.browser_backend.close()


# --------------------------------------------------------------------------
# Detection engine
# --------------------------------------------------------------------------

def is_blocked(resp: Response) -> bool:
    if resp.status in BLOCK_STATUSES:
        return True
    title = (resp.title or "").lower()
    if not title:
        m = re.search(r"^Title:\s*(.+?)\s*$", resp.text, re.M)
        if m:
            title = m.group(1).lower()
    if any(t in title for t in CHALLENGE_TITLES):
        return True
    text = (resp.text or "")[:1200].lower()
    return any(t in text for t in CHALLENGE_TEXT)


def _rev(pattern, text):
    return re.search(pattern, text, re.I | re.S) is not None


def detect(site: Site, resp: Response) -> tuple[str, str, str]:
    """Return (status, evidence, confidence)."""
    if resp.error:
        if resp.error.startswith("circuit open"):
            return UNKNOWN, resp.error, "low"
        return ERROR, resp.error, "low"
    if resp.status == 0:
        return ERROR, "no response", "low"

    # Site-specific redirect targets are a definitive signal and are checked
    # before anti-bot heuristics: e.g. GitLab sends missing/private users to
    # /users/sign_in, and that page itself may be Cloudflare-protected.
    for rx in site.nf_url:
        for _, u in resp.chain:
            if re.search(rx, u, re.I):
                return NOT_FOUND, f"redirected to {u}", site.confidence

    if is_blocked(resp):
        return UNKNOWN, f"blocked / anti-bot (HTTP {resp.status})", "low"

    # ---- explicit "not found" signals ----------------------------------
    if resp.status in site.nf_status:
        return NOT_FOUND, f"HTTP {resp.status}", "high"

    text = visible_text(resp.text)
    if site.nf_max_len and len(text) <= site.nf_max_len:
        return NOT_FOUND, f"empty/stub page ({len(text)} chars)", "high"

    for rx in site.nf_title:
        if resp.title and re.search(rx, resp.title, re.I):
            return NOT_FOUND, f"title: {resp.title!r}", "high"

    # Raw-HTML markers are used when the visible/DOM title is unreliable
    # (e.g. Telegram user pages). A found marker is checked before text
    # markers because missing pages can contain similar boilerplate text.
    for rx in site.found_html:
        if _rev(rx, resp.text):
            return FOUND, "HTML profile marker", "high"

    for rx in site.nf_body:
        if _rev(rx, text):
            return NOT_FOUND, f"page says: {_snippet(rx_client(rx, text))}", "high"

    # A redirect to a sign-in page means the profile is not publicly visible.
    # Reporting FOUND there would be a false positive, so stay honest.
    for _, u in resp.chain:
        if re.search(LOGIN_URL_RE, u, re.I):
            return UNKNOWN, f"login/private profile ({u})", "low"

    # ---- explicit "found" signals ---------------------------------------
    matched_url = None
    for rx in site.found_url:
        for _, u in resp.chain:
            if re.search(rx, u, re.I):
                matched_url = u
                break
        if matched_url:
            break
    if matched_url:
        return FOUND, f"profile URL {matched_url}", "high"

    for rx in site.found_title:
        if resp.title and re.search(rx, resp.title, re.I):
            return FOUND, f"title: {resp.title!r}", "high"

    for rx in site.found_body:
        if _rev(rx, text):
            return FOUND, f"page marker: {_snippet(rx_client(rx, text))}", "high"

    for rx in site.nf_html:
        if _rev(rx, resp.text):
            return NOT_FOUND, "HTML missing marker", "high"

    if resp.status in site.found_status and site.generic_found:
        return FOUND, f"HTTP {resp.status}", site.confidence

    if 200 <= resp.status < 300:
        return UNKNOWN, f"HTTP {resp.status} but no known profile marker", "low"

    return UNKNOWN, f"unexpected HTTP {resp.status}", "low"


def rx_client(pattern, text):
    m = re.search(pattern, text, re.I | re.S)
    return m.group(0) if m else ""


def _snippet(s, n=60):
    s = s.strip()
    return s[:n] + ("…" if len(s) > n else "")

# --------------------------------------------------------------------------
# Result model / scanning
# --------------------------------------------------------------------------

@dataclass
class Result:
    username: str
    site: Site
    status: str
    evidence: str
    confidence: str
    url: str = ""
    http_status: int = 0
    elapsed_ms: int = 0
    error: str = ""
    verified: bool | None = None
    cached: bool = False
    page_title: str = ""
    final_url: str = ""
    body_sha256: str = ""
    checked_at: str = ""


def scan_one(username: str, site: Site, client) -> Result:
    target = username.lower() if site.lowercase else username
    if not re.match(site.user_pattern, target):
        return Result(username, site, SKIPPED, "username not valid for this site",
                      "low", url="")
    quoted = urllib.parse.quote(target, safe=".@_-")
    url = site.url.format(u=quoted)
    req_site = replace(site, data=site.data.replace("{u}", target)) if site.data else site
    resp = client.request(req_site, url)
    status, evidence, conf = detect(site, resp)
    if (site.recheck_title and status == NOT_FOUND
            and evidence.startswith("title:")):
        # Some SPAs briefly serve a generic shell for a real profile.
        time.sleep(0.3 + random.random() * 0.3)
        second = client.request(req_site, url)
        status2, evidence2, conf2 = detect(site, second)
        if status2 == FOUND:
            status, evidence, conf = status2, evidence2 + " [recheck]", conf2
        elif status2 == UNKNOWN:
            status, evidence, conf = UNKNOWN, evidence2 + " [recheck]", conf2
        else:
            evidence += " [recheck]"
    if site.recheck_unknown and status == UNKNOWN:
        for _ in range(2):
            time.sleep(0.8 + random.random() * 0.7)
            second = client.request(req_site, url)
            status2, evidence2, conf2 = detect(site, second)
            if status2 != UNKNOWN:
                status, evidence, conf = status2, evidence2 + " [recheck]", conf2
                break
    display_tpl = site.display_url or DISPLAY_URLS.get(site.name)
    display_url = (display_tpl.replace("{u}", quoted)
                   if display_tpl else (resp.url or url))
    if site.display_json and resp.text:
        try:
            value = json.loads(resp.text).get(site.display_json)
        except (ValueError, AttributeError):
            value = None
        if isinstance(value, str) and value.startswith(("http://", "https://")):
            display_url = value
    return Result(username, site, status, evidence, conf,
                  url=display_url, http_status=resp.status,
                  elapsed_ms=int(resp.elapsed * 1000),
                  error=resp.error if status == ERROR else "",
                  page_title=resp.title,
                  final_url=resp.url,
                  body_sha256=hashlib.sha256(
                      (resp.text or "").encode("utf-8", "replace")).hexdigest(),
                  checked_at=_dt.datetime.now(
                      _dt.timezone.utc).isoformat(timespec="seconds"))


def verify_result(result: Result, client) -> Result:
    """Second request for FOUND results; catches flaky / soft-404 pages."""
    time.sleep(0.4 + random.random() * 0.3)
    second = scan_one(result.username, result.site, client)
    if second.status == FOUND:
        result.verified = True
        result.evidence += " [verified]"
    else:
        result.status = UNKNOWN
        result.confidence = "low"
        result.verified = False
        result.evidence = f"unstable: 2nd check was {second.status} ({second.evidence})"
    return result


# --------------------------------------------------------------------------
# Selection helpers
# --------------------------------------------------------------------------

def register_site(site: Site, replace: bool = False) -> bool:
    """Add a site definition at runtime (used by plugin packs)."""
    key = site.name.lower()
    existing = SITE_BY_NAME.get(key)
    if existing is not None:
        if not replace:
            return False
        for idx, old in enumerate(SITES):
            if old.name.lower() == key:
                SITES[idx] = site
                break
    else:
        SITES.append(site)
    SITE_BY_NAME[key] = site
    PLUGIN_SITES.add(site.name)
    return True


def die(msg: str, code: int = 2):
    print(f"mentalist: {msg}", file=sys.stderr)
    raise SystemExit(code)


def resolve_site(token: str) -> Site | None:
    key = token.strip().lower()
    key = ALIASES.get(key, key)
    if key in SITE_BY_NAME:
        return SITE_BY_NAME[key]
    for name, site in SITE_BY_NAME.items():
        if name.replace(" ", "") == key.replace(" ", ""):
            return site
    return None


def _site_tokens(text: str) -> list[str]:
    """Split a -s/-x list on commas, keeping multi-word site names intact."""
    out = []
    for chunk in text.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if resolve_site(chunk):
            out.append(chunk)
        else:
            out.extend(chunk.split())
    return out


def select_sites(args) -> list[Site]:
    browser = bool(getattr(args, "browser", False))
    sites = [s for s in SITES if args.experimental or not s.experimental]
    if not browser:
        sites = [s for s in sites if not s.browser_only]
    if args.sites:
        wanted, unknown = [], []
        for tok in _site_tokens(args.sites):
            site = resolve_site(tok)
            (wanted.append(site) if site else unknown.append(tok))
        if unknown:
            die(f"unknown site(s): {', '.join(unknown)}  (see --list-sites)")
        if not browser:
            blocked = [s.name for s in wanted if s.browser_only]
            if blocked:
                die(f"{', '.join(blocked)} require --browser (and cookies "
                    "for login-walled sites)")
        seen, out = set(), []
        for s in wanted:
            if s.name not in seen:
                seen.add(s.name)
                out.append(s)
        sites = out
    if args.category:
        cats = {c.strip().lower() for c in args.category.split(",")}
        sites = [s for s in sites if s.category.lower() in cats]
    if args.exclude:
        drop = set()
        for tok in _site_tokens(args.exclude):
            site = resolve_site(tok)
            if site:
                drop.add(site.name)
            else:
                drop.update(s.name for s in sites if s.name.lower() == tok.lower())
        sites = [s for s in sites if s.name not in drop]
    if not sites:
        die("no sites selected")
    return sites


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

class Palette:
    def __init__(self, enabled: bool):
        self.enabled = enabled

    def __call__(self, text: str, *codes: str) -> str:
        if not self.enabled or not codes:
            return text
        return "\033[" + ";".join(codes) + "m" + text + "\033[0m"


STATUS_STYLE = {
    FOUND:     ("✔", "32;1", "FOUND"),
    NOT_FOUND: ("✘", "31", "NOT FOUND"),
    UNKNOWN:   ("?", "33", "UNKNOWN"),
    ERROR:     ("!", "35", "ERROR"),
    SKIPPED:   ("·", "2", "SKIP"),
}

_HYPER_ENABLED = False
_SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def _ascii_only() -> bool:
    enc = (sys.stdout.encoding or "").lower()
    return "utf" not in enc


def _symbol(sym: str) -> str:
    return {"✔": "+", "✘": "-", "·": ".", "…": "..."}.get(sym, sym) if _ascii_only() else sym


def _truncate(text: str, width: int) -> str:
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    ell = ".." if _ascii_only() else "…"
    if width <= len(ell):
        return text[:width]
    # keep the beginning and the tail (domains/paths stay recognisable)
    keep = width - len(ell)
    head = (keep + 1) // 2
    tail = keep - head
    return text[:head] + ell + (text[-tail:] if tail else "")


def _osc8(text: str, url: str) -> str:
    return f"\033]8;;{url}\033\\{text}\033]8;;\033\\"


def _box_chars():
    if _ascii_only():
        return dict(h="-", v="|", tl="+", tr="+", bl="+", br="+",
                    lt="+", rt="+", tt="+", bt="+", x="+")
    return dict(h="─", v="│", tl="┌", tr="┐", bl="└", br="┘",
                lt="├", rt="┤", tt="┬", bt="┴", x="┼")


@dataclass
class Cell:
    text: str
    color: str | None = None
    link: str | None = None
    url_like: bool = False


def _truncate_url(url: str, width: int) -> str:
    """Shorten a URL while keeping scheme + host intact."""
    if len(url) <= width:
        return url
    try:
        parts = urllib.parse.urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}" if parts.scheme else url
    except ValueError:
        base = url
    ell = ".." if _ascii_only() else "…"
    if len(base) >= width:
        return base[: max(1, width - len(ell))] + ell
    rest = url[len(base):]
    keep = width - len(base) - len(ell)
    if keep <= 0:
        return base[: max(1, width - len(ell))] + ell
    return base + rest[:keep] + ell


def _render_table(headers, rows, widths, paint):
    ch = _box_chars()

    def hline(left, mid, right):
        return "  " + left + mid.join(ch["h"] * (w + 2) for w in widths) + right

    def render_row(cells):
        parts = []
        for cell, width in zip(cells, widths):
            text = (_truncate_url(cell.text, width) if cell.url_like
                    else _truncate(cell.text, width))
            body = _osc8(text, cell.link) if (cell.link and _HYPER_ENABLED) else text
            if cell.color:
                body = paint(body, cell.color)
            parts.append(body + " " * (width - len(text)))
        return "  " + ch["v"] + " " + (" " + ch["v"] + " ").join(parts) + " " + ch["v"]

    lines = [hline(ch["tl"], ch["tt"], ch["tr"])]
    lines.append(render_row([Cell(h, "1") for h in headers]))
    lines.append(hline(ch["lt"], ch["x"], ch["rt"]))
    for row in rows:
        lines.append(render_row(row))
    lines.append(hline(ch["bl"], ch["bt"], ch["br"]))
    return lines


def _status_cell(status: str, paint: Palette) -> Cell:
    sym, color, label = STATUS_STYLE.get(status, ("?", "0", status))
    return Cell(f"{_symbol(sym)} {label}", color)


def _result_cells(r: Result, args, paint: Palette, with_status: bool = True) -> list[Cell]:
    if r.status in (FOUND, NOT_FOUND):
        url_text = r.url
    else:
        url_text = r.evidence or r.url
    if r.status == FOUND:
        url_color, link = "36;4", r.url
    elif r.status == NOT_FOUND:
        url_color, link = "2", None
    elif r.status == UNKNOWN:
        url_color, link = "33", None
    else:
        url_color, link = "35", None
    is_url = r.status in (FOUND, NOT_FOUND)
    cells = []
    if with_status:
        cells.append(_status_cell(r.status, paint))
    cells += [Cell(r.site.name),
              Cell(r.site.category, "2"),
              Cell(url_text, url_color, link, url_like=is_url)]
    if args.verbose:
        info = f"{r.http_status or '-'} · {r.elapsed_ms} ms · {r.confidence}"
        if r.verified:
            info += " · verified"
        if r.cached:
            info += " · cache"
        cells.append(Cell(info, "2"))
    return cells


def _hidden_note(results: list[Result], paint: Palette):
    hidden = [r for r in results if r.status != FOUND]
    if not hidden:
        return
    counts = collections.Counter(r.status for r in hidden)
    parts = []
    if counts[NOT_FOUND]:
        parts.append(f"{counts[NOT_FOUND]} not found")
    if counts[UNKNOWN]:
        parts.append(f"{counts[UNKNOWN]} unknown")
    if counts[ERROR]:
        parts.append(f"{counts[ERROR]} error")
    if counts[SKIPPED]:
        parts.append(f"{counts[SKIPPED]} skipped")
    print()
    print(paint(f"  + {' · '.join(parts)} hidden   (--all to show every site)", "2"))


def print_user_block(username: str, results: list[Result], args, paint: Palette):
    found = [r for r in results if r.status == FOUND]
    shown = results if args.all else found
    print()
    header = paint(f"  {username}", "1;36")
    if args.all:
        header += paint(f"  ·  {len(results)} sites", "2")
    else:
        header += paint(f"  ·  {len(found)} found  ·  {len(results)} sites checked", "2")
    print(header)
    print()
    if not shown:
        print(paint("  no accounts found", "2"))
        _hidden_note(results, paint)
        return

    if args.compact:
        site_w = max(len("SITE"), max(len(r.site.name) for r in shown))
        for r in shown:
            line = "  "
            if args.all:
                sym, color, label = STATUS_STYLE.get(r.status, ("?", "0", r.status))
                pad = " " * max(1, 12 - (2 + len(label)))
                line += paint(_symbol(sym) + " " + label, color) + pad
            line += f"{r.site.name.ljust(site_w)}  "
            if r.status in (FOUND, NOT_FOUND):
                line += paint(r.url, "36;4" if r.status == FOUND else "2")
            else:
                line += paint(r.evidence or r.url, "33" if r.status == UNKNOWN else "35")
            if args.verbose:
                extra = f"{r.http_status or '-'} · {r.elapsed_ms} ms · {r.confidence}"
                if r.cached:
                    extra += " · cache"
                line += paint(f"   [{extra}]", "2")
            print(line)
        if not args.all:
            _hidden_note(results, paint)
        return

    with_status = args.all
    n_cols = 3 + (1 if with_status else 0) + (1 if args.verbose else 0)
    term = shutil.get_terminal_size((110, 24)).columns
    avail = max(84, term) - (3 * n_cols + 3)
    status_w = 12 if with_status else 0
    site_w = min(24, max(6, max(len(r.site.name) for r in shown)))
    cat_w = 8
    info_w = 30 if args.verbose else 0
    url_w = avail - status_w - site_w - cat_w - info_w
    if args.wide:
        url_w = max(url_w, max((len(r.url) for r in shown), default=40))
    url_w = min(max(40, url_w), 72)

    headers, widths = [], []
    if with_status:
        headers.append("STATUS")
        widths.append(status_w)
    headers += ["SITE", "CATEGORY", "URL"]
    widths += [site_w, cat_w, url_w]
    if args.verbose:
        headers.append("INFO")
        widths.append(info_w)
    rows = [_result_cells(r, args, paint, with_status=with_status) for r in shown]
    for line in _render_table(headers, rows, widths, paint):
        print(line)
    if not args.all:
        _hidden_note(results, paint)


def print_summary(results: list[Result], elapsed: float, site_count: int,
                  threads: int, paint: Palette,
                  workers_label: str | None = None):
    counts = {k: 0 for k in (FOUND, NOT_FOUND, UNKNOWN, ERROR, SKIPPED)}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1

    segs = [
        (f"{_symbol('✔')} {counts[FOUND]} found", "32;1"),
        (f"{_symbol('✘')} {counts[NOT_FOUND]} not found", "31"),
    ]
    if counts[UNKNOWN]:
        segs.append((f"{_symbol('?')} {counts[UNKNOWN]} unknown", "33"))
    if counts[ERROR]:
        segs.append((f"{_symbol('!')} {counts[ERROR]} error", "35"))
    if counts[SKIPPED]:
        segs.append((f"{_symbol('·')} {counts[SKIPPED]} skipped", "2"))
    plain1 = "   ".join(s for s, _ in segs)
    line1 = "   ".join(paint(s, c) for s, c in segs)

    reqs = len(results)
    rate = reqs / elapsed if elapsed > 0 else 0.0
    cached = sum(1 for r in results if r.cached)
    workers = workers_label or f"{threads} threads"
    plain2 = (f"{site_count} sites · {reqs} checks · {elapsed:.1f}s · "
              f"{workers} · {rate:.1f} req/s")
    if cached:
        plain2 += f" · {cached} cached"
    line2 = paint(plain2, "2")

    inner = max(len(plain1), len(plain2)) + 4
    ch = _box_chars()
    print()
    title = " Summary "
    inner = max(inner, len(title) + 3)
    print("  " + ch["tl"] + ch["h"] + paint(title, "1") + ch["h"] * (inner - len(title) - 1) + ch["tr"])
    print("  " + ch["v"] + "  " + line1 + " " * (inner - 2 - len(plain1)) + ch["v"])
    print("  " + ch["v"] + "  " + line2 + " " * (inner - 2 - len(plain2)) + ch["v"])
    print("  " + ch["bl"] + ch["h"] * inner + ch["br"])


def print_credit(paint: Palette):
    print()
    print("  " + paint(CREDIT, "2"))


def print_found_urls(results: list[Result], paint: Palette):
    found = [r for r in results if r.status == FOUND]
    if not found:
        return
    print()
    print(paint("  FOUND URLS", "1"))
    for r in found:
        print("  " + paint(r.url, "36;4"))


def _progress(done: int, total: int, label: str, started: float | None = None):
    if _ascii_only():
        ch = "|/-\\"[done % 4]
    else:
        ch = _SPINNER[done % len(_SPINNER)]
    extra = ""
    if started and done and total:
        elapsed = max(0.001, time.monotonic() - started)
        rate = done / elapsed
        eta = max(0.0, (total - done) / rate) if rate else 0.0
        extra = f" · {done * 100 // total}% · ETA {eta:.0f}s"
    sys.stderr.write(f"\r\033[2K  {ch} {label}  {done}/{total}{extra}")
    sys.stderr.flush()


class JsonlWriter:
    """Write one JSON object per completed result, flushed immediately."""

    def __init__(self, path):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.path.open("w", encoding="utf-8")
        self._lock = threading.Lock()

    def write(self, result: "Result"):
        payload = {
            "ts": time.time(),
            "username": result.username,
            "site": result.site.name,
            "category": result.site.category,
            "status": result.status,
            "url": result.url,
            "http_status": result.http_status,
            "confidence": result.confidence,
            "evidence": result.evidence,
            "elapsed_ms": result.elapsed_ms,
            "cached": result.cached,
            "error": result.error or None,
        }
        line = json.dumps(payload, ensure_ascii=False)
        with self._lock:
            self._fh.write(line + "\n")
            self._fh.flush()

    def close(self):
        try:
            self._fh.close()
        except OSError:
            pass


def write_json(path: str, results: list[Result], elapsed: float, quiet: bool = False):
    payload = {
        "tool": "mentalist",
        "version": VERSION,
        "developer": DEVELOPER,
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "elapsed_seconds": round(elapsed, 2),
        "summary": {k: sum(1 for r in results if r.status == k)
                    for k in (FOUND, NOT_FOUND, UNKNOWN, ERROR, SKIPPED)},
        "results": [{
            "username": r.username,
            "site": r.site.name,
            "category": r.site.category,
            "status": r.status,
            "url": r.url,
            "http_status": r.http_status,
            "confidence": r.confidence,
            "evidence": r.evidence,
            "elapsed_ms": r.elapsed_ms,
            "verified": r.verified,
            "cached": r.cached,
            "page_title": r.page_title,
            "final_url": r.final_url,
            "body_sha256": r.body_sha256,
            "checked_at": r.checked_at,
            "error": r.error or None,
            "third_party": r.site.third_party,
        } for r in results],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    if not quiet:
        print(paint_line(f"  JSON → {path}", "2"))


def write_csv(path: str, results: list[Result], quiet: bool = False):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["username", "site", "status", "url", "final_url",
                    "http_status", "confidence", "evidence", "elapsed_ms",
                    "verified", "cached", "page_title", "body_sha256",
                    "checked_at", "error"])
        for r in results:
            w.writerow([r.username, r.site.name, r.status, r.url,
                        r.final_url, r.http_status, r.confidence, r.evidence,
                        r.elapsed_ms,
                        "" if r.verified is None else str(r.verified).lower(),
                        str(r.cached).lower(), r.page_title, r.body_sha256,
                        r.checked_at, r.error])
    if not quiet:
        print(paint_line(f"  CSV  → {path}", "2"))


def write_evidence_manifest(path: str, username: str,
                            results: list[Result], elapsed: float,
                            quiet: bool = False) -> tuple[str, str]:
    entries = [{
        "site": r.site.name,
        "category": r.site.category,
        "status": r.status,
        "url": r.url,
        "final_url": r.final_url,
        "http_status": r.http_status,
        "page_title": r.page_title,
        "body_sha256": r.body_sha256,
        "confidence": r.confidence,
        "evidence": r.evidence,
        "verified": r.verified,
        "checked_at": r.checked_at,
        "elapsed_ms": r.elapsed_ms,
        "error": r.error or None,
    } for r in results]
    digest = hashlib.sha256(
        json.dumps(entries, sort_keys=True, ensure_ascii=False)
        .encode("utf-8")).hexdigest()
    payload = {
        "tool": "mentalist",
        "version": VERSION,
        "developer": DEVELOPER,
        "username": username,
        "generated_at": _dt.datetime.now(
            _dt.timezone.utc).isoformat(timespec="seconds"),
        "elapsed_seconds": round(elapsed, 2),
        "manifest_sha256": digest,
        "results": entries,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    if not quiet:
        print(paint_line(f"  evidence → {path}", "2"))
    return path, digest


def sign_manifest(path: str, key: str) -> str:
    """Detach-sign a manifest with GnuPG; returns the .asc path."""
    if not shutil.which("gpg"):
        raise RuntimeError("gpg was not found in PATH")
    signature = f"{path}.asc"
    proc = subprocess.run(
        ["gpg", "--batch", "--yes", "--local-user", key, "--armor",
         "--detach-sign", "--output", signature, path],
        capture_output=True, text=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"gpg signing failed: {detail}")
    return signature


_COLOR_ENABLED = True


def paint_line(text, *codes):
    return Palette(_COLOR_ENABLED)(text, *codes)


# --------------------------------------------------------------------------
# Modes: list / selftest
# --------------------------------------------------------------------------

def cmd_list_sites(args, paint):
    sites = select_sites(args)
    print()
    print(paint(f"  mentalist {VERSION}", "1;36")
          + paint(f"  ·  {len(sites)} sites", "2"))
    print()
    term = shutil.get_terminal_size((120, 24)).columns
    site_w = min(30, max(len("SITE"), max(len(s.name) for s in sites)))
    cat_w, conf_w = 9, 6
    url_w = max(30, term - (site_w + cat_w + conf_w) - 15)
    rows = []
    for s in sorted(sites, key=lambda x: (x.category, x.name)):
        flags = []
        if s.third_party:
            flags.append("3rd-party")
        if s.experimental:
            flags.append("experimental")
        name = s.name + (f"  ({', '.join(flags)})" if flags else "")
        rows.append([Cell(name, "1"), Cell(s.category, "2"),
                     Cell(s.confidence, "2"), Cell(s.url, "2", url_like=True)])
    for line in _render_table(["SITE", "CATEGORY", "CONF", "URL"], rows,
                              [site_w, cat_w, conf_w, url_w], paint):
        print(line)
    counts = collections.Counter(s.category for s in sites)
    print()
    print("  " + paint(" · ".join(f"{c} {n}" for c, n in sorted(counts.items())), "2"))
    print_credit(paint)


def cmd_selftest(args, paint):
    sites = [s for s in select_sites(args) if s.test_found and s.test_missing]
    try:
        client = HybridClient(timeout=args.timeout, retries=args.retries,
                              proxy=args.proxy, min_host_interval=args.delay,
                              backend=args.backend,
                              browser=getattr(args, "browser", False),
                              cookies=getattr(args, "cookies", None),
                              headed=getattr(args, "headed", False))
    except RuntimeError as exc:
        print(f"mentalist: {exc}", file=sys.stderr)
        return 2
    print(paint(f" mentalist self-test — {len(sites)} sites "
                f"(existing vs. random non-existing username)\n", "1;36"))
    tasks = []
    for s in sites:
        tasks.append((s, s.test_found, FOUND))
        tasks.append((s, s.test_missing, NOT_FOUND))
    results = _run_check_batch(client, tasks, args.threads)

    # A Cloudflare/rate-limit block is not a rule failure.  Retry blocked
    # checks a couple of times with a pause; if the site still refuses to talk,
    # report SKIP instead of guessing.
    for attempt in range(2):
        blocked = [t for t in tasks if _blocked_result(results[(t[0].name, t[2])])]
        if not blocked:
            break
        time.sleep(2.5 + 2.0 * attempt)
        results.update(_run_check_batch(client, blocked, min(args.threads, 4)))

    passed = failed = skipped = 0
    for s in sorted(sites, key=lambda x: x.name):
        got_found = results[(s.name, FOUND)]
        got_missing = results[(s.name, NOT_FOUND)]
        if _blocked_result(got_found) or _blocked_result(got_missing):
            skipped += 1
            verdict = paint("SKIP  (blocked)", "33")
            details = ""
        elif got_found.status == FOUND and got_missing.status == NOT_FOUND:
            passed += 1
            verdict = paint("PASS", "32;1")
            details = ""
        else:
            failed += 1
            verdict = paint("FAIL", "31;1")
            details = (f"  found→{got_found.status}({got_found.evidence[:40]}) "
                       f"missing→{got_missing.status}({got_missing.evidence[:40]})")
        print(f"  {verdict}  {s.name:<15}{details}")
    print()
    print(f"  {paint(str(passed) + ' passed', '32')} · "
          f"{paint(str(failed) + ' failed', '31')} · "
          f"{paint(str(skipped) + ' skipped/blocked', '33')}")
    if not getattr(args, "quiet", False):
        print_credit(paint)
    client.close()
    return 1 if failed else 0


def _health_verdict(got_found: Result, got_missing: Result) -> tuple[str, str]:
    if _blocked_result(got_found) or _blocked_result(got_missing):
        return "SKIP", "blocked / anti-bot"
    if got_found.status == FOUND and got_missing.status == NOT_FOUND:
        return "PASS", ""
    return "FAIL", (f"found→{got_found.status}, missing→{got_missing.status}")


def cmd_site_health(args, paint) -> int:
    """Live rule-health report for sites that carry test values."""
    sites = [s for s in select_sites(args) if s.test_found and s.test_missing]
    if not sites:
        print(paint("  no sites with test values selected", "33"))
        return 0
    try:
        client = HybridClient(timeout=args.timeout, retries=args.retries,
                              proxy=args.proxy, min_host_interval=args.delay,
                              backend=args.backend,
                              browser=getattr(args, "browser", False),
                              cookies=getattr(args, "cookies", None),
                              headed=getattr(args, "headed", False))
    except RuntimeError as exc:
        print(f"mentalist: {exc}", file=sys.stderr)
        return 2
    tasks = []
    for site in sites:
        tasks.append((site, site.test_found, FOUND))
        tasks.append((site, site.test_missing, NOT_FOUND))
    results = _run_check_batch(client, tasks, args.threads)
    for attempt in range(2):
        retry = [t for t in tasks
                 if _blocked_result(results[(t[0].name, t[2])])
                 or results[(t[0].name, t[2])].status == ERROR]
        if not retry:
            break
        time.sleep(2.5 + 2.0 * attempt)
        results.update(_run_check_batch(client, retry, min(args.threads, 4)))
    now = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    rows = []
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    for site in sorted(sites, key=lambda s: s.name):
        got_found = results[(site.name, FOUND)]
        got_missing = results[(site.name, NOT_FOUND)]
        verdict, reason = _health_verdict(got_found, got_missing)
        counts[verdict] += 1
        rows.append({
            "site": site.name,
            "category": site.category,
            "confidence": site.confidence,
            "verdict": verdict,
            "reason": reason,
            "found_status": got_found.status,
            "found_evidence": got_found.evidence,
            "missing_status": got_missing.status,
            "missing_evidence": got_missing.evidence,
            "checked_at": now,
        })
        if verdict != "PASS":
            color = "31;1" if verdict == "FAIL" else "33"
            print(f"  {paint(verdict.ljust(4), color)}  {site.name:<24}"
                  f" {paint(reason, '2')}")
    print()
    print(f"  {paint(str(counts['PASS']) + ' passed', '32')} · "
          f"{paint(str(counts['FAIL']) + ' failed', '31')} · "
          f"{paint(str(counts['SKIP']) + ' skipped', '33')}")
    report = {
        "tool": "mentalist",
        "version": VERSION,
        "generated_at": now,
        "summary": counts,
        "sites": rows,
    }
    if args.health_json:
        path = Path(args.health_json).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                        encoding="utf-8")
        print(paint(f"  health JSON → {path}", "2"))
    if args.health_html:
        path = Path(args.health_html).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        cells = []
        for row in rows:
            cells.append(
                f"<tr><td>{_html_escape(row['site'])}</td>"
                f"<td>{_html_escape(row['category'])}</td>"
                f"<td>{_html_escape(row['verdict'])}</td>"
                f"<td>{_html_escape(row['reason'])}</td>"
                f"<td>{_html_escape(row['found_evidence'])}</td>"
                f"<td>{_html_escape(row['missing_evidence'])}</td></tr>")
        markup = ("<!doctype html><html><head><meta charset='utf-8'>"
                  "<title>Mentalist site health</title><style>"
                  "body{font-family:system-ui,sans-serif;margin:24px}"
                  "table{border-collapse:collapse;width:100%}"
                  "td,th{border:1px solid #ddd;padding:6px;font-size:13px}"
                  "th{background:#f3f4f6;text-align:left}"
                  "</style></head><body><h1>Mentalist site health</h1>"
                  f"<p>Generated {now} · Mentalist {VERSION}</p>"
                  f"<p>PASS {counts['PASS']} · FAIL {counts['FAIL']} · "
                  f"SKIP {counts['SKIP']}</p><table><thead><tr>"
                  "<th>Site</th><th>Category</th><th>Verdict</th>"
                  "<th>Reason</th><th>Found check</th><th>Missing check</th>"
                  "</tr></thead><tbody>" + "".join(cells) +
                  "</tbody></table></body></html>")
        path.write_text(markup, encoding="utf-8")
        print(paint(f"  health HTML → {path}", "2"))
    if not getattr(args, "quiet", False):
        print_credit(paint)
    client.close()
    return 1 if counts["FAIL"] else 0


def _html_escape(value) -> str:
    import html as _html
    return _html.escape("" if value is None else str(value), quote=True)


def _blocked_result(r: Result) -> bool:
    if r.status != UNKNOWN:
        return False
    if (r.site.third_party and r.status == UNKNOWN
            and "no known profile marker" in r.evidence):
        return True
    return ("blocked" in r.evidence or "anti-bot" in r.evidence
            or "circuit open" in r.evidence
            or re.search(r"HTTP 5\d\d", r.evidence) is not None)


def _run_check_batch(client, tasks, threads) -> dict:
    out = {}
    with ThreadPoolExecutor(max_workers=threads) as pool:
        futs = {pool.submit(scan_one, u, s, client): (s, u, exp)
                for s, u, exp in tasks}
        for fut in as_completed(futs):
            s, u, exp = futs[fut]
            out[(s.name, exp)] = fut.result()
    return out
