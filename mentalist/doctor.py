"""Environment diagnostics: `mentalist --doctor`."""

from __future__ import annotations

import shutil
import socket
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import core
from .history import history_path

UA = core.DEFAULT_UA


def _get(url: str, timeout: float = 12.0):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read(2048)
            return r.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception as exc:  # noqa: BLE001 - diagnostics wants the message
        raise RuntimeError(type(exc).__name__ + ": " + str(exc)) from exc


def _dns(host: str) -> str:
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return sorted({str(info[4][0]) for info in infos})[0]


def _tls(host: str, timeout: float = 8.0) -> str:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            return tls.version() or "TLS"


def _fmt_bytes(n: int) -> str:
    value = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} GB"


def _deep_sample() -> list[core.Site]:
    seen = set()
    sample = []
    for site in core.SITES:
        if site.experimental or not (site.test_found and site.test_missing):
            continue
        if site.category in seen:
            continue
        seen.add(site.category)
        sample.append(site)
    return sample


def _deep_check(args, paint: core.Palette) -> int:
    sample = _deep_sample()
    if not sample:
        print(paint("  deep check: no sites with fixtures", "33"))
        return 0
    client = core.HybridClient(
        timeout=args.timeout, retries=args.retries, proxy=args.proxy,
        min_host_interval=args.delay, backend=args.backend)
    print()
    print(paint(f"  deep rule check · {len(sample)} sites (one per category)",
                "1;36"))
    failures = skipped = 0
    for site in sample:
        if not site.test_found or not site.test_missing:
            continue
        found = core.scan_one(site.test_found, site, client)
        missing = core.scan_one(site.test_missing, site, client)
        failed = False
        if found.status == core.UNKNOWN and missing.status == core.UNKNOWN:
            skipped += 1
            verdict = paint("SKIP  (blocked)", "33")
        elif found.status == core.FOUND and missing.status == core.NOT_FOUND:
            verdict = paint("PASS", "32;1")
        else:
            failures += 1
            failed = True
            verdict = paint("FAIL", "31;1")
        detail = ""
        if failed:
            detail = f"  found→{found.status} missing→{missing.status}"
        print(f"  {verdict}  {site.name:<16}{detail}")
    print()
    print(f"  {paint(str(len(sample) - failures - skipped) + ' passed', '32')} · "
          f"{paint(str(failures) + ' failed', '31')} · "
          f"{paint(str(skipped) + ' skipped/blocked', '33')}")
    return failures


def run_doctor(args, paint: core.Palette) -> int:
    checks: list[tuple[str, str, str]] = []

    def add(status: str, label: str, detail: str = ""):
        checks.append((status, label, detail))

    # --- local environment -------------------------------------------------
    py = sys.version_info
    if py >= (3, 11):
        add("OK", "Python", f"{py.major}.{py.minor}.{py.micro}")
    else:
        add("FAIL", "Python", f"{py.major}.{py.minor} (3.11+ required)")

    curl = shutil.which("curl")
    if curl:
        try:
            out = subprocess.run([curl, "--version"], capture_output=True,
                                 text=True, timeout=5)
            ver = out.stdout.splitlines()[0] if out.stdout else "curl"
            add("OK", "curl", f"{ver}  ({curl})")
        except Exception:  # noqa: BLE001
            add("WARN", "curl", f"found but not runnable ({curl})")
    else:
        add("WARN", "curl", "not found (Python backend only)")

    if getattr(args, "config_path", None):
        add("OK", "config", str(args.config_path))
    else:
        add("WARN", "config", "no config file (using built-in defaults)")

    try:
        import httpx
        add("OK", "httpx", httpx.__version__)
    except ImportError:
        add("WARN", "httpx", "not installed (optional: pip install 'httpx[http2]')")

    try:
        from .cache import cache_path
        p = (Path(args.cache_path).expanduser()
             if getattr(args, "cache_path", None) else cache_path())
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.with_suffix(".probe").open("w") as fh:
            fh.write("ok")
        p.with_suffix(".probe").unlink(missing_ok=True)
        add("OK", "cache", f"{p} (writable)")
    except Exception as exc:  # noqa: BLE001
        add("FAIL", "cache", f"not writable: {exc}")

    try:
        hp = (Path(args.history_path).expanduser()
              if getattr(args, "history_path", None) else history_path())
        hp.parent.mkdir(parents=True, exist_ok=True)
        probe = hp.with_suffix(".probe")
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        add("OK", "history", f"{hp} (writable)")
    except Exception as exc:  # noqa: BLE001
        add("FAIL", "history", f"not writable: {exc}")

    channels = []
    if getattr(args, "webhook", None):
        channels.append("webhook")
    if getattr(args, "slack_webhook", None):
        channels.append("slack")
    if getattr(args, "discord_webhook", None):
        channels.append("discord")
    if getattr(args, "telegram_token", None) and getattr(args, "telegram_chat", None):
        channels.append("telegram")
    if getattr(args, "no_notify", False):
        channels = []
    add("OK" if channels else "WARN", "notifications",
        ", ".join(channels) if channels else "none configured")

    plugins = getattr(args, "plugins_loaded", []) or []
    add("OK" if plugins else "WARN", "plugins",
        f"{len(plugins)} loaded" if plugins else "none")

    try:
        from .packs import pack_dir, read_info
        dest = (getattr(args, "sites_dest", None)
                or getattr(args, "sites_dir", None) or pack_dir())
        info = read_info(dest)
        if info:
            add("OK", "site pack",
                f"{info.get('version') or '?'} ({info.get('sites') or 0} sites)")
        else:
            add("WARN", "site pack", "none installed")
    except Exception as exc:  # noqa: BLE001
        add("WARN", "site pack", f"cannot read: {exc}")

    # --- network -----------------------------------------------------------
    for host in ("github.com", "r.jina.ai", "t.me"):
        try:
            ip = _dns(host)
            add("OK", f"DNS {host}", ip)
        except Exception as exc:  # noqa: BLE001
            add("FAIL", f"DNS {host}", str(exc))

    try:
        add("OK", "TLS github.com", _tls("github.com"))
    except Exception as exc:  # noqa: BLE001
        add("FAIL", "TLS github.com", str(exc))

    try:
        code = _get("https://github.com/robots.txt")
        add("OK", "HTTP github.com", f"robots.txt -> {code}")
    except Exception as exc:  # noqa: BLE001
        add("FAIL", "HTTP github.com", str(exc))

    try:
        code = _get("https://r.jina.ai/https://example.com", timeout=20)
        add("OK", "reader r.jina.ai", f"example.com -> {code}")
    except Exception as exc:  # noqa: BLE001
        add("WARN", "reader r.jina.ai", str(exc))

    # --- site database -----------------------------------------------------
    cats = sorted({s.category for s in core.SITES})
    add("OK", "sites", f"{len(core.SITES)} across {len(cats)} categories")

    # --- render ------------------------------------------------------------
    print()
    print(paint(f"  mentalist {core.VERSION} · doctor", "1;36"))
    print()
    label_w = max(len(label) for _, label, _ in checks)
    symbols = {"OK": ("✔", "32;1"), "WARN": ("!", "33"), "FAIL": ("✘", "31;1")}
    fails = warns = 0
    for status, label, detail in checks:
        sym, color = symbols[status]
        if status == "FAIL":
            fails += 1
        elif status == "WARN":
            warns += 1
        line = (paint(f"  {core._symbol(sym)} ", color)
                + f"{label.ljust(label_w)}  ")
        if detail:
            line += paint(detail, "2")
        print(line)
    print()
    summary = []
    summary.append(paint(f"{len(checks) - fails - warns} ok", "32;1"))
    if warns:
        summary.append(paint(f"{warns} warning", "33"))
    if fails:
        summary.append(paint(f"{fails} failure", "31;1"))
    print("  " + " · ".join(summary))
    if getattr(args, "deep", False):
        fails += _deep_check(args, paint)
    if not getattr(args, "quiet", False):
        core.print_credit(paint)
    return 1 if fails else 0
