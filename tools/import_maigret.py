"""Convert the Maigret site database into Mentalist's full-catalog pack.

The generated pack is loaded only with ``mentalist --full``. Rules are
conservative: Maigret's message strings become raw-HTML markers, and
status-code rules carry low confidence. Strict verification (control probe +
second request) protects the output from false positives.

Usage::

    python tools/import_maigret.py --output mentalist/data/maigret.json.gz
"""

from __future__ import annotations

import argparse
import glob
import gzip
import json
import os
import re
import sys
import urllib.parse
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mentalist import core  # noqa: E402

TAG_CATEGORIES = (
    ("security", {"security", "hacking", "infosec", "cyber", "pentest"}),
    ("coding", {"coding", "tech", "programming", "development", "apps", "science"}),
    ("gaming", {"gaming", "games"}),
    ("music", {"music", "audio"}),
    ("video", {"video", "streaming", "movies", "tv"}),
    ("design", {"design", "art", "photo", "photography", "images"}),
    ("writing", {"writing", "blog", "wiki", "books", "reading", "news"}),
    ("social", {"social", "forum", "discussion", "messaging", "dating"}),
)
KNOWN_CATEGORIES = {"coding", "social", "writing", "design", "gaming",
                    "security", "music", "video", "other"}


def find_data(explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise SystemExit(f"Maigret data not found: {path}")
        return path
    env = os.environ.get("MAIGRET_DATA")
    if env and Path(env).expanduser().is_file():
        return Path(env).expanduser()
    patterns = [
        "~/.local/share/pipx/venvs/maigret/lib/python*/site-packages/"
        "maigret/resources/data.json",
        "~/.local/pipx/venvs/maigret/lib/python*/site-packages/"
        "maigret/resources/data.json",
        "~/venvs/maigret/lib/python*/site-packages/maigret/resources/data.json",
        "/usr/lib/python3*/site-packages/maigret/resources/data.json",
        "/usr/local/lib/python3*/site-packages/maigret/resources/data.json",
    ]
    for pattern in patterns:
        for hit in sorted(glob.glob(os.path.expanduser(pattern))):
            return Path(hit)
    raise SystemExit(
        "Maigret data.json not found. Pass --data PATH or set MAIGRET_DATA.")


def host_of(url: str) -> str:
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def category_for(tags: list) -> str:
    values = {str(t).lower() for t in tags}
    for category, words in TAG_CATEGORIES:
        if values & words:
            return category
    return "other"


def compile_pattern(raw) -> str | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        re.compile(text)
    except re.error:
        return None
    return text


def escape_list(values) -> list[str]:
    if isinstance(values, str):
        values = [values]
    out = []
    for value in values or []:
        text = str(value)
        if text.strip():
            out.append(re.escape(text))
    return out


def merge(entry: dict, engines: dict) -> dict:
    engine = engines.get(entry.get("engine") or "", {}) or {}
    base = engine.get("site") or {}
    merged = {**base, **entry}
    return merged


def build_url(merged: dict) -> tuple[str | None, str | None]:
    template = merged.get("url") or ""
    if "{username}" not in template:
        return None, None
    profile = (template
               .replace("{urlMain}", str(merged.get("urlMain") or ""))
               .replace("{urlSubpath}", str(merged.get("urlSubpath") or ""))
               .replace("{username}", "{u}"))
    if not profile.startswith(("http://", "https://")):
        return None, None
    probe = merged.get("urlProbe")
    scan = profile
    if probe:
        scan = (str(probe)
                .replace("{urlMain}", str(merged.get("urlMain") or ""))
                .replace("{urlSubpath}", str(merged.get("urlSubpath") or ""))
                .replace("{username}", "{u}"))
        if not scan.startswith(("http://", "https://")):
            scan = profile
    display = profile if scan != profile else None
    return scan, display


def convert(name: str, entry: dict, engines: dict) -> dict | None:
    merged = merge(entry, engines)
    url, display = build_url(merged)
    if not url:
        return None
    check = merged.get("checkType")
    presence = escape_list(merged.get("presenseStrs")
                           or merged.get("presenceStrs"))
    absence = escape_list(merged.get("absenceStrs"))
    errors = merged.get("errorUrl") or []
    if isinstance(errors, str):
        errors = [errors]
    nf_url = [re.escape(str(x)) for x in errors if str(x).strip()]

    data: dict = {
        "name": name,
        "url": url,
        "category": category_for(merged.get("tags") or []),
        "confidence": "medium" if check in ("message", "response_url") else "low",
        "note": "maigret catalog" + (" (disabled in Maigret)"
                                      if entry.get("disabled") else ""),
    }
    if display:
        data["display_url"] = display
    if presence:
        data["found_html"] = presence
        data["generic_found"] = False
    if absence:
        data["nf_html"] = absence
    if nf_url:
        data["nf_url"] = nf_url
    if check == "status_code" or not check:
        data["nf_status"] = [404, 410]
    headers = merged.get("headers")
    if isinstance(headers, dict) and headers:
        data["headers"] = [[str(k), str(v)] for k, v in headers.items()]
    method = str(merged.get("requestMethod") or "GET").upper()
    if method != "GET":
        data["method"] = method
    payload = merged.get("requestPayload")
    if payload:
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False)
        data["data"] = str(payload).replace("{username}", "{u}")
    pattern = compile_pattern(merged.get("regexCheck"))
    if pattern:
        data["user_pattern"] = pattern
    return data


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", help="Maigret data.json path")
    parser.add_argument("--output", default="mentalist/data/maigret.json.gz")
    parser.add_argument("--report", default="/tmp/maigret-import-report.json")
    parser.add_argument("--active-only", action="store_true",
                        help="skip entries disabled in Maigret")
    args = parser.parse_args(argv)

    path = find_data(args.data)
    payload = json.loads(path.read_text(encoding="utf-8"))
    sites = payload.get("sites") or {}
    engines = payload.get("engines") or {}

    ours_names = {s.name.lower() for s in core.SITES}
    seen_templates = set()

    def template_of(url: str) -> str:
        parsed = urllib.parse.urlsplit(url)
        return f"{parsed.netloc}{parsed.path.replace('%7Bu%7D', '{u}')}"

    for site in core.SITES:
        seen_templates.add(template_of(site.url))
    entries, skipped = [], Counter()
    for name, raw in sites.items():
        if not isinstance(raw, dict):
            skipped["not a table"] += 1
            continue
        if raw.get("disabled") and args.active_only:
            skipped["disabled"] += 1
            continue
        tags = {str(t).lower() for t in (raw.get("tags") or [])}
        if tags & {"porn", "adult", "nsfw"}:
            skipped["adult"] += 1
            continue
        if name.lower() in ours_names:
            skipped["duplicate name"] += 1
            continue
        entry = convert(name, raw, engines)
        if entry is None:
            skipped["no username URL"] += 1
            continue
        template = template_of(entry["url"])
        if template in seen_templates:
            skipped["duplicate template"] += 1
            continue
        seen_templates.add(template)
        entries.append(entry)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw_json = json.dumps({"generated": date.today().isoformat(),
                           "source": "maigret",
                           "sites": entries},
                          ensure_ascii=False, separators=(",", ":"))
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9) as fh:
        fh.write(raw_json)
    report = {
        "source": str(path),
        "generated": date.today().isoformat(),
        "maigret_total": len(sites),
        "included": len(entries),
        "total_with_mentalist": len(entries) + len(core.SITES),
        "skipped": dict(skipped),
        "check_types": dict(Counter(
            "message" if "found_html" in e else "status" for e in entries)),
        "output_bytes": out.stat().st_size,
    }
    Path(args.report).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
