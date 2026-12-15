"""OSINT case exports: graph, Obsidian note and Maltego CSV.

All outputs are derived from public profile metadata and are explicitly labelled
as *possible* correlations, not identity proof.
"""

from __future__ import annotations

import csv
import html
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, core
from .correlate import Correlation, ProfileMeta

DISCLAIMER = ("Possible correlations only. They are not identity proof and "
              "must be verified manually.")


@dataclass
class CaseData:
    username: str
    results: list[core.Result]
    metas: list[ProfileMeta]
    correlations: list[Correlation]
    case: str = ""
    note: str = ""
    elapsed: float = 0.0
    strict: bool = True
    generated: str = ""

    def __post_init__(self):
        if not self.generated:
            self.generated = datetime.now(timezone.utc).isoformat(timespec="seconds")


def _esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _slug(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in value)


def _found(results: list[core.Result]) -> list[core.Result]:
    return [r for r in results if r.status == core.FOUND]


def _truncate(value: str, limit: int = 120) -> str:
    value = " ".join((value or "").split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def write_graph(path: str | Path, data: CaseData) -> Path:
    """Self-contained SVG/HTML graph; no external JS or CSS."""
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    metas = data.metas
    width, height = 980, max(520, 110 * max(1, len(metas)))
    cx, cy = width / 2, height / 2
    radius = max(140, min(360, 42 * len(metas) + 60))
    positions = {}
    for i, meta in enumerate(metas):
        angle = (2 * math.pi * i / max(1, len(metas))) - math.pi / 2
        positions[meta.site] = (cx + radius * math.cos(angle),
                                cy + radius * math.sin(angle))
    edges = []
    for pair in data.correlations:
        if pair.left not in positions or pair.right not in positions:
            continue
        x1, y1 = positions[pair.left]
        x2, y2 = positions[pair.right]
        level = "strong" if pair.score >= 3 else "medium" if pair.score >= 2 else "weak"
        edges.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'class="edge {level}"/>'
            f'<text x="{(x1 + x2) / 2:.1f}" y="{(y1 + y2) / 2:.1f}" '
            f'class="edge-label">{_esc(", ".join(pair.signals))}</text>')
    nodes = []
    for meta in metas:
        x, y = positions[meta.site]
        label = meta.site
        nodes.append(
            f'<g><a href="{_esc(meta.url)}" target="_blank" '
            f'rel="noopener noreferrer">'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="34" class="node"/>'
            f'<text x="{x:.1f}" y="{y + 4:.1f}" class="node-label">'
            f'{_esc(label[:22])}</text></a></g>')
    if not metas:
        body = '<p class="empty">No FOUND profiles with metadata were collected.</p>'
    else:
        body = (f'<svg viewBox="0 0 {width} {height}" role="img" '
                f'aria-label="Possible account correlation graph">'
                f'{"".join(edges)}{"".join(nodes)}</svg>')
    title = f"Mentalist correlation graph — {data.username}"
    markup = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;margin:0;
background:#0f1115;color:#e5e7eb}}
main{{max-width:1040px;margin:0 auto;padding:24px}}
h1{{font-size:22px;margin:0 0 4px}} .meta{{color:#9ca3af;font-size:13px}}
.note{{white-space:pre-wrap;background:#171a21;border:1px solid #2a2f3a;
border-radius:8px;padding:12px;margin:16px 0}}
svg{{width:100%;height:auto;background:#12151b;border:1px solid #2a2f3a;
border-radius:10px}}
.node{{fill:#1d4ed8;stroke:#93c5fd;stroke-width:2}}
.node-label{{fill:#fff;font-size:12px;text-anchor:middle;font-weight:600}}
 .edge{{stroke:#64748b;stroke-width:1.4;opacity:.65}}
.edge.strong{{stroke:#22c55e;stroke-width:3;opacity:.95}}
.edge.medium{{stroke:#f59e0b;stroke-width:2.2;opacity:.9}}
.edge.weak{{stroke:#64748b;stroke-width:1.2;opacity:.6}}
.edge-label{{fill:#cbd5e1;font-size:10px;text-anchor:middle}}
.empty{{color:#9ca3af}} footer{{color:#9ca3af;font-size:12px;margin-top:16px}}
a{{color:#93c5fd}} code{{background:#171a21;padding:2px 4px;border-radius:4px}}
</style></head><body><main>
<h1>{_esc(title)}</h1>
<div class="meta">Generated {_esc(data.generated)} · Mentalist {_esc(__version__)}
 · case: {_esc(data.case or "—")}</div>
<div class="note">{_esc(DISCLAIMER)}</div>
{body}
<footer>Open the HTML file directly; no external assets are loaded.</footer>
</main></body></html>"""
    path.write_text(markup, encoding="utf-8")
    return path


def write_obsidian(path: str | Path, data: CaseData) -> Path:
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    found = sorted(_found(data.results), key=lambda r: r.site.name.lower())
    lines = [
        "---",
        f"username: {data.username}",
        f"case: {data.case or ''}",
        f"generated: {data.generated}",
        f"tool: Mentalist {__version__}",
        "verified_only: true",
        "---",
        "",
        f"# {data.username}",
        "",
        f"> {DISCLAIMER}",
        "",
    ]
    if data.note:
        lines += ["## Case note", "", data.note, ""]
    lines += ["## Found accounts", "",
              "| Site | Category | URL | Confidence | Verified | Evidence |",
              "|---|---|---|---|---|---|"]
    for r in found:
        lines.append(
            f"| {r.site.name} | {r.site.category} | "
            f"[{r.url}]({r.url}) | {r.confidence} | "
            f"{'yes' if r.verified else 'no'} | {_truncate(r.evidence)} |")
    if not found:
        lines += ["_No verified accounts._"]
    lines += ["", "## Possible correlations", ""]
    if data.correlations:
        lines += [f"- **{p.left} ↔ {p.right}** — {', '.join(p.signals)} "
                  f"(score {p.score})" for p in data.correlations]
    else:
        lines += ["_No public correlations found._"]
    lines += ["", "## Profile metadata", ""]
    for meta in data.metas:
        lines += [f"### {meta.site}", "",
                  f"- URL: {meta.url}",
                  f"- Name: {meta.name or '—'}",
                  f"- Bio: {meta.bio or meta.description or '—'}",
                  f"- Location: {meta.location or '—'}",
                  f"- Website: {meta.website or '—'}",
                  f"- Joined: {meta.joined or '—'}",
                  f"- Followers: {meta.followers or '—'}",
                  f"- Following: {meta.following or '—'}",
                  f"- Avatar: {meta.avatar or '—'}"]
        if meta.links:
            lines += ["- Links: " + ", ".join(sorted(meta.links))]
        if meta.handles:
            lines += ["- Handles: " + ", ".join(sorted(meta.handles))]
        lines += [""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_maltego(path: str | Path, data: CaseData) -> tuple[Path, Path]:
    """Write Maltego entity CSV plus a link CSV for manual import."""
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    links_path = path.with_name(path.stem + "-links" + path.suffix)
    found = sorted(_found(data.results), key=lambda r: r.site.name.lower())
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Entity Type", "Value", "Weight", "Notes"])
        writer.writerow(["maltego.Person", data.username, 100,
                         f"Mentalist case {data.case}"] if data.case else
                        ["maltego.Person", data.username, 100, "Mentalist target"])
        for r in found:
            writer.writerow(["maltego.URL", r.url, 100,
                             f"{r.site.name} ({r.confidence})"])
            writer.writerow(["maltego.Phrase", r.site.name, 50, r.site.category])
    with links_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Source", "Target", "Relation", "Weight", "Notes"])
        for r in found:
            writer.writerow([data.username, r.url, "has_profile", 100,
                             r.site.name])
            writer.writerow([r.site.name, r.url, "hosts_profile", 50,
                             r.site.category])
        for pair in data.correlations:
            writer.writerow([pair.left, pair.right, "possible_relation",
                             pair.score, ", ".join(pair.signals)])
    return path, links_path


def write_manifest(path: str | Path, data: CaseData) -> Path:
    import json
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "tool": "mentalist",
        "version": __version__,
        "developer": core.DEVELOPER,
        "generated": data.generated,
        "username": data.username,
        "case": data.case,
        "note": data.note,
        "strict_verification": data.strict,
        "disclaimer": DISCLAIMER,
        "results": [{
            "site": r.site.name, "status": r.status, "url": r.url,
            "category": r.site.category, "confidence": r.confidence,
            "verified": r.verified, "evidence": r.evidence,
        } for r in data.results],
        "profiles": [{
            "site": m.site, "url": m.url, "title": m.title,
            "description": m.description, "avatar": m.avatar,
            "links": sorted(m.links), "same_as": sorted(m.same_as),
            "name": m.name, "bio": m.bio, "location": m.location,
            "website": m.website, "joined": m.joined,
            "followers": m.followers, "following": m.following,
            "handles": sorted(m.handles),
        } for m in data.metas],
        "correlations": [{
            "left": p.left, "right": p.right, "score": p.score,
            "signals": p.signals,
        } for p in data.correlations],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False),
                    encoding="utf-8")
    return path


def write_bundle(directory: str | Path, data: CaseData) -> list[Path]:
    directory = Path(directory).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    base = _slug(data.username)
    paths = [
        write_graph(directory / f"{base}-graph.html", data),
        write_obsidian(directory / f"{base}.md", data),
    ]
    maltego, links = write_maltego(directory / f"{base}-maltego.csv", data)
    paths += [maltego, links]
    core.write_json(str(directory / f"{base}-results.json"), data.results,
                    data.elapsed, quiet=True)
    core.write_evidence_manifest(
        str(directory / f"{base}-evidence.json"), data.username,
        data.results, data.elapsed, quiet=True)
    paths += [directory / f"{base}-results.json",
              directory / f"{base}-evidence.json",
              write_manifest(directory / f"{base}-intel.json", data)]
    return paths
