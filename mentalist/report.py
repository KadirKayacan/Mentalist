"""Self-contained HTML report generation."""

from __future__ import annotations

import datetime as _dt
import html
import os
from pathlib import Path

from . import core

STATUS_LABELS = {
    core.FOUND: "FOUND",
    core.NOT_FOUND: "NOT FOUND",
    core.UNKNOWN: "UNKNOWN",
    core.ERROR: "ERROR",
    core.SKIPPED: "SKIPPED",
}
STATUS_CLASS = {
    core.FOUND: "found",
    core.NOT_FOUND: "not-found",
    core.UNKNOWN: "unknown",
    core.ERROR: "error",
    core.SKIPPED: "skipped",
}

CSS = """
:root{
  color-scheme:light dark;
  --bg:#f6f7f9;--panel:#ffffff;--text:#171a1f;--muted:#6b7280;
  --line:#e5e7eb;--found:#15803d;--found-bg:#dcfce7;
  --miss:#b91c1c;--miss-bg:#fee2e2;--unk:#a16207;--unk-bg:#fef3c7;
  --err:#7e22ce;--err-bg:#f3e8ff;--skip:#6b7280;--skip-bg:#f3f4f6;
}
@media (prefers-color-scheme:dark){
  :root{--bg:#0f1115;--panel:#171a21;--text:#e5e7eb;--muted:#9ca3af;
  --line:#2a2f3a;--found:#4ade80;--found-bg:#12351f;
  --miss:#f87171;--miss-bg:#3a1414;--unk:#fbbf24;--unk-bg:#3a2c0a;
  --err:#c084fc;--err-bg:#2c143a;--skip:#9ca3af;--skip-bg:#1f2430;}
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
 font:15px/1.55 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:32px 20px 60px}
header h1{margin:6px 0 4px;font-size:30px;letter-spacing:-.02em}
.brand{font-weight:700;color:var(--muted);font-size:13px;letter-spacing:.14em;
 text-transform:uppercase}
.meta{color:var(--muted);margin:0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));
 gap:12px;margin:26px 0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;
 padding:14px 16px}
.card .n{display:block;font-size:26px;font-weight:700;line-height:1.1}
.card .l{color:var(--muted);font-size:12px;text-transform:uppercase;
 letter-spacing:.08em}
.card.found .n{color:var(--found)} .card.not-found .n{color:var(--miss)}
.card.unknown .n{color:var(--unk)} .card.error .n{color:var(--err)}
.card.skipped .n{color:var(--skip)}
h2{font-size:18px;margin:30px 0 12px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;
 overflow:hidden}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);
 vertical-align:top}
th{font-size:11px;text-transform:uppercase;letter-spacing:.08em;
 color:var(--muted);font-weight:600}
tr:last-child td{border-bottom:0}
a{color:inherit;text-decoration:none;border-bottom:1px solid var(--line);
 word-break:break-all}
a:hover{border-bottom-color:currentColor}
.badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;
 font-weight:700;letter-spacing:.04em;white-space:nowrap}
.badge.found{color:var(--found);background:var(--found-bg)}
.badge.not-found{color:var(--miss);background:var(--miss-bg)}
.badge.unknown{color:var(--unk);background:var(--unk-bg)}
.badge.error{color:var(--err);background:var(--err-bg)}
.badge.skipped{color:var(--skip);background:var(--skip-bg)}
.muted{color:var(--muted);font-size:12px}
.bars{display:grid;gap:8px;background:var(--panel);border:1px solid var(--line);
 border-radius:12px;padding:16px}
.bar{display:grid;grid-template-columns:150px 1fr 48px;gap:10px;align-items:center;
 font-size:13px}
.track{background:var(--line);border-radius:999px;height:8px;overflow:hidden}
.fill{display:block;height:8px;background:var(--found);border-radius:999px}
.diff{display:grid;gap:14px}
.diff h3{margin:0 0 6px;font-size:14px}
.diff .new{color:var(--found)} .diff .lost{color:var(--miss)}
.diff .changed{color:var(--unk)}
.empty{padding:22px;color:var(--muted)}
footer{margin-top:36px;color:var(--muted);font-size:12px;border-top:1px solid
 var(--line);padding-top:16px}
@media (max-width:640px){
 .bar{grid-template-columns:100px 1fr 40px}
 th:nth-child(3),td:nth-child(3){display:none}
}
"""


def _esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _link(url: str) -> str:
    if url and (url.startswith("http://") or url.startswith("https://")):
        return (f'<a href="{_esc(url)}" rel="noopener noreferrer" '
                f'target="_blank">{_esc(url)}</a>')
    return _esc(url)


def _badge(status: str) -> str:
    cls = STATUS_CLASS.get(status, "unknown")
    label = STATUS_LABELS.get(status, status)
    return f'<span class="badge {cls}">{_esc(label)}</span>'


def _when(ts: float | None) -> str:
    if not ts:
        return "-"
    return _dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def render_html(username: str, results: list[core.Result], elapsed: float,
                version: str, diff: dict | None = None) -> str:
    counts = {s: 0 for s in STATUS_LABELS}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1

    cats: dict[str, int] = {}
    for r in results:
        cats[r.site.category] = cats.get(r.site.category, 0) + 1
    max_cat = max(cats.values(), default=1) or 1

    cards = "".join(
        f'<div class="card {STATUS_CLASS[s]}"><span class="n">{counts[s]}</span>'
        f'<span class="l">{_esc(STATUS_LABELS[s])}</span></div>'
        for s in STATUS_LABELS
    )
    bars = "".join(
        f'<div class="bar"><span>{_esc(cat)}</span>'
        f'<span class="track"><span class="fill" style="width:'
        f'{(n / max_cat) * 100:.1f}%"></span></span>'
        f'<span class="muted">{n}</span></div>'
        for cat, n in sorted(cats.items())
    )

    rows = []
    for r in sorted(results, key=lambda x: (x.site.category, x.site.name.lower())):
        detail = _esc(r.evidence)
        if r.elapsed_ms:
            detail += f'<div class="muted">{r.http_status or "-"} · {r.elapsed_ms} ms</div>'
        if r.cached:
            detail += '<div class="muted">cached</div>'
        rows.append(
            f"<tr><td>{_badge(r.status)}</td><td><strong>{_esc(r.site.name)}</strong>"
            f"</td><td>{_esc(r.site.category)}</td><td>{_link(r.url)}</td>"
            f"<td>{detail}</td></tr>")
    table = "".join(rows) or ('<tr><td colspan="5" class="empty">'
                              'No results.</td></tr>')

    diff_html = ""
    if diff:
        prev = diff.get("prev", {})
        added = diff.get("added", [])
        removed = diff.get("removed", [])
        changed = diff.get("changed", [])
        sections = []

        def diff_table(items, kind, extra=None):
            if not items:
                return ""
            body = "".join(
                f"<tr><td>{_esc(i['site'])}</td>"
                f"<td>{_badge(i.get('status', ''))}</td>"
                + (f"<td>{_badge(i.get('prev_status') or '')} → "
                   f"{_badge(i.get('status', ''))}</td>" if extra else
                   f"<td>{_link(i.get('url', ''))}</td>")
                + "</tr>" for i in items)
            return (f'<div class="panel"><table><thead><tr><th>{kind}</th>'
                    + ("<th>Change</th>" if extra else "<th>URL</th>")
                    + f"</tr></thead><tbody>{body}</tbody></table></div>")

        if added:
            sections.append(f'<h3 class="new">New accounts ({len(added)})</h3>'
                            + diff_table(added, "Site"))
        if removed:
            sections.append(f'<h3 class="lost">Lost accounts ({len(removed)})</h3>'
                            + diff_table(removed, "Site"))
        if changed:
            sections.append(f'<h3 class="changed">Status changes ({len(changed)})</h3>'
                            + diff_table(changed, "Site", extra=True))
        if not sections:
            sections.append('<div class="panel"><div class="empty">No changes '
                            'between the two scans.</div></div>')
        diff_html = (
            f'<h2>Changes since scan #{_esc(prev.get("id", "?"))} '
            f'({_esc(_when(prev.get("finished_at")))})</h2>'
            f'<div class="diff">{"".join(sections)}</div>')

    generated = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>mentalist · {_esc(username)}</title><style>{CSS}</style></head>
<body><div class="wrap">
<header>
  <div class="brand">mentalist {_esc(version)}</div>
  <h1>{_esc(username)}</h1>
  <p class="meta">{len(results)} sites · {elapsed:.1f}s · {_esc(generated)}</p>
</header>
<section class="cards">{cards}</section>
<h2>Categories</h2>
<div class="bars">{bars or '<div class="muted">No categories.</div>'}</div>
{diff_html}
<h2>Results</h2>
<div class="panel"><table>
<thead><tr><th>Status</th><th>Site</th><th>Category</th><th>URL</th>
<th>Details</th></tr></thead><tbody>{table}</tbody></table></div>
<footer>Generated by mentalist {_esc(version)} · Developed by
<a href="https://github.com/kadirkayacan">@kadirkayacan</a>. Only publicly
visible profile data is reported; <code>UNKNOWN</code> means the site could not
be judged reliably.</footer>
</div></body></html>"""


def write_html(path: str | Path, username: str, results: list[core.Result],
               elapsed: float, version: str, diff: dict | None = None) -> Path:
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(render_html(username, results, elapsed, version, diff),
                   encoding="utf-8")
    os.replace(tmp, path)
    return path
