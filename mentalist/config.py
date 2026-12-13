"""Configuration loading for mentalist.

Configuration is optional and TOML based.  Search order:

1. ``--config PATH``
2. ``$MENTALIST_CONFIG``
3. ``./mentalist.toml``
4. ``$XDG_CONFIG_HOME/mentalist/config.toml`` (or ``~/.config/mentalist/config.toml``)

CLI flags always override configuration values.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

DEFAULTS: dict = {
    "threads": 16,
    "timeout": 12.0,
    "retries": 1,
    "delay": 0.30,
    "backend": "auto",
    "proxy": None,
    "proxy_file": None,
    "control": "auto",
    "strict": True,
    "full": False,
    "correlate": False,
    "recursive": False,
    "depth": 1,
    "max_discovered": 10,
    "browser": False,
    "cookies": None,
    "headed": False,
    "cache": True,
    "cache_ttl": 21600,
    "cache_path": None,
    "history": True,
    "history_path": None,
    "html": None,
    "watch": False,
    "interval": 3600,
    "max_runs": 0,
    "notify_on": "changes",
    "webhook": None,
    "slack_webhook": None,
    "discord_webhook": None,
    "telegram_token": None,
    "telegram_chat": None,
    "no_notify": False,
    "serve_host": "127.0.0.1",
    "serve_port": 8765,
    "serve_token": None,
    "sites_dir": None,
    "no_plugins": False,
    "circuit_breaker": True,
    "adaptive": True,
    "per_host_limit": 2,
    "processes": 1,
    "color": True,
    "hyperlinks": True,
    "all": False,
    "verify": False,
    "compact": False,
    "wide": False,
    "urls": False,
    "experimental": False,
    "quiet": False,
    "verbose": False,
    "log_level": "WARNING",
    "log_file": None,
    "sites": None,
    "exclude": None,
    "category": None,
    "json": None,
    "csv": None,
    "jsonl": None,
    "deadline": 0,
}

_CHOICES = {
    "backend": {"auto", "urllib", "curl", "httpx"},
    "control": {"auto", "all", "off"},
    "notify_on": {"changes", "found", "all"},
    "log_level": {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"},
}


_ENV_KEYS = {
    "webhook": "MENTALIST_WEBHOOK",
    "slack_webhook": "MENTALIST_SLACK_WEBHOOK",
    "discord_webhook": "MENTALIST_DISCORD_WEBHOOK",
    "telegram_token": "MENTALIST_TELEGRAM_TOKEN",
    "telegram_chat": "MENTALIST_TELEGRAM_CHAT",
}


class ConfigError(Exception):
    pass


def config_path(explicit: str | None = None) -> Path | None:
    if explicit:
        return Path(explicit).expanduser()
    env = os.environ.get("MENTALIST_CONFIG")
    if env:
        return Path(env).expanduser()
    local = Path("mentalist.toml")
    if local.is_file():
        return local
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    user = base / "mentalist" / "config.toml"
    return user if user.is_file() else None


def load_config(explicit: str | None = None) -> tuple[dict, Path | None]:
    path = config_path(explicit)
    if path is None:
        return dict(DEFAULTS), None
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc

    unknown = sorted(set(data) - set(DEFAULTS))
    if unknown:
        raise ConfigError(
            f"unknown option(s) in {path}: {', '.join(unknown)}")
    cfg = {**DEFAULTS, **data}
    for key, env in _ENV_KEYS.items():
        value = os.environ.get(env)
        if value:
            cfg[key] = value

    for key, choices in _CHOICES.items():
        if key == "log_level":
            cfg[key] = str(cfg[key]).upper()
        if cfg[key] not in choices:
            raise ConfigError(
                f"invalid {key!r} in {path}: {cfg[key]!r} "
                f"(expected {', '.join(sorted(choices))})")
    for key in ("threads", "retries", "cache_ttl", "interval", "max_runs",
                "serve_port"):
        try:
            cfg[key] = int(cfg[key])
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"{key!r} must be an integer") from exc
    for key in ("timeout", "delay", "deadline"):
        try:
            cfg[key] = float(cfg[key])
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"{key!r} must be a number") from exc

    return cfg, path


EXAMPLE = """\
# mentalist configuration (all keys are optional)
# CLI flags override these values.

threads = 16
timeout = 12
retries = 1
delay = 0.3
backend = "auto"          # auto | urllib | curl | httpx
control = "auto"          # auto | all | off
strict = true             # verify every FOUND (control + second request)
full = false              # load the 11k Maigret-derived catalog (--full)
correlate = false         # compare public profile metadata
recursive = false         # discover usernames from public metadata
depth = 1                 # recursion depth (1-3)
max_discovered = 10       # cap on newly discovered usernames
browser = false           # optional Playwright backend for login-walled sites
# cookies = "~/cookies.json"  # read-only JSON or Netscape cookies.txt
headed = false            # show the browser window (debugging) for possible links
cache = true
cache_ttl = 21600         # seconds
# cache_path = "~/.cache/mentalist/cache.db"
circuit_breaker = true
adaptive = true
per_host_limit = 2
processes = 1
color = true
hyperlinks = true
history = true
# history_path = "~/.local/share/mentalist/history.db"
# html = "report.html"

# watch mode + notifications
# watch = true
# interval = 3600
# max_runs = 0
# notify_on = "changes"        # changes | found | all
# slack_webhook = "https://hooks.slack.com/services/..."
# discord_webhook = "https://discord.com/api/webhooks/..."
# webhook = "https://example.com/hook"
# telegram_token = "123456:ABC..."
# telegram_chat = "-1001234567890"

# web UI / API defaults
# serve_host = "127.0.0.1"
# serve_port = 8765
# serve_token = "<random-token>"

# site plugin packs (sites.d/*.toml)
# sites_dir = "~/.config/mentalist/sites.d"
# no_plugins = false

# proxy = "http://127.0.0.1:8080"
# proxy_file = "proxies.txt"

# log_level = "WARNING"
# log_file = "mentalist.log"

# Default selection (comma separated, same syntax as -s/-x/-c)
# sites = "github,gitlab,linkedin"
# exclude = "medium,twitch"
# category = "security,social"

# Output defaults
# all = false
# verify = false
# compact = false
# wide = false
# urls = false
# json = "results.json"
# csv = "results.csv"
# jsonl = "results.jsonl"   # streaming, one line per result
# deadline = 0              # seconds per username scan (0 = off)
"""


def write_example(path: Path, force: bool = False) -> Path:
    path = Path(path).expanduser()
    if path.exists() and not force:
        raise ConfigError(f"refusing to overwrite existing {path} (use --force)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(EXAMPLE, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    return path
