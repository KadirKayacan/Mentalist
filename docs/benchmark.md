# Benchmark

[![Benchmark](https://img.shields.io/endpoint?url=https://kadirkayacan.github.io/Mentalist/assets/benchmark.json)](https://kadirkayacan.github.io/Mentalist/benchmark/)

Mentalist vs **Sherlock** and **Maigret** on ground-truthed usernames.

Run date: **2026-12-13**  
Versions: Mentalist **2.15.0**, Sherlock **0.16.2**, Maigret **0.6.7**

Mentalist runs the **standard catalog (514 sites)** with strict verification.
Sherlock uses its full catalog. Maigret uses its default top-500 scope. Ground
truth was confirmed through public APIs or `r.jina.ai`/profile pages.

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

## Why the other tools report false positives

Challenge pages and generic 200 pages: 7Cups ("confirm you are human"),
Bandcamp/Houzz (404/challenge), Trakt (Cloudflare), F3.cool (parked domain),
Pastebin/Jimdo/mssg.me/Memrise/Championat (404/generic), op.gg (search page).

Mentalist's strict verification control-probes every FOUND with a random user
and re-requests the profile; unconfirmed results become `UNKNOWN` instead of
`FOUND`.

## Trade-off

Mentalist is slower because of strict verification. Disable it with
`--no-strict` when speed matters more than precision.

## Reproduce

```bash
python tools/benchmark.py --truth benchmark/truth.json --timeout 300
```

The harness writes JSON and Markdown reports. Extend
[`benchmark/truth.json`](https://github.com/KadirKayacan/Mentalist/blob/main/benchmark/truth.json)
with more manually verified accounts for broader coverage.
