"""Write the landscape as a web page: one local file, or a folder for a static website."""

import json
from pathlib import Path
from typing import List

WEB = Path(__file__).resolve().parent.parent / "web"
ASSETS = ("viewer.js", "viewer.css")


def _script(month: dict) -> str:
    body = json.dumps(month, separators=(",", ":")).replace("</", "<\\/")
    return f"(window.CLICKDUST_MONTHS = window.CLICKDUST_MONTHS || []).push({body});\n"


def _page(head: str, scripts: str, south: bool, trees: str) -> str:
    template = (WEB / "index.html").read_text(encoding="utf-8")
    return (
        template.replace("<!--HEAD-->", head)
        .replace("<!--DATA-->", scripts)
        .replace("__HEMISPHERE__", "south" if south else "north")
        .replace("__TREES__", trees)
    )


def write_page(target: Path, months: List[dict], south: bool = False, trees: str = "season") -> Path:
    """A single self-contained HTML file that opens straight from disk."""
    style = (WEB / "viewer.css").read_text(encoding="utf-8")
    code = (WEB / "viewer.js").read_text(encoding="utf-8")
    data = "".join(_script(m) for m in months)
    html = _page(f"<style>\n{style}</style>", f"<script>\n{data}</script>\n<script>\n{code}</script>", south, trees)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    return target


def publish(folder: Path, months: List[dict], south: bool = False, trees: str = "season") -> List[Path]:
    """Write a static folder. Months already there and not passed in are kept, never deleted."""
    data = folder / "data"
    data.mkdir(parents=True, exist_ok=True)
    written = []
    for month in months:
        path = data / f"{month['month']}.js"
        path.write_text(_script(month), encoding="utf-8")
        written.append(path)
    for name in ASSETS:
        path = folder / name
        path.write_text((WEB / name).read_text(encoding="utf-8"), encoding="utf-8")
        written.append(path)
    names = sorted(p.name for p in data.glob("????-??.js"))
    scripts = "".join(f'<script src="data/{name}"></script>\n' for name in names)
    index = folder / "index.html"
    html = _page('<link rel="stylesheet" href="viewer.css">', scripts + '<script src="viewer.js"></script>', south, trees)
    index.write_text(html, encoding="utf-8")
    return written + [index]
