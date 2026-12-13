"""Small SQLite cache for scan results.

Caching is deliberately conservative: only final, non-error results are stored,
entries expire after ``ttl`` seconds, and the rules version is part of the key
so upgrading the tool invalidates old verdicts.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from pathlib import Path

from . import __version__


def _lock_down(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def cache_path() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "mentalist" / "cache.db"


class Cache:
    def __init__(self, path: str | Path | None = None, ttl: int = 21600,
                 enabled: bool = True):
        self.enabled = enabled and int(ttl) > 0
        self.ttl = max(0, int(ttl))
        self._lock = threading.Lock()
        self.conn: sqlite3.Connection | None = None
        self.path = Path(path).expanduser() if path else cache_path()
        if not enabled:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            _lock_down(self.path.parent, 0o700)
            self.conn = sqlite3.connect(str(self.path), check_same_thread=False,
                                        timeout=10)
            _lock_down(self.path, 0o600)
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute(
                "CREATE TABLE IF NOT EXISTS cache ("
                " key TEXT PRIMARY KEY, payload TEXT NOT NULL, created REAL NOT NULL)")
            self.conn.commit()
        except (OSError, sqlite3.Error):
            # A broken cache must never break a scan.
            self.enabled = False
            self.conn = None

    def _key(self, site: str, username: str) -> str:
        return f"{__version__}|{site}|{username.lower()}"

    def get(self, site: str, username: str) -> dict | None:
        if not self.enabled or self.conn is None:
            return None
        key = self._key(site, username)
        with self._lock:
            try:
                row = self.conn.execute(
                    "SELECT payload, created FROM cache WHERE key = ?",
                    (key,)).fetchone()
                if row is None:
                    return None
                payload, created = row
                if self.ttl and time.time() - created > self.ttl:
                    self.conn.execute("DELETE FROM cache WHERE key = ?", (key,))
                    self.conn.commit()
                    return None
            except sqlite3.Error:
                return None
        import json
        try:
            data = json.loads(payload)
        except (TypeError, ValueError):
            return None
        data["cached"] = True
        return data

    def put(self, site: str, username: str, payload: dict):
        if not self.enabled or self.conn is None or not self.ttl:
            return
        import json
        key = self._key(site, username)
        blob = json.dumps(payload, ensure_ascii=False)
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT OR REPLACE INTO cache (key, payload, created) "
                    "VALUES (?, ?, ?)", (key, blob, time.time()))
                self.conn.commit()
            except sqlite3.Error:
                pass

    def delete(self, site: str, username: str):
        if not self.enabled or self.conn is None:
            return
        key = self._key(site, username)
        with self._lock:
            try:
                self.conn.execute("DELETE FROM cache WHERE key = ?", (key,))
                self.conn.commit()
            except sqlite3.Error:
                pass

    def clear(self) -> int:
        if self.conn is None:
            return 0
        with self._lock:
            try:
                cur = self.conn.execute("DELETE FROM cache")
                self.conn.commit()
                return cur.rowcount if cur.rowcount >= 0 else 0
            except sqlite3.Error:
                return 0

    def stats(self) -> tuple[int, int]:
        """Return (entries, bytes_on_disk)."""
        if self.conn is None:
            return 0, 0
        with self._lock:
            try:
                n = self.conn.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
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
