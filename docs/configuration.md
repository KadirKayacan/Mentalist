# Configuration

Mentalist reads optional TOML configuration. CLI flags always win.

Search order:

1. `--config PATH`
2. `$MENTALIST_CONFIG`
3. `./mentalist.toml`
4. `$XDG_CONFIG_HOME/mentalist/config.toml` (usually `~/.config/mentalist/config.toml`)

Create a commented example:

```bash
mentalist --init-config
mentalist --config mentalist.toml torvalds
```

## Example

```toml
threads = 16
timeout = 12
retries = 1
delay = 0.3
backend = "auto"          # auto | urllib | curl
control = "auto"          # auto | all | off
strict = true             # verify every FOUND (control + second request)
full = false              # load the 11k Maigret-derived catalog
correlate = false         # compare public profile metadata
recursive = false         # discover usernames from public metadata
depth = 1                 # recursion depth (1-3)
max_discovered = 10       # cap on discovered usernames
browser = false           # optional Playwright backend
# cookies = "~/cookies.json"
headed = false
adaptive = true           # increase per-host delay after blocks
per_host_limit = 2        # max concurrent requests per host
processes = 1             # multi-process scanning (1 = off)
# backend = "httpx"       # optional: pip install "httpx[http2]"

cache = true
cache_ttl = 21600
# cache_path = "~/.cache/mentalist/cache.db"

history = true
# history_path = "~/.local/share/mentalist/history.db"
# html = "report.html"

# proxy = "http://127.0.0.1:8080"
# proxy_file = "proxies.txt"

# sites = "github,linkedin,security"
# exclude = "medium,twitch"
# category = "security,social"

# all = false
# verify = false
# compact = false
# wide = false
# urls = false
# json = "results.json"
# csv = "results.csv"
# jsonl = "results.jsonl"
# deadline = 60

# log_level = "WARNING"
# log_file = "mentalist.log"

# watch = true
# interval = 3600
# max_runs = 0
# notify_on = "changes"
# slack_webhook = "https://hooks.slack.com/services/..."
# discord_webhook = "https://discord.com/api/webhooks/..."
# webhook = "https://example.com/hook"
# telegram_token = "123456:ABC..."
# telegram_chat = "-1001234567890"

# serve_host = "127.0.0.1"
# serve_port = 8765
# serve_token = "<random-token>"

# sites_dir = "~/.config/mentalist/sites.d"
# no_plugins = false
```

Invalid keys, choices or number types fail at startup with a clear message.

## Secrets via environment

For webhooks and Telegram, environment variables override the config file
(but CLI flags still win):

```bash
export MENTALIST_WEBHOOK="https://example.com/hook"
export MENTALIST_SLACK_WEBHOOK="https://hooks.slack.com/services/..."
export MENTALIST_DISCORD_WEBHOOK="https://discord.com/api/webhooks/..."
export MENTALIST_TELEGRAM_TOKEN="123456:ABC..."
export MENTALIST_TELEGRAM_CHAT="-1001234567890"
```

## Plugin directories

- `--sites-dir PATH`
- `$MENTALIST_SITES_DIR`
- `./sites.d`
- `~/.config/mentalist/sites.d`

Disable with `--no-plugins` or `no_plugins = true`.

## Logging

```bash
mentalist torvalds --log-level INFO --log-file mentalist.log
```

Next: [Platforms](platforms.md).
