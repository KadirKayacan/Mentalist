# Platforms

**410 platforms** (227 curated + 183 extended) plus runtime plugin packs.
See the full list with:

```bash
mentalist --list-sites
mentalist --list-sites -c security
```

## Categories

| Category | Count | Examples |
|---|---|---|
| coding | 87 | GitHub, GitLab, Codeberg, Docker Hub, Hugging Face, Devpost, language forums |
| social | 65 | Telegram, Bluesky, Mastodon, TikTok, Threads, Facebook, X, Pinterest, Ekşi Sözlük, Weibo |
| writing | 42 | Medium, Substack, WordPress, Goodreads, StoryGraph, Naver Blog, Hatena |
| design | 27 | DeviantArt, Dribbble, Figma, Behance, VSCO, Cargo |
| gaming | 26 | Steam, Chess.com, Lichess, osu!, Speedrun.com, GOG, Minecraft |
| security | 20 | TryHackMe, HackerOne, Bugcrowd, CyberDefenders, Infosec Exchange, Privacy Guides |
| music | 20 | SoundCloud, Bandcamp, Last.fm, Spotify, Mixcloud, Podbean |
| video | 10 | YouTube, Twitch, Rumble, Dailymotion, Vimeo, PeerTube |
| other | 113 | LinkedIn, Patreon, Gumroad, Calendly, Wikipedia family, Kickstarter |

## Adding a platform

Create `sites.d/<name>.toml`:

```toml
[[site]]
name = "Example"
url = "https://example.com/{u}"
category = "other"
nf_status = [404]
nf_body = ["User not found"]
# display_url = "https://example.com/@{u}"
test_found = "real_user"
test_missing = "zzq9nope7t2"
```

Then verify:

```bash
mentalist --list-sites
mentalist --selftest -s "Example"
```

Rules are compiled at load time; unknown fields, invalid regexes or URLs
without `{u}` fail with a clear error. A plugin cannot silently shadow a
built-in site.

See [Configuration](configuration.md) for plugin directories.

## Remote rule packs

Export the current rules and install a checksummed pack elsewhere:

```bash
mentalist export-sites pack.json
sha256sum pack.json
mentalist update-sites https://example.com/pack.json --sha256 <hex>
mentalist --pack-info
mentalist --remove-sites-pack
```

Remote installs require SHA-256 unless `--allow-unsigned` is used. Packs are
validated before writing, writes are atomic, and the previous pack is kept as
`remote.json.bak`. Use `--dry-run` to validate only and `--plugins-only` to
export just local plugin sites.
