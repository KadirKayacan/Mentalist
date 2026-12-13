# Case management

Mentalist can group scans into persistent investigations ("cases") stored
locally in SQLite.

## Commands

```bash
mentalist case create CASE-001 --note "Initial scope"
mentalist case add CASE-001 alice bob
mentalist case list
mentalist case show CASE-001
mentalist case note CASE-001 "Manual review: LinkedIn confirmed"
mentalist case remove CASE-001
```

## Attach scans

Use `--case` on a normal scan; the case is created automatically if needed:

```bash
mentalist alice --case CASE-001
mentalist case show CASE-001
```

`case show` lists targets, stored scans (scan id, found/site totals) and notes.
The same `--case` value is also written into OSINT exports (`--intel`,
`--graph`, `--obsidian`, `--maltego`).

## Storage and privacy

- Database: `~/.local/share/mentalist/cases.db`
  (override with `MENTALIST_CASES_DB`).
- The database is created with `0600` permissions; the directory with `0700`.
- No case data leaves the machine.
- Removing a case deletes its targets, scans and notes.

## Example workflow

```bash
mentalist case create ACME-2026 --note "Authorized OSINT review"
mentalist alice --case ACME-2026 --recursive --max-discovered 5 \
  --intel cases/acme --manifest cases/acme/evidence.json
mentalist case add ACME-2026 alice_alt
mentalist case show ACME-2026
```
