# Installation

## Requirements

- Python **3.11+**
- No runtime dependencies (`curl` is used automatically when available)
- Optional: `windows-curses` on Windows for the TUI

## GitHub release (recommended)

```bash
pipx install git+https://github.com/KadirKayacan/Mentalist.git
# or pin a release tag:
pipx install "git+https://github.com/KadirKayacan/Mentalist.git@v2.18.0"
mentalist --version
```

Every release also ships a wheel and an sdist:

```bash
python3 -m pip install \
  https://github.com/KadirKayacan/Mentalist/releases/download/v2.18.0/mentalist-2.18.0-py3-none-any.whl
```

## From source

```bash
git clone https://github.com/KadirKayacan/Mentalist.git
cd Mentalist
python3 -m mentalist --version
./mentalist.py --version   # compatibility launcher
```

## Docker

```bash
docker build -t mentalist .
docker run --rm mentalist torvalds
TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
docker run --rm -p 8765:8765 mentalist serve --host 0.0.0.0 --token "$TOKEN"
echo "$TOKEN"   # paste into the web UI
docker run --rm -i mentalist mcp
```

## Homebrew

A tap formula is generated from the sdist attached to each GitHub release:

```bash
brew install <tap>/mentalist
```

To build from a locally generated formula:

```bash
python -m mentalist.homebrew 2.18.0 --github-release --output mentalist.rb
brew install --build-from-source ./mentalist.rb
```

See [Development](development.md) for the automation details.

## Optional browser mode

```bash
pip install "mentalist[browser] @ git+https://github.com/KadirKayacan/Mentalist.git"
playwright install chromium
mentalist USER --browser --cookies cookies.txt -s instagram,trakt
```

## Optional speed-up

HTTP/2 and connection pooling via httpx:

```bash
pip install "httpx[http2]"
mentalist torvalds --backend httpx
```

## Development install

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

Continue with [Configuration](configuration.md).
