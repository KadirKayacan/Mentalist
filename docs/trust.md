# Trust: evidence, health and benchmark

Mentalist is built around verifiable results. This page explains the evidence
manifest, GPG signing, site-health report and the public benchmark badge.

## Evidence manifest

```bash
mentalist USER --manifest evidence.json
```

For every result the manifest records:

- status, confidence, evidence and `verified`,
- final URL and page title,
- SHA-256 of the response body,
- check timestamp and elapsed time,
- a `manifest_sha256` over the sorted result entries.

```json
{
  "tool": "mentalist",
  "username": "alice",
  "manifest_sha256": "…",
  "results": [
    {
      "site": "GitHub",
      "status": "FOUND",
      "url": "https://github.com/alice",
      "final_url": "https://github.com/alice",
      "page_title": "alice - GitHub",
      "body_sha256": "…",
      "verified": true,
      "checked_at": "2026-12-13T17:00:00+00:00"
    }
  ]
}
```

`--intel DIR` also writes `<user>-evidence.json`.

## GPG signing

```bash
mentalist USER --manifest evidence.json --sign-key 0xKEYID
gpg --verify evidence.json.asc evidence.json
```

`--sign-key` detaches an armored signature next to the manifest. GnuPG must be
installed and the secret key available. It can be combined with `--intel`.

## Site health

```bash
mentalist --site-health \
  --health-json health.json \
  --health-html health.html
```

Runs each site's `test_found`/`test_missing` pair and reports:

- `PASS` — existing account found, random account not found,
- `FAIL` — rule or site behaviour changed,
- `SKIP` — blocked / Cloudflare / rate limited.

Only sites that carry test values are checked. `--threads`, `--delay`,
`--timeout` and `--no-strict` are respected. A full standard-catalog health run
takes a few minutes; schedule it in CI for ongoing rule maintenance.

## Benchmark badge

The README badge is served from a static Shields endpoint:

```text
https://img.shields.io/endpoint?url=https://kadirkayacan.github.io/Mentalist/assets/benchmark.json
```

The JSON is generated from the published benchmark:

```bash
python tools/benchmark.py --truth benchmark/truth.json
```

Update `docs/assets/benchmark.json` when publishing new benchmark numbers.

## What is not stored

Mentalist does not store full profile bodies, credentials or cookies. The
manifest contains hashes and public metadata only.
