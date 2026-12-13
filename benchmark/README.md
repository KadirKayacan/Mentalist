# Benchmark vs Sherlock and Maigret

[![Benchmark](https://img.shields.io/endpoint?url=https://kadirkayacan.github.io/Mentalist/assets/benchmark.json)](https://kadirkayacan.github.io/Mentalist/benchmark/)

Run date: **2026-12-13**  
Tools: Mentalist **2.15.0**, Sherlock **0.16.2**, Maigret **0.6.7**

Mentalist runs the **standard catalog (514 sites)** with strict verification.
Sherlock uses its full catalog (~481 entries). Maigret uses its default top-500
scope. Ground truth was verified through the site API or `r.jina.ai`/public
pages; only accounts that were manually or API-confirmed are included.

## Ground truth

| Username | Confirmed accounts |
|---|---|
| `kadirkayacan` | GitHub, GitHub Gist, X, YouTube, Twitch, TwitchTracker, Picsart, Pinterest, YouNow, Academia.edu, Smule |
| `lambertdefacer` | Telegram, YouTube |

## Results

| username | tool | TP | FP | FN | precision | recall | FP rate | time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| kadirkayacan | maigret | 9 | 7 | 2 | 0.56 | 0.82 | 0.44 | 22.3s |
| kadirkayacan | mentalist | 11 | 0 | 0 | **1.00** | **1.00** | **0.00** | 111.9s |
| kadirkayacan | sherlock | 5 | 6 | 6 | 0.46 | 0.46 | 0.55 | 67.8s |
| lambertdefacer | maigret | 2 | 5 | 0 | 0.29 | 1.00 | 0.71 | 21.8s |
| lambertdefacer | mentalist | 2 | 0 | 0 | **1.00** | **1.00** | **0.00** | 77.2s |
| lambertdefacer | sherlock | 2 | 7 | 0 | 0.22 | 1.00 | 0.78 | 70.9s |

**Precision** = TP / reported. **Recall** = TP / truth.
**FP rate** = FP / reported (share of reported results that are wrong).

## What the false positives were

- **Sherlock/Maigret:** 7Cups (`confirm you are human`), Bandcamp/Houzz (404 or
  challenge), Trakt (Cloudflare), F3.cool (parked domain), Pastebin/Jimdo/
  mssg.me/Memrise/Championat (404 or generic page), op.gg (search page).
- **Mentalist:** strict verification rejects all of those; unconfirmed results
  become `UNKNOWN` instead of `FOUND`.

## Trade-off

Mentalist is slower because every `FOUND` is control-probed with a random user
and re-requested (`--strict`, on by default). Use `--no-strict` for a faster,
less strict scan.

## Reproduce

```bash
python tools/benchmark.py --truth benchmark/truth.json --timeout 300
```

The harness writes JSON and Markdown reports. The sample is intentionally small;
expand `benchmark/truth.json` with more manually verified accounts for broader
coverage.
