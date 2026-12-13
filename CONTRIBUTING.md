# Contributing

Thanks for helping improve Mentalist.

## Development setup

```bash
git clone <repo> mentalist
cd mentalist
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

Run the checks:

```bash
python -m unittest discover -s tests -v
python -m ruff check .
python -m mypy mentalist
python -m mentalist --list-sites > /dev/null
```

The live rule test needs internet access and may report `SKIP` for sites that
are currently rate-limited:

```bash
python -m mentalist --selftest --threads 8 --delay 0.5
```

## Adding a platform

1. Probe the site with a real account and a random account. Compare status
   code, redirect chain, title, visible text and body length.
2. Add an `S(...)` entry to `SITES` in `mentalist/core.py`.
3. Add `test_found` and `test_missing` fixtures.
4. If the site is queried through an API or reader, add a canonical profile URL
   to `DISPLAY_URLS`.
5. Add a synthetic unit test to `tests/test_detection.py`.
6. Run `python -m mentalist --selftest -s "<site>"`.

Rules must never guess: when the signal is ambiguous, prefer `UNKNOWN` over a
false `FOUND`/`NOT_FOUND`.

## Code style

- Python 3.11+, standard library only for runtime dependencies.
- Keep HTTP, detection, configuration and presentation separate.
- Add tests for every behavioural change.
- Do not commit credentials, cookies or personal data.

## Pull requests

- One logical change per PR.
- Update `CHANGELOG.md` and `README.md` when behaviour changes.
- Make sure CI is green.
