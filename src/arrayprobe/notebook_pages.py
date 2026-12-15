# SPDX-License-Identifier: BSD-3-Clause
"""The GUI's Notebooks pages: the example notebooks listed in reading order and shown
read-only. Nothing in a notebook runs here; every cell is escaped or rendered to inert HTML."""

from __future__ import annotations

import html
import json
import re
import tomllib
from pathlib import Path

NOTEBOOKS_ROUTE = "/notebooks"
_DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "examples"
_PARA_SPLIT = re.compile(r"\n\s*\n")


def examples_root() -> Path:
    """The folder of example notebooks the notebooks pages list."""
    return _DEFAULT_ROOT


def _esc(value) -> str:
    return html.escape(str(value))


def _source(cell: dict) -> str:
    src = cell.get("source", "")
    return "".join(src) if isinstance(src, list) else str(src)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def describe(nb: dict, fallback: str) -> tuple[str, str]:
    """The notebook's title (first markdown heading) and its first paragraph, as plain text."""
    title, desc = "", ""
    for cell in nb.get("cells", []):
        if cell.get("cell_type") != "markdown":
            continue
        paras: list[str] = []
        for block in _PARA_SPLIT.split(_source(cell)):
            block = block.strip()
            if not block:
                continue
            m = re.match(r"#+\s+(.*)", block)
            if m and not title:
                title = m.group(1).strip()
                rest = block[m.end():].strip()
                if rest:
                    paras.append(rest)
            elif not m:
                paras.append(block)
        if title and paras and not desc:
            desc = re.sub(r"\s+", " ", paras[0])
        if title and desc:
            break
    desc = re.sub(r"[*_`]", "", desc)
    if len(desc) > 220:
        desc = desc[:217].rstrip() + "..."
    return title or fallback, desc


def entries(root: Path | None = None) -> list[dict]:
    """Notebooks in ORDER.toml order: ``name`` (path under examples/), ``group``, ``title``,
    ``description``. A listed notebook whose file is absent is left out."""
    root = root or examples_root()
    order = root / "ORDER.toml"
    if not order.is_file():
        return []
    rows = tomllib.loads(order.read_text(encoding="utf-8")).get("notebook", [])
    out = []
    for row in sorted(rows, key=lambda r: r.get("number", 0)):
        path = root / row["name"]
        if not path.is_file():
            continue
        try:
            title, desc = describe(_load(path), Path(row["name"]).stem)
        except (OSError, ValueError):
            continue
        out.append({"name": row["name"], "group": row.get("group", ""),
                    "title": title, "description": desc})
    return out


def _group_label(group: str) -> str:
    return re.sub(r"^[A-Z]\s+", "", group)


def render_list(root: Path | None = None) -> str:
    """The notebooks page: every example notebook under ``root`` with its title and a
    one-line description, as HTML."""
    from arrayprobe import run_page
    items = entries(root)
    if not items:
        body = ('<div class="card"><h2>Notebooks</h2><p>No example notebooks were found next '
                "to this installation. They are in the examples/ folder of the source "
                "repository.</p></div>")
    else:
        parts = ['<div class="card"><h2>Example notebooks</h2><p>Read-only previews, in '
                 "the order to read them. Each page gives the command to open the notebook "
                 "in Jupyter.</p></div>"]
        groups: dict[str, list[dict]] = {}
        for it in items:
            groups.setdefault(it["group"], []).append(it)
        for group, rows in groups.items():
            trs = "".join(
                f'<tr><td><a href="{NOTEBOOKS_ROUTE}/{_esc(r["name"])}">{_esc(r["title"])}</a>'
                f'</td><td>{_esc(r["description"])}</td></tr>' for r in rows)
            parts.append(f'<div class="card"><h2>{_esc(_group_label(group))}</h2>'
                         f'<table class="ftable"><tbody>{trs}</tbody></table></div>')
        body = "".join(parts)
    nav = f'<a href="{NOTEBOOKS_ROUTE}" aria-current="page">Notebooks</a>'
    return run_page._page("Notebooks", nav, body)


def _resolve(name: str, root: Path) -> Path | None:
    """The notebook file for ``name``, only if ORDER.toml lists it; anything else is None."""
    listed = {e["name"] for e in entries(root)}
    return (root / name) if name in listed else None


def _render_fallback(nb: dict) -> str:
    out = []
    for cell in nb.get("cells", []):
        src = _source(cell)
        if cell.get("cell_type") == "markdown":
            for p in _PARA_SPLIT.split(src):
                if p.strip():
                    out.append(f"<p>{_esc(p.strip())}</p>")
        elif cell.get("cell_type") == "code":
            out.append(f"<pre>{_esc(src)}</pre>")
            for o in cell.get("outputs", []):
                text = o.get("text") or o.get("data", {}).get("text/plain")
                if text:
                    t = "".join(text) if isinstance(text, list) else text
                    out.append(f"<pre>{_esc(t)}</pre>")
                png = o.get("data", {}).get("image/png")
                if png:
                    png = "".join(png) if isinstance(png, list) else png
                    png = re.sub(r"[^A-Za-z0-9+/=]", "", png)
                    out.append(f'<img alt="output" src="data:image/png;base64,{png}">')
    return "".join(out)


def _render_nbconvert(path: Path) -> str | None:
    try:
        import nbformat
        from nbconvert import HTMLExporter
        nb = nbformat.read(str(path), as_version=4)
        for cell in nb.cells:  # stored outputs only; keep text and PNG, drop the rest
            if cell.cell_type != "code":
                continue
            for o in cell.get("outputs", []):
                data = o.get("data")
                if data:
                    for k in [k for k in data if k not in ("text/plain", "image/png")]:
                        del data[k]
        exp = HTMLExporter(template_name="basic")
        body, _ = exp.from_notebook_node(nb)
        return re.sub(r"(?is)<script.*?</script>", "", body)
    except Exception:
        return None


def render_notebook(name: str, root: Path | None = None) -> tuple[int, str]:
    """One example notebook rendered as a page, with a button that copies the command to open
    it in Jupyter: an HTTP status and the HTML (404 when no notebook has that name)."""
    from arrayprobe import run_page
    root = root or examples_root()
    path = _resolve(name, root)
    nav = f'<a href="{NOTEBOOKS_ROUTE}">All notebooks</a>'
    if path is None:
        body = (f'<div class="card"><h2>Notebook not found</h2><p>There is no example '
                f'notebook called {_esc(name)}. <a href="{NOTEBOOKS_ROUTE}">See the list of '
                f"notebooks</a>.</p></div>")
        return 404, run_page._page("Notebook not found", nav, body)
    nb = _load(path)
    title, desc = describe(nb, path.stem)
    rendered = _render_nbconvert(path) or _render_fallback(nb)
    cmd = f"jupyter lab {path.resolve()}"
    body = (f'<div class="card"><h2>{_esc(title)}</h2><p>{_esc(desc)}</p>'
            f'<p><button type="button" id="copycmd" data-cmd="{_esc(cmd)}">'
            f"Copy the command to open it in Jupyter</button> <code>{_esc(cmd)}</code></p></div>"
            f'<div class="card nb">{rendered}</div>')
    script = ("document.getElementById('copycmd').addEventListener('click',function(){"
              "var c=this.getAttribute('data-cmd');"
              "if(navigator.clipboard){navigator.clipboard.writeText(c);}"
              "this.textContent='Copied';});")
    return 200, run_page._page(_esc(title), nav, body, script)
