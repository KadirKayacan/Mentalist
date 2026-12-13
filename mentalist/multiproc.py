"""Multi-process scanning.

Sites are grouped by hostname and whole host groups are distributed across
worker processes, so a host is never hit by two processes at once. Results are
returned to the parent process, which owns history, control probes, verification
and output. Workers use their own HTTP client and cache connection.
"""

from __future__ import annotations

import multiprocessing as mp
import time

from . import core
from .cache import Cache

_CLIENT = None
_CACHE = None
_DEADLINE_AT: float | None = None


def _init(config: dict):
    global _CLIENT, _CACHE, _DEADLINE_AT
    _CLIENT = core.HybridClient(
        timeout=float(config.get("timeout", 12)),
        retries=int(config.get("retries", 1)),
        proxy=config.get("proxy"),
        min_host_interval=float(config.get("delay", 0.3)),
        backend=config.get("backend", "auto"),
        circuit_enabled=bool(config.get("circuit_breaker", True)),
        adaptive=bool(config.get("adaptive", True)))
    _CACHE = Cache(path=config.get("cache_path"),
                   ttl=int(config.get("cache_ttl", 21600)),
                   enabled=not bool(config.get("no_cache", False)))
    deadline = float(config.get("deadline", 0) or 0)
    _DEADLINE_AT = time.monotonic() + deadline if deadline else None


def _scan_site(username: str, site: core.Site) -> core.Result:
    if _DEADLINE_AT is not None and time.monotonic() >= _DEADLINE_AT:
        return core.Result(username, site, core.SKIPPED, "deadline exceeded",
                           "low", url=site.url.format(u=username))
    if _CACHE is not None and _CACHE.enabled:
        hit = _CACHE.get(site.name, username)
        if hit is not None:
            return core.Result(
                username, site, hit["status"], hit["evidence"],
                hit["confidence"], url=hit["url"],
                http_status=hit.get("http_status", 0),
                elapsed_ms=0, error=hit.get("error", "") or "", cached=True)
    try:
        res = core.scan_one(username, site, _CLIENT)
    except Exception as exc:  # noqa: BLE001
        res = core.Result(username, site, core.ERROR,
                          f"worker: {exc}", "low",
                          url=site.url.format(u=username))
    if (_CACHE is not None and not res.error
            and res.status in (core.FOUND, core.NOT_FOUND, core.SKIPPED)):
        _CACHE.put(site.name, username, {
            "status": res.status, "evidence": res.evidence,
            "confidence": res.confidence, "url": res.url,
            "http_status": res.http_status, "error": res.error,
        })
    return res


def _scan_host(task) -> list[core.Result]:
    username, group = task
    return [_scan_site(username, site) for site in group]


def _context():
    methods = mp.get_all_start_methods()
    # forkserver/spawn avoid forking a potentially multi-threaded parent.
    for method in ("forkserver", "spawn"):
        if method in methods:
            return mp.get_context(method)
    return mp.get_context("fork")


def scan_groups(username: str, groups: list[list[core.Site]], config: dict,
                processes: int):
    """Yield batches of results as host groups complete."""
    workers = max(1, min(int(processes), len(groups)))
    context = _context()
    pool = context.Pool(processes=workers, initializer=_init,
                        initargs=(config,))
    try:
        tasks = [(username, group) for group in groups]
        for batch in pool.imap_unordered(_scan_host, tasks, chunksize=1):
            yield batch
    except BaseException:
        pool.terminate()
        pool.join()
        raise
    else:
        pool.close()
        pool.join()
