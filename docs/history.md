# History & reports

Every scan is stored locally in SQLite:

```
~/.local/share/mentalist/history.db
```

History is on by default. Disable it with `--no-history`; relocate it with
`--history-path PATH`.

## Listing scans

```bash
mentalist --history
mentalist --history torvalds
mentalist --clear-history
```

## Diff

```bash
mentalist torvalds --diff          # scan, then compare with the previous scan
mentalist --diff-only torvalds     # compare the two latest stored scans
```

Changes are grouped as:

- **NEW** — accounts found now but not before
- **LOST** — accounts that disappeared
- **CHANGED** — status changes such as `UNKNOWN → FOUND`

## HTML report

```bash
mentalist torvalds --html report.html
mentalist torvalds --diff --html report.html
```

The report is a self-contained HTML file: summary cards, category bars, full
result table and an optional changes section. Dark mode is automatic.

With multiple usernames the file name becomes `report-<username>.html`.

## Watch mode

```bash
mentalist torvalds --watch --interval 3600 \
  --slack-webhook https://hooks.slack.com/services/...
```

`--watch` scans every `--interval` seconds, stores history and reports changes.
`--max-runs N` stops after N cycles (useful for testing).

## Notifications

| Option | Meaning |
|---|---|
| `--slack-webhook URL` | Slack incoming webhook |
| `--discord-webhook URL` | Discord webhook |
| `--webhook URL` | generic JSON `{"text": "..."}` |
| `--telegram-token TOKEN --telegram-chat ID` | Telegram bot |
| `--notify-on changes` | only when something changed (default) |
| `--notify-on found` | when new accounts are found |
| `--notify-on all` | every cycle |
| `--no-notify` | ignore configured channels |
| `--test-notify` | send a test message |

Secrets can be supplied via `MENTALIST_*` environment variables; they are never
logged.

Next: [Web UI & API](api.md).
