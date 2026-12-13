# MCP server

`mentalist mcp` speaks newline-delimited JSON-RPC 2.0 over stdio, so AI agents can
call Mentalist directly. stdout is reserved for the protocol; diagnostics go to
stderr.

## Claude Desktop

```json
{
  "mcpServers": {
    "mentalist": {"command": "mentalist", "args": ["mcp"]}
  }
}
```

## Tools

| Tool | Arguments | Description |
|---|---|---|
| `scan_username` | `username`, `sites`, `category`, `verify`, `control`, `all` | Scan and return found accounts, counts and diff |
| `list_sites` | `category` | List supported platforms |
| `get_history` | `username`, `limit` | Stored scans |
| `diff_scans` | `username` or `from`/`to` | Compare scans |
| `health` | — | Version, platform count, categories |

`scan_username` returns readable text plus `structuredContent` JSON, which is
useful for agents that parse results.

## Example session

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"health","arguments":{}}}' \
  | mentalist mcp
```

MCP mode accepts the same cache/history/proxy/plugin options as the CLI.

Next: [Terminal UI](tui.md).
