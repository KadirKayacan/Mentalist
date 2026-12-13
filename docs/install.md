# Installation

## Requirements

- Python **3.11+**
- No runtime dependencies (`curl` is used automatically when available)
- Optional: `windows-curses` on Windows for the TUI

## pipx / pip

```bash
pipx install mentalist
# or
python3 -m pip install mentalist
mentalist --version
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
docker run --rm -p 8765:8765 mentalist serve --host 0.0.0.0 --token change-me
docker run --rm -i mentalist mcp
```

## Homebrew

A tap formula is generated after the first PyPI release:

```bash
brew install <tap>/mentalist
```

To build from a locally generated formula:

```bash
python -m mentalist.homebrew 2.10.0 --output mentalist.rb
brew install --build-from-source ./mentalist.rb
```

See [Development](development.md) for the automation details.

## Optional speed-up

HTTP/2 and connection pooling via httpx:

```bash
pip install "mentalist[speed]"
mentalist torvalds --backend httpx
```

## Development install

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

Continue with [Configuration](configuration.md).
