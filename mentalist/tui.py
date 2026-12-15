"""Interactive terminal UI (`mentalist tui`).

Standard library only (curses). The screen is split into results, history and
a details pane. Scanning runs in a background thread so the UI stays responsive.
"""

from __future__ import annotations

import locale
import queue
import sys
import textwrap
import threading
import time
import webbrowser
from dataclasses import dataclass, field

try:  # Windows needs the `windows-curses` package.
    import curses
except ImportError:  # pragma: no cover - platform dependent
    curses = None  # type: ignore[assignment]

from . import __version__, core
from .history import diff_scans
from .server import ServerConfig, ServerContext

UNICODE = "utf" in (sys.stdout.encoding or "").lower()
SYMBOLS = {
    core.FOUND: "✔" if UNICODE else "+",
    core.NOT_FOUND: "✘" if UNICODE else "-",
    core.UNKNOWN: "?" ,
    core.ERROR: "!",
    core.SKIPPED: "·" if UNICODE else ".",
}
COLOR_FOR = {
    core.FOUND: 1,
    core.NOT_FOUND: 2,
    core.UNKNOWN: 3,
    core.ERROR: 4,
    core.SKIPPED: 6,
}


@dataclass
class TuiState:
    username: str = ""
    category: str = ""
    categories: list[str] = field(default_factory=list)
    results: list[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)
    focus: str = "input"
    sel: int = 0
    hsel: int = 0
    roff: int = 0
    hoff: int = 0
    status: str = ""
    scanning: bool = False
    scan_id: int | None = None
    diff: dict | None = None
    show_all: bool = False
    quit: bool = False


# -- pure helpers (tested without curses) -----------------------------------

def visible_results(results: list[dict], show_all: bool) -> list[dict]:
    if show_all:
        return list(results)
    return [r for r in results if r.get("status") == core.FOUND]


def summary_counts(results: list[dict]) -> dict:
    counts = {s: 0 for s in (core.FOUND, core.NOT_FOUND, core.UNKNOWN,
                             core.ERROR, core.SKIPPED)}
    for row in results:
        status = str(row.get("status") or "")
        counts[status] = counts.get(status, 0) + 1
    return counts


def result_line(row: dict, width: int) -> str:
    status = row.get("status", "")
    sym = SYMBOLS.get(status, "?")
    site = str(row.get("site", ""))[:20]
    cat = str(row.get("category", ""))[:9]
    url = str(row.get("url") or row.get("evidence") or "")
    return f"{sym} {site:<20} {cat:<9} {url}"[:max(0, width)]


def history_line(scan: dict) -> str:
    when = time.strftime("%m-%d %H:%M", time.localtime(scan["finished_at"]))
    return (f"#{scan['id']} {scan['username'][:14]:<14} "
            f"{scan['found']}f/{scan['site_count']}s  {when}")


def detail_lines(row: dict | None, width: int) -> list[str]:
    if not row:
        return ["No selection."]
    lines = [f"{row.get('site', '?')} · {row.get('status', '?')} · "
             f"HTTP {row.get('http_status') or '-'} · "
             f"{row.get('elapsed_ms') or 0} ms · "
             f"{row.get('confidence', '')}"]
    if row.get("url"):
        lines += textwrap.wrap(str(row["url"]), width) or [""]
    if row.get("evidence"):
        lines += textwrap.wrap("evidence: " + str(row["evidence"]), width)
    return lines[:5]


def diff_lines(diff: dict, width: int) -> list[str]:
    prev = diff.get("prev", {})
    lines = [f"Changes since scan #{prev.get('id', '?')} "
             f"({time.strftime('%Y-%m-%d %H:%M', time.localtime(prev.get('finished_at', 0)))})",
             ""]
    sections = (("NEW", "added", "+"), ("LOST", "removed", "-"),
                ("CHANGED", "changed", "~"))
    for title, key, prefix in sections:
        items = diff.get(key, [])
        lines.append(f"{title} ({len(items)})")
        for item in items[:20]:
            if key == "changed":
                text = (f"{prefix} {item['site']} — {item.get('prev_status')} "
                        f"→ {item.get('status')}")
            else:
                text = f"{prefix} {item['site']} — {item.get('url', '')}"
            lines.extend(textwrap.wrap(text, width) or [""])
        if len(items) > 20:
            lines.append(f"… and {len(items) - 20} more")
        lines.append("")
    if not any(diff.get(k) for _, k, _ in sections):
        lines.append("No changes.")
    return lines


def rows_payload(scan: dict, rows: dict) -> list[dict]:
    out = []
    for site_name, row in rows.items():
        entry = dict(row)
        site = core.SITE_BY_NAME.get((site_name or "").lower())
        entry["category"] = site.category if site else "other"
        out.append(entry)
    out.sort(key=lambda r: (r.get("category") or "",
                            (r.get("site") or "").lower()))
    return out


# -- curses helpers ----------------------------------------------------------

def _put(win, y, x, text, attr=0):
    try:
        height, width = win.getmaxyx()
        if y < 0 or y >= height or x < 0 or x >= width:
            return
        win.addnstr(y, x, str(text), max(0, width - x - 1), attr)
    except curses.error:
        pass


def _init_colors():
    if not curses.has_colors():
        return
    try:
        curses.start_color()
        try:
            curses.use_default_colors()
        except curses.error:
            pass
        curses.init_pair(1, curses.COLOR_GREEN, -1)
        curses.init_pair(2, curses.COLOR_RED, -1)
        curses.init_pair(3, curses.COLOR_YELLOW, -1)
        curses.init_pair(4, curses.COLOR_MAGENTA, -1)
        curses.init_pair(5, curses.COLOR_CYAN, -1)
        curses.init_pair(6, curses.COLOR_WHITE, -1)
    except curses.error:
        pass


def _color(status: str) -> int:
    return curses.color_pair(COLOR_FOR.get(status, 6))


def _draw(stdscr, state: TuiState):
    height, width = stdscr.getmaxyx()
    stdscr.erase()
    if height < 18 or width < 76:
        _put(stdscr, 0, 1, "Terminal too small — resize to at least 76x18.",
             curses.A_BOLD)
        stdscr.refresh()
        return

    visible = visible_results(state.results, state.show_all)
    counts = summary_counts(state.results)
    cat = state.category or "all"
    _put(stdscr, 0, 1,
         f" mentalist {__version__} · {len(core.SITES)} sites · "
         f"@kadirkayacan · "
         f"category: {cat} · "
         f"{'all results' if state.show_all else 'found only'}",
         curses.color_pair(5) | curses.A_BOLD)

    focus_mark = "▸" if state.focus == "input" else " "
    user = state.username
    if state.focus == "input":
        user += "_"
    _put(stdscr, 1, 1, f"{focus_mark} Username: {user}", curses.A_BOLD)
    _put(stdscr, 1, max(24, width // 2),
         f"[ ] category: {cat}   {counts.get(core.FOUND, 0)} found")

    sep = "─" if UNICODE else "-"
    _put(stdscr, 2, 0, sep * width, curses.color_pair(6))

    detail_h = 5
    footer_y = height - 1
    status_y = height - 2
    detail_top = height - detail_h - 2
    main_top = 3
    main_bottom = detail_top - 1
    rows = max(1, main_bottom - main_top - 1)
    left_w = max(42, int(width * 0.62))
    right_x = left_w + 1
    right_w = width - right_x - 1

    _put(stdscr, main_top, 1,
         f"RESULTS · {len(visible)} shown / {len(state.results)}",
         curses.A_BOLD)
    if not visible:
        _put(stdscr, main_top + 1, 2,
             "No results yet — type a username and press Enter.")
    else:
        if state.sel < state.roff:
            state.roff = state.sel
        if state.sel >= state.roff + rows:
            state.roff = state.sel - rows + 1
        for idx in range(rows):
            pos = state.roff + idx
            if pos >= len(visible):
                break
            row = visible[pos]
            attr = _color(row.get("status", ""))
            if state.focus == "results" and pos == state.sel:
                attr |= curses.A_REVERSE
            _put(stdscr, main_top + 1 + idx, 1,
                 result_line(row, left_w - 2), attr)

    for y in range(main_top, detail_top):
        _put(stdscr, y, left_w, "│" if UNICODE else "|", curses.color_pair(6))

    _put(stdscr, main_top, right_x, f"HISTORY · {len(state.history)}",
         curses.A_BOLD)
    hist_rows = rows
    if not state.history:
        _put(stdscr, main_top + 1, right_x + 1, "No stored scans yet.")
    else:
        if state.hsel < state.hoff:
            state.hoff = state.hsel
        if state.hsel >= state.hoff + hist_rows:
            state.hoff = state.hsel - hist_rows + 1
        for idx in range(hist_rows):
            pos = state.hoff + idx
            if pos >= len(state.history):
                break
            attr = curses.A_NORMAL
            if state.focus == "history" and pos == state.hsel:
                attr = curses.A_REVERSE
            _put(stdscr, main_top + 1 + idx, right_x,
                 history_line(state.history[pos])[:right_w], attr)

    _put(stdscr, detail_top - 1, 0, sep * width, curses.color_pair(6))
    if visible and state.sel >= len(visible):
        state.sel = len(visible) - 1
    selected = visible[state.sel] if visible else None
    for i, line in enumerate(detail_lines(selected, width - 4)):
        _put(stdscr, detail_top + i, 2, line, curses.color_pair(6))

    spinner = "|/-\\"[int(time.time() * 4) % 4] if not UNICODE else "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"[int(time.time() * 8) % 10]
    status = state.status
    if state.scanning:
        status = f"{spinner} scanning… {counts.get(core.FOUND, 0)} found"
    _put(stdscr, status_y, 1, status[:width - 2], curses.A_DIM)

    _put(stdscr, footer_y, 1,
         "[Tab] pane  [↑↓] move  [Enter] scan/open  [d] diff  [a] all  "
         "[r] rescan  [?] help  [Esc] quit", curses.A_DIM)
    stdscr.refresh()


def _overlay(stdscr, title: str, lines: list[str]):
    height, width = stdscr.getmaxyx()
    box_h = min(height - 2, max(6, len(lines) + 4))
    longest = max([len(title)] + [len(x) for x in lines[:box_h - 4]] or [0])
    box_w = min(width - 2, max(40, longest + 4))
    y = max(0, (height - box_h) // 2)
    x = max(0, (width - box_w) // 2)
    win = curses.newwin(box_h, box_w, y, x)
    win.box()
    _put(win, 0, 2, f" {title} ", curses.A_BOLD)
    for idx, line in enumerate(lines[:box_h - 4]):
        _put(win, 1 + idx, 2, line, curses.A_NORMAL)
    _put(win, box_h - 2, 2, " any key to close ", curses.A_DIM)
    win.refresh()
    win.getch()
    del win
    stdscr.touchwin()
    stdscr.refresh()


def _start_scan(state: TuiState, ctx: ServerContext, q: queue.Queue,
                threads: list):
    if state.scanning:
        return
    username = state.username.strip()
    if not username:
        state.status = "Enter a username first."
        return
    state.scanning = True
    state.status = "scanning…"
    state.diff = None

    def work():
        try:
            payload = ctx.scan(username, None, state.category or None,
                               False, "auto")
            q.put(("ok", payload))
        except Exception as exc:  # noqa: BLE001
            q.put(("err", f"{type(exc).__name__}: {exc}"))

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    threads.append(thread)


def _load_scan(state: TuiState, ctx: ServerContext, index: int):
    if not state.history:
        return
    scan = state.history[index]
    item = ctx.history.get_scan(scan["id"])
    if item is None:
        state.status = "Scan not found."
        return
    scan_info, rows = item
    state.username = scan_info["username"]
    state.results = rows_payload(scan_info, rows)
    state.summary = summary_counts(state.results)
    state.scan_id = scan_info["id"]
    state.status = (f"loaded scan #{scan_info['id']} · "
                    f"{scan_info['site_count']} sites")
    state.sel = 0
    state.roff = 0
    state.diff = None


def _show_diff(stdscr, state: TuiState, ctx: ServerContext):
    username = state.username.strip()
    if not username and state.history:
        username = state.history[state.hsel]["username"]
    if not username:
        state.status = "No username for diff."
        return
    pair = ctx.history.latest_two(username)
    if pair is None:
        state.status = "Need at least two stored scans."
        return
    diff = diff_scans(*pair)
    _overlay(stdscr, f"Diff · {username}",
             diff_lines(diff, max(30, stdscr.getmaxyx()[1] - 8)))


HELP = [
    "Tab           switch pane (input / results / history)",
    "type          edit username (input pane)",
    "Enter         scan (input) · open URL (results) · load scan (history)",
    "↑ ↓ j k       move selection",
    "PgUp PgDn     page up/down",
    "g G           first / last",
    "[ ]           previous / next category",
    "a             toggle found-only / all results",
    "d             diff latest two scans",
    "o             open selected URL",
    "r             rescan current username",
    "R             reload history",
    "Esc           quit (q also quits outside the input pane)",
]


def _handle_key(stdscr, state: TuiState, ctx: ServerContext, q, threads,
                ch: int):
    if ch == 27:  # Esc
        state.quit = True
        return
    if ch == curses.KEY_RESIZE:
        stdscr.clear()
        return
    if ch == 9:  # Tab
        order = ["input", "results", "history"]
        state.focus = order[(order.index(state.focus) + 1) % len(order)]
        return

    # While editing, letters are part of the username: only control keys,
    # arrows and Enter are interpreted.
    if state.focus == "input":
        if ch in (10, 13, curses.KEY_ENTER):
            _start_scan(state, ctx, q, threads)
        elif ch in (curses.KEY_BACKSPACE, 127, 8):
            state.username = state.username[:-1]
        elif ch == 21:  # Ctrl-U
            state.username = ""
        elif ch in (curses.KEY_UP, curses.KEY_DOWN):
            visible = visible_results(state.results, state.show_all)
            delta = -1 if ch == curses.KEY_UP else 1
            state.sel = min(max(0, len(visible) - 1),
                            max(0, state.sel + delta))
        elif 32 <= ch <= 126 and len(state.username) < 64:
            state.username += chr(ch)
        return

    if ch == ord("q"):
        state.quit = True
        return
    if ch == ord("?"):
        _overlay(stdscr, "Help", HELP)
        return
    if ch == ord("["):
        if state.categories:
            idx = (state.categories.index(state.category)
                   if state.category in state.categories else 0)
            state.category = state.categories[(idx - 1) % len(state.categories)]
        return
    if ch == ord("]"):
        if state.categories:
            idx = (state.categories.index(state.category)
                   if state.category in state.categories else 0)
            state.category = state.categories[(idx + 1) % len(state.categories)]
        return
    if ch == ord("a"):
        state.show_all = not state.show_all
        state.sel = 0
        state.roff = 0
        return
    if ch == ord("r"):
        _start_scan(state, ctx, q, threads)
        return
    if ch == ord("d"):
        _show_diff(stdscr, state, ctx)
        return
    if ch == ord("R"):
        state.history = ctx.history.list_scans(limit=50)
        state.hsel = min(state.hsel, max(0, len(state.history) - 1))
        state.status = f"history: {len(state.history)} scan(s)"
        return
    if ch in (ord("i"), ord("/")):
        state.focus = "input"
        return

    if state.focus == "history":
        if ch in (curses.KEY_UP, ord("k")):
            state.hsel = max(0, state.hsel - 1)
        elif ch in (curses.KEY_DOWN, ord("j")):
            state.hsel = min(max(0, len(state.history) - 1), state.hsel + 1)
        elif ch in (10, 13, curses.KEY_ENTER):
            _load_scan(state, ctx, state.hsel)
        elif ch == curses.KEY_HOME:
            state.hsel = 0
        elif ch == curses.KEY_END:
            state.hsel = max(0, len(state.history) - 1)
        return

    visible = visible_results(state.results, state.show_all)
    if ch in (curses.KEY_UP, ord("k")):
        state.sel = max(0, state.sel - 1)
    elif ch in (curses.KEY_DOWN, ord("j")):
        state.sel = min(max(0, len(visible) - 1), state.sel + 1)
    elif ch == curses.KEY_PPAGE:
        state.sel = max(0, state.sel - 10)
    elif ch == curses.KEY_NPAGE:
        state.sel = min(max(0, len(visible) - 1), state.sel + 10)
    elif ch in (curses.KEY_HOME, ord("g")):
        state.sel = 0
    elif ch in (curses.KEY_END, ord("G")):
        state.sel = max(0, len(visible) - 1)
    elif ch in (10, 13, curses.KEY_ENTER):
        if state.focus == "results" and visible:
            url = visible[state.sel].get("url", "")
            if url.startswith("http"):
                webbrowser.open(url)
                state.status = f"opened {url}"
    elif ch == ord("o") and visible:
        url = visible[state.sel].get("url", "")
        if url.startswith("http"):
            webbrowser.open(url)
            state.status = f"opened {url}"


def _main(stdscr, ctx: ServerContext, args):
    _init_colors()
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    stdscr.keypad(True)
    stdscr.timeout(100)

    state = TuiState()
    state.categories = [""] + sorted(
        {s.category for s in core.SITES if not s.experimental and not s.browser_only})
    state.history = ctx.history.list_scans(limit=50)
    state.status = "Ready. Type a username and press Enter."

    q: queue.Queue = queue.Queue()
    threads: list = []

    while not state.quit:
        if state.scanning:
            try:
                kind, payload = q.get_nowait()
            except queue.Empty:
                pass
            else:
                state.scanning = False
                if kind == "ok":
                    state.results = payload.get("results", [])
                    state.summary = payload.get("summary", {})
                    state.scan_id = payload.get("scan_id")
                    state.diff = payload.get("diff")
                    state.sel = 0
                    state.roff = 0
                    state.status = (
                        f"scan #{payload.get('scan_id')} · "
                        f"{payload.get('summary', {}).get(core.FOUND, 0)} found · "
                        f"{payload.get('site_count', 0)} sites · "
                        f"{payload.get('elapsed', 0)}s")
                    state.history = ctx.history.list_scans(limit=50)
                else:
                    state.status = f"error: {payload}"
        try:
            _draw(stdscr, state)
        except curses.error:
            pass
        ch = stdscr.getch()
        if ch != -1:
            _handle_key(stdscr, state, ctx, q, threads, ch)

    for thread in threads:
        thread.join(timeout=0.5)


def run_tui(args) -> int:
    if curses is None:
        print("mentalist: python curses is not available; on Windows install "
              "`windows-curses`", file=sys.stderr)
        return 2
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("mentalist: tui requires an interactive terminal "
              "(try `mentalist serve` for the web UI)", file=sys.stderr)
        return 2
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass
    cfg = ServerConfig(
        threads=args.threads, timeout=args.timeout, retries=args.retries,
        delay=args.delay, backend=args.backend, proxy=args.proxy,
        cache_path=args.cache_path, cache_ttl=args.cache_ttl,
        no_cache=args.no_cache, history_path=args.history_path,
        no_history=args.no_history, adaptive=args.adaptive,
        per_host_limit=args.per_host_limit)
    ctx = ServerContext(cfg)
    try:
        curses.wrapper(_main, ctx, args)
    except KeyboardInterrupt:
        pass
    finally:
        ctx.close()
    return 0
