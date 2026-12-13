# Homebrew formula

The formula is generated from the sdist attached to a GitHub release; the
generator downloads it and hashes the bytes it installs.

```bash
python -m mentalist.homebrew 2.12.1 --github-release \
  --output packaging/homebrew/mentalist.rb
# latest PyPI release (legacy):
python -m mentalist.homebrew --latest --output packaging/homebrew/mentalist.rb
```

Install locally:

```bash
brew install --build-from-source ./packaging/homebrew/mentalist.rb
```

## Tap automation

`.github/workflows/homebrew.yml` runs on a published GitHub release (or
manually). Configure two repository secrets:

| Secret | Value |
|---|---|
| `HOMEBREW_TAP_REPO` | `owner/homebrew-mentalist` |
| `HOMEBREW_TAP_TOKEN` | token with `contents: write` on the tap repo |

The workflow writes `Formula/mentalist.rb` to the tap repository. Users can then
run:

```bash
brew install <owner>/mentalist/mentalist
```

For an offline test:

```bash
python -m mentalist.homebrew 2.12.1 --github-release \
  --sdist-file mentalist-2.12.1.tar.gz --output /tmp/mentalist.rb
```
