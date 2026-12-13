# Terminal UI

```bash
mentalist tui
```

The TUI uses the standard library `curses` — no extra dependencies. On Windows
install `windows-curses` first.

Layout: username input, results pane, history pane, selected-result details and
a status line. Scans run in a background thread so the interface stays
responsive.

| Key | Action |
|---|---|
| `Tab` | cycle input / results / history |
| `Enter` | scan (input) · open URL (results) · load scan (history) |
| `↑ ↓` / `j k` | move selection |
| `PgUp` / `PgDn` | page |
| `g` / `G` | first / last |
| `[` / `]` | previous / next category |
| `a` | found-only / all results |
| `d` | diff the latest two scans |
| `r` | rescan |
| `R` | reload history |
| `o` | open the selected URL |
| `?` | help |
| `Esc` | quit (`q` also quits outside the input pane) |

The TUI requires an interactive terminal. In scripts, CI or pipes use the
regular CLI, the web UI (`mentalist serve`) or MCP.
