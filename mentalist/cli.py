"""Command line interface for mentalist v2."""

from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import os
import re
import secrets
import sys
import threading
import urllib.parse
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import __version__, core
from .cache import Cache, cache_path
from .config import ConfigError, load_config, write_example
from .doctor import run_doctor
from .history import History, diff_scans
from .notify import Notifier, build_message, should_notify
from . import report

log = logging.getLogger("mentalist")


def die(msg: str, code: int = 2):
    print(f"mentalist: {msg}", file=sys.stderr)
    raise SystemExit(code)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mentalist",
        description="Verified username availability checker. "
                    "Existing profile => FOUND, missing => NOT_FOUND, "
                    "and anything ambiguous => UNKNOWN (never guessed).",
        epilog="Examples:\n"
               "  mentalist torvalds\n"
               "  mentalist torvalds --all -v\n"
               "  mentalist torvalds -c security\n"
               "  mentalist torvalds --json out.json --urls\n"
               "  mentalist --doctor\n"
               "  mentalist --selftest\n",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("usernames", nargs="*", help="one or more usernames")
    p.add_argument("--file", "-f", metavar="PATH",
                   help="read usernames from a file (one per line)")
    p.add_argument("--sites", "-s", metavar="LIST",
                   help="only these sites (comma separated, see --list-sites)")
    p.add_argument("--exclude", "-x", metavar="LIST", help="skip these sites")
    p.add_argument("--category", "-c", metavar="LIST",
                   help="filter by category (security,coding,social,video,music,"
                        "gaming,design,writing,other)")

    p.add_argument("--threads", "-t", type=int,
                   help="parallel requests (default: 16)")
    p.add_argument("--timeout", type=float,
                   help="per-request timeout in seconds (default: 12)")
    p.add_argument("--retries", type=int,
                   help="retries on network errors / 5xx (default: 1)")
    p.add_argument("--delay", type=float,
                   help="minimum seconds between requests to the same host")
    p.add_argument("--proxy", metavar="URL", help="HTTP(S) proxy URL")
    p.add_argument("--proxy-file", metavar="PATH",
                   help="pick a random proxy from this file (one per line)")
    p.add_argument("--backend", choices=("auto", "urllib", "curl", "httpx"),
                   help="HTTP engine (default: auto)")
    p.add_argument("--circuit-breaker", action=argparse.BooleanOptionalAction,
                   help="stop hammering a host after repeated blocks")
    p.add_argument("--adaptive", action=argparse.BooleanOptionalAction,
                   help="increase per-host delays after blocks (default: on)")
    p.add_argument("--per-host-limit", type=int,
                   help="max concurrent requests per host (default: 2)")
    p.add_argument("--processes", "-p", type=int,
                   help="worker processes for scanning (default: 1)")

    p.add_argument("--verify", action="store_true",
                   help="re-check FOUND results with a second request")
    p.add_argument("--control", choices=("auto", "all", "off"),
                   help="control-probe FOUND results to catch soft-404s "
                        "(auto = medium-confidence sites)")
    p.add_argument("--strict", action=argparse.BooleanOptionalAction,
                   help="verify every FOUND with a control user and a second "
                        "request (default: on)")
    p.add_argument("--full", "--all-sites", dest="full", action="store_true",
                   help="load the full 11k Maigret-derived catalog "
                        "(slow; default: curated catalog)")
    p.add_argument("--correlate", action="store_true",
                   help="compare public profile metadata for possible links "
                        "(not identity proof)")
    p.add_argument("--recursive", action="store_true",
                   help="discover new usernames from public profile metadata")
    p.add_argument("--depth", type=int, default=1,
                   help="recursive discovery depth (default: 1, max: 3)")
    p.add_argument("--max-discovered", type=int, default=10,
                   help="maximum discovered usernames (default: 10)")
    p.add_argument("--discovery-json", metavar="PATH",
                   help="write discovered usernames and sources as JSON")
    p.add_argument("--browser", action="store_true",
                   help="use optional Playwright for browser-only sites "
                        "(Instagram, Trakt)")
    p.add_argument("--cookies", metavar="PATH",
                   help="read-only JSON or Netscape cookies for --browser")
    p.add_argument("--headed", action="store_true",
                   help="show the browser window (debugging)")
    p.add_argument("--intel", metavar="DIR",
                   help="write an OSINT case bundle (graph, Markdown, "
                        "Maltego CSV and JSON)")
    p.add_argument("--graph", metavar="PATH",
                   help="write a self-contained correlation graph HTML")
    p.add_argument("--obsidian", metavar="PATH",
                   help="write an Obsidian/Markdown case note")
    p.add_argument("--maltego", metavar="PATH",
                   help="write Maltego entity/link CSV files")
    p.add_argument("--case",
                   help="attach the scan to a persistent case and label exports")
    p.add_argument("--note", help="case note for OSINT exports")
    p.add_argument("--site-health", action="store_true",
                   help="live health report for sites with test values")
    p.add_argument("--health-json", metavar="PATH",
                   help="write the site-health report as JSON")
    p.add_argument("--health-html", metavar="PATH",
                   help="write the site-health report as HTML")
    p.add_argument("--manifest", metavar="PATH",
                   help="write a SHA-256 evidence manifest (JSON)")
    p.add_argument("--sign-key", metavar="KEY",
                   help="GPG key ID to detach-sign evidence manifests")

    p.add_argument("--json", metavar="PATH", help="write full results as JSON")
    p.add_argument("--csv", metavar="PATH", help="write results as CSV")
    p.add_argument("--jsonl", metavar="PATH",
                   help="stream one JSON object per completed result")
    p.add_argument("--deadline", type=float,
                   help="stop each username scan after N seconds (0 = off)")
    p.add_argument("--all", action="store_true",
                   help="show every result (by default only FOUND accounts are listed)")
    p.add_argument("--quiet", "-q", action="store_true",
                   help="print nothing except FOUND rows")
    p.add_argument("--compact", action="store_true",
                   help="plain aligned rows instead of the boxed table")
    p.add_argument("--wide", action="store_true",
                   help="never truncate URLs (may wrap narrow terminals)")
    p.add_argument("--urls", action="store_true",
                   help="print a clean list of FOUND URLs after the summary")
    p.add_argument("--no-hyperlinks", action="store_true",
                   help="disable OSC-8 clickable links in the table")
    p.add_argument("--experimental", action="store_true",
                   help="include experimental sites")
    p.add_argument("--verbose", "-v", action="store_true",
                   help="show HTTP status, latency, confidence and evidence")
    p.add_argument("--explain", action="store_true",
                   help="print the rule/evidence behind every result (implies --all)")
    p.add_argument("--no-color", action="store_true", help="disable colors")

    p.add_argument("--no-cache", action="store_true", help="disable the disk cache")
    p.add_argument("--cache-ttl", type=int, help="cache lifetime in seconds")
    p.add_argument("--cache-path", help="cache database path")
    p.add_argument("--clear-cache", action="store_true", help="delete cached results")

    p.add_argument("--no-history", action="store_true",
                   help="do not store scan history")
    p.add_argument("--history-path", help="history database path")
    p.add_argument("--clear-history", action="store_true",
                   help="delete stored scan history")
    p.add_argument("--history", nargs="?", const="*", metavar="USER",
                   help="list stored scans (optionally for USER) and exit")
    p.add_argument("--diff", action="store_true",
                   help="compare this scan with the previous stored scan")
    p.add_argument("--diff-only", metavar="USER",
                   help="compare the two latest stored scans for USER and exit")
    p.add_argument("--html", metavar="PATH",
                   help="write a self-contained HTML report")

    p.add_argument("--watch", action="store_true",
                   help="rescan periodically and report changes")
    p.add_argument("--interval", type=int,
                   help="seconds between watch cycles (default: 3600)")
    p.add_argument("--max-runs", type=int,
                   help="stop after N watch cycles (0 = forever)")
    p.add_argument("--notify-on", choices=("changes", "found", "all"),
                   help="when to send notifications (default: changes)")
    p.add_argument("--webhook", help="generic JSON webhook URL")
    p.add_argument("--slack-webhook", help="Slack incoming webhook URL")
    p.add_argument("--discord-webhook", help="Discord webhook URL")
    p.add_argument("--telegram-token", help="Telegram bot token")
    p.add_argument("--telegram-chat", help="Telegram chat id")
    p.add_argument("--no-notify", action="store_true",
                   help="do not send notifications even if configured")
    p.add_argument("--test-notify", action="store_true",
                   help="send a test notification and exit")

    p.add_argument("--log-level",
                   choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
                   help="logging level (default: WARNING)")
    p.add_argument("--log-file", help="write logs to this file")

    p.add_argument("--config", metavar="PATH", help="TOML configuration file")
    p.add_argument("--init-config", nargs="?", const="mentalist.toml",
                   metavar="PATH", help="write an example config file and exit")
    p.add_argument("--force", action="store_true",
                   help="overwrite files for --init-config")

    p.add_argument("--sites-dir", metavar="PATH",
                   help="directory with plugin site packs (*.toml, *.json)")
    p.add_argument("--sites-dest", metavar="DIR",
                   help="destination for a remote site pack")
    p.add_argument("--update-sites", metavar="URL",
                   help="install a site-rule pack from a URL")
    p.add_argument("--sha256", metavar="HEX",
                   help="expected SHA-256 of the site pack")
    p.add_argument("--allow-unsigned", action="store_true",
                   help="install a remote pack without a checksum (discouraged)")
    p.add_argument("--pack-info", action="store_true",
                   help="show the installed remote site pack")
    p.add_argument("--remove-sites-pack", action="store_true",
                   help="remove the installed remote site pack")
    p.add_argument("--export-sites", metavar="PATH",
                   help="export current site rules as a JSON pack")
    p.add_argument("--plugins-only", action="store_true",
                   help="with --export-sites, export only plugin sites")
    p.add_argument("--pack-name", default="mentalist sites",
                   help="pack name for --export-sites")
    p.add_argument("--dry-run", action="store_true",
                   help="validate/export without writing files")
    p.add_argument("--no-plugins", action="store_true",
                   help="do not load site plugin packs")
    p.add_argument("--tui", action="store_true",
                   help="open the interactive terminal UI")
    p.add_argument("--mcp", action="store_true",
                   help="run a Model Context Protocol server over stdio")
    p.add_argument("--serve", action="store_true",
                   help="start the local web UI and JSON API")
    p.add_argument("--host", default="127.0.0.1",
                   help="web server bind address (default: 127.0.0.1)")
    p.add_argument("--port", type=int, default=8765,
                   help="web server port (default: 8765)")
    p.add_argument("--token",
                   help="require this API token for /api/* requests")
    p.add_argument("--open", dest="open_browser", action="store_true",
                   help="open the web UI in a browser")
    p.add_argument("--doctor", action="store_true",
                   help="diagnose environment, network and reader connectivity")
    p.add_argument("--deep", action="store_true",
                   help="with --doctor, run a live rule check on a sample")
    p.add_argument("--list-sites", action="store_true", help="list available sites")
    p.add_argument("--selftest", action="store_true",
                   help="verify detection rules against known accounts")
    p.add_argument("--version", action="version",
                   version=f"mentalist {__version__} · {core.CREDIT}")
    return p


def parse_args(argv):
    if argv is None:
        argv = sys.argv[1:]
    argv = list(argv)
    if argv and argv[0] in ("serve", "mcp", "tui"):
        argv = ["--" + argv[0]] + argv[1:]
    elif argv and argv[0] in ("update-sites", "export-sites"):
        cmd = argv[0]
        rest = argv[1:]
        if rest and not rest[0].startswith("-"):
            argv = ["--" + cmd, rest[0]] + rest[1:]
        else:
            argv = ["--" + cmd] + rest
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--config")
    known, _ = pre.parse_known_args(argv)
    try:
        cfg, cfg_path = load_config(known.config)
    except ConfigError as exc:
        die(str(exc))

    p = build_parser()
    p.set_defaults(
        threads=cfg["threads"], timeout=cfg["timeout"], retries=cfg["retries"],
        delay=cfg["delay"], backend=cfg["backend"], proxy=cfg["proxy"],
        proxy_file=cfg["proxy_file"], control=cfg["control"],
        strict=cfg["strict"], full=cfg["full"],
        correlate=cfg["correlate"], recursive=cfg["recursive"],
        depth=cfg["depth"], max_discovered=cfg["max_discovered"],
        browser=cfg["browser"],
        cookies=cfg["cookies"], headed=cfg["headed"],
        cache_ttl=cfg["cache_ttl"], circuit_breaker=cfg["circuit_breaker"],
        adaptive=cfg["adaptive"], per_host_limit=cfg["per_host_limit"],
        processes=cfg["processes"],
        no_cache=not cfg["cache"], no_color=not cfg["color"],
        no_hyperlinks=not cfg["hyperlinks"], all=cfg["all"],
        verify=cfg["verify"], compact=cfg["compact"], wide=cfg["wide"],
        urls=cfg["urls"], experimental=cfg["experimental"],
        quiet=cfg["quiet"], verbose=cfg["verbose"],
        log_level=cfg["log_level"], log_file=cfg["log_file"],
        sites=cfg["sites"], exclude=cfg["exclude"],
        category=cfg["category"], json=cfg["json"], csv=cfg["csv"],
        jsonl=cfg["jsonl"], deadline=cfg["deadline"],
        cache_path=cfg.get("cache_path"), no_history=not cfg["history"],
        history_path=cfg["history_path"], html=cfg["html"],
        watch=cfg["watch"], interval=cfg["interval"],
        max_runs=cfg["max_runs"], notify_on=cfg["notify_on"],
        webhook=cfg["webhook"], slack_webhook=cfg["slack_webhook"],
        discord_webhook=cfg["discord_webhook"],
        telegram_token=cfg["telegram_token"],
        telegram_chat=cfg["telegram_chat"], no_notify=cfg["no_notify"],
        host=cfg["serve_host"], port=cfg["serve_port"],
        token=cfg["serve_token"], sites_dir=cfg["sites_dir"],
        no_plugins=cfg["no_plugins"],
    )
    args = p.parse_args(argv)
    args.config_path = cfg_path
    if args.strict:
        args.verify = True
        args.control = "all"
    if args.intel or args.graph or args.obsidian or args.maltego:
        args.correlate = True
    if args.sign_key and not (args.manifest or args.intel):
        die("--sign-key requires --manifest or --intel")
    if args.cookies and not args.browser:
        die("--cookies requires --browser")
    if args.recursive and args.watch:
        die("--recursive cannot be combined with --watch")
    args.depth = max(1, min(int(args.depth or 1), 3))
    args.max_discovered = max(1, min(int(args.max_discovered or 10), 50))

    if args.full:
        from .catalog import load_full_catalog
        try:
            added = load_full_catalog()
        except RuntimeError as exc:
            die(str(exc))
        log.info("full catalog: %d sites added (%d total)", added,
                 len(core.SITES))

    args.usernames = list(dict.fromkeys(args.usernames))
    if args.file:
        try:
            with open(args.file, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        args.usernames.append(line)
        except OSError as exc:
            die(f"cannot read {args.file}: {exc}")
        args.usernames = list(dict.fromkeys(args.usernames))

    if not (args.usernames or args.list_sites or args.selftest
            or args.doctor or args.site_health or args.init_config
            or args.clear_cache
            or args.clear_history or args.history is not None
            or args.diff_only or args.test_notify or args.serve
            or args.mcp or args.tui or args.update_sites
            or args.export_sites or args.pack_info
            or args.remove_sites_pack):
        p.print_help()
        raise SystemExit(2)

    for u in args.usernames:
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$", u):
            die(f"invalid username {u!r} (allowed: letters, digits, . _ -)")

    args.threads = max(1, min(args.threads, 64))
    args.timeout = max(1.0, args.timeout)
    args.retries = max(0, min(args.retries, 5))
    args.delay = max(0.0, args.delay)
    if args.explain:
        args.all = True
    if args.diff and args.no_history:
        die("--diff requires scan history (do not combine it with --no-history)")
    if args.diff_only and args.no_history:
        die("--diff-only requires scan history (do not combine it with --no-history)")
    if args.watch:
        if not args.usernames:
            die("--watch requires at least one username")
        if args.no_history:
            die("--watch requires scan history (do not combine it with --no-history)")
        if args.history is not None or args.diff_only:
            die("--watch cannot be combined with --history or --diff-only")
        args.diff = True
    if bool(args.telegram_token) != bool(args.telegram_chat):
        die("--telegram-token and --telegram-chat must be used together")
    if args.serve:
        if args.usernames:
            die("--serve does not take usernames; use the web form")
        if args.watch or args.history is not None or args.diff_only:
            die("--serve cannot be combined with --watch, --history or --diff-only")
    if args.tui:
        if args.usernames:
            die("--tui does not take usernames")
        if (args.serve or args.mcp or args.watch
                or args.history is not None or args.diff_only):
            die("--tui cannot be combined with --serve, --mcp, --watch, "
                "--history or --diff-only")
    pack_actions = [bool(args.update_sites), bool(args.export_sites),
                    bool(args.pack_info), bool(args.remove_sites_pack)]
    if sum(pack_actions) > 1:
        die("choose one site pack action")
    if any(pack_actions) and args.usernames:
        die("site pack commands do not take usernames")
    if args.update_sites and not args.sha256 and not args.allow_unsigned:
        die("--update-sites requires --sha256 (or --allow-unsigned)")
    if args.plugins_only and not args.export_sites:
        die("--plugins-only requires --export-sites")
    if args.dry_run and not (args.update_sites or args.export_sites):
        die("--dry-run requires --update-sites or --export-sites")
    if args.deep and not args.doctor:
        die("--deep requires --doctor")
    if args.mcp:
        if args.usernames:
            die("--mcp does not take usernames")
        if (args.serve or args.watch or args.history is not None
                or args.diff_only):
            die("--mcp cannot be combined with --serve, --watch, --history "
                "or --diff-only")
    args.interval = max(1, int(args.interval))
    args.max_runs = max(0, int(args.max_runs))
    args.deadline = max(0.0, float(args.deadline or 0))
    args.per_host_limit = max(1, min(int(args.per_host_limit or 2), 8))
    args.processes = max(1, min(int(args.processes or 1), 16))
    if args.backend == "httpx" and importlib.util.find_spec("httpx") is None:
        die("--backend httpx requires httpx: pip install 'httpx[http2]'")
    return args


def _setup_logging(args):
    level = getattr(logging, (args.log_level or "WARNING").upper(), logging.WARNING)
    kwargs = {"level": level,
              "format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}
    if args.log_file:
        kwargs["filename"] = args.log_file
    logging.basicConfig(**kwargs)
    log.debug("mentalist %s starting", __version__)
    if args.config_path:
        log.info("config: %s", args.config_path)


def _pick_proxy(args) -> str | None:
    if args.proxy:
        return args.proxy
    if args.proxy_file:
        path = Path(args.proxy_file).expanduser()
        try:
            lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()]
        except OSError as exc:
            die(f"cannot read proxy file {path}: {exc}")
        proxies = [ln for ln in lines if ln and not ln.startswith("#")]
        if not proxies:
            die(f"no proxies found in {path}")
        chosen = secrets.choice(proxies)
        log.info("using proxy from %s", path)
        return chosen
    return None


def _host_of(site: core.Site) -> str:
    try:
        return urllib.parse.urlsplit(site.url.format(u="x")).hostname or site.name
    except (ValueError, KeyError):
        return site.name


def _group_by_host(sites: list[core.Site]) -> list[tuple[str, list[core.Site]]]:
    groups: dict[str, list[core.Site]] = {}
    order: list[str] = []
    for site in sites:
        host = _host_of(site)
        if host not in groups:
            groups[host] = []
            order.append(host)
        groups[host].append(site)
    return [(host, groups[host]) for host in order]


def _host_jobs(sites: list[core.Site], limit: int) -> list[list[core.Site]]:
    jobs: list[list[core.Site]] = []
    for _, group in _group_by_host(sites):
        chunks = min(max(1, limit), len(group))
        if chunks <= 1:
            jobs.append(group)
        else:
            split: list[list[core.Site]] = [[] for _ in range(chunks)]
            for idx, site in enumerate(group):
                split[idx % chunks].append(site)
            jobs.extend(split)
    return jobs


def _scan_one(username: str, site: core.Site, client: core.HybridClient,
              cache: Cache, args) -> core.Result:
    cancel = getattr(args, "cancel_event", None)
    if cancel is not None and cancel.is_set():
        return core.Result(username, site, core.SKIPPED, "cancelled", "low",
                           url=site.url.format(u=username))
    if cache.enabled:
        hit = cache.get(site.name, username)
        if hit is not None:
            return core.Result(
                username, site, hit["status"], hit["evidence"],
                hit["confidence"], url=hit["url"],
                http_status=hit.get("http_status", 0),
                elapsed_ms=0, error=hit.get("error", "") or "", cached=True)
    res = core.scan_one(username, site, client)
    if (cache.enabled and not res.error
            and res.status in (core.FOUND, core.NOT_FOUND, core.SKIPPED)):
        cache.put(site.name, username, {
            "status": res.status, "evidence": res.evidence,
            "confidence": res.confidence, "url": res.url,
            "http_status": res.http_status, "error": res.error,
        })
    return res


def _scan_user_processes(username, groups, cache, args, tty,
                         on_result=None) -> list[core.Result]:
    from .multiproc import scan_groups

    config = {
        "timeout": args.timeout, "retries": args.retries,
        "proxy": args.proxy, "delay": args.delay, "backend": args.backend,
        "circuit_breaker": args.circuit_breaker, "adaptive": args.adaptive,
        "cache_path": args.cache_path, "cache_ttl": args.cache_ttl,
        "no_cache": args.no_cache, "deadline": args.deadline,
    }
    total = sum(len(g) for g in groups)
    results: list[core.Result] = []
    done = 0
    started = time.monotonic()
    try:
        for batch in scan_groups(username, groups, config, args.processes):
            for res in batch:
                results.append(res)
                done += 1
                if on_result is not None:
                    on_result(res)
                if tty and not args.quiet:
                    core._progress(done, total, username, started)
    finally:
        if tty and not args.quiet:
            sys.stderr.write("\r\033[2K")
            sys.stderr.flush()
    return results


def _scan_user(username, sites, client, cache, args, tty,
               on_result=None) -> list[core.Result]:
    processes = int(getattr(args, "processes", 1) or 1)
    if processes > 1:
        groups = [g for _, g in _group_by_host(sites)]
        if len(groups) > 1:
            return _scan_user_processes(username, groups, cache, args, tty,
                                        on_result=on_result)
    results: list[core.Result] = []
    total = len(sites)
    started = time.monotonic()
    cancel = getattr(args, "cancel_event", None)
    deadline = getattr(args, "deadline", 0) or 0
    if cancel is not None:
        cancel.clear()
    timer = None
    if deadline and cancel is not None:
        timer = threading.Timer(deadline, cancel.set)
        timer.daemon = True
        timer.start()
    lock = threading.Lock()
    done = [0]

    def host_work(group: list[core.Site]) -> list[core.Result]:
        out = []
        for site in group:
            if cancel is not None and cancel.is_set():
                res = core.Result(username, site, core.SKIPPED, "cancelled",
                                  "low", url=site.url.format(u=username))
            else:
                try:
                    res = _scan_one(username, site, client, cache, args)
                except Exception as exc:  # noqa: BLE001
                    res = core.Result(username, site, core.ERROR,
                                      f"internal: {exc}", "low",
                                      url=site.url.format(u=username))
            out.append(res)
            with lock:
                done[0] += 1
                if on_result is not None:
                    on_result(res)
                if tty and not args.quiet:
                    core._progress(done[0], total, username, started)
        return out

    limit = max(1, int(getattr(args, "per_host_limit", 2) or 2))
    jobs = _host_jobs(sites, limit)
    try:
        with ThreadPoolExecutor(max_workers=min(args.threads, len(jobs))) as pool:
            futs = [pool.submit(host_work, job) for job in jobs]
            try:
                for fut in as_completed(futs):
                    results.extend(fut.result())
            except KeyboardInterrupt:
                if cancel is not None:
                    cancel.set()
                for fut in futs:
                    fut.cancel()
                raise
    finally:
        if timer is not None:
            timer.cancel()
    if tty and not args.quiet:
        sys.stderr.write("\r\033[2K")
        sys.stderr.flush()
    return results


def _control_probe(results, client, args, cache):
    if args.control == "off":
        return
    targets = [r for r in results if r.status == core.FOUND
               and (args.control == "all" or r.site.confidence != "high")]
    if not targets:
        return
    control_user = "zzq" + secrets.token_hex(4)
    log.info("control probing %d results as %s", len(targets), control_user)
    with ThreadPoolExecutor(max_workers=min(args.threads, len(targets))) as pool:
        futs = {pool.submit(core.scan_one, control_user, r.site, client): r
                for r in targets}
        for fut in as_completed(futs):
            r = futs[fut]
            try:
                control = fut.result()
            except Exception:  # noqa: BLE001
                continue
            if control.status == core.FOUND:
                r.status = core.UNKNOWN
                r.confidence = "low"
                r.verified = False
                r.evidence = (f"control probe matched ({control_user}) "
                              "— possible soft-404")
                cache.delete(r.site.name, r.username)
                log.warning("control probe matched on %s", r.site.name)
            elif control.status == core.NOT_FOUND:
                r.verified = True


def _strict_filter(results, cache):
    """Strict mode: a FOUND that could not be confirmed is not reported."""
    for r in results:
        if r.status == core.FOUND and not r.verified:
            r.status = core.UNKNOWN
            r.confidence = "low"
            r.evidence = ("strict: could not verify with a control user "
                          "and a second request")
            cache.delete(r.site.name, r.username)


def _verify_found(results, client, args, cache):
    found = [r for r in results if r.status == core.FOUND]
    if not found:
        return
    with ThreadPoolExecutor(max_workers=args.threads) as pool:
        list(pool.map(lambda r: core.verify_result(r, client), found))
    for r in found:
        if r.status != core.FOUND:
            cache.delete(r.site.name, r.username)


def _rule_summary(site: core.Site) -> str:
    parts = []
    if site.nf_status != (404, 410):
        parts.append(f"nf_status={site.nf_status}")
    if site.nf_url:
        parts.append(f"nf_url={site.nf_url}")
    if site.nf_body:
        parts.append(f"nf_body={site.nf_body}")
    if site.nf_title:
        parts.append(f"nf_title={site.nf_title}")
    if site.nf_max_len:
        parts.append(f"nf_max_len={site.nf_max_len}")
    if site.found_status != (200,):
        parts.append(f"found_status={site.found_status}")
    if site.found_url:
        parts.append(f"found_url={site.found_url}")
    if site.found_body:
        parts.append(f"found_body={site.found_body}")
    if site.found_title:
        parts.append(f"found_title={site.found_title}")
    if not site.generic_found:
        parts.append("generic_found=False")
    if site.confidence != "high":
        parts.append(f"confidence={site.confidence}")
    if site.third_party:
        parts.append("third_party=True")
    return " ".join(parts) or "generic status rule"


def _print_explain(results, paint: core.Palette):
    print()
    print(paint("  RULE DETAIL", "1"))
    for r in results:
        print()
        head = f"  {r.site.name}  ·  {r.status}"
        print(paint(head, "1;36"))
        print(paint(f"    url:      {r.url}", "2"))
        print(paint(f"    http:     {r.http_status or '-'}  ·  "
                    f"{r.elapsed_ms} ms  ·  {r.confidence}", "2"))
        print(paint(f"    evidence: {r.evidence}", "2"))
        print(paint(f"    rule:     {_rule_summary(r.site)}", "2"))
        if r.cached:
            print(paint("    cached:   yes", "2"))



def _print_history(scans, paint: core.Palette):
    if not scans:
        print(paint("  no stored scans", "2"))
        return
    print()
    print(paint(f"  HISTORY · {len(scans)} scan(s)", "1"))
    print()
    headers = ["ID", "USER", "WHEN", "SITES", "FOUND", "UNKNOWN", "ERROR"]
    rows = []
    for scan in scans:
        when = time.strftime("%Y-%m-%d %H:%M",
                             time.localtime(scan["finished_at"]))
        rows.append([
            core.Cell(str(scan["id"]), "2"),
            core.Cell(scan["username"], "1"),
            core.Cell(when),
            core.Cell(str(scan["site_count"]), "2"),
            core.Cell(str(scan["found"]), "32;1"),
            core.Cell(str(scan["unknown"]), "33"),
            core.Cell(str(scan["error"]), "35"),
        ])
    widths = [6, max(6, max(len(s["username"]) for s in scans)),
              19, 7, 7, 9, 7]
    for line in core._render_table(headers, rows, widths, paint):
        print(line)


def _print_diff(diff: dict, paint: core.Palette):
    prev = diff["prev"]
    when = time.strftime("%Y-%m-%d %H:%M",
                         time.localtime(prev["finished_at"]))
    print()
    print(paint(f"  CHANGES · since scan #{prev['id']} ({when})", "1;36"))
    added = diff["added"]
    removed = diff["removed"]
    changed = diff["changed"]
    if not (added or removed or changed):
        print(paint("  no changes", "2"))
        return
    for item in added:
        print("  " + paint("+ NEW    ", "32;1")
              + f"{item['site']:<22} " + paint(item["url"], "36;4"))
    for item in removed:
        print("  " + paint("- LOST   ", "31;1")
              + f"{item['site']:<22} " + paint(item["url"], "2"))
    for item in changed:
        print("  " + paint("~ CHANGE ", "33;1")
              + f"{item['site']:<22} "
              + paint(f"{item['prev_status']} → {item['status']}", "2"))


def _rows_to_results(scan: dict, rows: dict) -> list[core.Result]:
    out = []
    for site_name, row in rows.items():
        site = core.SITE_BY_NAME.get(site_name.lower())
        if site is None:
            site = core.Site(name=site_name, url="")
        out.append(core.Result(
            scan["username"], site, row["status"], row.get("evidence", ""),
            row.get("confidence") or "low", url=row.get("url", ""),
            http_status=row.get("http_status") or 0,
            elapsed_ms=row.get("elapsed_ms") or 0,
            cached=bool(row.get("cached"))))
    return out


def _html_path(base: str, username: str, many: bool) -> Path:
    path = Path(base).expanduser()
    if not many:
        return path
    return path.with_name(f"{path.stem}-{username}{path.suffix or '.html'}")



def _build_notifier(args):
    if args.no_notify:
        return None
    notifier = Notifier(
        webhook=args.webhook, slack=args.slack_webhook,
        discord=args.discord_webhook,
        telegram_token=args.telegram_token,
        telegram_chat=args.telegram_chat)
    return notifier if notifier.enabled else None


def _export_path(path: str, username: str, many: bool) -> Path:
    target = Path(path).expanduser()
    if many:
        target = target.with_name(f"{target.stem}-{username}{target.suffix}")
    return target


def _write_intel(args, username, results, metas, correlations, elapsed, paint):
    from . import intel
    if not (args.intel or args.graph or args.obsidian or args.maltego
            or args.manifest or args.sign_key):
        return
    data = intel.CaseData(
        username=username, results=results, metas=metas,
        correlations=correlations, case=args.case or "",
        note=args.note or "", elapsed=elapsed, strict=args.strict)
    many = len(args.usernames) > 1
    written = []
    if args.intel:
        written += intel.write_bundle(args.intel, data)
    if args.graph:
        written.append(intel.write_graph(
            _export_path(args.graph, username, many), data))
    if args.obsidian:
        written.append(intel.write_obsidian(
            _export_path(args.obsidian, username, many), data))
    if args.maltego:
        written += list(intel.write_maltego(
            _export_path(args.maltego, username, many), data))
    evidence = None
    if args.manifest:
        evidence, _ = core.write_evidence_manifest(
            str(_export_path(args.manifest, username, many)),
            username, results, elapsed, quiet=True)
        written.append(Path(evidence))
    if args.intel:
        evidence = Path(args.intel).expanduser() / (
            f"{''.join(c if c.isalnum() or c in '-_.' else '-' for c in username)}"
            "-evidence.json")
    if args.sign_key and evidence and evidence.is_file():
        try:
            signature = core.sign_manifest(str(evidence), args.sign_key)
        except RuntimeError as exc:
            die(str(exc))
        written.append(Path(signature))
    if written and not args.quiet:
        print(paint("\n  Exports:", "1;36"))
        for path in written:
            print(paint(f"    {path}", "2"))


def _process_user(username, sites, client, cache, history, args, paint, tty,
                  on_result=None):
    user_start = time.monotonic()
    started_epoch = time.time()
    prev = (history.previous_scan(username)
            if args.diff and history.enabled else None)
    results = _scan_user(username, sites, client, cache, args, tty,
                         on_result=on_result)
    _control_probe(results, client, args, cache)
    if args.verify:
        _verify_found(results, client, args, cache)
    if args.strict:
        _strict_filter(results, cache)
    metas, correlations = [], []
    need_metas = (args.correlate or getattr(args, "recursive", False)
                  or args.intel or args.graph or args.obsidian
                  or args.maltego or args.manifest)
    if need_metas and any(r.status == core.FOUND for r in results):
        from . import correlate
        metas = correlate.collect_metadata(client, results, args.threads)
        correlations = correlate.correlate_profiles(metas)
    ordered = sorted(results, key=lambda r: sites.index(r.site))

    scan_id = None
    if history.enabled:
        scan_id = history.save_scan(username, ordered, started_epoch,
                                    time.time(), __version__)
    if args.case:
        from . import cases
        try:
            cases.attach_scan(args.case, username, scan_id, len(ordered),
                              sum(1 for r in ordered
                                  if r.status == core.FOUND))
        except Exception as exc:  # noqa: BLE001
            log.warning("case update failed: %s", exc)
    diff = None
    first_scan = bool(args.diff and prev is None)
    if args.diff and prev is not None and scan_id:
        curr = history.get_scan(scan_id)
        if curr is not None:
            diff = diff_scans(prev, curr)

    if args.quiet:
        for r in ordered:
            if r.status == core.FOUND:
                print(f"{username}\t{r.site.name}\t{r.url}")
    else:
        core.print_user_block(username, ordered, args, paint)
        if correlations:
            from . import correlate
            print(paint("\n  Possible account links (not identity proof)", "1;36"))
            print(correlate.render_correlations(correlations))
        if diff is not None:
            _print_diff(diff, paint)
        elif first_scan:
            print(paint("  first stored scan; no diff yet", "2"))
        if args.explain:
            _print_explain(ordered, paint)

    _write_intel(args, username, ordered, metas, correlations,
                 time.monotonic() - user_start, paint)

    if args.html:
        path = _html_path(args.html, username, len(args.usernames) > 1)
        report.write_html(path, username, ordered,
                          time.monotonic() - user_start,
                          __version__, diff)
        if not args.quiet:
            print(paint(f"  HTML → {path}", "2"))
    return (ordered, diff, time.monotonic() - user_start,
            prev is not None, metas)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] == "case":
        from . import cases
        return cases.main(argv[1:])
    args = parse_args(argv)
    args.cancel_event = threading.Event()
    _setup_logging(args)

    color = (not args.no_color and sys.stdout.isatty()
             and os.environ.get("NO_COLOR") is None)
    hyper = (sys.stdout.isatty() and not args.no_hyperlinks
             and os.environ.get("TERM", "dumb") != "dumb")
    core._COLOR_ENABLED = color
    core._HYPER_ENABLED = hyper
    paint = core.Palette(color)

    if args.init_config:
        try:
            path = write_example(Path(args.init_config), force=args.force)
        except ConfigError as exc:
            die(str(exc))
        print(f"mentalist: wrote {path}")
        return 0

    if not args.no_plugins:
        from .plugins import PluginError, load_plugins
        try:
            added = load_plugins(args.sites_dir)
        except PluginError as exc:
            if (args.doctor or args.pack_info or args.remove_sites_pack
                    or args.update_sites):
                log.warning("plugin load failed: %s", exc)
                added = []
            else:
                die(str(exc))
        if added:
            log.info("loaded plugin site(s): %s", ", ".join(added))
    else:
        added = []
    args.plugins_loaded = added

    if (args.update_sites or args.export_sites or args.pack_info
            or args.remove_sites_pack):
        from . import packs
        dest = args.sites_dest or args.sites_dir or packs.pack_dir()
        if args.pack_info:
            info = packs.read_info(dest)
            if info is None:
                print(paint("  no remote site pack installed", "2"))
            else:
                print(paint("  site pack", "1;36"))
                print(f"  name:    {info.get('name') or '-'}")
                print(f"  version: {info.get('version') or '-'}")
                print(f"  sites:   {info.get('sites') or 0}")
                print(f"  url:     {info.get('url') or '-'}")
                print(f"  sha256:  {info.get('sha256') or '-'}")
                when = info.get("installed_at")
                if when:
                    print(f"  installed: "
                          f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(when))}")
            return 0
        if args.remove_sites_pack:
            removed = packs.remove_pack(dest)
            print(paint(f"mentalist: {'removed' if removed else 'no'} site pack",
                        "2"))
            return 0
        if args.update_sites:
            if args.allow_unsigned and not args.sha256:
                print("mentalist: warning: installing an unsigned pack",
                      file=sys.stderr)
            try:
                sites, path, _ = packs.update_from_url(
                    args.update_sites, dest, args.sha256,
                    args.allow_unsigned, args.dry_run)
            except packs.PackError as exc:
                die(str(exc))
            verb = "validated" if args.dry_run else "installed"
            print(paint(f"mentalist: {verb} {len(sites)} site(s)"
                        + ("" if args.dry_run else f" → {path}"), "2"))
            return 0
        if args.export_sites:
            try:
                path, count = packs.export_file(
                    args.export_sites, name=args.pack_name,
                    plugins_only=args.plugins_only, dry_run=args.dry_run)
            except packs.PackError as exc:
                die(str(exc))
            suffix = " (dry run)" if args.dry_run else f" → {path}"
            print(paint(f"mentalist: exported {count} site(s){suffix}", "2"))
            return 0

    if args.doctor:
        args.proxy = _pick_proxy(args)
        args.cache_path = args.cache_path or str(cache_path())
        return run_doctor(args, paint)

    if args.site_health:
        return core.cmd_site_health(args, paint)
    if args.list_sites:
        core.cmd_list_sites(args, paint)
        return 0

    if args.selftest:
        args.proxy = _pick_proxy(args)
        return core.cmd_selftest(args, paint)

    notifier = _build_notifier(args)
    if args.test_notify:
        if notifier is None:
            die("no notification channel configured "
                "(use --slack-webhook, --discord-webhook, --webhook or Telegram)")
        results = notifier.send(notifier.test_message())
        for name, ok, detail in results:
            print("  " + paint(f"{name}: {'ok' if ok else 'failed'} ({detail})",
                               "32;1" if ok else "31;1"))
        return 0 if all(ok for _, ok, _ in results) else 1

    args.proxy = _pick_proxy(args)
    if args.tui:
        from .tui import run_tui
        return run_tui(args)
    if args.mcp:
        from .mcp import run_mcp
        return run_mcp(args)
    if args.serve:
        from .server import run_server
        return run_server(args, paint)

    try:
        client = core.HybridClient(
            timeout=args.timeout, retries=args.retries, proxy=args.proxy,
            min_host_interval=args.delay, backend=args.backend,
            circuit_enabled=args.circuit_breaker, adaptive=args.adaptive,
            browser=args.browser, cookies=args.cookies, headed=args.headed)
    except RuntimeError as exc:
        die(str(exc))

    cache = Cache(path=args.cache_path, ttl=args.cache_ttl,
                  enabled=(not args.no_cache) or args.clear_cache)
    if args.clear_cache:
        removed = cache.clear()
        print(paint(f"mentalist: cleared {removed} cache entries", "2"))
        if args.no_cache:
            cache.enabled = False
        if not args.usernames:
            cache.close()
            return 0
    if args.verbose and cache.enabled:
        entries, size = cache.stats()
        log.info("cache: %d entries, %.1f KB", entries, size / 1024.0)

    history = History(path=args.history_path, enabled=not args.no_history)
    if args.clear_history:
        removed = history.clear()
        print(paint(f"mentalist: cleared {removed} scan(s) from history", "2"))
        if not args.usernames and args.history is None and not args.diff_only:
            history.close()
            cache.close()
            return 0
    if args.history is not None:
        user = None if args.history == "*" else args.history
        _print_history(history.list_scans(user, limit=30), paint)
        history.close()
        cache.close()
        return 0
    if args.diff_only:
        pair = history.latest_two(args.diff_only)
        if pair is None:
            die(f"need at least two stored scans for {args.diff_only!r}")
        diff = diff_scans(*pair)
        _print_diff(diff, paint)
        if args.html:
            scan, rows = pair[1]
            results = _rows_to_results(scan, rows)
            path = _html_path(args.html, args.diff_only, False)
            report.write_html(path, args.diff_only, results, 0.0,
                              __version__, diff)
            print(paint(f"  HTML → {path}", "2"))
        history.close()
        cache.close()
        return 0

    try:
        jsonl_writer = core.JsonlWriter(args.jsonl) if args.jsonl else None
    except OSError as exc:
        die(f"cannot write --jsonl {args.jsonl}: {exc}")
    on_result = jsonl_writer.write if jsonl_writer is not None else None

    sites = core.select_sites(args)
    tty = sys.stderr.isatty()
    start = time.monotonic()
    all_results: list[core.Result] = []
    if not args.quiet:
        stamp = time.strftime("%Y-%m-%d %H:%M")
        print(paint(f"  mentalist {__version__}", "1;36")
              + paint(f"  ·  {len(sites)} sites  ·  {stamp}", "2"))
        if notifier is not None:
            print(paint(f"  notifications: {', '.join(notifier.names())}", "2"))

    if args.watch:
        cycle = 0
        try:
            while True:
                cycle += 1
                cycle_start = time.monotonic()
                if not args.quiet:
                    print()
                    print(paint(f"  watch · cycle {cycle} · "
                                f"{time.strftime('%Y-%m-%d %H:%M:%S')}", "1;36"))
                cycle_results: list[core.Result] = []
                for username in args.usernames:
                    ordered, diff, _, had_prev, _ = _process_user(
                        username, sites, client, cache, history, args, paint,
                        tty, on_result=on_result)
                    cycle_results.extend(ordered)
                    found = sum(1 for r in ordered if r.status == core.FOUND)
                    if (notifier is not None
                            and should_notify(args.notify_on, diff, found,
                                              not had_prev)):
                        text = build_message(
                            username, diff, ordered, len(sites),
                            time.strftime("%Y-%m-%d %H:%M"))
                        for name, ok, detail in notifier.send(text):
                            if not args.quiet:
                                print("  " + paint(
                                    f"notify {name}: "
                                    f"{'ok' if ok else 'failed'} ({detail})",
                                    "2" if ok else "33"))
                if not args.quiet:
                    label = (f"{args.processes} processes"
                             if args.processes > 1
                             else f"{args.threads} threads")
                    core.print_summary(cycle_results,
                                       time.monotonic() - cycle_start,
                                       len(sites), args.threads, paint,
                                       workers_label=label)
                    if args.urls:
                        core.print_found_urls(cycle_results, paint)
                    core.print_credit(paint)
                if args.json:
                    core.write_json(args.json, cycle_results,
                                    time.monotonic() - cycle_start,
                                    quiet=args.quiet)
                if args.csv:
                    core.write_csv(args.csv, cycle_results, quiet=args.quiet)
                if args.max_runs and cycle >= args.max_runs:
                    break
                time.sleep(args.interval)
        except KeyboardInterrupt:
            args.cancel_event.set()
            if not args.quiet:
                print(paint("\n  watch stopped", "2"))
        if jsonl_writer is not None:
            jsonl_writer.close()
        history.close()
        cache.close()
        client.close()
        return 0

    discovered = []
    seen_users = {u.lower() for u in args.usernames}
    queue = [(u, 0, []) for u in args.usernames]
    try:
        while queue:
            username, depth, sources = queue.pop(0)
            if sources and not args.quiet:
                print(paint(f"\n  discovered: {username}  ← "
                            f"{', '.join(sources)}", "2"))
            ordered, diff, _, had_prev, metas = _process_user(
                username, sites, client, cache, history, args, paint, tty,
                on_result=on_result)
            all_results.extend(ordered)
            found = sum(1 for r in ordered if r.status == core.FOUND)
            if (notifier is not None
                    and should_notify(args.notify_on, diff, found,
                                      not had_prev)):
                text = build_message(username, diff, ordered, len(sites),
                                     time.strftime("%Y-%m-%d %H:%M"))
                for name, ok, detail in notifier.send(text):
                    if not args.quiet:
                        print("  " + paint(
                            f"notify {name}: "
                            f"{'ok' if ok else 'failed'} ({detail})",
                            "2" if ok else "33"))
            if (args.recursive and depth < args.depth and metas
                    and len(discovered) < args.max_discovered):
                from . import discover
                remaining = args.max_discovered - len(discovered)
                candidates = discover.extract_candidates(
                    metas, username, seen_users, limit=remaining)
                for candidate in candidates:
                    seen_users.add(candidate.username.lower())
                    queue.append((candidate.username, depth + 1,
                                  candidate.sources))
                    discovered.append({
                        "username": candidate.username,
                        "sources": candidate.sources,
                        "depth": depth + 1,
                        "from": username,
                    })
                if candidates and not args.quiet:
                    for candidate in candidates:
                        print(paint(f"  + @{candidate.username}  ← "
                                    f"{', '.join(candidate.sources)}", "36"))
    except KeyboardInterrupt:
        args.cancel_event.set()
        if jsonl_writer is not None:
            jsonl_writer.close()
        history.close()
        cache.close()
        client.close()
        if not args.quiet:
            print(paint("\n  interrupted", "2"))
        return 130

    elapsed = time.monotonic() - start
    if args.discovery_json:
        path = Path(args.discovery_json).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "tool": "mentalist",
            "roots": args.usernames,
            "discovered": discovered,
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        if not args.quiet:
            print(paint(f"  discovery JSON → {path}", "2"))
    if not args.quiet:
        label = (f"{args.processes} processes" if args.processes > 1
                 else f"{args.threads} threads")
        core.print_summary(all_results, elapsed, len(sites), args.threads,
                           paint, workers_label=label)
        if args.urls:
            core.print_found_urls(all_results, paint)
        core.print_credit(paint)
    if args.json:
        core.write_json(args.json, all_results, elapsed, quiet=args.quiet)
    if args.csv:
        core.write_csv(args.csv, all_results, quiet=args.quiet)
    if jsonl_writer is not None:
        jsonl_writer.close()
    history.close()
    cache.close()
    client.close()
    return 0 if any(r.status == core.FOUND for r in all_results) else 1
