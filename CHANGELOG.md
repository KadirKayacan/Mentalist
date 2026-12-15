# Changelog

## 2.19.1

### Added

- Developer credit **@kadirkayacan** in terminal summaries, `--version`,
  HTML reports, TUI header, web UI footer, JSON/evidence/intel manifests and
  MCP `health`. 157 offline tests.

## 2.19.0
## 2.19.0

### Added

- **Recursive username discovery** (`--recursive`, `--depth`,
  `--max-discovered`, `--discovery-json`): extracts candidates from public
  @mentions, `sameAs`/`rel=me` links and profile URLs, then scans them with the
  same strict verification. Arbitrary link paths are ignored.
- **Advanced profile metadata**: name, bio, location, website, joined,
  followers, following, handles and sameAs from JSON-LD, meta tags and visible
  text. Included in intel manifests, Markdown and correlation.
- **Persistent case management** (`mentalist case create|list|show|add|note|remove`):
  local SQLite database (0600), targets, scans and notes. `--case` attaches
  scans and labels OSINT exports.
- Docs: `docs/discovery.md`, `docs/cases.md`.
- 5 additional tests (156 total).

## 2.18.0
## 2.18.0

### Added

- **Optional Playwright browser backend** (`--browser`) for JavaScript/login
  sites, with read-only cookie loading (`--cookies`, JSON or Netscape format)
  and `--headed` debugging.
- **Instagram** and **Trakt** as browser-only sites. Instagram works for public
  profiles without cookies; Trakt generally needs a cookie export to pass
  Cloudflare. Login/challenge pages remain `UNKNOWN`.
- Browser-only sites are excluded from the default selection; `--browser`
  includes them (514 standard + 2 browser-only).
- `browser`, `cookies` and `headed` configuration keys; `browser` extra in
  `pyproject.toml`.
- Cookbook: `docs/browser.md`; cookie/selection/rule tests (151 total).

## 2.17.0
## 2.17.0

### Added

- **Evidence manifests** (`--manifest`): status, evidence, final URL, page
  title, response-body SHA-256, check timestamp and `manifest_sha256` for every
  result. JSON/CSV include the new fields.
- **GPG signing** (`--sign-key KEYID`): detached armored signature next to the
  manifest; verified with `gpg --verify`.
- **Site health** (`--site-health`): live PASS/FAIL/SKIP report using each
  site's known-existing/known-missing pair, with `--health-json` and
  `--health-html` outputs.
- **Benchmark badge** served from `docs/assets/benchmark.json` (Shields
  endpoint) and shown in the README/docs.
- `--intel` bundles now include `<user>-evidence.json`.
- Trust documentation: `docs/trust.md`; 145 offline tests.

## 2.16.0
## 2.16.0

### Added

- **OSINT case bundle** (`--intel DIR`): self-contained correlation graph
  HTML, Obsidian/Markdown case note, Maltego entity/link CSVs, results JSON and
  an intel manifest JSON.
- Individual exports: `--graph`, `--obsidian`, `--maltego`.
- `--case` / `--note` labels are included in the Markdown and manifest.
- Correlation and export data are explicitly labelled as possible links, not
  identity proof.
- Docs: `docs/osint.md`; 4 additional tests (142 total).

## 2.15.0
## 2.15.0

### Added

- **Standard catalog over 500**: 100 high-confidence Maigret Discourse forums
  are promoted to `mentalist/standard_plus.py`, bringing the default catalog to
  **514 sites** (232 curated + 182 extended + 100 promoted).
- **OSINT correlation** (`--correlate`): compares public titles, descriptions,
  avatar URLs and external links among FOUND accounts and prints possible links
  with signals. Never presented as identity proof.
- **Benchmark harness** (`tools/benchmark.py`) for Mentalist, Sherlock and
  Maigret with precision, recall, FP rate and timing.
- Initial benchmark: Mentalist **1.00 precision / 1.00 recall / 0.00 FP rate**;
  Maigret 0.56/0.82/0.44; Sherlock 0.46/0.46/0.55.

### Changed

- 138 offline tests; docs include `benchmark.md` and the correlation feature.

## 2.14.1
## 2.14.1

### Fixed

- **Lichess** results linked to `https://lichess.org/@user` instead of the
  correct `https://lichess.org/@/user`. The API already confirmed the account;
  only the displayed URL was wrong.
- API-backed sites can now supply a canonical URL via `display_json`; Lichess
  uses the `url` field from its API response (preserving the account's case).
- 133 offline tests.

## 2.14.0
## 2.14.0

### Added

- **Full catalog mode**: `--full` / `--all-sites` loads 10,699 additional
  Maigret-derived sites, for **11,113 total** (more than Maigret's 11,071 raw
  entries and 10,335 active sites).
- `mentalist/catalog.py` lazily loads the compressed pack
  `mentalist/data/maigret.json.gz`; the default 414-site scan stays fast.
- Maigret engine templates are converted to profile URLs, and its message
  markers become raw-HTML rules (`found_html`/`nf_html`); status rules carry
  `low` confidence. Adult/piracy entries are excluded.
- `tools/import_maigret.py` regenerates the pack; `tests/test_full_catalog.py`
  validates count, uniqueness and URL shapes.
- Third-party attribution in `THIRD_PARTY_NOTICES.md`.

### Changed

- 132 offline tests; strict verification remains the default for full scans.

## 2.13.0
## 2.13.0

### Added

- **Strict verification is now the default.** Every `FOUND` result is
  control-probed with a random username and re-requested. Results that cannot
  be confirmed are downgraded to `UNKNOWN`, so the default output contains only
  verified accounts.
- `--strict/--no-strict` and the `strict` configuration key. Use
  `--no-strict` for the previous faster behaviour.
- `-v` shows `verified` for confirmed rows.

### Changed

- 129 offline tests.

## 2.12.2
## 2.12.2

### Fixed

- **Telegram** user pages were wrongly classified as `NOT_FOUND`: Telegram uses
  `Telegram: Contact @user` for both existing users and missing names.
- Added raw-HTML signals (`found_html`, `nf_html`) to the detection engine and
  plugin format. The Telegram rule now looks for the profile title block and
  uses the "you can contact @user right away" text for missing users.
- Compared with Sherlock for `lambertdefacer`: Telegram was the only real miss.
  Sherlock's 7Cups, Bandcamp, F3.cool, Houzz, Trakt and Twitch results were
  challenge pages, 404s, a parked domain or a generic shell.

### Changed

- 128 offline tests.

## 2.12.1
## 2.12.1

### Changed

- Reader-backed **Facebook** and **Smule** checks retry an `UNKNOWN` result up
  to two times. Their sites intermittently show a login wall or Cloudflare
  challenge; a real profile is now found more often, while challenges still
  return `UNKNOWN` instead of a false result.
- 127 offline tests.

## 2.12.0
## 2.12.0

### Added

- **Picsart** via its JSON API (`status=success` vs `reason=user_not_found`).
- **GitHub Gist** and **TwitchTracker** with 404-based rules.
- **Smule** and **Academia.edu** via the `r.jina.ai` reader. Cloudflare
  challenges now return `UNKNOWN` instead of a false result.
- Reader responses (`Title: ...`) are parsed into the detection title, so
  title rules work for Jina-backed sites.
- Removed the duplicate extended `Twitter` entry; `X (Twitter)` covers it.

### Changed

- 414 platforms (232 curated + 182 extended).
- 126 offline tests.
- Compared with maigret for `kadirkayacan`: added Picsart, GitHub Gist,
  TwitchTracker, Smule and Academia.edu, which maigret found but Mentalist
  missed. Maigret's Pastebin, Jimdo, mssg.me, Memrise, Championat, Wattpad
  and op.gg hits were false positives (404/parked/search pages).

## 2.11.1
## 2.11.1

### Fixed

- **Pinterest** now uses the oEmbed endpoint (`/oembed.json?url=...`): a 200
  response with author data means FOUND, a 400 "Url was not found" means
  NOT_FOUND. The old JS-shell length heuristic missed real profiles.
- **YouNow** is back in the catalog using its JSON API; missing users return
  `errorMsg: "No users found"` with HTTP 200.
- Challenge pages such as `Client Challenge`, "Let's confirm you are human" and
  "Enable JavaScript and cookies to continue" are now classified as `UNKNOWN`
  instead of FOUND/NOT_FOUND. This prevents the false positives Sherlock
  reports on Bandcamp, Houzz, Trakt, 7Cups and parked domains.

### Changed

- 411 platforms (228 curated + 183 extended); 121 offline tests.
- Verified against Sherlock for `kadirkayacan`: Mentalist now finds Pinterest
  and YouNow, while the remaining Sherlock hits were challenge pages or parked
  domains.

## 2.11.0
## 2.11.0

### Added

- Expanded the catalog from 227 to **410 platforms** (183 extended sites).
- Extended rules were derived by probing a real account and two random accounts
  per site; sites without a clear, stable distinction were skipped.
- New coverage includes Mastodon/Lemmy/Pixelfed/PeerTube instances, forums,
  marketplaces, regional networks and additional social platforms.
- Extended sites are scanned by default and marked with
  `note="extended catalog; probed ..."`; most use a 404/410 status rule
  (`medium` confidence), while title/body/redirect rules are `high` confidence.
- `tools/import_sherlock.py` and `tools/validate_extended.py` maintainer tools.
- 3 additional tests (119 total, 2 skipped when httpx is absent).

## 2.10.2
## 2.10.2

### Changed

- The project and its GitHub content are now entirely in English: README
  rewritten, documentation examples translated, and release notes in English.
- No functional changes; this is a documentation-only release.

## 2.10.1
## 2.10.1

### Security

- `mentalist serve` now refuses a non-loopback bind without `--token` instead
  of printing a warning and exposing an unauthenticated API.
- Token-less loopback servers validate the `Host` header, blocking DNS
  rebinding, and reject cross-origin `POST` requests.
- `POST /api/scan` requires `Content-Type: application/json`, which prevents
  cross-site form/`text-plain` requests from triggering scans.
- History/cache databases are created with `0600` permissions and their
  directories with `0700`; `--init-config` writes `mentalist.toml` as `0600`.
- Documentation uses generated tokens (no `change-me`) and explains that the
  built-in HTTP server needs a TLS proxy for remote access.

### Changed

- Docker image runs as a non-root user.
- CI treats mypy failures as errors and skips duplicate runs for tags.
- Added `[project.urls]` metadata and cleaned up the example TOML.
- 4 additional tests (116 total, 2 skipped when httpx is absent).

## 2.10.0
## 2.10.0

### Changed
- Releases are now published on GitHub only: the release workflow attaches the
  wheel and sdist, and Homebrew formulas are generated from the release sdist.
- Renamed the project and package to **Mentalist**. The CLI is now
  `mentalist`; config, cache, history and plugin paths use `mentalist`, and
  environment variables use the `MENTALIST_` prefix.

### Added
- Multi-process scanning (`--processes N`, `-p`) using `forkserver`/`spawn`:
  host groups are distributed across worker processes, each host is scanned by
  one process, and results are merged in the parent.
- Workers share the disk cache; history, control probing, verification, reports
  and output stay in the parent.
- Deadline handling inside workers and clean pool termination on interrupt.
- `processes` configuration key; `--doctor`/docs updated.
- 5 additional tests (112 total, 2 skipped when httpx is absent).

## 2.9.0
## 2.9.0

### Added
- JSON site-rule packs with `mentalist export-sites`, `mentalist update-sites`,
  `--pack-info` and `--remove-sites-pack`.
- SHA-256 verification for remote packs; `--allow-unsigned` for trusted local
  sources, `--dry-run` for validation only, `--plugins-only` for export.
- Atomic pack writes with `remote.json.bak` backup and metadata in
  `.remote-pack.json`; `--doctor` reports the installed pack.
- Plugin loader accepts `sites.d/*.json` packs as well as TOML.
- 6 additional tests (107 total, 2 skipped when httpx is absent).

## 2.8.0
## 2.8.0

### Added
- Host-based scheduler: sites are grouped by hostname and each host is scanned
  sequentially by one worker, preventing thread starvation and parallel bursts
  at the same server.
- Adaptive per-host pacing: delays grow on 403/429/5xx (up to 30s) and decay on
  success; `--adaptive/--no-adaptive` and the `adaptive` config key.
- `--per-host-limit` (default 2) caps concurrent requests per hostname.
- Optional `httpx` backend with HTTP/2 and connection pooling
  (`pip install "mentalist[speed]"`, `--backend httpx`), including curl fallback.
- `--doctor` reports httpx availability.
- 3 additional tests (101 total, 2 skipped when httpx is absent).

## 2.7.0
## 2.7.0

### Added
- Per-username scan deadline (`--deadline`) with cancellation of queued sites.
- Streaming JSONL output (`--jsonl`) written as each result completes.
- Progress ETA and percentage in the TTY progress line.
- Clean `Ctrl+C` handling (cancel event, partial results, exit 130).
- `--doctor --deep` runs a live rule check on one site per category.
- `deadline` and `jsonl` configuration keys.
- 4 additional tests (96 total).

## 2.6.0
## 2.6.0

### Added
- MkDocs Material documentation site (`docs/`, `mkdocs.yml`) with a GitHub
  Pages workflow.
- Homebrew formula generator (`python -m mentalist.homebrew`) that verifies the
  PyPI sdist checksum and renders `Formula/mentalist.rb`; optional tap push
  workflow using `HOMEBREW_TAP_REPO` / `HOMEBREW_TAP_TOKEN`.
- `docs` optional dependency and `make docs` / `make docs-build` /
  `make homebrew` targets.
- 8 additional tests (92 total).

## 2.5.0
## 2.5.0

### Added
- Interactive terminal UI (`mentalist tui` / `--tui`) built with the standard
  library `curses`: username input, category cycling, found/all toggle,
  results and history panes, details pane, background scanning and a diff
  overlay.
- Keys: Tab, arrows/j/k, Enter, `[`/`]`, `a`, `d`, `r`, `R`, `o`, `?`,
  `Esc` (quit; `q` quits outside the input pane).
- Graceful error when curses is unavailable or the terminal is not a TTY.
- 7 additional tests (84 total).

## 2.4.0
## 2.4.0

### Added
- Site plugin packs: `sites.d/*.toml`, loaded from `--sites-dir`,
  `$MENTALIST_SITES_DIR`, `./sites.d` and `~/.config/mentalist/sites.d`;
  `--no-plugins` to disable. Regex validation and duplicate protection.
- MCP server over stdio (`mentalist mcp` / `--mcp`) with tools
  `scan_username`, `list_sites`, `get_history`, `diff_scans` and `health`.
  Readable text plus `structuredContent`.
- Release workflow (tag -> tests -> sdist/wheel -> GitHub release -> PyPI
  trusted publishing) and a Homebrew formula template.
- `sites_dir` / `no_plugins` configuration keys; `--doctor` reports plugins.
- 7 additional tests (77 total).

## 2.3.0
## 2.3.0

### Added
- `mentalist serve` starts a local web UI and JSON API (standard library only,
  binds to 127.0.0.1 by default).
- Endpoints: `/api/health`, `/api/sites`, `/api/categories`, `/api/scan`,
  `/api/history`, `/api/history/{id}`, `/api/diff`, `/api/report/{id}`.
- Optional API token auth (`--token`), CSP/security headers, request size limit
  and a two-scan concurrency guard.
- `--host`, `--port`, `--open`; `serve_host`, `serve_port`, `serve_token`
  configuration keys.
- 6 additional tests (70 total).

## 2.2.0
## 2.2.0

### Added
- Watch mode: `--watch`, `--interval`, `--max-runs`; each cycle scans,
  stores history and reports changes.
- Notifications: Slack (`--slack-webhook`), Discord
  (`--discord-webhook`), generic JSON webhook (`--webhook`) and Telegram
  (`--telegram-token`, `--telegram-chat`).
- `--notify-on changes|found|all`, `--no-notify` and `--test-notify`.
- Notification settings in TOML (`watch`, `interval`, `max_runs`,
  `notify_on`, webhook URLs, Telegram credentials).
- `--doctor` reports the configured notification channels.
- Env overrides for webhook/Telegram secrets.
- 9 additional tests (64 total).

## 2.1.0
## 2.1.0

### Added
- Local scan history in SQLite (`~/.local/share/mentalist/history.db`) with
  `--history`, `--clear-history`, `--no-history` and `--history-path`.
- `--diff` compares a fresh scan with the previous stored scan; `--diff-only
  USER` compares the two latest stored scans without network access.
- New/lost accounts and status changes are reported separately.
- Self-contained HTML report (`--html PATH`) with summary cards, category bars,
  full result table and an optional changes section.
- Config keys `history`, `history_path` and `html`.
- 8 additional tests (55 total).

## 2.0.0
## 2.0.0

Professional foundation release.

### Added
- Installable package (`pipx install .`) and `mentalist` console entry point;
  `python -m mentalist` works as well.
- TOML configuration (`mentalist.toml`, `~/.config/mentalist/config.toml`,
  `MENTALIST_CONFIG`, `--config`, `--init-config`). CLI flags override config.
- `--doctor` environment/network/cache/reader diagnostics.
- `--explain` prints the rule and evidence behind every result.
- SQLite result cache with TTL (`--cache-ttl`, `--no-cache`, `--clear-cache`,
  `--cache-path`).
- Control probing (`--control auto|all|off`) to catch soft-404 drift on
  medium-confidence sites.
- `Retry-After` support and a per-host circuit breaker
  (`--circuit-breaker/--no-circuit-breaker`).
- `--proxy-file` with random proxy selection.
- Structured logging (`--log-level`, `--log-file`).
- Packaging, CI workflow, daily selftest workflow, Docker image, LICENSE,
  CONTRIBUTING and SECURITY documents.
- Test-suite coverage for config and cache modules.

### Changed
- Code is organised as a package (`mentalist/core.py`, `cli.py`, `config.py`,
  `cache.py`, `doctor.py`); the top-level `mentalist.py` is a compatibility shim.
- Default output lists only FOUND accounts; use `--all` for every result.
- Display URLs are canonical profile URLs even for API/reader-backed sites.

## 1.3.0

- Expanded to 227 platforms, including LinkedIn, TikTok, Threads, Facebook,
  Spotify, Behance, Vimeo, Ekşi Sözlük, Weibo, Habr, V2EX and more.
- Default found-only output, `--all`, canonical display URLs.

## 1.2.0

- Expanded to 202 platforms; added security category and TryHackMe.
- Boxed table, colors, OSC-8 links, summary panel.

## 1.1.0

- Expanded to 102 platforms, curl fallback, self-test, login-wall guard.

## 1.0.0

- Initial release: verified per-site rules, 61 platforms.
