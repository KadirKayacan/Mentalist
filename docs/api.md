# Web UI & API

Start a local web interface and JSON API:

```bash
mentalist serve                         # http://127.0.0.1:8765/
mentalist serve --port 9000
mentalist serve --open                  # open a browser

# network access requires a token:
export MENTALIST_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
mentalist serve --host 0.0.0.0 --token "$MENTALIST_TOKEN"
```

The UI has a username form, category filter, verify/control options, summary
cards, a full results table, history and a diff view. It is a single page with
no external JS or CSS.

## Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | version, platform count, categories |
| `GET` | `/api/sites` | all platforms with category/confidence |
| `GET` | `/api/categories` | category counts |
| `POST` | `/api/scan` | run a scan |
| `GET` | `/api/history?username=...&limit=20` | stored scans |
| `GET` | `/api/history/{id}` | scan + results |
| `GET` | `/api/diff?username=...` | latest two scans |
| `GET` | `/api/diff?from=1&to=2` | two specific scans |
| `GET` | `/api/report/{id}` | HTML report for a stored scan |

## Scan request

```bash
curl -H "X-API-Key: $MENTALIST_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"username":"torvalds","sites":["github","linkedin"]}' \
     http://127.0.0.1:8765/api/scan
```

Optional body fields: `category`, `verify` (bool), `control`
(`auto|all|off`), `sites` (array or comma string).

## Security

- Binds to `127.0.0.1` by default. A non-loopback bind **without `--token`
  is refused** instead of only warning.
- Without a token, the `Host` header must be loopback, which blocks DNS
  rebinding. Cross-origin writes and non-JSON `POST` bodies are rejected.
- Always use a random token; `change-me` is not a safe value. For remote
  access put a TLS reverse proxy in front, because the built-in server is HTTP.
- CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`.
- 64 KB request body limit.
- At most two concurrent scans; extra requests get `429`.
- Tokens and webhooks are not logged.

Next: [MCP server](mcp.md).
