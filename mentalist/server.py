"""Local web UI and JSON API (`mentalist serve`).

Standard library only: ThreadingHTTPServer + vanilla HTML/JS. The server binds
to 127.0.0.1 by default and refuses non-loopback binds without `--token`.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import sys
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from . import __version__, cli, core
from . import report
from .cache import Cache
from .history import History, diff_scans

log = logging.getLogger("mentalist.server")

USER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def is_loopback(host: str) -> bool:
    return str(host).strip().lower().strip("[]") in {"127.0.0.1", "localhost", "::1"}


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8765
    token: str | None = None
    threads: int = 16
    timeout: float = 12.0
    retries: int = 1
    delay: float = 0.30
    backend: str = "auto"
    proxy: str | None = None
    cache_path: str | None = None
    cache_ttl: int = 21600
    no_cache: bool = False
    history_path: str | None = None
    no_history: bool = False
    adaptive: bool = True
    per_host_limit: int = 2


def _select_sites(site_names, category):
    if site_names:
        wanted, unknown = [], []
        seen = set()
        for token in site_names:
            site = core.resolve_site(str(token))
            if site is None:
                unknown.append(token)
            elif site.name not in seen:
                seen.add(site.name)
                wanted.append(site)
        if unknown:
            raise ValueError("unknown site(s): " + ", ".join(map(str, unknown)))
        sites = wanted
    else:
        sites = [s for s in core.SITES if not s.experimental and not s.browser_only]
    if category:
        cats = {c.strip().lower() for c in str(category).split(",")}
        sites = [s for s in sites if s.category.lower() in cats]
    if not sites:
        raise ValueError("no sites selected")
    return sites


def _result_json(r: core.Result) -> dict:
    return {
        "site": r.site.name,
        "category": r.site.category,
        "status": r.status,
        "url": r.url,
        "http_status": r.http_status,
        "confidence": r.confidence,
        "evidence": r.evidence,
        "elapsed_ms": r.elapsed_ms,
        "cached": r.cached,
    }


def _summary(results) -> dict:
    counts = {k: 0 for k in (core.FOUND, core.NOT_FOUND, core.UNKNOWN,
                             core.ERROR, core.SKIPPED)}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    return counts


class ServerContext:
    def __init__(self, config: ServerConfig, scanner=None):
        self.config = config
        self.scanner = scanner
        self._sem = threading.Semaphore(2)
        self.client = core.HybridClient(
            timeout=config.timeout, retries=config.retries,
            proxy=config.proxy, min_host_interval=config.delay,
            backend=config.backend)
        self.cache = Cache(path=config.cache_path, ttl=config.cache_ttl,
                           enabled=not config.no_cache)
        self.history = History(path=config.history_path,
                               enabled=not config.no_history)

    def scan(self, username, site_names, category, verify, control) -> dict:
        if not USER_RE.match(username):
            raise ValueError("invalid username")
        if control not in ("auto", "all", "off"):
            raise ValueError("invalid control mode")
        if self.scanner is not None:
            return self.scanner(username, site_names, category, verify, control)
        if not self._sem.acquire(timeout=1.0):
            raise TimeoutError("another scan is already running")
        try:
            sites = _select_sites(site_names, category)
            ns = SimpleNamespace(
                threads=self.config.threads, timeout=self.config.timeout,
                retries=self.config.retries, delay=self.config.delay,
                backend=self.config.backend, control=control,
                quiet=True, verify=verify,
                per_host_limit=self.config.per_host_limit)
            started_wall = time.time()
            started = time.monotonic()
            prev = (self.history.previous_scan(username)
                    if self.history.enabled else None)
            results = cli._scan_user(username, sites, self.client,
                                     self.cache, ns, tty=False)
            if control != "off":
                cli._control_probe(results, self.client, ns, self.cache)
            if verify:
                cli._verify_found(results, self.client, ns, self.cache)
            ordered = sorted(results, key=lambda r: sites.index(r.site))
            scan_id = None
            if self.history.enabled:
                scan_id = self.history.save_scan(
                    username, ordered, started_wall, time.time(), __version__)
            diff = None
            if prev is not None and scan_id:
                curr = self.history.get_scan(scan_id)
                if curr is not None:
                    diff = diff_scans(prev, curr)
            return {
                "username": username,
                "scan_id": scan_id,
                "site_count": len(sites),
                "elapsed": round(time.monotonic() - started, 2),
                "summary": _summary(ordered),
                "results": [_result_json(r) for r in ordered],
                "diff": diff,
            }
        finally:
            self._sem.release()

    def close(self):
        self.client.close()
        self.cache.close()
        self.history.close()


def _rows_to_results(scan, rows):
    """Convert stored rows back into Result objects for HTML reports."""
    return cli._rows_to_results(scan, rows)


def make_server(ctx: ServerContext, host: str, port: int) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"context": ctx})
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.daemon_threads = True
    return httpd


class Handler(BaseHTTPRequestHandler):
    context: ServerContext
    server_version = f"mentalist/{__version__}"

    # -- plumbing ----------------------------------------------------------
    def log_message(self, fmt, *args):  # noqa: A003
        log.debug("%s - %s", self.address_string(), fmt % args)

    def _authorized(self) -> bool:
        token = self.context.config.token
        if not token:
            return True
        supplied = ""
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            supplied = auth[7:].strip()
        else:
            supplied = self.headers.get("X-API-Key", "").strip()
        return secrets.compare_digest(supplied, token)

    def _host_allowed(self) -> bool:
        """Block DNS-rebinding Host headers when no token is configured.

        A token already protects the API, so only token-less (loopback-only)
        servers need this check.
        """
        if self.context.config.token:
            return True
        raw = (self.headers.get("Host") or "").strip().lower()
        if not raw:
            return True
        if raw.startswith("["):                # [::1]:8765
            name = raw.split("]", 1)[0] + "]"
        elif raw.count(":") == 1:              # 127.0.0.1:8765
            name = raw.split(":", 1)[0]
        else:
            name = raw
        return name in LOOPBACK_HOSTS

    def _origin_allowed(self) -> bool:
        """Reject cross-origin API writes (CSRF defence in depth)."""
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True
        parsed = urllib.parse.urlsplit(origin)
        if parsed.scheme not in ("http", "https"):
            return False
        if (parsed.netloc or "").lower() == (self.headers.get("Host") or "").lower():
            return True
        return (parsed.hostname or "") in {"127.0.0.1", "localhost", "::1"}

    def _security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")

    def _json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(data)

    def _html(self, markup: str, status=200):
        data = markup.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self._security_headers()
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self, limit=65536):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("invalid Content-Length")
        if length <= 0:
            raise ValueError("empty request body")
        if length > limit:
            raise ValueError("request body too large")
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid JSON") from exc

    # -- routes ------------------------------------------------------------
    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        if not self._host_allowed():
            self._json({"error": "invalid Host header"}, 403)
            return
        if path.startswith("/api/") and not self._authorized():
            self._json({"error": "unauthorized"}, 401)
            return
        try:
            if path == "/":
                self._html(INDEX_HTML.replace("__VERSION__", __version__)
                           .replace("__SITES__", str(len(core.SITES))))
            elif path == "/api/health":
                self._json({"status": "ok", "version": __version__,
                            "sites": len(core.SITES),
                            "categories": len({s.category for s in core.SITES})})
            elif path == "/api/sites":
                self._json({"sites": [
                    {"name": s.name, "category": s.category,
                     "confidence": s.confidence,
                     "third_party": s.third_party,
                     "experimental": s.experimental}
                    for s in sorted(core.SITES, key=lambda x: (x.category, x.name))
                ]})
            elif path == "/api/categories":
                counts = {}
                for s in core.SITES:
                    if s.experimental:
                        continue
                    counts[s.category] = counts.get(s.category, 0) + 1
                self._json({"categories": counts})
            elif path == "/api/history":
                user = query.get("username", [None])[0]
                try:
                    limit = min(100, max(1, int(query.get("limit", ["20"])[0])))
                except ValueError:
                    limit = 20
                self._json({"scans": self.context.history.list_scans(user, limit)})
            elif path.startswith("/api/history/"):
                self._history_item(path.rsplit("/", 1)[-1])
            elif path == "/api/diff":
                self._diff(query)
            elif path.startswith("/api/report/"):
                self._report(path.rsplit("/", 1)[-1])
            else:
                self._json({"error": "not found"}, 404)
        except ValueError as exc:
            self._json({"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001
            log.exception("GET %s failed", path)
            self._json({"error": type(exc).__name__}, 500)

    def do_POST(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if not self._host_allowed():
            self._json({"error": "invalid Host header"}, 403)
            return
        if not self._origin_allowed():
            self._json({"error": "cross-origin request rejected"}, 403)
            return
        ctype = (self.headers.get("Content-Type") or "").split(
            ";", 1)[0].strip().lower()
        if ctype != "application/json":
            self._json({"error": "Content-Type must be application/json"}, 415)
            return
        if not self._authorized():
            self._json({"error": "unauthorized"}, 401)
            return
        if parsed.path != "/api/scan":
            self._json({"error": "not found"}, 404)
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._json({"error": str(exc)}, 400)
            return
        username = str(body.get("username", "")).strip()
        sites = body.get("sites")
        if isinstance(sites, str):
            sites = [x for x in re.split(r"[,\s]+", sites) if x]
        category = body.get("category")
        verify = bool(body.get("verify"))
        control = str(body.get("control") or "auto")
        try:
            payload = self.context.scan(username, sites, category,
                                        verify, control)
        except TimeoutError as exc:
            self._json({"error": str(exc)}, 429)
        except ValueError as exc:
            self._json({"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001
            log.exception("scan failed")
            self._json({"error": type(exc).__name__}, 500)
        else:
            self._json(payload)

    # -- api helpers -------------------------------------------------------
    def _history_item(self, raw_id):
        try:
            scan_id = int(raw_id)
        except ValueError:
            raise ValueError("invalid scan id")
        item = self.context.history.get_scan(scan_id)
        if item is None:
            self._json({"error": "scan not found"}, 404)
            return
        scan, rows = item
        results = []
        for row in rows.values():
            entry = dict(row)
            site = core.SITE_BY_NAME.get((row.get("site") or "").lower())
            entry["category"] = site.category if site else "other"
            results.append(entry)
        results.sort(key=lambda r: (r.get("category") or "",
                                    (r.get("site") or "").lower()))
        self._json({"scan": scan, "results": results})

    def _diff(self, query):
        username = query.get("username", [None])[0]
        raw_from = query.get("from", [None])[0]
        raw_to = query.get("to", [None])[0]
        if raw_from and raw_to:
            try:
                older = self.context.history.get_scan(int(raw_from))
                newer = self.context.history.get_scan(int(raw_to))
            except ValueError:
                raise ValueError("invalid scan id")
            if older is None or newer is None:
                self._json({"error": "scan not found"}, 404)
                return
            diff = diff_scans(older, newer)
        elif username:
            pair = self.context.history.latest_two(username)
            if pair is None:
                raise ValueError("need at least two stored scans for this user")
            diff = diff_scans(*pair)
        else:
            raise ValueError("username or from/to required")
        self._json({"diff": diff})

    def _report(self, raw_id):
        try:
            scan_id = int(raw_id)
        except ValueError:
            raise ValueError("invalid scan id")
        item = self.context.history.get_scan(scan_id)
        if item is None:
            self._json({"error": "scan not found"}, 404)
            return
        scan, rows = item
        results = _rows_to_results(scan, rows)
        markup = report.render_html(scan["username"], results, 0.0,
                                    __version__, None)
        self._html(markup)


def run_server(args, paint: core.Palette) -> int:
    host = args.host
    port = int(args.port)
    cfg = ServerConfig(
        host=host, port=port, token=args.token,
        threads=args.threads, timeout=args.timeout, retries=args.retries,
        delay=args.delay, backend=args.backend, proxy=args.proxy,
        cache_path=args.cache_path, cache_ttl=args.cache_ttl,
        no_cache=args.no_cache, history_path=args.history_path,
        no_history=args.no_history, adaptive=args.adaptive,
        per_host_limit=args.per_host_limit)
    ctx = ServerContext(cfg)
    if not is_loopback(host) and not cfg.token:
        print(paint("  ! refusing to bind to a non-loopback address without "
                    "an API token", "31"), file=sys.stderr)
        print(paint("    pass --token <secret> (or keep --host 127.0.0.1)",
                    "2"), file=sys.stderr)
        return 2
    httpd = make_server(ctx, host, port)
    actual_port = httpd.server_address[1]
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{shown_host}:{actual_port}/"
    print()
    print(paint(f"  mentalist {__version__} · web UI", "1;36"))
    print(paint(f"  {url}", "4"))
    print(paint(f"  {len(core.SITES)} sites · API token: "
                f"{'required' if cfg.token else 'disabled'} · Ctrl+C to stop",
                "2"))
    if not is_loopback(host):
        print(paint("  ! bound to a non-loopback address; traffic is HTTP, "
                    "put a TLS proxy in front for remote use", "33"))
    if args.open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
    try:
        httpd.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        print(paint("\n  server stopped", "2"))
    finally:
        httpd.server_close()
        ctx.close()
    return 0


INDEX_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>mentalist web</title>
<style>
:root{color-scheme:light dark;--bg:#f6f7f9;--panel:#fff;--text:#171a1f;
--muted:#6b7280;--line:#e5e7eb;--accent:#2563eb;--found:#15803d;
--found-bg:#dcfce7;--miss:#b91c1c;--miss-bg:#fee2e2;--unk:#a16207;
--unk-bg:#fef3c7;--err:#7e22ce;--err-bg:#f3e8ff;--skip:#6b7280;--skip-bg:#f3f4f6}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--panel:#171a21;
--text:#e5e7eb;--muted:#9ca3af;--line:#2a2f3a;--accent:#60a5fa;
--found:#4ade80;--found-bg:#12351f;--miss:#f87171;--miss-bg:#3a1414;
--unk:#fbbf24;--unk-bg:#3a2c0a;--err:#c084fc;--err-bg:#2c143a;
--skip:#9ca3af;--skip-bg:#1f2430}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);
font:15px/1.5 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.top{display:flex;gap:16px;align-items:center;justify-content:space-between;
padding:14px 22px;border-bottom:1px solid var(--line);background:var(--panel);
position:sticky;top:0;z-index:5;flex-wrap:wrap}
.brand{font-weight:800;letter-spacing:-.02em;font-size:18px}
.brand span{color:var(--muted);font-weight:500;font-size:12px}
.top .sites{color:var(--muted);font-size:12px}
.token input{background:var(--bg);border:1px solid var(--line);color:var(--text);
border-radius:8px;padding:7px 10px;font:inherit;font-size:12px;width:220px}
main{max-width:1100px;margin:0 auto;padding:24px 18px 60px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;
padding:16px;margin-bottom:18px}
.row{display:flex;gap:10px;flex-wrap:wrap}
input[type=text],select{background:var(--bg);border:1px solid var(--line);
color:var(--text);border-radius:9px;padding:10px 12px;font:inherit;min-width:0}
#username{flex:1;min-width:180px}
button{background:var(--accent);color:#fff;border:0;border-radius:9px;
padding:10px 16px;font:inherit;font-weight:600;cursor:pointer}
button.secondary{background:transparent;color:var(--text);
border:1px solid var(--line);font-weight:500}
button:disabled{opacity:.55;cursor:default}
.opts{display:flex;gap:16px;align-items:center;color:var(--muted);
font-size:13px;margin-top:12px;flex-wrap:wrap}
.opts label{display:flex;gap:6px;align-items:center}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));
gap:10px;margin-bottom:18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;
padding:12px 14px}
.card .n{display:block;font-size:24px;font-weight:800;line-height:1.1}
.card .l{color:var(--muted);font-size:11px;text-transform:uppercase;
letter-spacing:.08em}
.card.found .n{color:var(--found)}.card.not-found .n{color:var(--miss)}
.card.unknown .n{color:var(--unk)}.card.error .n{color:var(--err)}
.card.skipped .n{color:var(--skip)}
h2{font-size:16px;margin:22px 0 10px}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);
vertical-align:top}
th{font-size:11px;text-transform:uppercase;letter-spacing:.07em;
color:var(--muted);font-weight:600}
tr:last-child td{border-bottom:0}
a{color:inherit;text-decoration:none;border-bottom:1px solid var(--line);
word-break:break-all}a:hover{border-bottom-color:currentColor}
.badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:10px;
font-weight:800;letter-spacing:.04em;white-space:nowrap}
.found{color:var(--found);background:var(--found-bg)}
.not-found{color:var(--miss);background:var(--miss-bg)}
.unknown{color:var(--unk);background:var(--unk-bg)}
.error{color:var(--err);background:var(--err-bg)}
.skipped{color:var(--skip);background:var(--skip-bg)}
.muted{color:var(--muted);font-size:12px}
.hist{display:grid;gap:6px}
.hist button{display:grid;grid-template-columns:44px 1fr auto;gap:10px;
align-items:center;background:transparent;border:1px solid var(--line);
color:var(--text);border-radius:9px;padding:8px 10px;font-size:13px;
text-align:left;font-weight:400}
.hist button:hover{border-color:var(--accent)}
.diff{display:grid;gap:10px}
.diff h3{margin:0 0 6px;font-size:13px}
.err{color:var(--miss);min-height:18px;font-size:13px}
footer{max-width:1100px;margin:30px auto 0;padding:0 18px;color:var(--muted);
font-size:12px}
@media(max-width:640px){th:nth-child(3),td:nth-child(3){display:none}}
</style></head><body>
<div class="top">
  <div class="brand">mentalist <span>__VERSION__ · __SITES__ sites</span></div>
  <div class="token"><input id="token" type="password"
    placeholder="API token (if required)" autocomplete="off"></div>
</div>
<main>
  <form id="scan-form" class="panel">
    <div class="row">
      <input id="username" placeholder="username" autocomplete="off"
        spellcheck="false" required>
      <select id="category"><option value="">all categories</option></select>
      <button type="submit" id="scan-btn">Scan</button>
    </div>
    <div class="opts">
      <label><input type="checkbox" id="verify"> verify</label>
      <label><input type="checkbox" id="control"> control probe</label>
      <span id="status" class="muted"></span>
    </div>
    <div id="error" class="err"></div>
  </form>
  <section id="summary" class="cards"></section>
  <section id="diff"></section>
  <h2 id="results-title" style="display:none">Results</h2>
  <section id="results"></section>
  <h2>History</h2>
  <section id="history" class="hist"></section>
</main>
<footer>Local instance · Developed by <a href="https://github.com/kadirkayacan"
target="_blank" rel="noopener noreferrer">@kadirkayacan</a> · only publicly
visible profile data · UNKNOWN means the site could not be judged reliably.</footer>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",
  ">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const STATUS={FOUND:["FOUND","found"],NOT_FOUND:["NOT FOUND","not-found"],
  UNKNOWN:["UNKNOWN","unknown"],ERROR:["ERROR","error"],SKIPPED:["SKIP","skipped"]};
let token=sessionStorage.getItem("mentalist-token")||"";
$("token").value=token;
$("token").addEventListener("change",()=>{
  token=$("token").value.trim();
  sessionStorage.setItem("mentalist-token",token);
  loadMeta();
  loadHistory();
});
async function api(path,opts={}){
  const headers=Object.assign({"Content-Type":"application/json"},opts.headers||{});
  if(token)headers["X-API-Key"]=token;
  const res=await fetch(path,Object.assign({},opts,{headers}));
  let data={};
  try{data=await res.json();}catch(e){}
  if(res.status===401){$("token").focus();throw new Error("API token required");}
  if(!res.ok)throw new Error(data.error||("HTTP "+res.status));
  return data;
}
function badge(status){const [label,cls]=STATUS[status]||[status,"unknown"];
  return `<span class="badge ${cls}">${esc(label)}</span>`;}
function link(url){if(!url)return "";const safe=esc(url);
  if(/^https?:\/\//i.test(url))return `<a href="${safe}" target="_blank"
  rel="noopener noreferrer">${safe}</a>`;return safe;}
function renderSummary(summary){
  const order=["FOUND","NOT_FOUND","UNKNOWN","ERROR","SKIPPED"];
  $("summary").innerHTML=order.map(k=>{
    const [label,cls]=STATUS[k];return `<div class="card ${cls}">
    <span class="n">${summary[k]??0}</span><span class="l">${esc(label)}</span></div>`;
  }).join("");
}
function renderResults(results,username){
  $("results-title").style.display="block";
  $("results-title").textContent=`Results · ${username}`;
  if(!results.length){$("results").innerHTML='<div class="panel muted">No results.</div>';return;}
  const rows=results.map(r=>`<tr><td>${badge(r.status)}</td>
    <td><strong>${esc(r.site)}</strong></td><td>${esc(r.category||"")}</td>
    <td>${link(r.url)}</td><td class="muted">${esc(r.evidence||"")}
    ${r.http_status?`<br>${r.http_status} · ${r.elapsed_ms||0} ms`:""}
    ${r.cached?"<br>cached":""}</td></tr>`).join("");
  $("results").innerHTML=`<div class="panel"><table><thead><tr><th>Status</th>
    <th>Site</th><th>Category</th><th>URL</th><th>Details</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
}
function renderDiff(diff){
  if(!diff){$("diff").innerHTML="";return;}
  const block=(items,kind,extra)=>!items.length?"":`<div class="panel">
    <h3>${kind} (${items.length})</h3><table><thead><tr><th>Site</th>
    <th>${extra?"Change":"URL"}</th></tr></thead><tbody>${items.map(i=>`<tr>
    <td>${esc(i.site)}</td><td>${extra?esc((i.prev_status||"?")+" → "+(i.status||"?")):link(i.url)}</td>
    </tr>`).join("")}</tbody></table></div>`;
  const parts=[block(diff.added||[],"New accounts"),block(diff.removed||[],"Lost accounts"),
    block(diff.changed||[],"Status changes",true)].filter(Boolean).join("");
  $("diff").innerHTML=`<h2>Changes since scan #${esc(diff.prev?.id??"?")}</h2>
    <div class="diff">${parts||'<div class="panel muted">No changes.</div>'}</div>`;
}
async function loadMeta(){
  try{
    const cats=await api("/api/categories");
    const sel=$("category");
    sel.innerHTML='<option value="">all categories</option>';
    Object.entries(cats.categories||{}).sort().forEach(([name,n])=>{
      const o=document.createElement("option");o.value=name;
      o.textContent=`${name} (${n})`;sel.appendChild(o);
    });
  }catch(e){$("error").textContent=e.message;}
}
async function loadHistory(){
  try{
    const data=await api("/api/history?limit=12");
    const scans=data.scans||[];
    if(!scans.length){$("history").innerHTML='<div class="muted">No stored scans yet.</div>';return;}
    $("history").innerHTML=scans.map(s=>`<button type="button"
      data-id="${s.id}" data-user="${esc(s.username)}">
      <span class="muted">#${s.id}</span>
      <span><strong>${esc(s.username)}</strong>
      <span class="muted"> · ${new Date(s.finished_at*1000).toLocaleString()}</span></span>
      <span class="muted">${s.found} found · ${s.site_count} sites</span>
      </button>`).join("");
    $("history").querySelectorAll("button").forEach(btn=>{
      btn.addEventListener("click",()=>openScan(Number(btn.dataset.id)));
    });
    const latest=scans[0];
    if(latest&&!$("diff").innerHTML&&scans.length>1){
      // Show a quick diff for the latest scan on first load.
      try{
        const d=await api("/api/diff?username="+encodeURIComponent(latest.username));
        renderDiff(d.diff);
      }catch(e){}
    }
  }catch(e){$("history").innerHTML=`<div class="err">${esc(e.message)}</div>`;}
}
async function openScan(id){
  try{
    $("error").textContent="";
    const data=await api("/api/history/"+id);
    const scan=data.scan;
    const results=data.results||[];
    const summary={FOUND:0,NOT_FOUND:0,UNKNOWN:0,ERROR:0,SKIPPED:0};
    results.forEach(r=>{summary[r.status]=(summary[r.status]||0)+1;});
    renderSummary(summary);renderResults(results,scan.username);$("diff").innerHTML="";
    $("status").textContent=`scan #${id} · ${new Date(scan.finished_at*1000).toLocaleString()}`;
  }catch(e){$("error").textContent=e.message;}
}
$("scan-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const username=$("username").value.trim();
  if(!username)return;
  const btn=$("scan-btn");btn.disabled=true;
  $("error").textContent="";
  $("status").textContent="scanning… this can take 20-30 seconds";
  try{
    const payload={username,category:$("category").value||null,
      verify:$("verify").checked,control:$("control").checked?"all":"off"};
    const data=await api("/api/scan",{method:"POST",body:JSON.stringify(payload)});
    renderSummary(data.summary);renderResults(data.results,data.username);
    renderDiff(data.diff);
    $("status").textContent=`${data.site_count} sites · ${data.elapsed}s`;
    await loadHistory();
  }catch(err){$("error").textContent=err.message;
    $("status").textContent="";}
  finally{btn.disabled=false;}
});
loadMeta();
loadHistory();
</script></body></html>"""
