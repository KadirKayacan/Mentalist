"""Optional Playwright backend for JavaScript/login-walled sites.

Enabled only with ``--browser``. Requires the ``browser`` extra::

    pip install "mentalist[browser]"
    playwright install chromium

Cookies are loaded read-only from a local JSON or Netscape cookies.txt file and
are never written, logged or embedded in reports.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path

from .core import DEFAULT_UA, Response

INSTALL_HINT = ('the browser backend requires: pip install "mentalist[browser]" '
                "&& playwright install chromium")


def load_cookies(path: str | Path) -> list[dict]:
    """Load Playwright cookies from JSON or a Netscape cookies.txt file."""
    path = Path(path).expanduser()
    if not path.is_file():
        raise ValueError(f"cookie file not found: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"cannot read cookie file: {exc}") from exc
    stripped = text.lstrip()
    try:
        if stripped.startswith(("[", "{")):
            payload = json.loads(text)
            if isinstance(payload, dict):
                payload = payload.get("cookies") or []
            if not isinstance(payload, list):
                raise ValueError("JSON cookies must be a list")
            cookies = []
            for item in payload:
                if not isinstance(item, dict):
                    continue
                name, value = item.get("name"), item.get("value")
                domain = item.get("domain") or item.get("url")
                if not (name and value is not None and domain):
                    continue
                cookie = {k: item[k] for k in
                          ("name", "value", "domain", "path", "expires",
                           "httpOnly", "secure", "sameSite")
                          if k in item and item[k] is not None}
                cookies.append(cookie)
            return cookies
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid cookie JSON: {exc}") from exc

    cookies = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        domain, _flag, path_, secure, expires, name, value = parts[:7]
        try:
            expiry = int(float(expires))
        except ValueError:
            expiry = -1
        cookies.append({
            "name": name,
            "value": value,
            "domain": domain,
            "path": path_ or "/",
            "secure": secure.upper() == "TRUE",
            "expires": expiry if expiry > 0 else -1,
        })
    return cookies


class BrowserBackend:
    """Serialized Playwright worker for browser-only sites."""

    def __init__(self, timeout: float = 20.0, proxy: str | None = None,
                 cookies_path: str | None = None, headed: bool = False):
        try:
            import playwright.sync_api  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(INSTALL_HINT) from exc
        self.timeout = float(timeout)
        self.proxy = proxy
        self.headed = headed
        try:
            self.cookies = load_cookies(cookies_path) if cookies_path else []
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._pw = None
        self._browser = None
        self._context = None

    def _ensure(self):
        if self._browser is not None:
            return
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        launch = {"headless": not self.headed}
        if self.proxy:
            launch["proxy"] = {"server": self.proxy}
        self._browser = self._pw.chromium.launch(**launch)
        self._context = self._browser.new_context(user_agent=DEFAULT_UA)
        if self.cookies:
            self._context.add_cookies(self.cookies)

    def _request(self, site, url: str) -> Response:
        started = time.monotonic()
        page = None
        try:
            self._ensure()
            assert self._context is not None
            page = self._context.new_page()
            if site.headers:
                page.set_extra_http_headers(dict(site.headers))
            response = page.goto(url, wait_until="domcontentloaded",
                                 timeout=int(self.timeout * 1000))
            try:
                page.wait_for_load_state("networkidle", timeout=3000)
            except Exception:  # noqa: BLE001 - best effort
                pass
            status = response.status if response is not None else 0
            final = page.url
            text = page.content()
            return Response(status=status, url=final, chain=[(status, final)],
                            headers={}, text=text, title=page.title(),
                            elapsed=time.monotonic() - started)
        except Exception as exc:  # noqa: BLE001
            return Response(error=f"browser: {exc}",
                            elapsed=time.monotonic() - started)
        finally:
            if page is not None:
                try:
                    page.close()
                except Exception:  # noqa: BLE001
                    pass

    def request(self, site, url: str) -> Response:
        try:
            future = self._executor.submit(self._request, site, url)
            return future.result(timeout=self.timeout + 15)
        except FutureTimeout:
            return Response(error="browser timeout")
        except Exception as exc:  # noqa: BLE001
            return Response(error=f"browser: {exc}")

    def _shutdown(self):
        try:
            if self._context is not None:
                self._context.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            if self._browser is not None:
                self._browser.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:  # noqa: BLE001
            pass

    def close(self):
        try:
            self._executor.submit(self._shutdown).result(timeout=15)
        except Exception:  # noqa: BLE001
            pass
        self._executor.shutdown(wait=False)
