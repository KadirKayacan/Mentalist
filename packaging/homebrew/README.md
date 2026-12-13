# Homebrew formula

The formula is generated from the published PyPI sdist; the generator also
verifies the sdist checksum.

```bash
python -m mentalist.homebrew 2.10.0 --output packaging/homebrew/mentalist.rb
# latest release:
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
python -m mentalist.homebrew 2.10.0 \
  --pypi-json fixture.json --sdist-file mentalist-2.10.0.tar.gz \
  --output /tmp/mentalist.rb
```
