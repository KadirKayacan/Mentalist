# Browser mode

Optional Playwright backend for JavaScript/login-walled sites. It is **off by
default**; the standard scan remains lightweight and dependency-free.

## Install

```bash
pip install "mentalist[browser] @ git+https://github.com/KadirKayacan/Mentalist.git"
playwright install chromium
```

With pipx:

```bash
pipx install git+https://github.com/KadirKayacan/Mentalist.git
pipx inject mentalist playwright
playwright install chromium
```

`--browser` fails with a clear install hint if Playwright is missing.

## Cookies

`--cookies` accepts either a Playwright JSON list or a Netscape `cookies.txt`
exported by a browser extension:

```bash
mentalist USER --browser --cookies ~/instagram-cookies.txt -s instagram
```

- Cookies are read **only** for the scan; they are never written, logged or
  embedded in reports/manifests.
- Keep the file private (`chmod 600`) and use a dedicated account where possible.
- Without cookies, public Instagram profiles are usually readable; Trakt may
  still show a Cloudflare challenge.

## Usage

```bash
# public Instagram profile
mentalist USER --browser -s instagram

# Trakt behind Cloudflare with a session export
mentalist USER --browser --cookies ~/cookies.txt -s trakt

# debug: show the browser window
mentalist USER --browser --headed -s instagram

# both browser-only sites
mentalist USER --browser --cookies ~/cookies.txt -s instagram,trakt
```

Browser-only sites are excluded from the default catalog selection. `--browser`
adds them (the catalog contains 514 standard + 2 browser-only sites).

## Detection rules

| Site | FOUND | NOT_FOUND |
|---|---|---|
| Instagram | rendered profile title contains `Instagram photos and videos` | `Profile isn't available` / page-not-found markers |
| Trakt | 200 profile page (authenticated/Cloudflare-cleared) | 404 / not-found rows |

Login pages and Cloudflare challenges still resolve to `UNKNOWN`, never a false
`FOUND`. Strict verification (control probe + second request) still applies.

## Limits

- Browser requests are serialized; scans with browser sites are slower.
- Cookies expire; re-export them when a site starts returning `UNKNOWN`.
- Respect the target site's terms of service and only access accounts you are
  authorized to check.
- The browser backend is optional and not used by `serve`, `mcp` or `tui`.
