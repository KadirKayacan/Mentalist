"""Notification channels for mentalist.

Webhook URLs and bot tokens are secrets: they are never printed or logged.
Only the channel name and the HTTP status are reported.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

from . import core

log = logging.getLogger("mentalist.notify")

LIMITS = {"slack": 3900, "discord": 1900, "telegram": 4000, "webhook": 8000}


def clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 20)] + "\n… (truncated)"


def build_message(username: str, diff: dict | None = None,
                  results: list[core.Result] | None = None,
                  site_count: int = 0, when: str = "") -> str:
    lines = [f"mentalist · {username}"]
    if diff:
        added = diff.get("added", [])
        removed = diff.get("removed", [])
        changed = diff.get("changed", [])
        lines.append(f"{len(added)} new · {len(removed)} lost · "
                     f"{len(changed)} changed")
        lines.append("")
        for item in added[:10]:
            lines.append(f"+ {item['site']} — {item.get('url', '')}")
        if len(added) > 10:
            lines.append(f"+ … and {len(added) - 10} more new")
        for item in removed[:10]:
            lines.append(f"- {item['site']} — {item.get('url', '')}")
        if len(removed) > 10:
            lines.append(f"- … and {len(removed) - 10} more lost")
        for item in changed[:10]:
            lines.append(f"~ {item['site']} — "
                         f"{item.get('prev_status')} → {item.get('status')}")
        if len(changed) > 10:
            lines.append(f"~ … and {len(changed) - 10} more changes")
    else:
        found = sum(1 for r in (results or []) if r.status == core.FOUND)
        sites = "site" if site_count == 1 else "sites"
        lines.append(f"{found} found · {site_count} {sites}")
        for r in (results or []):
            if r.status == core.FOUND:
                lines.append(f"+ {r.site.name} — {r.url}")
    if when:
        lines.append("")
        lines.append(when)
    return "\n".join(lines)


def should_notify(mode: str, diff: dict | None, found_count: int,
                  first_scan: bool) -> bool:
    if mode == "all":
        return True
    if mode == "changes":
        return bool(diff and (diff.get("added") or diff.get("removed")
                              or diff.get("changed")))
    if mode == "found":
        return bool((diff and diff.get("added"))
                    or (first_scan and found_count > 0))
    return False


def _default_transport(url: str, data: bytes, headers: dict,
                       timeout: float) -> int:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(1024)
            return int(resp.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)


class Notifier:
    def __init__(self, webhook: str | None = None, slack: str | None = None,
                 discord: str | None = None, telegram_token: str | None = None,
                 telegram_chat: str | None = None, timeout: float = 10.0,
                 transport=None):
        self.timeout = timeout
        self.transport: Callable[[str, bytes, dict, float], int] = (
            transport or _default_transport)
        self.channels: list[tuple[str, Callable[[str], int]]] = []
        if webhook:
            self.channels.append(("webhook", self._webhook(webhook)))
        if slack:
            self.channels.append(("slack",
                                  self._json_channel(slack, "text", LIMITS["slack"])))
        if discord:
            self.channels.append(("discord",
                                  self._json_channel(discord, "content",
                                                     LIMITS["discord"])))
        if telegram_token and telegram_chat:
            self.channels.append(("telegram", self._telegram(telegram_token,
                                                             telegram_chat)))

    @property
    def enabled(self) -> bool:
        return bool(self.channels)

    def names(self) -> list[str]:
        return [name for name, _ in self.channels]

    def _json_channel(self, url: str, key: str, limit: int):
        def send(text: str) -> int:
            payload = json.dumps({key: clip(text, limit)},
                                 ensure_ascii=False).encode("utf-8")
            return self.transport(url, payload,
                                  {"Content-Type": "application/json"}, self.timeout)
        return send

    def _webhook(self, url: str):
        def send(text: str) -> int:
            payload = json.dumps({"text": clip(text, LIMITS["webhook"])},
                                 ensure_ascii=False).encode("utf-8")
            return self.transport(url, payload,
                                  {"Content-Type": "application/json"}, self.timeout)
        return send

    def _telegram(self, token: str, chat: str):
        def send(text: str) -> int:
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            data = urllib.parse.urlencode({
                "chat_id": chat,
                "text": clip(text, LIMITS["telegram"]),
                "disable_web_page_preview": "true",
            }).encode("utf-8")
            return self.transport(url, data,
                                  {"Content-Type": "application/x-www-form-urlencoded"},
                                  self.timeout)
        return send

    def send(self, text: str) -> list[tuple[str, bool, str]]:
        results = []
        for name, fn in self.channels:
            try:
                status = fn(text)
                ok = 200 <= int(status) < 300
                results.append((name, ok, str(status)))
                if not ok:
                    log.warning("notification channel %s returned HTTP %s",
                                name, status)
            except Exception as exc:  # noqa: BLE001
                results.append((name, False, type(exc).__name__))
                log.warning("notification channel %s failed: %s", name,
                            type(exc).__name__)
        return results

    def test_message(self) -> str:
        return ("mentalist test notification\n\n"
                "If you can read this, the channel is configured correctly.")

