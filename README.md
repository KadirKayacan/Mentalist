# Mentalist

[![CI](https://github.com/KadirKayacan/Mentalist/actions/workflows/ci.yml/badge.svg)](https://github.com/KadirKayacan/Mentalist/actions/workflows/ci.yml)
[![Docs](https://github.com/KadirKayacan/Mentalist/actions/workflows/docs.yml/badge.svg)](https://kadirkayacan.github.io/Mentalist/)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://github.com/KadirKayacan/Mentalist)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Benchmark](https://img.shields.io/endpoint?url=https://kadirkayacan.github.io/Mentalist/assets/benchmark.json)](https://kadirkayacan.github.io/Mentalist/benchmark/)

**Mentalist** is a terminal-based **verified** username search. It works like
Sherlock/maigret, but never guesses from a single HTTP status code: every site
carries a detection rule written by measuring real behaviour. When it cannot be
sure, it returns **UNKNOWN** — it never produces a wrong "found / not found".

Developed by **[@kadirkayacan](https://github.com/kadirkayacan)**.

**514 standard platforms** + **2 browser-only** (Instagram, Trakt) plus an
optional **11,113-site full catalog** (`--full`, derived from Maigret). By default only platforms with an
**existing account** are shown; use `--all` to see every result.

Security platforms, LinkedIn, TikTok, Threads, Facebook, Spotify, Behance,
Vimeo, developer communities, social networks, design, music, games, blogs,
freelance and more.

Zero mandatory runtime dependencies (Python standard library). If `curl` is
available it is used automatically as a fallback HTTP engine.

```
$ ./mentalist.py torvalds

  mentalist 2.19.1  ·  514 sites  ·  2026-12-13 16:30

  torvalds  ·  79 found  ·  514 sites checked

  ┌──────────────┬──────────┬──────────────────────────────────────────────────┐
  │ SITE         │ CATEGORY │ URL                                              │
  ├──────────────┼──────────┼──────────────────────────────────────────────────┤
  │ GitHub       │ coding   │ https://github.com/torvalds                      │
  │ Keybase      │ coding   │ https://keybase.io/torvalds                      │
  │ TikTok       │ social   │ https://www.tiktok.com/@torvalds                 │
  │ Spotify      │ music    │ https://open.spotify.com/user/torvalds           │
  │ Letterboxd   │ other    │ https://letterboxd.com/torvalds/                 │
  └──────────────┴──────────┴──────────────────────────────────────────────────┘

  + 413 not found · 22 unknown hidden   (--all to show every site)

  ┌─ Summary ─────────────────────────────────────────────────┐
  │  ✔ 79 found   ✘ 413 not found   ? 22 unknown              │
  │  514 sites · 514 checks · 50.2s · 10 threads · 10.2 req/s │
  └───────────────────────────────────────────────────────────┘
```

## Why another tool?

Known problems with tools like Sherlock/maigret:

* **Soft-404**: the site returns 200 but the page says "no such user" → false **FOUND**.
* **Cloudflare / bot wall**: returns 403 → false **NOT_FOUND** or silently skipped.
* **Login/JS wall**: every user gets the same 200 page → meaningless result.
* **Redirects**: a missing user is redirected to the home/login page, and because
  it is still 200 it is treated as "exists".

Mentalist combines several signals per site to tell these cases apart:

| Signal | Example |
|---|---|
| HTTP status code | GitHub: 404 = absent, 200 = present; LinkedIn: 999 = hidden/blocked → UNKNOWN |
| Redirect target | HackerRank: `/profile/x` → `/x` = absent; TryHackMe: `/not-found` |
| Title (`<title>`) | Telegram: `Telegram: View @x` exists, `Telegram: Contact @x` does not |
| Page text | Steam: `Steam Community :: Error`; Hashnode: `User not found` |
| Body length | Hacker News: a 13-byte "No such user." = absent |
| JSON field | Duolingo: `"users":[]`; AniList: `"User":null`; Kitsu: `"data":[]` |
| Profile URL pattern | osu!: `/users/12345`, Goodreads: `/user/show/12345` |
| Login wall | StoryGraph: `/users/sign_in` = hidden profile → `UNKNOWN` |

Every rule was written by comparing a **real existing user** with a
**non-existent random user**. On Discourse communities the built-in `system`
account was used as a reference. `--selftest` re-checks these rules live at any
time.

## Features

* 514 standard platforms + 2 browser-only (Instagram, Trakt)
* Optional **full catalog**: 11,113 sites with `--full`
* Optional **OSINT correlation** (`--correlate`): shared avatars, links and bios
* **OSINT case bundle** (`--intel DIR`): graph, Obsidian note, Maltego CSV, JSON
* **Evidence manifests** (`--manifest`): body/title hashes, timestamps and
  manifest SHA-256; optional GPG signing with `--sign-key`
* **Site health** (`--site-health`): live PASS/FAIL/SKIP report per site
* **Optional browser mode** (`--browser`): Playwright + cookies for Instagram
  and Trakt
* **Recursive username discovery** (`--recursive`): @mentions, sameAs and
  profile links, up to depth 3
* **Advanced profile metadata**: name, bio, location, website, joined,
  followers, following, handles and sameAs
* **Persistent case management** (`mentalist case`): targets, scans and notes
* **Benchmark harness** vs Sherlock and Maigret (`tools/benchmark.py`)
* **FOUND-only output by default**; `--all` shows everything
* `FOUND` / `NOT_FOUND` / `UNKNOWN` / `ERROR` / `SKIPPED` states
* Boxed table, colours, clickable URLs (OSC-8), live progress
* **Real profile URL** display for sites queried through APIs/readers
* Multiple usernames, category and site filters
* JSON / CSV output, clean URL list (`--urls`)
* **Strict verification by default**: every `FOUND` is control-probed with a
  random username and re-checked; unverified results become `UNKNOWN`
* Result verification / soft-404 control with `--verify` and `--control`
* Inspect every rule and its evidence with `--explain`
* Environment, network and reader diagnostics with `--doctor`
* Live rule validation with `--selftest`
* TOML configuration (`--init-config`, `--config`)
* SQLite result cache (`--cache-ttl`, `--no-cache`, `--clear-cache`)
* `Retry-After` support and a per-host circuit breaker
* Proxy rotation with `--proxy-file`
* Configurable logging (`--log-level`, `--log-file`)
* Concurrent requests, polite per-host delay, backoff retry for 429/5xx
* Cloudflare/anti-bot detection → `UNKNOWN`
* Automatic `curl` fallback when needed (different TLS/HTTP2 fingerprint)
* API-backed sites: Wikipedia/Wikimedia, AniList, Kitsu, Minecraft, DMOJ, Letterboxd RSS…
* Packaged: `pipx install <repo>`, `python -m mentalist`, Docker
* Local scan history (SQLite) and change tracking with `--diff`
* Self-contained **HTML report** (`--html`)
* `--watch` mode + Slack / Discord / Telegram / generic webhook notifications
* Local **web UI + JSON API** (`mentalist serve`)
* **MCP server** (`mentalist mcp`) for AI agents
* **Site plugin packs** via `sites.d/*.toml`
* **Terminal TUI** (`mentalist tui`) — results, history and diff on one screen
* MkDocs **documentation site** and GitHub Pages workflow
* **Homebrew formula** generated from the GitHub release sdist and tap automation
* `--deadline`, cancellation, progress with ETA and **streaming JSONL**
* Live rule health check with `--doctor --deep`
* Host-based scheduler and adaptive rate limiting
* Optional **httpx / HTTP2** backend (`pip install 'httpx[http2]'`)
* **Site rule packs**: export, SHA-256 verified update, info/remove
* **Multi-process scanning** (`--processes N`)

## Installation

### Install from GitHub (recommended)

```bash
pipx install git+https://github.com/KadirKayacan/Mentalist.git
# or pin a release:
pipx install "git+https://github.com/KadirKayacan/Mentalist.git@v2.19.1"
mentalist --version
```

Every release attaches a wheel and an sdist to GitHub Releases:

```bash
python3 -m pip install \
  https://github.com/KadirKayacan/Mentalist/releases/download/v2.19.1/mentalist-2.19.1-py3-none-any.whl
```

### From source

```bash
git clone https://github.com/KadirKayacan/Mentalist.git
cd Mentalist
python3 -m mentalist --version
./mentalist.py --version      # compatibility launcher
```

Python **3.11+** is required. There are no runtime dependencies; when `curl` is
available it is used automatically as a fallback engine for some Cloudflare
sites (disable with `--backend urllib`).

### Docker

```bash
docker build -t mentalist .
docker run --rm mentalist torvalds
TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
docker run --rm -p 8765:8765 mentalist serve --host 0.0.0.0 --token "$TOKEN"
echo "$TOKEN"   # paste into the web UI
docker run --rm -i mentalist mcp
```

The image runs as a non-root user. A non-loopback bind without `--token` is
refused.

### Homebrew

A tap formula is generated from the sdist attached to each GitHub release:

```bash
brew install <tap>/mentalist
```

Generate a formula locally:

```bash
python -m mentalist.homebrew 2.19.1 --github-release --output mentalist.rb
brew install --build-from-source ./mentalist.rb
```

## Usage

```bash
# one username, curated catalog (only found accounts are shown)
./mentalist.py torvalds

# optional browser mode for login/JS-walled sites
./mentalist.py USER --browser -s instagram
./mentalist.py USER --browser --cookies cookies.txt -s instagram,trakt

# maximum coverage: 11,113 sites (takes several minutes)
./mentalist.py --full torvalds

# recursive discovery from public profile metadata
./mentalist.py torvalds --recursive --depth 1 --max-discovered 5

# compare public profile metadata (not identity proof)
./mentalist.py torvalds --correlate

# write a complete OSINT case bundle
./mentalist.py torvalds --intel cases/linus \
  --case "LINUS-2026-001" --note "First pass"

# signed evidence manifest
./mentalist.py torvalds --manifest evidence.json --sign-key 0xKEYID
gpg --verify evidence.json.asc evidence.json

# live rule health report
./mentalist.py --site-health --health-json health.json --health-html health.html

# also show missing / unknown results
./mentalist.py torvalds --all

# detailed output (HTTP code, latency, confidence)
./mentalist.py torvalds -v

# multiple usernames
./mentalist.py torvalds linus john

# specific sites / categories
./mentalist.py torvalds -s github,gitlab,keybase
./mentalist.py torvalds -s "TryHackMe,HackerOne,LinkedIn"
./mentalist.py torvalds -c security
./mentalist.py torvalds -c coding,social
./mentalist.py torvalds -x medium,twitch

# read from a file (one username per line)
./mentalist.py --file users.txt

# save output
./mentalist.py torvalds --json results.json --csv results.csv

# scan control
./mentalist.py torvalds --deadline 60      # upper bound per username
./mentalist.py torvalds --jsonl stream.jsonl # write each result as it completes
./mentalist.py torvalds --backend httpx     # optional HTTP/2 + pooling
./mentalist.py torvalds --no-adaptive       # disable automatic delay growth
./mentalist.py torvalds --per-host-limit 1  # one request per host at a time
./mentalist.py torvalds --processes 4       # distribute host groups over 4 processes

# clean URL list / quiet mode
./mentalist.py torvalds --urls
./mentalist.py torvalds -q          # username<TAB>site<TAB>URL

# strict verification is on by default; disable it for a faster scan
./mentalist.py torvalds --no-strict

# confirm FOUND results with a second request (implied by strict)
./mentalist.py torvalds --verify

# display options
./mentalist.py torvalds --compact   # borderless aligned rows
./mentalist.py torvalds --wide      # do not shorten URLs
./mentalist.py torvalds --no-hyperlinks --no-color

# site list and live test
./mentalist.py --list-sites
./mentalist.py --list-sites -c security
./mentalist.py --selftest

# proxy / timeout / concurrency
./mentalist.py torvalds --proxy http://127.0.0.1:8080 -t 20 --timeout 20

# configuration
./mentalist.py --init-config
./mentalist.py --config mentalist.toml torvalds

# diagnostics and rule explanation
./mentalist.py --doctor
./mentalist.py torvalds --explain
./mentalist.py torvalds --control all

# cache
./mentalist.py torvalds --no-cache
./mentalist.py torvalds --cache-ttl 600
./mentalist.py --clear-cache

# proxy file / log
./mentalist.py torvalds --proxy-file proxies.txt
./mentalist.py torvalds --log-level INFO --log-file mentalist.log

# history / change tracking / report
./mentalist.py torvalds --diff              # compare with the previous scan
./mentalist.py --diff-only torvalds         # compare the last two scans offline
./mentalist.py --history                    # list stored scans
./mentalist.py --clear-history
./mentalist.py torvalds --html report.html

# watch + notifications
./mentalist.py torvalds --watch --interval 3600 \
  --slack-webhook https://hooks.slack.com/services/...
./mentalist.py torvalds --watch --notify-on found \
  --discord-webhook https://discord.com/api/webhooks/...
./mentalist.py --test-notify --slack-webhook https://hooks.slack.com/services/...

# web UI + API
./mentalist.py serve
./mentalist.py serve --port 9000 --token "$MENTALIST_TOKEN"

# terminal TUI
./mentalist.py tui

# MCP server (stdio)
./mentalist.py mcp

# site plugins
./mentalist.py --sites-dir ./sites.d --list-sites

# site rule packs
./mentalist.py export-sites pack.json
./mentalist.py update-sites https://example.com/pack.json --sha256 <hex>
./mentalist.py --pack-info
./mentalist.py --remove-sites-pack
```

## Configuration

Override the defaults with TOML. Search order: `--config` → `$MENTALIST_CONFIG`
→ `./mentalist.toml` → `~/.config/mentalist/config.toml`.

```bash
./mentalist.py --init-config          # writes mentalist.toml
./mentalist.py --config mentalist.toml torvalds
```

```toml
threads = 12
timeout = 15
retries = 2
delay = 0.5
backend = "auto"          # auto | urllib | curl | httpx
control = "auto"          # auto | all | off
strict = true             # verify every FOUND (control + second request)
full = false              # load the 11k Maigret-derived catalog
correlate = false         # compare public profile metadata
recursive = false         # discover usernames from public metadata
depth = 1                 # recursion depth (1-3)
max_discovered = 10       # cap on discovered usernames
cache = true
cache_ttl = 3600
circuit_breaker = true
color = true
hyperlinks = true

# proxy = "http://127.0.0.1:8080"
# proxy_file = "proxies.txt"
# sites = "github,linkedin,security"
# exclude = "medium,twitch"
# log_level = "INFO"
# all = true
# json = "results.json"
# deadline = 60            # seconds (0 = off)
# adaptive = true          # increase per-host delay when blocked
# per_host_limit = 2       # max concurrent requests per host
# processes = 1            # multi-process scanning (1 = off)
# jsonl = "results.jsonl"  # streaming
# history = true
# history_path = "~/.local/share/mentalist/history.db"
# html = "report.html"

# watch = true
# interval = 3600
# max_runs = 0
# notify_on = "changes"
# slack_webhook = "https://hooks.slack.com/services/..."
# discord_webhook = "https://discord.com/api/webhooks/..."
# webhook = "https://example.com/hook"
# telegram_token = "123456:ABC..."
# telegram_chat = "-1001234567890"

# web UI / API
# serve_host = "127.0.0.1"
# serve_port = 8765
# serve_token = "<random-token>"
```

CLI flags always override the config file. Unknown keys and invalid values fail
at startup.

## Diagnostics and reliability

* **`--doctor`** — checks Python, `curl`, config, cache, DNS, TLS, HTTP and
  `r.jina.ai` access. `--doctor --deep` probes one site from each category live.
* **`--explain`** — prints the HTTP status, evidence and the rule that fired for
  every result (output automatically switches to `--all`).
* **`--control auto|all|off`** — compares FOUND results against a random control
  username. If the control is also "found", the result is downgraded to
  `UNKNOWN` (soft-404 protection). Strict mode uses `all`.
* **Strict mode (default)** — `--strict` is on unless `--no-strict` is passed.
  It control-probes every FOUND result, repeats the check, and downgrades any
  result that cannot be confirmed. `-v` shows `verified` for confirmed rows.
* **Cache** — `~/.cache/mentalist/cache.db`, 6 hours by default. `--no-cache`,
  `--cache-ttl`, `--clear-cache`, `--cache-path`. `UNKNOWN` and `ERROR` results
  are never cached, so temporary blocks do not become permanent.
* **Circuit breaker** — requests stop when the same host keeps blocking
  (`--circuit-breaker/--no-circuit-breaker`).
* **Retry-After** — the wait time in 429/503 responses is respected.
* **Logging** — `--log-level DEBUG|INFO|WARNING|ERROR` and `--log-file`.

### History, `--diff` and HTML report

Every scan is written to a local SQLite database
(`~/.local/share/mentalist/history.db`). It stays local; disable it with
`--no-history` or move it with `--history-path`.

```bash
mentalist torvalds                 # new scan + history entry
mentalist torvalds --diff          # show changes since the previous scan
mentalist --diff-only torvalds     # compare the last two entries without network
mentalist --history torvalds       # list stored scans
mentalist --clear-history
mentalist torvalds --html report.html
```

`--diff` reports three groups:

* **NEW** — accounts that appeared,
* **LOST** — accounts that disappeared,
* **CHANGE** — status changes (e.g. `UNKNOWN → FOUND`).

The HTML report is a single file (no external CSS/JS): summary cards, category
breakdown, the full result table and, when available, the change section. With
multiple usernames the file name becomes `report-<username>.html`.

### Watch mode and notifications

`--watch` scans on every cycle, records history and reports changes. History is
enabled by default and cannot be combined with `--no-history`.

```bash
# scan hourly, send changes to Slack
mentalist torvalds --watch --interval 3600 \
  --slack-webhook https://hooks.slack.com/services/...

# every 10 minutes, notify only for NEW accounts
mentalist torvalds --watch --interval 600 --notify-on found \
  --discord-webhook https://discord.com/api/webhooks/...

# Telegram
mentalist torvalds --watch \
  --telegram-token 123456:ABC... --telegram-chat -1001234567890

# one-off scan + change notification
mentalist torvalds --diff --slack-webhook https://hooks.slack.com/services/...

# test the channels
mentalist --test-notify --slack-webhook https://hooks.slack.com/services/...
```

| Option | Meaning |
|---|---|
| `--notify-on changes` | Only when accounts are added/lost/changed (default) |
| `--notify-on found` | Only for newly found accounts |
| `--notify-on all` | Send a summary every cycle |
| `--max-runs N` | Stop after N cycles (for testing) |
| `--no-notify` | Ignore channels configured in the config file |
| `--test-notify` | Send a test message |

Notification text includes new/lost/changed accounts and their URLs. Webhook
URLs and bot tokens are treated as **secrets** and are never logged. Keep
`mentalist.toml` with restrictive permissions.

Environment variables can be used to keep secrets out of the command line
(CLI > env > config):

```bash
export MENTALIST_SLACK_WEBHOOK="https://hooks.slack.com/services/..."
export MENTALIST_DISCORD_WEBHOOK="https://discord.com/api/webhooks/..."
export MENTALIST_WEBHOOK="https://example.com/hook"
export MENTALIST_TELEGRAM_TOKEN="123456:ABC..."
export MENTALIST_TELEGRAM_CHAT="-1001234567890"
```

### Web UI and JSON API

```bash
mentalist serve                         # http://127.0.0.1:8765/
mentalist serve --port 9000
mentalist serve --open                  # open a browser

# network access requires a token:
export MENTALIST_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
mentalist serve --token "$MENTALIST_TOKEN"               # Bearer / X-API-Key
mentalist serve --host 0.0.0.0 --token "$MENTALIST_TOKEN"
```

The UI has a username form, category filter, `verify` / `control` options,
summary cards, a full result table, history and a diff view. It is a single page
with no external JS/CSS. It binds to `127.0.0.1` by default; a non-loopback bind
without `--token` is refused.

API endpoints:

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | version, site count, category count |
| `GET` | `/api/sites` | all sites (category, confidence, third_party) |
| `GET` | `/api/categories` | category breakdown |
| `POST` | `/api/scan` | `{"username": "...", "sites": [...], "category": "...", "verify": false, "control": "auto"}` |
| `GET` | `/api/history?username=...&limit=20` | stored scans |
| `GET` | `/api/history/{id}` | scan + results |
| `GET` | `/api/diff?username=...` | difference between the last two scans |
| `GET` | `/api/diff?from=1&to=2` | two specific scans |
| `GET` | `/api/report/{id}` | HTML report for a stored scan |

```bash
curl -H "X-API-Key: $MENTALIST_TOKEN" http://127.0.0.1:8765/api/health
curl -H "X-API-Key: $MENTALIST_TOKEN" -H "Content-Type: application/json" \
  -d '{"username":"torvalds","sites":["github","linkedin"]}' \
  http://127.0.0.1:8765/api/scan
```

The server binds to loopback only by default and applies CSP, `X-Frame-Options`,
`nosniff` and a 64 KB request body limit. Cross-origin writes and non-JSON
`POST` bodies are rejected; tokens are never logged.

With Docker:

```bash
TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
docker run --rm -p 8765:8765 mentalist serve --host 0.0.0.0 --token "$TOKEN"
```

### States

| State | Meaning |
|---|---|
| `FOUND` | The profile exists |
| `NOT_FOUND` | No profile (or it is not public) |
| `UNKNOWN` | The site blocked us / no decision — **no guessing** |
| `ERROR` | Network error, timeout, TLS failure |
| `SKIPPED` | The username is invalid for that site (e.g. a dot on subdomain sites) |

With `--verify`, FOUND results are checked a second time; inconsistent results
become `UNKNOWN`.

### Exit codes

* `0` — at least one `FOUND`
* `1` — no `FOUND`
* `2` — usage error

Suitable for scripts together with `-q`.

### Terminal TUI

```bash
mentalist tui
```

Username input, category selection, result list, history and selected-result
details on a single screen. Scans run in the background; the interface does not
freeze.

| Key | Action |
|---|---|
| `Tab` | switch between input / results / history panels |
| `Enter` | scan (input) · open URL (result) · load scan (history) |
| `↑ ↓` / `j k` | move selection |
| `[` `]` | change category |
| `a` | found only / all results |
| `d` | diff of the last two scans |
| `r` | rescan |
| `R` | refresh history |
| `o` | open the selected URL |
| `?` | help |
| `Esc` | quit (`q` also quits outside the input panel) |

No extra dependencies (`curses`). On Windows install `windows-curses`. The TUI
needs an interactive terminal; in pipes/CI use `mentalist serve` or the normal
CLI.

## Site plugins (`sites.d`)

Add a new platform without touching the code. `Site` fields are written as TOML:

```toml
# sites.d/example.toml
[[site]]
name = "Example"
url = "https://example.com/{u}"
category = "other"
nf_status = [404]
nf_body = ["User not found"]
# display_url = "https://example.com/@{u}"
test_found = "real_user"
test_missing = "zzq9nope7t2"
```

Search order: `--sites-dir` → `$MENTALIST_SITES_DIR` → `./sites.d` →
`~/.config/mentalist/sites.d`. Disable with `--no-plugins`.

- Regex fields are compiled while loading; an invalid plugin stops with a clear
  message.
- If a built-in site has the same name, the plugin is skipped.
- Plugins are also visible to `--list-sites`, `--selftest`, `serve` and `mcp`.

### Remote site rule packs

Export the current rules as a JSON pack, or install a checksum-verified pack:

```bash
mentalist export-sites pack.json
sha256sum pack.json
mentalist update-sites https://example.com/pack.json --sha256 <hex>
mentalist --pack-info
mentalist --remove-sites-pack
```

- **SHA-256 is required** for remote packs; use `--allow-unsigned` only for
  sources you trust.
- All sites are validated before the pack is written; writes are atomic and the
  previous pack is kept as `remote.json.bak`.
- `--dry-run` validates only and writes nothing.
- `--plugins-only` exports just the local plugin sites.
- The default destination is `~/.config/mentalist/sites.d`; override it with
  `--sites-dest`.

## MCP server (AI agents)

`mentalist mcp` speaks newline-delimited JSON-RPC 2.0 over stdio; stdout is
reserved for the protocol and logs go to stderr.

Claude Desktop configuration:

```json
{
  "mcpServers": {
    "mentalist": {"command": "mentalist", "args": ["mcp"]}
  }
}
```

| Tool | Description |
|---|---|
| `scan_username` | scan a username (`sites`, `category`, `verify`, `control`, `all`) |
| `list_sites` | list platforms (category filter) |
| `get_history` | stored scans |
| `diff_scans` | compare two scans or the last two entries |
| `health` | version, site and category counts |

`scan_username` returns both readable text and JSON as `structuredContent`.

## How it works

1. **Selection**: the username is inserted into the site template; for sites
   that use a subdomain (Tumblr, WordPress, Blogspot, Gumroad, Teachable,
   Cargo…) invalid characters are filtered out and that site is skipped.
2. **Request**: urllib with realistic headers, cookie support, up to 6
   redirects, gzip/deflate decoding and a 1.5 MB body limit. Sites that require
   POST/JSON (AniList) are supported.
3. **Anti-bot check**: 202/401/403/429/451/503/999 and Cloudflare/DDoS-Guard/
   Anubis signatures → `UNKNOWN`.
4. **Rule engine**: site-specific "missing" signals → "found" signals → generic
   2xx.
5. **curl fallback**: Python's TLS/HTTP2 fingerprint is blocked by some sites;
   the request is retried with `curl` and the better result is used.
6. **Reader fallback**: TikTok, Threads, Facebook, Spotify, Behance and Weibo are
   queried through the `r.jina.ai` reader because of login/JS walls. If the
   reader is blocked too, the result is `UNKNOWN`.
7. **Verification** (`--verify`): FOUND results are confirmed with a second
   request.
8. **Cache**: FOUND/NOT_FOUND/SKIPPED results are served from SQLite for the TTL;
   UNKNOWN and ERROR are not stored, so temporary blocks do not become permanent.
9. **Control** (`--control`): on medium-confidence sites FOUND results are
   compared with a random username; if the control is found too, the result is
   downgraded to `UNKNOWN`.

Requests are **grouped by host**: sites on the same host are scanned with at most
`--per-host-limit` (default 2) concurrent requests, preventing thread starvation
and uncontrolled parallel load on one server. `--per-host-limit 1` makes scanning
fully sequential. The per-host delay starts at `--delay` and grows
**adaptively** (up to 30 s) on 429/403/5xx, then decays on successful responses
(`--no-adaptive` disables this). 429/5xx responses are retried with
`Retry-After` support (`--retries`, default 1). 514 sites are typically scanned
in 40–70 seconds.

With `--processes N`, host groups are distributed across N worker processes;
each host is scanned by a single process, so one server never receives
multi-process load. History, control probing and verification stay in the main
process. `--processes` is off by default (thread mode is usually enough for
network-bound scans).

The optional `httpx` backend uses HTTP/2 and connection pooling:

```bash
pip install "httpx[http2]"
mentalist torvalds --backend httpx
```

## Covered sites (514 curated / 11,113 full)

Full list and categories: `./mentalist.py --list-sites` (add `--full` for the
complete catalog).

| Source | Entries |
|---|---:|
| Sherlock | 481 |
| Maigret | 11,071 raw / 10,335 active |
| **Mentalist standard** | **514** |
| **Mentalist browser-only** | **2** (Instagram, Trakt) |
| **Mentalist `--full`** | **11,113 (10,699 Maigret pack + 514 standard; 100 overlap)** |

`--full` includes Maigret's disabled entries and skips adult/piracy entries; its
rules are conservative (`low`/`medium` confidence) and every FOUND still goes
through strict verification. Use `--deadline` to cap long full scans.

The 514 standard sites are 232 curated + 182 extended + 100 promoted Discourse
forums. The 100 promoted forums are generated by `tools/promote_maigret.py`
from Maigret's standard Discourse engine rules and remain strict-verified.

The sections below list the 232 curated platforms. The 182 **extended** sites
(Mastodon/Lemmy instances, forums, marketplaces and regional networks) are
included by default; every extended rule was derived by probing a real account and
two random accounts. Use `--list-sites` for the complete list.

### 🔐 Security (10)
**TryHackMe**, **HackerOne**, **Bugcrowd**, **HackThisSite**, **CyberDefenders**,
**Infosec Exchange** (Mastodon), **Privacy Guides**, **Bitwarden Community**,
**Signal Community**, **Let's Encrypt Community**

### 💻 Coding and developer communities (58)
GitHub, GitHub Gist, GitLab, Bitbucket, Codeberg, Sourcehut, Gitea, Gitdab, Docker Hub, Hugging Face,
Keybase, Packagist, RubyGems, NuGet, Codeforces, CodeChef, AtCoder, CodeWars, Exercism,
HackerRank, Hacker News, Dev.to, Hashnode, Scratch, StackBlitz, Lobsters, Kattis, Hex.pm,
HackerEarth, Scrimba, DMOJ, Devpost, Devfolio; plus Python, Rust, Julia, freeCodeCamp,
PyTorch, Kotlin, Gradle, Arduino, PlatformIO, n8n, Netlify, Auth0, Posit, Elastic, HashiCorp,
Grafana, Traefik, GitLab, Docker, Grok, Discourse Meta forums; V2EX, Cnblogs,
Ruby China, Habr.

### 👥 Social (31)
Telegram, Bluesky, Mastodon, Tumblr, VK, X (Twitter), Reddit, Pinterest, 9GAG, Disqus, Vero,
Pixelfed, Misskey, Clapper, Couchsurfing, **TikTok**, **Threads**, **Facebook**,
**Ekşi Sözlük**, **DonanımHaber**, **Pikabu**, **Weibo**;
Hachyderm, mstdn.social, mas.to, mstdn.jp, Pawoo, Universeodon, mstdn.party,
Vivaldi Social, ohai.social.

### ✍️ Writing / blogs / publishing (30)
Medium, Substack, WordPress, Blogspot, Weebly, LiveJournal, HackerNoon, Goodreads, StoryGraph, Academia.edu,
Hardcover, Open Library, Scribd, SlideShare, Tapas, Inkitt, Overblog, Canalblog, Eklablog,
GitBook, Buttondown, ConvertKit (Kit), Paragraph, Speaker Deck, Ameba, FC2 Blog,
Seesaa Blog, Naver Blog, Tistory, Hatena Blog.

### 🎨 Design / photography (16)
DeviantArt, Dribbble, Flickr, Pexels, Gravatar, VSCO, Figma, Sketchfab, Picsart, Society6,
MyMiniFactory, Cargo, Carbonmade, YouPic, ImageShack, **Behance**.

### 🎮 Games (11)
Steam, Chess.com, Lichess, osu!, Speedrun.com, Kick, itch.io, Kongregate, Xbox Gamertag,
Minecraft, GOG.

### 🎵 Music / podcasts (11)
SoundCloud, Bandcamp, Last.fm, Genius, Hearthis, Podbean, Audiomack, Mixcloud, Podomatic, Smule,
**Spotify**.

### 🎬 Video (9)
YouTube, Twitch, TwitchTracker, Rumble, Dailymotion, Tenor, PeerTube, **YouNow**, **Vimeo**.

### 📚 Other (56)
**LinkedIn**, Patreon, Gumroad, About.me, Linktree, Lnk.bio, Bio.link, Stan, Calendly, Cal.com,
Duolingo, Strava, Runkeeper, Udemy, MyAnimeList, AniList, Kitsu, Letterboxd, TMDB, Wikipedia,
Wiktionary, Wikibooks, Wikinews, Wikiquote, Wikisource, Wikiversity, Wikivoyage,
Wikimedia Commons, OpenStreetMap, Fandom, MyDramaList, Kickstarter, Indie Hackers,
Open Collective, Freelancer, Guru, Workana, Contra, Twine, Arc.dev, Wellfound, Redbubble,
Poshmark, Depop, Big Cartel, Teachable, WebStarts, Obsidian, Fedora, KDE,
ArduPilot, openHAB, iNaturalist, Instructables, Hackster, Circle.

## Deliberately out of scope

The following popular sites were **not included** because no reliable rule could
be derived. Producing no result is preferred to producing a wrong one:

| Site | Reason |
|---|---|
| Instagram | Same login page for existing and missing profiles; API/embed/reader also blocked |
| Quora | Cloudflare + login wall |
| Snapchat | Same 404 page for existing and missing users |
| Imgur, 500px, Photobucket | JS-rendered shell page |
| LeetCode, npm, Product Hunt, Trakt, Unsplash | Cloudflare 403 (curl did not bypass it either) |
| Kaggle | reCAPTCHA |
| Hack The Box, Root-Me, Intigriti | ID instead of username / Anubis bot wall |
| HackForums, Null Byte | Challenge / 500 |
| AO3, Wattpad | Aggressive rate limiting / TLS issues |
| ArtStation, Khan Academy, Codecademy | No server-side distinction |

To add a site, follow the guide below and verify it with `--selftest`.

## Adding a new site

Add an `S(...)` entry to the `SITES` list. All fields live in the `Site` dataclass:

```python
S("Example", "https://example.com/{u}", "coding",
  nf_status=(404,),                       # status code when missing
  nf_url=(r"/login",),                    # redirect URL pattern when missing
  nf_body=(r"User not found",),           # page text when missing
  nf_title=(r"^Not Found$",),             # <title> when missing
  nf_max_len=50,                          # very short body when missing
  found_status=(200,),                    # status code when present
  found_url=(r"/user/\d+",),              # profile URL pattern when present
  found_body=(r"Joined",),                # page text when present
  found_title=(r"^Profile",),             # <title> when present
  method="GET", headers=(("Accept", "application/json"),),
  confidence="high", generic_found=True,
  test_found="real_user", test_missing="zzq9nope7t2")
```

For APIs that require POST use `method="POST"` and
`data='{"...":"{u}"}'`; `{u}` is replaced with the username automatically (see
AniList).

To show the real profile URL in the table for sites queried through APIs/readers,
add an entry to `DISPLAY_URLS`.

Verification workflow:

```bash
./mentalist.py --selftest -s example     # checks an existing + missing user
./mentalist.py real_user -s example -v
./mentalist.py zzq9nope7t2 -s example -v
```

If the rule is wrong, `--selftest` reports **FAIL**. When adding a new rule, also
add a synthetic test under `tests/test_detection.py`.

### Rule-writing tips

* First measure the behaviour of a **missing** user (are two different random
  names the same?).
* If a "missing" page returns 200, always add `nf_body`/`nf_title`.
* If there is a redirect, use `nf_url` (or `found_url`); do not trust the status
  code.
* When unsure, set `generic_found=False`: return `UNKNOWN` unless a known
  "found" marker appears.
* On Discourse forums the built-in `system` account is a reliable "found"
  reference.
* For sites behind Cloudflare,
  `headers=(("User-Agent", "curl/8.5.0"), ("Accept", "*/*"))` sometimes helps;
  some sites only return content with that combination.
* Prefer a public API/RSS over HTML when possible (Wikipedia, AniList, Kitsu,
  Letterboxd RSS).
* For login/JS walls, try the `r.jina.ai` reader; its response starts with a
  `Title: ...` line, so write `nf_body` patterns accordingly.

## Accuracy and limitations

* The **full catalog** (`--full`) uses Maigret-derived rules with `low`/`medium`
  confidence. Strict verification is essential there: a status-code match is
  control-probed and re-requested before it can be shown.
* **Strict verification** is enabled by default: a FOUND result is shown only
  after a random control user is checked and the profile is re-requested. If
  either step contradicts it, the result becomes `UNKNOWN`. Use `--no-strict`
  for a faster, less strict scan.
* Only **public** profiles are detected. Hidden/private profiles may appear as
  `NOT_FOUND` (or `UNKNOWN` on some sites); that is not a bug, it is the limit of
  what the site exposes.
* Sites change their behaviour. `--selftest` exists to catch that; update the
  rule when a site reports FAIL. Sites that cannot be tested at that moment due
  to Cloudflare/IP blocks are reported as **SKIP**, not FAIL.
* On MediaWiki sites (Wikipedia, Wiktionary, Wikivoyage…) use underscores for
  usernames with spaces: `Jimbo_Wales`.
* TikTok, Threads, Facebook, Spotify, Behance and Weibo are queried through the
  third-party `r.jina.ai` reader; their results are marked `third_party`. If the
  reader is rate-limited, the result is `UNKNOWN`.
* X (Twitter) results come from the third-party `api.vxtwitter.com`, not X's own
  API.
* On LinkedIn, a 999 response means "no public profile **or** temporary
  throttle", so it is reported as `UNKNOWN`.
* Scanning too fast triggers rate limits and temporary blocks. The default delay
  and `-t` values are kept reasonable; use `--delay 1 -t 8` to be gentler.
* This tool only queries public information. You are responsible for how you use
  it; respect the target sites' terms of service and local law.

## OSINT correlation and case bundles

```bash
mentalist USER --correlate
mentalist USER --intel cases/USER --case "CASE-001" --note "First pass"
```

`--correlate` fetches public profile pages for FOUND results and compares the
visible title, description, avatar URL and external links. It prints possible
account links with the signals that matched.

`--intel DIR` writes a complete case bundle: a self-contained correlation graph
(`*-graph.html`), an Obsidian/Markdown note, Maltego entity and link CSVs, the
raw results JSON and an intel manifest JSON. Individual exports are available
with `--graph`, `--obsidian` and `--maltego`.

**Correlations are not identity proof.** They are leads for manual review. See
[OSINT exports](docs/osint.md).

## Case management

```bash
mentalist case create CASE-001 --note "Scope"
mentalist case add CASE-001 alice bob
mentalist alice --case CASE-001
mentalist case show CASE-001
```

Cases live in local SQLite (`~/.local/share/mentalist/cases.db`, `0600`) and
group targets, scans and notes. `--case` also labels OSINT exports. See
[Case management](docs/cases.md).

## Recursive discovery

`--recursive` extracts candidate usernames from public `@mentions`, `sameAs` /
`rel=me` links and profile URLs, then scans them with the same strict
verification. Use `--depth` (1–3) and `--max-discovered` (default 10) to bound
the search. See [Recursive discovery](docs/discovery.md).

## Browser mode (optional)

`--browser` enables a Playwright backend for browser-only sites:

```bash
pip install "mentalist[browser] @ git+https://github.com/KadirKayacan/Mentalist.git"
playwright install chromium
mentalist USER --browser --cookies ~/cookies.txt -s instagram,trakt
```

Cookies are read-only, never logged or stored. Login walls and Cloudflare
challenges still return `UNKNOWN`; strict verification still applies. See
[Browser mode](docs/browser.md).

## Trust: evidence, health and signed reports

`--manifest` records the status, evidence, final URL, page title, SHA-256 of the
response body and a timestamp for every result, plus a `manifest_sha256`.
`--sign-key KEYID` detaches a GPG signature (`manifest.json.asc`). `--intel`
bundles the manifest with the OSINT exports.

`--site-health` runs each site's known-existing/known-missing test pair and
reports PASS/FAIL/SKIP; `--health-json` and `--health-html` write the full
report. See [Trust & evidence](docs/trust.md).

## Benchmark

`tools/benchmark.py` runs Mentalist, Sherlock and Maigret on the same
ground-truthed usernames and reports precision, recall, FP rate and time:

| Tool | Precision | Recall | FP rate | Time (kadirkayacan / lambertdefacer) |
|---|---:|---:|---:|---:|
| Mentalist | **1.00** | **1.00** | **0.00** | 111.9s / 77.2s |
| Maigret | 0.56 | 0.82 | 0.44 | 22.3s / 21.8s |
| Sherlock | 0.46 | 0.46 | 0.55 | 67.8s / 70.9s |

Full methodology and per-user tables: [Benchmark](https://github.com/KadirKayacan/Mentalist/blob/main/docs/benchmark.md).

## Development

```bash
python3 -m unittest discover -s tests -v   # 157 offline tests
python3 -m mentalist --selftest              # live rule test (needs network)
python3 -m mentalist --doctor
python3 -m ruff check .
python3 -m mypy mentalist
python3 -m mkdocs build --strict
```

Package layout:

* `mentalist/core.py` — site definitions, HTTP layer, detection engine, table/summary output
* `mentalist/cli.py` — command line, config, cache, control probe, explain
* `mentalist/config.py` — TOML configuration
* `mentalist/cache.py` — SQLite cache
* `mentalist/doctor.py` — environment/network diagnostics
* `mentalist/history.py` — SQLite scan history and diff
* `mentalist/report.py` — HTML report
* `mentalist/notify.py` — Slack/Discord/Telegram/webhook notifications
* `mentalist/server.py` — web UI and JSON API
* `mentalist/plugins.py` — `sites.d` plugin loader
* `mentalist/catalog.py` — lazy loader for the 11k full catalog
* `mentalist/correlate.py` — public-metadata correlation
* `mentalist/intel.py` — graph, Obsidian and Maltego case exports
* `mentalist/http_browser.py` — optional Playwright backend and cookie loader
* `mentalist/discover.py` — recursive username candidate extraction
* `mentalist/cases.py` — persistent multi-investigation database
* `mentalist/standard_plus.py` — 100 promoted Discourse forums
* `mentalist/data/maigret.json.gz` — generated Maigret-derived pack
* `mentalist/mcp.py` — MCP (stdio) server
* `mentalist/tui.py` — curses-based terminal interface
* `mentalist.py` — thin launcher for `./mentalist.py`

CI: GitHub Actions runs lint + tests + package build, plus a daily `--selftest`
workflow. Tagged versions make `release.yml` build the sdist/wheel and create a
GitHub release with both artifacts; there is no PyPI step. `docs.yml` publishes
the MkDocs site to GitHub Pages. `homebrew.yml` generates the formula from the
release sdist and pushes it to the tap repository when `HOMEBREW_TAP_REPO` /
`HOMEBREW_TAP_TOKEN` are configured.

Documentation lives under `docs/`:

```bash
python3 -m mkdocs serve
python3 -m mkdocs build --strict
```

The Docker image is defined in `Dockerfile`. Contribution guide:
`CONTRIBUTING.md`. Third-party data attribution: `THIRD_PARTY_NOTICES.md`.
