# Usage

## Basic scan

```bash
mentalist torvalds
```

Only `FOUND` accounts are listed by default. The summary always shows the full
counts:

```
  ✔ 58 found   ✘ 157 not found   ? 12 unknown
```

## Show everything

```bash
mentalist torvalds --all
mentalist torvalds --all -v
mentalist torvalds --explain
```

- `--all` lists `NOT_FOUND`, `UNKNOWN`, `ERROR` and `SKIPPED` too.
- `-v` adds HTTP status, latency and confidence.
- `--explain` prints the exact site rule and evidence behind every result.

## Filters

```bash
mentalist torvalds -c security
mentalist torvalds -c coding,social
mentalist torvalds -s github,gitlab,linkedin
mentalist torvalds -s "TryHackMe,HackerOne"
mentalist torvalds -x medium,twitch
```

## Multiple usernames

```bash
mentalist torvalds linus john
mentalist --file users.txt
```

## HTTP backends and pacing

```bash
mentalist torvalds --backend urllib   # default
mentalist torvalds --backend curl     # different TLS fingerprint
mentalist torvalds --backend httpx    # optional HTTP/2 + pooling
mentalist torvalds --no-adaptive      # disable per-host backoff
mentalist torvalds --per-host-limit 1 # strictly one request per host
mentalist torvalds --processes 4      # distribute host groups over 4 processes
```

Requests are grouped per host so one busy host cannot occupy the whole worker
pool. Delays grow automatically after 403/429/5xx responses and decay on
success.

## Full catalog

`--full` (alias `--all-sites`) loads 10,699 Maigret-derived sites in addition to
the curated catalog. It takes several minutes; combine it with `--deadline` or
`--per-host-limit` on slow networks. Rules are low/medium confidence, so strict
verification (the default) is strongly recommended.

## Recursive discovery and cases

`--recursive` discovers new usernames from public profile metadata and scans
them up to `--depth` (1–3), capped by `--max-discovered`. See
[Recursive discovery](discovery.md).

`--case` attaches scans to a persistent investigation managed with
`mentalist case ...`. See [Case management](cases.md).

## Correlation and OSINT exports

`--correlate` compares public profile titles, bios, avatars and external links
among FOUND accounts. It reports **possible** links with the matching signals,
never an identity confirmation.

`--intel DIR` writes a complete case bundle (HTML graph, Markdown note,
Maltego CSVs and JSON). See [OSINT exports](osint.md).

## Scan control

```bash
mentalist torvalds --deadline 60        # per-username scan deadline
mentalist torvalds --jsonl stream.jsonl # one JSON object per completed result
```

- `--deadline` sets a wall-clock limit per username; queued sites are marked
  `SKIPPED` when it expires.
- `--jsonl` streams results as they complete (useful for long scans and
  pipelines). `Ctrl+C` stops cleanly.

## Output

```bash
mentalist torvalds --json results.json --csv results.csv
mentalist torvalds --urls
mentalist torvalds -q          # username<TAB>site<TAB>url
mentalist torvalds --compact
mentalist torvalds --wide
```

## Verification

```bash
mentalist torvalds --verify          # second request for every FOUND result
mentalist torvalds --control all     # control-probe every FOUND result
mentalist torvalds --no-strict       # skip the default strict verification
mentalist --full torvalds            # scan 11,113 sites (slow)
mentalist torvalds --correlate      # compare public profile metadata
mentalist torvalds --intel cases/t  # graph + note + Maltego + JSON bundle
mentalist torvalds --graph g.html   # self-contained correlation graph
mentalist torvalds --obsidian c.md  # Obsidian case note
mentalist torvalds --maltego m.csv  # Maltego entities/links
mentalist torvalds --manifest evidence.json --sign-key 0xKEYID
mentalist --site-health --health-json health.json --health-html health.html
mentalist USER --recursive --depth 1 --max-discovered 5
mentalist case create CASE-001
mentalist USER --case CASE-001
mentalist case show CASE-001
mentalist USER --browser -s instagram
mentalist USER --browser --cookies cookies.txt -s instagram,trakt
```

Strict verification is on by default: every FOUND result is control-probed and
re-checked, and unconfirmed results become `UNKNOWN`. Use `--no-strict` to turn
it off.

`--control` fetches a random username from the same site. If that control also
looks like a profile, the result is downgraded to `UNKNOWN` (soft-404 guard).

## Statuses

| Status | Meaning |
|---|---|
| `FOUND` | The profile exists |
| `NOT_FOUND` | No profile (or not publicly visible) |
| `UNKNOWN` | Blocked / ambiguous — never guessed |
| `ERROR` | Network, TLS or timeout error |
| `SKIPPED` | Username is invalid for that site |

## Exit codes

- `0` — at least one `FOUND`
- `1` — no `FOUND`
- `2` — usage or configuration error

Next: [Configuration](configuration.md).
