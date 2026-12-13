# Recursive username discovery

```bash
mentalist USER --recursive --depth 1 --max-discovered 10
mentalist USER --recursive --discovery-json discovered.json
```

After scanning a username, Mentalist inspects the **public metadata** of FOUND
profiles and extracts candidate usernames from:

- explicit `@mentions` in the title/bio,
- `sameAs` / `<a rel="me">` links,
- profile URLs on known platforms (`github.com/user`, `twitter.com/user`,
  `youtube.com/@user`, `t.me/user`, Mastodon `@user`, …).

Arbitrary link paths are ignored (for example `github.com/articles` or
`docs.github.com/en`). The root username and already-seen names are excluded.
Candidates are scanned with the same catalog and strict verification, up to
`--max-discovered` (default 10, max 50) and `--depth` (1–3).

## Example

```bash
mentalist alice --recursive --depth 2 --max-discovered 5 \
  --discovery-json alice-discovery.json
```

```text
  + @alice_dev  ← GitHub @mention, github.com link
  discovered: alice_dev  ← GitHub @mention
  ...
```

`--discovery-json` records:

```json
{
  "roots": ["alice"],
  "discovered": [
    {"username": "alice_dev", "sources": ["GitHub @mention"],
     "depth": 1, "from": "alice"}
  ]
}
```

## Limits

- Discovery is only as good as the public metadata; login-walled profiles may
  expose nothing.
- Candidates are **leads**, not confirmed identities. Each one is scanned and
  independently verified.
- Recursive discovery is disabled with `--watch`.
- Use small `--max-discovered` values for large investigations.
