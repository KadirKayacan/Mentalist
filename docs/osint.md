# OSINT exports

Mentalist can turn a scan into a case bundle for manual OSINT review. All data
comes from **public profile pages**; correlations are **leads, not identity
proof**.

## Correlation

```bash
mentalist USER --correlate
```

Fetches public profile titles, descriptions, avatar URLs and external links for
FOUND accounts, then compares them. Signals:

- same avatar URL,
- shared external link,
- similar bio/title tokens.

Output is printed as `Site A ↔ Site B [strong|medium|weak] <signals>`.

## Case bundle

```bash
mentalist USER --intel cases/acme \
  --case "ACME-2026-001" \
  --note "First pass; verify LinkedIn manually"
```

`--intel DIR` writes:

| File | Contents |
|---|---|
| `<user>-graph.html` | self-contained correlation graph (SVG, no external assets) |
| `<user>.md` | Obsidian/Markdown case note with frontmatter, accounts, evidence, metadata |
| `<user>-maltego.csv` | Maltego entities (`maltego.Person`, `maltego.URL`, `maltego.Phrase`) |
| `<user>-maltego-links.csv` | source/target/relation rows for manual import |
| `<user>-results.json` | the raw scan result set |
| `<user>-intel.json` | manifest: case, note, profiles, correlations, disclaimer |

Individual exports are also available:

```bash
mentalist USER --graph graph.html
mentalist USER --obsidian case.md
mentalist USER --maltego entities.csv
```

Any of these flags automatically enables correlation.

## What is extracted

Only fields already visible on the public page:

- `<title>`, `og:title`, `og:description`, `<meta name="description">`,
- `og:image` / `twitter:image` (avatar URL),
- JSON-LD `Person`/`ProfilePage` fields,
- name, bio, location, website, joined, followers, following and `sameAs`,
- explicit `@handles` and external links.

See [Recursive discovery](discovery.md) for how handles and sameAs links become
candidate usernames, and [Case management](cases.md) for grouping scans.

Sites that block the metadata request are skipped; no authenticated data is
used.

## Limits

- A shared avatar or link can be copied or coincidental. **Do not present a
  correlation as proof of identity.** Verify manually.
- Login-walled sites may have no metadata and therefore no correlations.
- Maltego CSV import support varies by version; the links CSV is provided for
  manual mapping.
- The Markdown note records `strict_verification: true|false` so readers know
  whether `--no-strict` was used.

## Example

```bash
mentalist torvalds --intel cases/linus --case "Linus" --note "test case"
```

```text
Exports:
  cases/linus/torvalds-graph.html
  cases/linus/torvalds.md
  cases/linus/torvalds-maltego.csv
  cases/linus/torvalds-maltego-links.csv
  cases/linus/torvalds-results.json
  cases/linus/torvalds-intel.json
```
