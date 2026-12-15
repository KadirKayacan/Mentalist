# Mentalist

**Mentalist** is a **verified username availability checker** across 514 platforms + 2 browser-only sites. Built for
people who would rather see `UNKNOWN` than a wrong answer.

```bash
pipx install git+https://github.com/KadirKayacan/Mentalist.git
mentalist torvalds
# maximum coverage:
mentalist --full torvalds
```

```
  mentalist 2.19.1  ·  514 sites

  torvalds  ·  79 found  ·  514 sites checked

  │ SITE         │ CATEGORY │ URL                                  │
  │ GitHub       │ coding   │ https://github.com/torvalds          │
  │ Keybase      │ coding   │ https://keybase.io/torvalds          │
  │ TikTok       │ social   │ https://www.tiktok.com/@torvalds     │
```

## Why another tool?

Most username scanners only look at the HTTP status code. That produces false
`FOUND` results on soft-404 pages and false `NOT_FOUND` results behind
Cloudflare or login walls.

Mentalist stores a per-site rule derived from **a real existing account** versus
**a random non-existing one**:

| Signal | Example |
|---|---|
| Status code | GitHub: 404 vs 200 |
| Redirect target | HackerRank `/profile/x` → `/x`; TryHackMe `/not-found` |
| Title | Telegram `View @x` vs `Contact @x` |
| Visible text | Steam `Error`; Hashnode `User not found` |
| JSON field | Duolingo `"users":[]`; AniList `"User":null` |
| Canonical URL | osu! `/users/12345`; Goodreads `/user/show/12345` |

If the site cannot be judged reliably, the result is `UNKNOWN`.

## Features

- 414 curated platforms (232 curated + 182 extended) + `sites.d` plugin packs
- optional **11,113-site full catalog** with `--full`
- `FOUND` / `NOT_FOUND` / `UNKNOWN` / `ERROR` / `SKIPPED`
- Found-only output by default, `--all` for everything
- `--verify`, `--control` (soft-404 probe), `--explain`
- SQLite history, `--diff`, self-contained HTML reports
- `--watch` with Slack / Discord / Telegram / webhook notifications
- Local web UI + REST API (`mentalist serve`)
- MCP server for AI agents (`mentalist mcp`)
- Interactive terminal UI (`mentalist tui`)
- TOML config, cache, logging, proxy, circuit breaker
- Zero runtime dependencies (Python 3.11+)

## Next steps

- [Installation](install.md)
- [Usage](usage.md)
- [Configuration](configuration.md)
- [Platforms](platforms.md)
- [Web UI & API](api.md)
- [MCP server](mcp.md)
- [Terminal UI](tui.md)
