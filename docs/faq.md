# FAQ

## Why do some results say `UNKNOWN`?

The site blocked the request, required JavaScript/login, or returned a page
that cannot be distinguished from a real profile. Mentalist refuses to guess.
Retry later, use `--delay`, or check the site manually.

## Why is Instagram not included?

Instagram serves the **same login page** (HTTP 200) to unauthenticated clients
for both existing and missing profiles. I tested the profile page, `/embed/`,
`web_profile_info`, `topsearch` and `r.jina.ai`: every one returned a login wall
or the same 404 for both a known account (`nasa`) and a random name.

Adding Instagram would therefore either report `UNKNOWN` for everyone or
produce a false `FOUND`/`NOT_FOUND`, which violates Mentalist's accuracy rule.
It is deliberately excluded instead of guessed. If you need it, check the
profile manually while logged in, or use a custom plugin with your own
authenticated endpoint.

## Why is platform X missing?

It has no public profile URL, requires authentication, or is protected by
Cloudflare/JS in a way that produces false positives. See the excluded list in
the main README. You can add your own rule via a
[plugin pack](platforms.md#adding-a-platform).

## A `FOUND` result looks wrong

Run:

```bash
mentalist USERNAME --all --explain
```

This shows the evidence and the exact rule that matched. Then try:

```bash
mentalist USERNAME --verify --control all
```

`--control` re-checks with a random username and downgrades soft-404 matches to
`UNKNOWN`.

## Why are there no `NOT_FOUND` rows?

The default output only lists found accounts. Use `--all`.

## Does it store my searches?

Only locally, in `~/.local/share/mentalist/history.db`. Disable with
`--no-history`; move it with `--history-path`.

## Does it send data anywhere?

- Scan requests go to the target sites.
- X (Twitter) uses `api.vxtwitter.com`.
- TikTok, Threads, Facebook, Spotify, Behance and Weibo use the optional
  `r.jina.ai` reader.
- Webhooks/Telegram only when configured.

No analytics or telemetry.

## Can I run it behind a proxy?

```bash
mentalist USER --proxy http://127.0.0.1:8080
mentalist USER --proxy-file proxies.txt
```

SOCKS5 proxies work through the `curl` backend (`--backend curl`).

## Is this legal?

Mentalist only queries publicly visible profile pages. You are responsible for
following the target sites' terms of service and local law.
