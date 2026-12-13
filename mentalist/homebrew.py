"""Generate a Homebrew formula from a GitHub release (or PyPI) sdist.

Examples:

    python -m mentalist.homebrew 2.6.0 --github-release \
        --output packaging/homebrew/mentalist.rb
    python -m mentalist.homebrew 2.6.0 --output packaging/homebrew/mentalist.rb
    python -m mentalist.homebrew --latest --print

For offline tests:

    python -m mentalist.homebrew 2.6.0 --github-release \
        --sdist-file mentalist-2.6.0.tar.gz --output /tmp/mentalist.rb
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

PYPI_JSON = "https://pypi.org/pypi/mentalist/json"
PYPI_VERSION = "https://pypi.org/pypi/mentalist/{version}/json"
GITHUB_REPO = "KadirKayacan/Mentalist"
GITHUB_ASSET = ("https://github.com/{repo}/releases/download/"
                "v{version}/mentalist-{version}.tar.gz")
DEFAULT_HOMEPAGE = "https://github.com/KadirKayacan/Mentalist"

TEMPLATE = """class Mentalist < Formula
  include Language::Python::Virtualenv

  desc "Verified username availability checker across 200+ platforms"
  homepage "{{HOMEPAGE}}"
  url "{{URL}}"
  sha256 "{{SHA256}}"
  license "MIT"
  version "{{VERSION}}"

  depends_on "python@3.12"
  depends_on "curl"

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match "mentalist #{version}", shell_output("#{bin}/mentalist --version")
  end
end
"""


class FormulaError(Exception):
    pass


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def select_sdist(payload: dict) -> dict:
    urls = payload.get("urls") or []
    sdists = [u for u in urls if u.get("packagetype") == "sdist"]
    if not sdists:
        raise FormulaError("PyPI payload has no sdist (source distribution)")
    sdists.sort(key=lambda u: u.get("upload_time_iso_8601", ""))
    chosen = sdists[-1]
    if not str(chosen.get("url", "")).startswith("https://"):
        raise FormulaError("sdist URL is missing or not HTTPS")
    if not chosen.get("digests", {}).get("sha256"):
        raise FormulaError("sdist is missing a sha256 digest")
    return chosen


def render_formula(version: str, url: str, sha256: str,
                   homepage: str = DEFAULT_HOMEPAGE) -> str:
    if not re.match(r"^\d+\.\d+\.\d+([.\-+][A-Za-z0-9.\-]+)?$", version):
        raise FormulaError(f"invalid version: {version!r}")
    if not url.startswith("https://"):
        raise FormulaError("formula URL must be HTTPS")
    if not re.match(r"^[0-9a-f]{64}$", sha256):
        raise FormulaError("sha256 must be 64 lowercase hex characters")
    return (TEMPLATE.replace("{{VERSION}}", version)
            .replace("{{URL}}", url)
            .replace("{{SHA256}}", sha256)
            .replace("{{HOMEPAGE}}", homepage))


def fetch_pypi(version: str | None = None) -> dict:
    url = PYPI_VERSION.format(version=version) if version else PYPI_JSON
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "mentalist-homebrew"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise FormulaError(f"cannot fetch PyPI metadata: {exc}") from exc


def download_sdist(url: str) -> Path:
    req = urllib.request.Request(url, headers={"User-Agent": "mentalist-homebrew"})
    fd, name = tempfile.mkstemp(prefix="mentalist-sdist-", suffix=".tar.gz")
    os.close(fd)
    tmp = Path(name)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, tmp.open("wb") as fh:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
    except Exception as exc:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        raise FormulaError(f"cannot download sdist: {exc}") from exc
    return tmp


def github_asset_url(version: str, repo: str = GITHUB_REPO) -> str:
    if not re.match(r"^\d+\.\d+\.\d+([.\-+][A-Za-z0-9.\-]+)?$", version):
        raise FormulaError(f"invalid version: {version!r}")
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$",
                    repo):
        raise FormulaError(f"invalid repository: {repo!r}")
    return GITHUB_ASSET.format(repo=repo, version=version)


def build_github_formula(version: str, sdist_file: str | None = None,
                         repo: str = GITHUB_REPO,
                         homepage: str = DEFAULT_HOMEPAGE) -> str:
    """Build a formula that installs the sdist attached to a GitHub release."""
    url = github_asset_url(version, repo)
    if sdist_file:
        path = Path(sdist_file)
        if not path.is_file():
            raise FormulaError(f"sdist not found: {path}")
        digest = sha256_file(path)
    else:
        path = download_sdist(url)
        try:
            digest = sha256_file(path)
        finally:
            path.unlink(missing_ok=True)
    return render_formula(version, url, digest, homepage)


def build_formula(version: str | None, pypi_json: str | None = None,
                  sdist_file: str | None = None,
                  homepage: str = DEFAULT_HOMEPAGE) -> tuple[str, str]:
    if pypi_json:
        try:
            payload = json.loads(Path(pypi_json).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise FormulaError(f"cannot read {pypi_json}: {exc}") from exc
    else:
        payload = fetch_pypi(version)
    resolved = version or str(payload.get("info", {}).get("version", ""))
    sdist = select_sdist(payload)
    if sdist_file:
        path = Path(sdist_file)
        if not path.is_file():
            raise FormulaError(f"sdist not found: {path}")
        digest = sha256_file(path)
    else:
        path = download_sdist(sdist["url"])
        try:
            digest = sha256_file(path)
        finally:
            path.unlink(missing_ok=True)
    expected = sdist["digests"]["sha256"]
    if digest != expected:
        raise FormulaError(
            f"sdist sha256 mismatch: expected {expected}, got {digest}")
    return render_formula(resolved, sdist["url"], digest, homepage), resolved


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mentalist.homebrew",
        description="Generate a Homebrew formula for a PyPI release.")
    parser.add_argument("version", nargs="?",
                        help="mentalist version (default: query PyPI latest)")
    parser.add_argument("--latest", action="store_true",
                        help="use the latest version from PyPI")
    parser.add_argument("--github-release", action="store_true",
                        help="use the sdist attached to a GitHub release")
    parser.add_argument("--repo", default=GITHUB_REPO,
                        help=f"GitHub repository (default: {GITHUB_REPO})")
    parser.add_argument("--pypi-json", metavar="PATH",
                        help="use a saved PyPI JSON payload (offline)")
    parser.add_argument("--sdist-file", metavar="PATH",
                        help="use a local sdist instead of downloading")
    parser.add_argument("--homepage", default=DEFAULT_HOMEPAGE)
    parser.add_argument("--output", "-o", metavar="PATH",
                        help="write the formula to this file")
    parser.add_argument("--print", dest="to_stdout", action="store_true",
                        help="print the formula instead of writing a file")
    args = parser.parse_args(argv)
    if args.latest:
        args.version = None
    try:
        if args.github_release:
            if not args.version:
                raise FormulaError("a version is required with --github-release")
            formula = build_github_formula(args.version, args.sdist_file,
                                           args.repo, args.homepage)
            version = args.version
        else:
            formula, version = build_formula(args.version, args.pypi_json,
                                             args.sdist_file, args.homepage)
    except FormulaError as exc:
        print(f"mentalist-homebrew: {exc}", file=sys.stderr)
        return 2
    if args.to_stdout or not args.output:
        sys.stdout.write(formula)
        return 0
    path = Path(args.output).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(formula, encoding="utf-8")
    print(f"wrote {path} (mentalist {version})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
