"""Minimal MCP (Model Context Protocol) server over stdio.

No third-party dependencies: newline-delimited JSON-RPC 2.0 on stdin/stdout.
All diagnostics go to stderr; stdout is reserved for protocol messages.

Example (Claude Desktop):

    {
      "mcpServers": {
        "mentalist": {"command": "mentalist", "args": ["mcp"]}
      }
    }
"""

from __future__ import annotations

import json
import logging
import sys

from . import __version__, core
from .history import diff_scans
from .server import ServerConfig, ServerContext

log = logging.getLogger("mentalist.mcp")

PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "scan_username",
        "description": "Check a username across mentalist's verified platforms. "
                       "Returns found accounts, status counts and changes since "
                       "the previous stored scan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "username": {"type": "string"},
                "sites": {"type": "array", "items": {"type": "string"},
                          "description": "optional site names"},
                "category": {"type": "string",
                             "description": "e.g. security, coding, social"},
                "verify": {"type": "boolean", "default": False},
                "control": {"type": "string",
                            "enum": ["auto", "all", "off"],
                            "default": "auto"},
                "all": {"type": "boolean", "default": False,
                        "description": "include NOT_FOUND/UNKNOWN rows"},
            },
            "required": ["username"],
        },
    },
    {
        "name": "list_sites",
        "description": "List supported platforms, optionally filtered by category.",
        "inputSchema": {
            "type": "object",
            "properties": {"category": {"type": "string"}},
        },
    },
    {
        "name": "get_history",
        "description": "List stored scans for a user (or all users).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "username": {"type": "string"},
                "limit": {"type": "integer", "default": 20},
            },
        },
    },
    {
        "name": "diff_scans",
        "description": "Compare two scans, or the latest two scans of a user.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "username": {"type": "string"},
                "from": {"type": "integer"},
                "to": {"type": "integer"},
            },
        },
    },
    {
        "name": "health",
        "description": "Return server version, platform count and categories.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _text_result(text: str, payload: dict | None = None,
                 is_error: bool = False) -> dict:
    result = {"content": [{"type": "text", "text": text}], "isError": is_error}
    if payload is not None:
        result["structuredContent"] = payload
    return result


def _format_scan(payload: dict, show_all: bool) -> str:
    summary = payload.get("summary", {})
    lines = [
        f"mentalist · {payload.get('username', '?')}",
        (f"{summary.get(core.FOUND, 0)} found · "
         f"{summary.get(core.NOT_FOUND, 0)} not found · "
         f"{summary.get(core.UNKNOWN, 0)} unknown · "
         f"{summary.get(core.ERROR, 0)} error · "
         f"{summary.get(core.SKIPPED, 0)} skipped"),
        f"{payload.get('site_count', 0)} sites · "
        f"{payload.get('elapsed', 0)}s",
    ]
    results = payload.get("results", [])
    found = [r for r in results if r.get("status") == core.FOUND]
    lines.append("")
    if found:
        lines.append("FOUND ACCOUNTS")
        for row in found[:100]:
            lines.append(f"- {row['site']} — {row['url']}")
        if len(found) > 100:
            lines.append(f"- … and {len(found) - 100} more")
    else:
        lines.append("No accounts found.")
    if show_all:
        lines.append("")
        lines.append("ALL RESULTS")
        for row in results[:300]:
            lines.append(f"- [{row['status']}] {row['site']} — {row['url']} "
                         f"({row.get('evidence', '')})")
    diff = payload.get("diff")
    if diff:
        lines.append("")
        lines.append("CHANGES")
        for item in diff.get("added", [])[:20]:
            lines.append(f"+ {item['site']} — {item.get('url', '')}")
        for item in diff.get("removed", [])[:20]:
            lines.append(f"- {item['site']} — {item.get('url', '')}")
        for item in diff.get("changed", [])[:20]:
            lines.append(f"~ {item['site']} — {item.get('prev_status')} → "
                         f"{item.get('status')}")
    return "\n".join(lines)


def _format_diff(diff: dict) -> str:
    prev = diff.get("prev", {})
    lines = [f"changes since scan #{prev.get('id', '?')}"]
    for title, key, prefix in (("new", "added", "+"),
                               ("lost", "removed", "-"),
                               ("changed", "changed", "~")):
        items = diff.get(key, [])
        lines.append("")
        lines.append(f"{title.upper()} ({len(items)})")
        for item in items[:50]:
            if key == "changed":
                lines.append(f"{prefix} {item['site']} — "
                             f"{item.get('prev_status')} → {item.get('status')}")
            else:
                lines.append(f"{prefix} {item['site']} — {item.get('url', '')}")
    return "\n".join(lines)


class McpServer:
    def __init__(self, context: ServerContext):
        self.context = context

    # -- JSON-RPC ----------------------------------------------------------
    def handle(self, message):
        if not isinstance(message, dict):
            return self._error(None, -32600, "Invalid Request")
        method = message.get("method")
        msg_id = message.get("id")
        params = message.get("params") or {}
        if method == "initialize":
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "mentalist", "version": __version__},
            }
        elif method in ("notifications/initialized", "initialized"):
            return None
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            result = self._call_tool(params.get("name"),
                                     params.get("arguments") or {})
        else:
            return self._error(msg_id, -32601, "Method not found")
        if msg_id is None:
            return None
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def _error(self, msg_id, code, message):
        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": code, "message": message}}

    def _call_tool(self, name, args):
        try:
            if name == "scan_username":
                return self._scan(args)
            if name == "list_sites":
                return self._list_sites(args)
            if name == "get_history":
                return self._get_history(args)
            if name == "diff_scans":
                return self._diff(args)
            if name == "health":
                return self._health()
            return _text_result(f"unknown tool: {name}", is_error=True)
        except Exception as exc:  # noqa: BLE001
            log.exception("tool %s failed", name)
            return _text_result(f"error: {exc}", is_error=True)

    # -- tools -------------------------------------------------------------
    def _scan(self, args):
        username = str(args.get("username", "")).strip()
        sites = args.get("sites")
        if isinstance(sites, str):
            sites = [x for x in sites.replace(",", " ").split() if x]
        category = args.get("category")
        verify = bool(args.get("verify", False))
        control = str(args.get("control") or "auto")
        show_all = bool(args.get("all", False))
        payload = self.context.scan(username, sites, category, verify, control)
        return _text_result(_format_scan(payload, show_all), payload)

    def _list_sites(self, args):
        category = args.get("category")
        sites = [s for s in core.SITES if not s.experimental and not s.browser_only]
        if category:
            cats = {c.strip().lower() for c in str(category).split(",")}
            sites = [s for s in sites if s.category.lower() in cats]
        lines = [f"{len(sites)} sites"]
        current = None
        for site in sorted(sites, key=lambda s: (s.category, s.name.lower())):
            if site.category != current:
                current = site.category
                lines.append("")
                lines.append(f"## {current}")
            lines.append(f"- {site.name} — {site.url}")
        payload = {"sites": [
            {"name": s.name, "category": s.category,
             "confidence": s.confidence, "third_party": s.third_party}
            for s in sites]}
        return _text_result("\n".join(lines), payload)

    def _get_history(self, args):
        username = args.get("username")
        try:
            limit = min(100, max(1, int(args.get("limit", 20))))
        except (TypeError, ValueError):
            limit = 20
        scans = self.context.history.list_scans(username, limit)
        lines = [f"{len(scans)} stored scan(s)"]
        for scan in scans:
            lines.append(
                f"- #{scan['id']} {scan['username']} · "
                f"{scan['site_count']} sites · {scan['found']} found · "
                f"{scan['unknown']} unknown")
        return _text_result("\n".join(lines), {"scans": scans})

    def _diff(self, args):
        raw_from, raw_to = args.get("from"), args.get("to")
        if raw_from is not None and raw_to is not None:
            older = self.context.history.get_scan(int(raw_from))
            newer = self.context.history.get_scan(int(raw_to))
            if older is None or newer is None:
                return _text_result("scan not found", is_error=True)
            diff = diff_scans(older, newer)
        else:
            username = args.get("username")
            if not username:
                return _text_result("username or from/to required", is_error=True)
            pair = self.context.history.latest_two(str(username))
            if pair is None:
                return _text_result("need at least two stored scans",
                                    is_error=True)
            diff = diff_scans(*pair)
        return _text_result(_format_diff(diff), {"diff": diff})

    def _health(self):
        cats = len({s.category for s in core.SITES})
        payload = {"status": "ok", "version": __version__,
                   "sites": len(core.SITES), "categories": cats,
                   "developer": core.DEVELOPER}
        return _text_result(
            f"mentalist {__version__} · {payload['sites']} sites · "
            f"{cats} categories", payload)

    # -- transport ---------------------------------------------------------
    def serve(self, instream=None, outstream=None):
        instream = instream or sys.stdin
        outstream = outstream or sys.stdout
        for line in instream:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                response = self._error(None, -32700, "Parse error")
            else:
                response = self.handle(message)
            if response is not None:
                outstream.write(json.dumps(response, ensure_ascii=False) + "\n")
                outstream.flush()
        return 0


def run_mcp(args) -> int:
    cfg = ServerConfig(
        threads=args.threads, timeout=args.timeout, retries=args.retries,
        delay=args.delay, backend=args.backend, proxy=args.proxy,
        cache_path=args.cache_path, cache_ttl=args.cache_ttl,
        no_cache=args.no_cache, history_path=args.history_path,
        no_history=args.no_history, adaptive=args.adaptive,
        per_host_limit=args.per_host_limit)
    ctx = ServerContext(cfg)
    try:
        return McpServer(ctx).serve()
    finally:
        ctx.close()
