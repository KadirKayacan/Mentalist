"""Site plugin packs (`sites.d/*.toml`).

Plugins let users add platforms without touching the package source. Only the
fields of :class:`mentalist.core.Site` are accepted; regex fields are compiled at
load time so a broken plugin fails fast with a clear message.
"""

from __future__ import annotations

import json
import logging
import os
import re
import tomllib
from dataclasses import fields
from pathlib import Path
from typing import NoReturn

from . import core

log = logging.getLogger("mentalist.plugins")

TUPLE_FIELDS = {
    "nf_status", "nf_url", "nf_body", "nf_title", "nf_html",
    "found_status", "found_url", "found_body", "found_title", "found_html",
}
REGEX_FIELDS = {
    "nf_url", "nf_body", "nf_title", "nf_html", "found_url", "found_body",
    "found_title", "found_html", "user_pattern",
}
SITE_FIELDS = {f.name for f in fields(core.Site)}
PLUGIN_FIELDS = SITE_FIELDS | {"display_url"}


class PluginError(Exception):
    pass


def default_dirs() -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("MENTALIST_SITES_DIR")
    if env:
        dirs.append(Path(env).expanduser())
    dirs.append(Path("sites.d"))
    xdg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    dirs.append(xdg / "mentalist" / "sites.d")
    return dirs


def _fail(source: Path, msg: str, exc: Exception | None = None) -> NoReturn:
    detail = f"{source}: {msg}"
    if exc is not None:
        detail += f" ({exc})"
    raise PluginError(detail) from exc


def _build_site(entry: dict, source: Path) -> tuple[core.Site, str | None]:
    if not isinstance(entry, dict):
        _fail(source, "each [[site]] entry must be a table")
    unknown = sorted(set(entry) - PLUGIN_FIELDS)
    if unknown:
        _fail(source, f"unknown field(s): {', '.join(unknown)}")
    name = entry.get("name")
    url = entry.get("url")
    if not isinstance(name, str) or not name.strip():
        _fail(source, "missing or invalid 'name'")
    data = entry.get("data")
    if not isinstance(url, str) or not (
            "{u}" in url or (isinstance(data, str) and "{u}" in data)):
        _fail(source, "'url' or 'data' must contain {u}")

    kwargs: dict = {}
    for key, value in entry.items():
        if key in ("name", "url", "display_url"):
            continue
        if key == "headers":
            try:
                kwargs[key] = tuple(tuple(pair) for pair in value)
            except (TypeError, ValueError) as exc:
                _fail(source, "'headers' must be a list of [name, value] pairs", exc)
        elif key in TUPLE_FIELDS:
            if isinstance(value, str):
                value = [value]
            if isinstance(value, tuple):
                value = list(value)
            if not isinstance(value, list):
                _fail(source, f"'{key}' must be a list")
            if key in ("nf_status", "found_status"):
                if not all(isinstance(x, int) for x in value):
                    _fail(source, f"'{key}' must contain integers")
            elif key in REGEX_FIELDS:
                for pattern in value:
                    try:
                        re.compile(str(pattern))
                    except re.error as exc:
                        _fail(source, f"invalid regex in '{key}'", exc)
            kwargs[key] = tuple(value)
        elif key == "user_pattern":
            try:
                re.compile(str(value))
            except re.error as exc:
                _fail(source, "invalid 'user_pattern' regex", exc)
            kwargs[key] = str(value)
        elif key == "method":
            if str(value).upper() not in ("GET", "POST"):
                _fail(source, "'method' must be GET or POST")
            kwargs[key] = str(value).upper()
        elif key in ("nf_max_len", "timeout"):
            if value is None:
                continue
            try:
                kwargs[key] = int(value) if key == "nf_max_len" else float(value)
            except (TypeError, ValueError) as exc:
                _fail(source, f"'{key}' must be a number", exc)
        elif key in ("lowercase", "generic_found", "recheck_title",
                     "recheck_unknown", "third_party", "browser",
                     "browser_only", "experimental"):
            kwargs[key] = bool(value)
        else:
            kwargs[key] = value

    site = core.Site(name=name.strip(), url=url, **kwargs)
    display = entry.get("display_url")
    if display is not None and (not isinstance(display, str) or "{u}" not in display):
        _fail(source, "'display_url' must contain {u}")
    return site, display


def load_file(path: Path) -> list[tuple[core.Site, str | None]]:
    try:
        raw = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            data = json.loads(raw)
        else:
            data = tomllib.loads(raw)
    except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
        _fail(path, "cannot parse site file", exc)
    entries = data.get("site", data.get("sites"))
    if entries is None:
        _fail(path, "no [[site]] entries found")
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        _fail(path, "'site' must be a list of tables")
    return [_build_site(entry, path) for entry in entries]


def load_plugins(sites_dir: str | Path | None = None,
                 no_plugins: bool = False) -> list[str]:
    if no_plugins:
        return []
    if sites_dir:
        dirs = [Path(sites_dir).expanduser()]
        if not dirs[0].is_dir():
            raise PluginError(f"sites directory not found: {dirs[0]}")
    else:
        dirs = default_dirs()

    added: list[str] = []
    for directory in dirs:
        if not directory.is_dir():
            continue
        files = sorted([*directory.glob("*.toml"), *directory.glob("*.json")])
        for path in files:
            if path.name.startswith("."):
                continue
            for site, display in load_file(path):
                if not core.register_site(site):
                    log.warning("plugin site %r already exists (%s); skipped",
                                site.name, path)
                    continue
                if display:
                    core.DISPLAY_URLS[site.name] = display
                added.append(site.name)
                log.info("loaded plugin site %s from %s", site.name, path)
    return added
