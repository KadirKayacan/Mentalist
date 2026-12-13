"""Optional httpx backend (HTTP/2 + connection pooling).

Install with:

    pip install "mentalist[speed]"

Use with:

    mentalist torvalds --backend httpx
"""

from __future__ import annotations

import time

from . import core


class HttpXBackend:
    def __init__(self, timeout: float = 12.0, proxy: str | None = None,
                 retries: int = 1):
        import httpx  # imported here so httpx stays optional

        self.timeout = timeout
        self.retries = max(0, int(retries))
        limits = httpx.Limits(max_connections=32,
                              max_keepalive_connections=16)

        def build(http2: bool):
            if proxy:
                return httpx.Client(http2=http2, proxy=proxy, timeout=timeout,
                                    follow_redirects=True, limits=limits)
            return httpx.Client(http2=http2, timeout=timeout,
                                follow_redirects=True, limits=limits)

        try:
            self.client = build(True)
        except ImportError:
            # h2 is not installed; HTTP/1.1 still benefits from pooling.
            self.client = build(False)

    def request(self, site: core.Site, url: str) -> core.Response:
        headers = {
            "User-Agent": core.DEFAULT_UA,
            "Accept": ("text/html,application/xhtml+xml,application/xml;"
                       "q=0.9,*/*;q=0.8"),
            "Accept-Language": "en-US,en;q=0.9",
        }
        headers.update(dict(site.headers))
        content = site.data.encode("utf-8") if site.data else None
        started = time.monotonic()
        last_error = ""
        for attempt in range(self.retries + 1):
            try:
                resp = self.client.request(
                    site.method, url, headers=headers, content=content,
                    timeout=site.timeout or self.timeout)
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self.retries:
                    time.sleep(0.7 * (attempt + 1))
                continue
            if resp.status_code in core.RETRY_STATUSES and attempt < self.retries:
                delay = 1.0 * (attempt + 1)
                retry_after = resp.headers.get("retry-after")
                if retry_after:
                    try:
                        delay = min(30.0, max(delay, float(retry_after)))
                    except ValueError:
                        pass
                time.sleep(delay)
                continue
            chain = [(h.status_code, str(h.url)) for h in resp.history]
            chain.append((resp.status_code, str(resp.url)))
            text = resp.text
            return core.Response(
                status=resp.status_code, url=str(resp.url), chain=chain,
                headers={k.lower(): v for k, v in resp.headers.items()},
                text=text, title=core._title(text),
                elapsed=time.monotonic() - started)
        return core.Response(error=last_error,
                             elapsed=time.monotonic() - started)

    def close(self):
        try:
            self.client.close()
        except Exception:  # noqa: BLE001
            pass
