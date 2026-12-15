# Development

## Setup

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev,docs,speed]"
```

## Checks

```bash
python3 -m unittest discover -s tests -v
python3 -m ruff check .
python3 -m mypy mentalist
python3 -m mentalist --list-sites > /dev/null
python3 -m mentalist --doctor
```

The live rule check needs internet access and may report `SKIP` for
rate-limited sites:

```bash
python3 -m mentalist --selftest --threads 8 --delay 0.5
```

## Package layout

| File | Purpose |
|---|---|
| `mentalist/core.py` | curated site definitions, HTTP, detection, output |
| `mentalist/extended.py` | generated extended catalog rules |
| `mentalist/cli.py` | CLI, config merge, cache, control probe |
| `mentalist/config.py` | TOML configuration |
| `mentalist/cache.py` | SQLite result cache |
| `mentalist/history.py` | SQLite scan history + diff |
| `mentalist/report.py` | self-contained HTML report |
| `mentalist/notify.py` | Slack/Discord/Telegram/webhook |
| `mentalist/server.py` | web UI + JSON API |
| `mentalist/mcp.py` | MCP server |
| `mentalist/tui.py` | curses TUI |
| `mentalist/plugins.py` | `sites.d` loader |
| `mentalist/homebrew.py` | Homebrew formula generator |

## Extended catalog

`mentalist/extended.py` is generated; do not edit it by hand. The importer
probes a claimed account and two random accounts per site and only keeps sites
whose responses are clearly distinguishable:

```bash
# fresh probe run (needs the Sherlock data.json snapshot)
python tools/import_sherlock.py --data /tmp/sherlock-sites.json \
  --output mentalist/extended.py

# validate every generated rule through the real engine
python tools/validate_extended.py --workers 8
```

Sites with `403`/`429`, JS-only shells, or identical responses for existing and
random users are skipped. Status-only rules get `medium` confidence; title,
body and redirect rules get `high`. The generated report is written to
`/tmp/sherlock-report.json` and `/tmp/extended-validation.json`.

## Full catalog

The 11k full catalog is generated from Maigret's `resources/data.json`:

```bash
python tools/import_maigret.py --output mentalist/data/maigret.json.gz
```

The pack is loaded lazily by `mentalist/catalog.py` only when `--full` is used.
It is validated by `tests/test_full_catalog.py` (count, uniqueness, URL shapes).
Maigret and Sherlock data attribution is in `THIRD_PARTY_NOTICES.md`.

## Correlation and benchmark

```bash
python -m mentalist USER --correlate
python tools/benchmark.py --truth benchmark/truth.json --timeout 300
python tools/promote_maigret.py --count 100
python -m mentalist --site-health --health-json /tmp/health.json
python -m mentalist USER --manifest /tmp/evidence.json
```

`mentalist/discover.py` extracts recursive candidates, `mentalist/cases.py`
manages local investigations, `mentalist/correlate.py` extracts public metadata and
`mentalist/intel.py` writes graph/Obsidian/Maltego exports.
`tools/benchmark.py` runs Mentalist, Sherlock and Maigret and writes
`benchmark/results.md`/`.json`. `tools/promote_maigret.py` regenerates
`mentalist/standard_plus.py`.

## Docs

```bash
mkdocs serve
mkdocs build --strict
```

## Extended catalog

`mentalist/extended.py` is generated; do not edit it by hand. The importer
probes a claimed account and two random accounts per site and only keeps sites
whose responses are clearly distinguishable:

```bash
# fresh probe run (needs the Sherlock data.json snapshot)
python tools/import_sherlock.py --data /tmp/sherlock-sites.json \
  --output mentalist/extended.py

# validate every generated rule through the real engine
python tools/validate_extended.py --workers 8
```

Sites with `403`/`429`, JS-only shells, or identical responses for existing and
random users are skipped. Status-only rules get `medium` confidence; title,
body and redirect rules get `high`. The generated report is written to
`/tmp/sherlock-report.json` and `/tmp/extended-validation.json`.

## Full catalog

The 11k full catalog is generated from Maigret's `resources/data.json`:

```bash
python tools/import_maigret.py --output mentalist/data/maigret.json.gz
```

The pack is loaded lazily by `mentalist/catalog.py` only when `--full` is used.
It is validated by `tests/test_full_catalog.py` (count, uniqueness, URL shapes).
Maigret and Sherlock data attribution is in `THIRD_PARTY_NOTICES.md`.

## Correlation and benchmark

```bash
python -m mentalist USER --correlate
python tools/benchmark.py --truth benchmark/truth.json --timeout 300
python tools/promote_maigret.py --count 100
python -m mentalist --site-health --health-json /tmp/health.json
python -m mentalist USER --manifest /tmp/evidence.json
```

`mentalist/discover.py` extracts recursive candidates, `mentalist/cases.py`
manages local investigations, `mentalist/correlate.py` extracts public metadata and
`mentalist/intel.py` writes graph/Obsidian/Maltego exports.
`tools/benchmark.py` runs Mentalist, Sherlock and Maigret and writes
`benchmark/results.md`/`.json`. `tools/promote_maigret.py` regenerates
`mentalist/standard_plus.py`.

## Docs deployment

`.github/workflows/docs.yml` builds the site with `mkdocs build --strict` and
deploys it to GitHub Pages. Enable **Settings → Pages → Source: GitHub Actions**
once in the repository.

## Release

Tagging `v*` triggers `.github/workflows/release.yml`:

1. tests
2. sdist + wheel
3. `twine check`
4. GitHub release with both artifacts attached

The release is GitHub-only; no PyPI credentials or environments are required.

## Homebrew

After a GitHub release (the sdist is attached as an asset), generate the formula:

```bash
python -m mentalist.homebrew 2.19.1 --github-release \
  --output packaging/homebrew/mentalist.rb
```

The `homebrew` workflow can push it to a tap if `HOMEBREW_TAP_REPO` and
`HOMEBREW_TAP_TOKEN` secrets are configured.

## Adding a site

See [Platforms](platforms.md). Every new rule needs a synthetic test in
`tests/test_detection.py` and a live `--selftest` check.
