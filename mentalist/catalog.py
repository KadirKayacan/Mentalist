"""Lazy loader for the full Maigret-derived catalog.

The 10k+ catalog is shipped as a compressed JSON pack and is only read when
``mentalist --full`` is used. Default scans stay fast.
"""

from __future__ import annotations

import gzip
import json
import logging
from pathlib import Path

from . import core

log = logging.getLogger("mentalist.catalog")

_DATA = Path(__file__).with_name("data") / "maigret.json.gz"
_TUPLE_FIELDS = (
    "nf_status", "nf_url", "nf_body", "nf_title", "nf_html",
    "found_status", "found_url", "found_body", "found_title", "found_html",
)
_loaded = False


def data_path() -> Path:
    return _DATA


def is_loaded() -> bool:
    return _loaded


def _site_from_entry(entry: dict) -> core.Site:
    fields = dict(entry)
    for key in _TUPLE_FIELDS:
        if key in fields and fields[key] is not None:
            fields[key] = tuple(fields[key])
    if fields.get("headers"):
        fields["headers"] = tuple(tuple(pair) for pair in fields["headers"])
    return core.Site(**fields)


def load_full_catalog() -> int:
    """Append the full catalog to ``core.SITES``; return the number added."""
    global _loaded
    if _loaded:
        return 0
    if not _DATA.is_file():
        raise RuntimeError(f"full catalog not found: {_DATA}")
    with gzip.open(_DATA, "rt", encoding="utf-8") as fh:
        payload = json.load(fh)
    added = skipped = 0
    for entry in payload.get("sites", []):
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        key = name.lower()
        if key in core.SITE_BY_NAME:
            skipped += 1
            continue
        try:
            site = _site_from_entry(entry)
        except (TypeError, ValueError) as exc:
            log.warning("full catalog: skipping %s: %s", name, exc)
            skipped += 1
            continue
        core.SITES.append(site)
        core.SITE_BY_NAME[key] = site
        added += 1
    _loaded = True
    log.info("full catalog: %d sites added, %d skipped", added, skipped)
    return added


def unload_full_catalog() -> int:
    """Remove the full catalog again (used by tests)."""
    global _loaded
    before = len(core.SITES)
    core.SITES[:] = [s for s in core.SITES
                     if not s.note.startswith("maigret catalog")]
    core.SITE_BY_NAME.clear()
    core.SITE_BY_NAME.update({s.name.lower(): s for s in core.SITES})
    _loaded = False
    return before - len(core.SITES)
