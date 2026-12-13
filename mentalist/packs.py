"""Versioned site-rule packs.

A pack is a JSON document with a list of site definitions. It can be exported
from an existing installation and installed on another machine:

    mentalist export-sites pack.json
    mentalist update-sites https://example.com/pack.json --sha256 <hex>
    mentalist --pack-info
    mentalist --remove-sites-pack

Remote installs require a SHA-256 checksum unless `--allow-unsigned` is used.
The pack is validated before anything is written; writes are atomic.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import hmac
import json
import os
import shutil
import time
import urllib.request
from dataclasses import asdict
from pathlib import Path

from . import core, plugins

SCHEMA = 1
MAX_PACK_BYTES = 10 * 1024 * 1024
REMOTE_NAME = "remote.json"
META_NAME = ".remote-pack.json"


class PackError(Exception):
    pass


def pack_dir() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "mentalist" / "sites.d"


def site_to_dict(site: core.Site) -> dict:
    data = asdict(site)
    display = core.DISPLAY_URLS.get(site.name)
    if display:
        data["display_url"] = display
    return data


def export_payload(name: str = "mentalist sites", version: str | None = None,
                   plugins_only: bool = False) -> dict:
    sites = core.SITES
    if plugins_only:
        sites = [s for s in sites if s.name in core.PLUGIN_SITES]
    if not sites:
        raise PackError("no sites to export")
    return {
        "schema": SCHEMA,
        "name": name,
        "version": version or _dt.datetime.now().strftime("%Y.%m.%d.%H%M"),
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "sites": [site_to_dict(s) for s in sites],
    }


def validate_payload(payload: dict) -> list[tuple[core.Site, str | None]]:
    if not isinstance(payload, dict):
        raise PackError("pack must be a JSON object")
    if payload.get("schema") != SCHEMA:
        raise PackError(f"unsupported pack schema: {payload.get('schema')!r}")
    entries = payload.get("sites")
    if not isinstance(entries, list) or not entries:
        raise PackError("pack contains no sites")
    out: list[tuple[core.Site, str | None]] = []
    seen: set[str] = set()
    for idx, entry in enumerate(entries):
        try:
            site, display = plugins._build_site(entry, Path(f"<pack:{idx}>"))
        except plugins.PluginError as exc:
            raise PackError(str(exc)) from exc
        key = site.name.lower()
        if key in seen:
            raise PackError(f"duplicate site in pack: {site.name}")
        seen.add(key)
        out.append((site, display))
    return out


def _atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def install_payload(payload: dict, dest_dir: str | Path,
                    url: str = "", sha256: str = "",
                    dry_run: bool = False) -> tuple[list, Path]:
    sites = validate_payload(payload)
    dest = Path(dest_dir).expanduser()
    remote = dest / REMOTE_NAME
    meta = dest / META_NAME
    if dry_run:
        return sites, remote
    dest.mkdir(parents=True, exist_ok=True)
    if remote.is_file():
        shutil.copy2(remote, remote.with_name(REMOTE_NAME + ".bak"))
    _atomic_write(remote, json.dumps(payload, ensure_ascii=False, indent=1))
    info = {
        "schema": SCHEMA,
        "name": payload.get("name", ""),
        "version": payload.get("version", ""),
        "url": url,
        "sha256": sha256,
        "installed_at": time.time(),
        "sites": len(sites),
    }
    _atomic_write(meta, json.dumps(info, ensure_ascii=False, indent=1))
    return sites, remote


def fetch_pack(url: str, sha256: str | None = None,
               allow_unsigned: bool = False,
               timeout: float = 30.0) -> tuple[dict, str]:
    if not url.startswith(("https://", "http://", "file://")):
        raise PackError("pack URL must be https://, http:// or file://")
    req = urllib.request.Request(url, headers={"User-Agent": "mentalist-pack"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            length = resp.headers.get("Content-Length")
            if length and int(length) > MAX_PACK_BYTES:
                raise PackError("pack is too large")
            raw = resp.read(MAX_PACK_BYTES + 1)
    except PackError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise PackError(f"cannot download pack: {exc}") from exc
    if len(raw) > MAX_PACK_BYTES:
        raise PackError("pack is too large")
    digest = hashlib.sha256(raw).hexdigest()
    if sha256:
        if not hmac.compare_digest(digest.lower(), sha256.lower()):
            raise PackError(
                f"checksum mismatch: expected {sha256.lower()}, got {digest}")
    elif not allow_unsigned:
        raise PackError(
            "a --sha256 checksum is required for remote packs "
            "(or pass --allow-unsigned)")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PackError("pack is not valid JSON") from exc
    return payload, digest


def update_from_url(url: str, dest_dir: str | Path, sha256: str | None = None,
                    allow_unsigned: bool = False,
                    dry_run: bool = False) -> tuple[list, Path, str]:
    payload, digest = fetch_pack(url, sha256, allow_unsigned)
    sites, path = install_payload(payload, dest_dir, url, digest, dry_run)
    return sites, path, digest


def export_file(path: str | Path, name: str = "mentalist sites",
                version: str | None = None, plugins_only: bool = False,
                dry_run: bool = False) -> tuple[Path, int]:
    payload = export_payload(name, version, plugins_only)
    target = Path(path).expanduser()
    if not dry_run:
        _atomic_write(target, json.dumps(payload, ensure_ascii=False, indent=1))
    return target, len(payload["sites"])


def read_info(dest_dir: str | Path) -> dict | None:
    meta = Path(dest_dir).expanduser() / META_NAME
    if not meta.is_file():
        return None
    try:
        return json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def remove_pack(dest_dir: str | Path) -> bool:
    dest = Path(dest_dir).expanduser()
    removed = False
    for name in (REMOTE_NAME, REMOTE_NAME + ".bak", META_NAME):
        path = dest / name
        if path.is_file():
            try:
                path.unlink()
                removed = True
            except OSError:
                pass
    return removed
