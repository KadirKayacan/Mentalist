"""Local scan history and scan-to-scan diffing."""

from __future__ import annotations

import os
import sqlite3
import threading
from pathlib import Path

from . import core

STATUSES = (core.FOUND, core.NOT_FOUND, core.UNKNOWN, core.ERROR, core.SKIPPED)


def _lock_down(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def history_path() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "mentalist" / "history.db"


class History:
    def __init__(self, path: str | Path | None = None, enabled: bool = True):
        self.enabled = enabled
        self._lock = threading.Lock()
        self.path = Path(path).expanduser() if path else history_path()
        self.conn: sqlite3.Connection | None = None
        if not enabled:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            _lock_down(self.path.parent, 0o700)
            self.conn = sqlite3.connect(str(self.path), check_same_thread=False,
                                        timeout=10)
            _lock_down(self.path, 0o600)
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS scans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    started_at REAL NOT NULL,
                    finished_at REAL NOT NULL,
                    site_count INTEGER NOT NULL,
                    found INTEGER NOT NULL,
                    not_found INTEGER NOT NULL,
                    unknown INTEGER NOT NULL,
                    error INTEGER NOT NULL,
                    skipped INTEGER NOT NULL,
                    tool_version TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_scans_user
                    ON scans(username, id DESC);
                CREATE TABLE IF NOT EXISTS results (
                    scan_id INTEGER NOT NULL
                        REFERENCES scans(id) ON DELETE CASCADE,
                    site TEXT NOT NULL,
                    status TEXT NOT NULL,
                    url TEXT,
                    evidence TEXT,
                    confidence TEXT,
                    http_status INTEGER,
                    elapsed_ms INTEGER,
                    cached INTEGER,
                    PRIMARY KEY (scan_id, site)
                );
                """
            )
            self.conn.commit()
        except (OSError, sqlite3.Error):
            self.enabled = False
            self.conn = None

    # -- writing -----------------------------------------------------------
    def save_scan(self, username: str, results: list[core.Result],
                  started: float, finished: float,
                  version: str) -> int | None:
        if not self.enabled or self.conn is None:
            return None
        counts = {s: 0 for s in STATUSES}
        for r in results:
            counts[r.status] = counts.get(r.status, 0) + 1
        rows = [(r.site.name, r.status, r.url, r.evidence, r.confidence,
                 r.http_status, r.elapsed_ms, int(r.cached)) for r in results]
        with self._lock:
            try:
                cur = self.conn.execute(
                    "INSERT INTO scans (username, started_at, finished_at, "
                    "site_count, found, not_found, unknown, error, skipped, "
                    "tool_version) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (username, started, finished, len(results),
                     counts[core.FOUND], counts[core.NOT_FOUND],
                     counts[core.UNKNOWN], counts[core.ERROR],
                     counts[core.SKIPPED], version))
                scan_id = int(cur.lastrowid or 0)
                self.conn.executemany(
                    "INSERT OR REPLACE INTO results (scan_id, site, status, url, "
                    "evidence, confidence, http_status, elapsed_ms, cached) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    [(scan_id, *row) for row in rows])
                self.conn.commit()
                return scan_id
            except sqlite3.Error:
                self.conn.rollback()
                return None

    # -- reading -----------------------------------------------------------
    def list_scans(self, username: str | None = None,
                   limit: int = 20) -> list[dict]:
        if not self.enabled or self.conn is None:
            return []
        sql = ("SELECT id, username, started_at, finished_at, site_count, "
               "found, not_found, unknown, error, skipped, tool_version "
               "FROM scans ")
        args: list = []
        if username:
            sql += "WHERE username = ? "
            args.append(username)
        sql += "ORDER BY id DESC LIMIT ?"
        args.append(max(1, int(limit)))
        with self._lock:
            try:
                rows = self.conn.execute(sql, args).fetchall()
            except sqlite3.Error:
                return []
        keys = ("id", "username", "started_at", "finished_at", "site_count",
                "found", "not_found", "unknown", "error", "skipped",
                "tool_version")
        return [dict(zip(keys, row)) for row in rows]

    def get_scan(self, scan_id: int) -> tuple[dict, dict[str, dict]] | None:
        if not self.enabled or self.conn is None:
            return None
        with self._lock:
            try:
                row = self.conn.execute(
                    "SELECT id, username, started_at, finished_at, site_count, "
                    "found, not_found, unknown, error, skipped, tool_version "
                    "FROM scans WHERE id = ?", (scan_id,)).fetchone()
                if row is None:
                    return None
                rrows = self.conn.execute(
                    "SELECT site, status, url, evidence, confidence, "
                    "http_status, elapsed_ms, cached FROM results "
                    "WHERE scan_id = ?", (scan_id,)).fetchall()
            except sqlite3.Error:
                return None
        keys = ("id", "username", "started_at", "finished_at", "site_count",
                "found", "not_found", "unknown", "error", "skipped",
                "tool_version")
        scan = dict(zip(keys, row))
        rkeys = ("site", "status", "url", "evidence", "confidence",
                 "http_status", "elapsed_ms", "cached")
        results = {rr[0]: dict(zip(rkeys, rr)) for rr in rrows}
        return scan, results

    def previous_scan(self, username: str,
                      before_id: int | None = None) -> tuple[dict, dict] | None:
        if not self.enabled or self.conn is None:
            return None
        sql = "SELECT id FROM scans WHERE username = ?"
        args: list = [username]
        if before_id is not None:
            sql += " AND id < ?"
            args.append(before_id)
        sql += " ORDER BY id DESC LIMIT 1"
        with self._lock:
            try:
                row = self.conn.execute(sql, args).fetchone()
            except sqlite3.Error:
                return None
        return self.get_scan(int(row[0])) if row else None

    def latest_two(self, username: str) -> tuple[tuple[dict, dict],
                                                 tuple[dict, dict]] | None:
        scans = self.list_scans(username, limit=2)
        if len(scans) < 2:
            return None
        older = self.get_scan(scans[1]["id"])
        newer = self.get_scan(scans[0]["id"])
        if older is None or newer is None:
            return None
        return older, newer

    def clear(self) -> int:
        if self.conn is None:
            return 0
        with self._lock:
            try:
                cur = self.conn.execute("DELETE FROM scans")
                self.conn.commit()
                return cur.rowcount if cur.rowcount >= 0 else 0
            except sqlite3.Error:
                return 0

    def stats(self) -> tuple[int, int]:
        if self.conn is None:
            return 0, 0
        with self._lock:
            try:
                n = self.conn.execute("SELECT COUNT(*) FROM scans").fetchone()[0]
            except sqlite3.Error:
                n = 0
        try:
            size = self.path.stat().st_size
        except OSError:
            size = 0
        return int(n), int(size)

    def close(self):
        if self.conn is not None:
            with self._lock:
                try:
                    self.conn.close()
                except sqlite3.Error:
                    pass
                self.conn = None


def diff_scans(older: tuple[dict, dict], newer: tuple[dict, dict]) -> dict:
    prev_scan, prev = older
    curr_scan, curr = newer
    added, removed, changed = [], [], []
    for site, row in curr.items():
        p = prev.get(site)
        if row["status"] == core.FOUND and (p is None or p["status"] != core.FOUND):
            added.append({"site": site, "url": row.get("url", ""),
                          "status": row["status"],
                          "prev_status": p["status"] if p else None})
        elif (p is not None and p["status"] != row["status"]
              and not (p["status"] == core.FOUND
                       and row["status"] != core.FOUND)):
            changed.append({"site": site, "url": row.get("url", ""),
                            "status": row["status"],
                            "prev_status": p["status"]})
    for site, row in prev.items():
        c = curr.get(site)
        if row["status"] == core.FOUND and (c is None or c["status"] != core.FOUND):
            removed.append({"site": site, "url": row.get("url", ""),
                            "status": row["status"],
                            "prev_status": row["status"]})
    added.sort(key=lambda x: x["site"].lower())
    removed.sort(key=lambda x: x["site"].lower())
    changed.sort(key=lambda x: x["site"].lower())
    return {
        "prev": prev_scan,
        "curr": curr_scan,
        "added": added,
        "removed": removed,
        "changed": changed,
    }
