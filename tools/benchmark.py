"""Benchmark Mentalist, Sherlock and Maigret against a ground-truth file.

Truth format::

    {
      "username": ["github.com", "x.com", "youtube.com"],
      ...
    }

Hostnames are compared after normalisation (``www.`` stripped and X/Twitter
aliases folded). Metrics:

- precision = TP / reported
- recall    = TP / truth
- FP rate   = FP / reported  (share of reported results that are false)

This is a maintainer tool, not a runtime dependency.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHERLOCK_FOUND = re.compile(r"^\[\+\]\s+[^:]+:\s+(\S+)", re.M)


def host_of(url: str) -> str:
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
    host = host.removeprefix("www.")
    if host in {"x.com", "mobile.twitter.com"}:
        host = "twitter.com"
    if host == "youtu.be":
        host = "youtube.com"
    if host == "independent.academia.edu" or host.endswith(".academia.edu"):
        host = "academia.edu"
    return host


def truth_hosts(values: list[str]) -> set[str]:
    out = set()
    for value in values:
        value = value if "://" in value else "https://" + value
        host = host_of(value)
        if host:
            out.add(host)
    return out


def run(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str, float]:
    started = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                              timeout=timeout)
        return proc.returncode, proc.stdout + proc.stderr, time.monotonic() - started
    except subprocess.TimeoutExpired:
        return 124, "timeout", time.monotonic() - started


def mentalist(user: str, workdir: Path, timeout: int) -> tuple[set[str], float]:
    out = workdir / f"mentalist-{user}.json"
    code, log, elapsed = run(
        [sys.executable, "-m", "mentalist", user, "--json", str(out),
         "--no-cache", "--quiet"], ROOT, timeout)
    if not out.is_file():
        return set(), elapsed
    payload = json.loads(out.read_text(encoding="utf-8"))
    return {host_of(r["url"]) for r in payload["results"]
            if r["status"] == "FOUND" and r.get("url")}, elapsed


def sherlock(user: str, workdir: Path, timeout: int) -> tuple[set[str], float]:
    code, log, elapsed = run(
        ["sherlock", user, "--print-found", "--no-color",
         f"--timeout={timeout // 10 or 1}"], workdir, timeout)
    return {host_of(u) for u in SHERLOCK_FOUND.findall(log)}, elapsed


def maigret(user: str, workdir: Path, timeout: int) -> tuple[set[str], float]:
    folder = workdir / f"maigret-{user}"
    folder.mkdir(exist_ok=True)
    code, log, elapsed = run(
        ["maigret", user, "-J", "ndjson", "-fo", str(folder),
         "--no-color", "--no-progressbar", "--no-recursion",
         "--no-extracting", "--no-autoupdate",
         f"--timeout={max(5, timeout // 20)}"], ROOT, timeout)
    found = set()
    report = folder / f"report_{user}_ndjson.json"
    if report.is_file():
        for line in report.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if (row.get("status") or {}).get("status") == "Claimed":
                found.add(host_of(row.get("url_user") or ""))
    return found, elapsed


TOOLS = {"mentalist": mentalist, "sherlock": sherlock, "maigret": maigret}


def metrics(found: set[str], truth: set[str]) -> dict:
    tp = len(found & truth)
    fp = len(found - truth)
    fn = len(truth - found)
    reported = len(found)
    return {
        "reported": reported,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(tp / reported, 3) if reported else 0.0,
        "recall": round(tp / len(truth), 3) if truth else 0.0,
        "fp_rate": round(fp / reported, 3) if reported else 0.0,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--truth", default="benchmark/truth.json")
    parser.add_argument("--usernames", nargs="*",
                        help="default: every username in the truth file")
    parser.add_argument("--tools", nargs="*", default=sorted(TOOLS),
                        choices=sorted(TOOLS))
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--json", default="/tmp/benchmark.json")
    parser.add_argument("--markdown", default="/tmp/benchmark.md")
    args = parser.parse_args(argv)

    truth = json.loads(Path(args.truth).read_text(encoding="utf-8"))
    usernames = args.usernames or list(truth)
    rows = []
    with tempfile.TemporaryDirectory(prefix="mentalist-bench-") as tmp:
        workdir = Path(tmp)
        for username in usernames:
            expected = truth_hosts(truth.get(username, []))
            for tool in args.tools:
                found, elapsed = TOOLS[tool](username, workdir, args.timeout)
                result = metrics(found, expected)
                result.update(username=username, tool=tool,
                               elapsed=round(elapsed, 1),
                               found=sorted(found),
                               missing=sorted(expected - found),
                               extra=sorted(found - expected))
                rows.append(result)
                print(f"{username:16} {tool:10} "
                      f"TP={result['tp']:<3} FP={result['fp']:<3} "
                      f"FN={result['fn']:<3} P={result['precision']:.2f} "
                      f"R={result['recall']:.2f} "
                      f"FPR={result['fp_rate']:.2f} {elapsed:.1f}s")

    Path(args.json).write_text(json.dumps(rows, indent=2), encoding="utf-8")
    header = ("| username | tool | TP | FP | FN | precision | recall | "
              "FP rate | time |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    lines = [header]
    for row in rows:
        lines.append(
            f"| {row['username']} | {row['tool']} | {row['tp']} | {row['fp']} | "
            f"{row['fn']} | {row['precision']:.2f} | {row['recall']:.2f} | "
            f"{row['fp_rate']:.2f} | {row['elapsed']:.1f}s |")
    Path(args.markdown).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nwrote {args.json} and {args.markdown}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
