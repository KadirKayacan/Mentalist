"""Persistent multi-investigation (case) management.

Cases are stored locally in SQLite (``~/.local/share/mentalist/cases.db``).
The database is created with 0600 permissions; no case data leaves the machine.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS targets (
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    username TEXT NOT NULL COLLATE NOCASE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (case_id, username)
);
CREATE TABLE IF NOT EXISTS scans (
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    username TEXT NOT NULL,
    scan_id INTEGER,
    site_count INTEGER NOT NULL DEFAULT 0,
    found INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def db_path(path: str | Path | None = None) -> Path:
    if path:
        return Path(path).expanduser()
    env = os.environ.get("MENTALIST_CASES_DB")
    if env:
        return Path(env).expanduser()
    base = Path(os.environ.get("XDG_DATA_HOME",
                               Path.home() / ".local" / "share"))
    return base / "mentalist" / "cases.db"


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    target = db_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(target.parent, 0o700)
    except OSError:
        pass
    conn = sqlite3.connect(str(target), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    conn.commit()
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValueError("case name cannot be empty")
    if len(name) > 100:
        raise ValueError("case name is too long (max 100)")
    return name


def ensure_case(name: str, note: str = "", path=None) -> int:
    name = _clean_name(name)
    with connect(path) as conn:
        row = conn.execute("SELECT id FROM cases WHERE name = ?",
                           (name,)).fetchone()
        if row:
            if note:
                conn.execute("UPDATE cases SET note = ? WHERE id = ?",
                             (note, row["id"]))
            return int(row["id"])
        cur = conn.execute(
            "INSERT INTO cases(name, created_at, note) VALUES (?, ?, ?)",
            (name, _now(), note))
        if cur.lastrowid is None:
            raise ValueError("could not create case")
        return int(cur.lastrowid)


def add_target(name: str, username: str, path=None) -> bool:
    username = username.strip()
    if not username:
        raise ValueError("username cannot be empty")
    case_id = ensure_case(name, path=path)
    with connect(path) as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO targets(case_id, username, created_at) "
            "VALUES (?, ?, ?)", (case_id, username, _now()))
        return cur.rowcount > 0


def attach_scan(name: str, username: str, scan_id: int | None,
                site_count: int, found: int, path=None) -> None:
    case_id = ensure_case(name, path=path)
    with connect(path) as conn:
        conn.execute(
            "INSERT INTO scans(case_id, username, scan_id, site_count, found, "
            "created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (case_id, username, scan_id, site_count, found, _now()))
        conn.execute(
            "INSERT OR IGNORE INTO targets(case_id, username, created_at) "
            "VALUES (?, ?, ?)", (case_id, username, _now()))


def add_note(name: str, body: str, path=None) -> None:
    body = (body or "").strip()
    if not body:
        raise ValueError("note cannot be empty")
    case_id = ensure_case(name, path=path)
    with connect(path) as conn:
        conn.execute(
            "INSERT INTO notes(case_id, body, created_at) VALUES (?, ?, ?)",
            (case_id, body, _now()))


def list_cases(path=None) -> list[dict]:
    with connect(path) as conn:
        rows = conn.execute(
            "SELECT c.id, c.name, c.created_at, c.note, "
            "(SELECT COUNT(*) FROM targets t WHERE t.case_id = c.id) "
            "AS targets, "
            "(SELECT COUNT(*) FROM scans s WHERE s.case_id = c.id) AS scans, "
            "(SELECT MAX(created_at) FROM scans s WHERE s.case_id = c.id) "
            "AS last_scan FROM cases c ORDER BY c.created_at DESC").fetchall()
        return [dict(row) for row in rows]


def show_case(name: str, path=None) -> dict | None:
    name = _clean_name(name)
    with connect(path) as conn:
        case = conn.execute("SELECT * FROM cases WHERE name = ?",
                            (name,)).fetchone()
        if not case:
            return None
        targets = conn.execute(
            "SELECT username, created_at FROM targets WHERE case_id = ? "
            "ORDER BY username", (case["id"],)).fetchall()
        scans = conn.execute(
            "SELECT username, scan_id, site_count, found, created_at "
            "FROM scans WHERE case_id = ? ORDER BY created_at DESC",
            (case["id"],)).fetchall()
        notes = conn.execute(
            "SELECT body, created_at FROM notes WHERE case_id = ? "
            "ORDER BY created_at", (case["id"],)).fetchall()
        return {
            "case": dict(case),
            "targets": [dict(row) for row in targets],
            "scans": [dict(row) for row in scans],
            "notes": [dict(row) for row in notes],
        }


def remove_case(name: str, path=None) -> bool:
    name = _clean_name(name)
    with connect(path) as conn:
        cur = conn.execute("DELETE FROM cases WHERE name = ?", (name,))
        return cur.rowcount > 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="mentalist case",
                                     description="Manage investigations")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("name")
    create.add_argument("--note", default="")
    sub.add_parser("list")
    show = sub.add_parser("show")
    show.add_argument("name")
    add = sub.add_parser("add")
    add.add_argument("name")
    add.add_argument("usernames", nargs="+")
    note = sub.add_parser("note")
    note.add_argument("name")
    note.add_argument("text")
    remove = sub.add_parser("remove")
    remove.add_argument("name")
    args = parser.parse_args(argv)

    try:
        if args.command == "create":
            ensure_case(args.name, args.note)
            print(f"created case {args.name!r}")
        elif args.command == "list":
            rows = list_cases()
            if not rows:
                print("no cases")
                return 0
            print(f"{'CASE':<24} {'TARGETS':>7} {'SCANS':>5}  LAST SCAN")
            for row in rows:
                print(f"{row['name']:<24} {row['targets']:>7} "
                      f"{row['scans']:>5}  {row['last_scan'] or '-'}")
        elif args.command == "show":
            data = show_case(args.name)
            if not data:
                print(f"case not found: {args.name}", file=sys.stderr)
                return 1
            case = data["case"]
            print(f"case: {case['name']}")
            print(f"created: {case['created_at']}")
            if case["note"]:
                print(f"note: {case['note']}")
            print("\ntargets:")
            for target in data["targets"]:
                print(f"  {target['username']}")
            print("\nscans:")
            for scan in data["scans"]:
                print(f"  {scan['created_at']}  {scan['username']}  "
                      f"found={scan['found']}/{scan['site_count']}  "
                      f"scan={scan['scan_id']}")
            print("\nnotes:")
            for note in data["notes"]:
                print(f"  {note['created_at']}  {note['body']}")
        elif args.command == "add":
            for username in args.usernames:
                add_target(args.name, username)
            print(f"added {len(args.usernames)} target(s) to {args.name!r}")
        elif args.command == "note":
            add_note(args.name, args.text)
            print(f"added note to {args.name!r}")
        elif args.command == "remove":
            if remove_case(args.name):
                print(f"removed case {args.name!r}")
            else:
                print(f"case not found: {args.name}", file=sys.stderr)
                return 1
    except (ValueError, sqlite3.Error) as exc:
        print(f"mentalist case: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
