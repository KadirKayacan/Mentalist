"""Validate generated extended-site rules against the real engine."""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mentalist import core  # noqa: E402

SECOND_MISSING = "zzq8nope6t1"


def check(client, site: core.Site, username: str, expected: str) -> dict:
    result = core.scan_one(username, site, client)
    return {
        "site": site.name,
        "username": username,
        "expected": expected,
        "got": result.status,
        "evidence": result.evidence,
        "http": result.http_status,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--report", default="/tmp/extended-validation.json")
    parser.add_argument("--only", help="comma-separated site names")
    args = parser.parse_args(argv)

    sites = [s for s in core.SITES
             if s.note.startswith("extended catalog")]
    if args.only:
        wanted = {x.strip().lower() for x in args.only.split(",")}
        sites = [s for s in sites if s.name.lower() in wanted]
    client = core.HybridClient(timeout=10.0, retries=1,
                               min_host_interval=0.20,
                               circuit_enabled=False, adaptive=False)
    tasks = []
    for site in sites:
        if site.test_found:
            tasks.append((site, site.test_found, core.FOUND))
        tasks.append((site, site.test_missing or SECOND_MISSING, core.NOT_FOUND))
        tasks.append((site, SECOND_MISSING, core.NOT_FOUND))

    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(check, client, *task): task for task in tasks}
        for idx, fut in enumerate(as_completed(futures), 1):
            try:
                results.append(fut.result())
            except Exception as exc:  # noqa: BLE001
                site = futures[fut][0]
                results.append({"site": site.name, "got": "EXC",
                                "evidence": str(exc)})
            if idx % 50 == 0:
                print(f"  {idx}/{len(tasks)} checks")
    client.close()

    failures = [r for r in results if r.get("got") != r.get("expected")]
    by_site = {}
    for item in failures:
        by_site.setdefault(item["site"], []).append(item)
    print(f"checked {len(sites)} sites, {len(failures)} failed checks, "
          f"{len(by_site)} sites with failures")
    for name, items in sorted(by_site.items()):
        detail = "; ".join(f"{x.get('username')}: {x.get('got')} "
                           f"({x.get('evidence')})" for x in items)
        print(f"  {name}: {detail}")
    Path(args.report).write_text(json.dumps(
        {"sites": len(sites), "results": results, "failures": failures},
        indent=2), encoding="utf-8")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
