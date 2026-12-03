"""Render a normalized report into a single self-contained HTML file."""

from __future__ import annotations

import base64
import datetime as _dt
import json
import mimetypes
import os
import re
from importlib import resources
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markdown_it import MarkdownIt
from markupsafe import Markup, escape

from . import __version__
from .charts import render_chart, sparkline
from .diagram import render_relations
from .diffview import build_diff, unified_rows
from .normalize import Notes, block_stats, normalize_report
from .themes import TEMPLATES, strings
from .util import contrast, fmt_num, ink_for, is_numeric_text, mix, readable_on, safe_filename, status_of

PKG = resources.files("clean_html_report")
_MD = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False, "breaks": True}).enable(
    ["table", "strikethrough"])

_TD_RE = re.compile(r"<td(\s[^>]*)?>([^<]{1,30})</td>")
_TASK_RE = re.compile(r"<li>\s*(?:<p>)?\[( |x|X)\]\s*")
_LINK_RE = re.compile(r'<a href="(https?://[^"]+)"')

# CommonMark will not close `**B안(단계 이관)**을` (punctuation inside, a Korean particle outside), which is how
# Korean is normally written. Mark bold spans up front (outside code) and swap the markers for tags after rendering.
_CODE_SPLIT = re.compile(r"(```[\s\S]*?```|~~~[\s\S]*?~~~|`[^`\n]*`)")
_STRONG_RE = re.compile(r"\*\*(?=\S)([^*\n]+?)(?<=\S)\*\*")
_SO, _SC = "\ue000", "\ue001"
_ATTR_RE = re.compile(r'(?:alt|title|href|src)="[^"]*"')


def _mark_strong(text: str) -> str:
    if "**" not in text:
        return text
    parts = _CODE_SPLIT.split(text)
    for i in range(0, len(parts), 2):
        parts[i] = _STRONG_RE.sub(lambda m: _SO + m.group(1) + _SC, parts[i])
    return "".join(parts)


def _unmark_strong(html: str) -> str:
    if _SO not in html and _SC not in html:
        return html
    html = _ATTR_RE.sub(lambda m: m.group(0).replace(_SO, "").replace(_SC, ""), html)
    return html.replace(_SO, "<strong>").replace(_SC, "</strong>")


def badge_html(text: str, tone: str | None) -> Markup:
    tone = tone or "neutral"
    return Markup(f'<span class="badge b-{tone}"><i class="bi" aria-hidden="true"></i>{escape(text)}</span>')


def md_block(text: str) -> Markup:
    text = re.sub(r"<br\s*/?>", "  \n", str(text or ""), flags=re.I)
    html = _unmark_strong(_MD.render(_mark_strong(text)))
    html = html.replace("<table>", '<div class="tbl-wrap"><table class="tbl md">').replace("</table>", "</table></div>")

    def td(m: re.Match) -> str:
        attrs, content = m.group(1) or "", m.group(2)
        raw = content.strip()
        st = status_of(raw.replace("&amp;", "&"))
        if st:
            from .util import strip_status_emoji

            return f"<td{attrs}>{badge_html(strip_status_emoji(raw), st)}</td>"
        if is_numeric_text(raw) and "text-align" not in attrs:
            return f'<td{attrs} class="num">{content}</td>'
        return m.group(0)

    html = _TD_RE.sub(td, html)
    html = _TASK_RE.sub(lambda m: '<li class="task">' + ('<span class="tk done">✓</span>' if m.group(1).strip()
                                                          else '<span class="tk"></span>'), html)
    html = _LINK_RE.sub(r'<a href="\1" target="_blank" rel="noopener"', html)
    return Markup(html)


def md_inline(text: Any) -> Markup:
    if text is None:
        return Markup("")
    s = str(text)
    if not s:
        return Markup("")
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    out = _unmark_strong(_MD.renderInline(_mark_strong(s))).replace("\n", "<br>")
    return Markup(_LINK_RE.sub(r'<a href="\1" target="_blank" rel="noopener"', out))


_PATHLIKE = re.compile(r"[^\s<>*`\[\]]{14,}")


def md_path(text: Any) -> Markup:
    """Meta values are often long paths/ids: allow a break after / \\ _ . instead of mid-word."""
    s = "" if text is None else str(text)
    if _PATHLIKE.fullmatch(s):
        seps = r"[/\\]" if re.search(r"[/\\]", s) else r"[_.]" if re.search(r"[_.]", s) else None
        if seps:
            return Markup(re.sub(f"({seps})(?=.)", r"\1<wbr>", str(escape(s))))
    return md_inline(s)


# --------------------------------------------------------------------------- per-block view models


def _content_width(template: str, width: str) -> float:
    """Approximate rendered chart width in CSS px, so SVG text stays ~11-12px on screen."""
    cw = TEMPLATES[template]["content_width"]
    pad, gap = 44.0, 20.0  # card inner padding (both sides), grid gap
    frac = {"full": 1.0, "half": 0.5, "third": 1 / 3, "two-thirds": 2 / 3}.get(width, 1.0)
    per_row = {"full": 1, "half": 2, "third": 3, "two-thirds": 1.5}.get(width, 1)
    return (cw - gap * (per_row - 1)) * frac - pad


def _prep_table(b: dict) -> dict:
    cols = b["columns"]
    n = len(cols)
    numeric = []
    for j in range(n):
        vals = [r[j]["text"] for r in b["rows"] if r[j].get("text") not in ("", None) and not r[j].get("tone")]
        numeric.append(bool(vals) and sum(is_numeric_text(v) for v in vals) / len(vals) >= 0.7)
    rows = []
    for r in b["rows"]:
        cells = []
        for j, c in enumerate(r):
            text = c.get("text")
            if isinstance(text, (int, float)) and not isinstance(text, bool):
                disp = fmt_num(float(text))
            else:
                disp = "" if text is None else str(text)
            tone = c.get("tone")
            auto = status_of(disp) if not c.get("bool") else None
            if c.get("badge") or (auto and not numeric[j]):
                from .util import strip_status_emoji

                html = badge_html(strip_status_emoji(disp), tone or auto)
            elif c.get("bool"):
                html = Markup(f'<span class="bool {"yes" if tone else "no"}">{escape(disp)}</span>')
            else:
                html = md_inline(disp)
                if c.get("href"):
                    html = Markup(f'<a href="{escape(c["href"])}" target="_blank" rel="noopener">{html}</a>')
            if c.get("strong"):
                html = Markup(f"<strong>{html}</strong>")
            cells.append({"html": html, "num": numeric[j] and not c.get("badge")})
        rows.append(cells)
    aligns = []
    for j, c in enumerate(cols):
        a = c.get("align")
        aligns.append(a if a in ("left", "right", "center") else ("right" if numeric[j] else "left"))
    return {"aligns": aligns, "rows_vm": rows}


def _resolve_image(src: str, base_dir: Path, notes: Notes, where: str) -> str | None:
    if src.startswith(("data:", "http://", "https://")):
        return src
    p = Path(src[7:] if src.startswith("file://") else src).expanduser()
    if not p.is_absolute():
        p = base_dir / p
    if not p.is_file():
        notes.drop(where, f"image file not found: {p}")
        return None
    if p.stat().st_size > 8 * 1024 * 1024:
        notes.drop(where, f"image larger than 8MB, not embedded: {p}")
        return None
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def _prepare(report: dict, notes: Notes, base_dir: Path) -> dict:
    tpl = report["template"]
    tcfg = TEMPLATES[tpl]
    S = strings(report["language"])
    S = {**S, "item": "항목" if report["language"] == "ko" else "Item"}
    fig_n = tab_n = 0
    words = len(report.get("summary", ""))
    blocks_vm = []
    for i, b in enumerate(report["blocks"]):
        vm: dict[str, Any] = {"b": b, "cls": f"w-{b.get('width', 'full')}"}
        t = b["type"]
        if t == "markdown":
            vm["html"] = md_block(b["text"])
            words += len(b["text"])
        elif t == "chart":
            vm["chart"] = render_chart(b, _content_width(tpl, b.get("width", "full")), S)
            if tcfg["figure_numbers"]:
                fig_n += 1
                vm["fig_label"] = f"{S['figure']} {fig_n}."
        elif t == "table":
            vm.update(_prep_table(b))
            if tcfg["figure_numbers"] and (b.get("title") or b.get("caption")):
                tab_n += 1
                vm["fig_label"] = f"{S['table']} {tab_n}."
        elif t == "kpi":
            vm["sparks"] = [sparkline(it["trend"]) if it.get("trend") else Markup("") for it in b["items"]]
            n = len(b["items"])
            vm["cols"] = 4 if n in (4, 7, 8) or n > 8 else (3 if n in (3, 5, 6, 9) else n)
        elif t == "callout":
            vm["html"] = md_block(b["text"]) if b["text"] else Markup("")
            vm["default_title"] = S["callout"].get(b["tone"], "")
            words += len(b["text"])
        elif t == "image":
            src = _resolve_image(b["src"], base_dir, notes, f"blocks[{i}]")
            if src is None:
                continue
            vm["src"] = src
            if tcfg["figure_numbers"]:
                fig_n += 1
                vm["fig_label"] = f"{S['figure']} {fig_n}."
        elif t == "cards":
            n = len(b["items"])
            vm["cols"] = b.get("columns") or (1 if n == 1 else 2 if n in (2, 4) else 3)
            if b.get("width") in ("half", "third"):
                vm["cols"] = min(vm["cols"], 2 if b.get("width") == "half" else 1)
        elif t == "code":
            vm["lines"] = b["code"].count("\n") + 1
        elif t == "diff":
            d = build_diff(b.get("left"), b.get("right"), b.get("unified"), b.get("context", 3))
            mode = b["mode"]
            if b.get("width") in ("half", "third"):
                mode = "unified"
            vm["d"] = d
            vm["mode"] = mode
            vm["rows"] = unified_rows(d["rows"]) if mode == "unified" else d["rows"]
            if d["left_name"] and b["left_title"] in (S["before"],):
                b["left_title"] = d["left_name"]
            if d["right_name"] and b["right_title"] in (S["after"],):
                b["right_title"] = d["right_name"]
            if d["truncated"]:
                notes.fix(f"blocks[{i}]", "diff truncated to the first 4000 lines per side")
        elif t == "compare":
            order = ["same", "similar", "diff", "only_left", "only_right"]
            vm["order"] = [s for s in order if b["counts"].get(s)]
        elif t == "relations":
            vm["svg"] = render_relations(b, _content_width(tpl, b.get("width", "full")), f"r{i}")
            if tcfg["figure_numbers"]:
                fig_n += 1
                vm["fig_label"] = f"{S['figure']} {fig_n}."
        elif t in ("decision", "questions"):
            words += 200
        blocks_vm.append(vm)

    accent = report["accent"]
    accent_text = readable_on(accent, 4.6)
    accent_dark_text = accent
    while contrast(accent_dark_text, "#191919") < 4.6:
        accent_dark_text = mix(accent_dark_text, "#ffffff", 0.08)
    reading = max(1, round(words / 500)) if report["language"] == "ko" else max(1, round(words / 1100))
    return {
        "r": report,
        "S": S,
        "cfg": tcfg,
        "blocks": blocks_vm,
        "accent": accent,
        "accent_ink": ink_for(accent),
        "accent_text": accent_text,
        "accent_dark_text": accent_dark_text,
        "reading_time": S["reading_time"].format(n=reading),
        "generated_at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "version": __version__,
    }


# --------------------------------------------------------------------------- jinja


def _env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(PKG / "templates")),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["md"] = md_block
    env.filters["mdi"] = md_inline
    env.filters["mdp"] = md_path
    env.globals["badge"] = badge_html
    env.globals["status_of"] = status_of
    return env


_ENV: Environment | None = None


def _asset(name: str) -> str:
    return (PKG / "static" / name).read_text(encoding="utf-8")


def render_html(report: dict, notes: Notes, *, base_dir: Path | None = None, source: Any = None) -> str:
    global _ENV
    if _ENV is None:
        _ENV = _env()
    vm = _prepare(report, notes, base_dir or Path.cwd())
    css = _asset("base.css") + "\n" + _asset(f"themes/{report['template']}.css")
    js = _asset("report.js")
    src_json = ""
    if source is not None:
        # \u003c keeps "</script>" and "<!--" inert inside the JSON script element (still valid JSON)
        src_json = json.dumps(source, ensure_ascii=False, default=str).replace("<", "\\u003c")
    slot = "/*@@clean-report-fonts@@*/"
    html = _ENV.get_template("report.html.j2").render(
        **vm, css=Markup(css), js=Markup(js), source_json=Markup(src_json), font_css=Markup(slot))
    from . import fontembed

    roles = TEMPLATES[report["template"]].get("fonts", ("sans", "mono"))
    return html.replace(slot, fontembed.font_css(fontembed.visible_text(html), roles), 1)


# --------------------------------------------------------------------------- files


def output_dir() -> Path:
    """CLEAN_REPORT_OUTPUT_DIR, else ./reports (if writable), else ~/clean-html-reports."""
    d = os.environ.get("CLEAN_REPORT_OUTPUT_DIR") or os.environ.get("REPORT_OUTPUT_DIR")
    if d:
        return Path(d).expanduser()
    cand = Path.cwd() / "reports"
    try:
        cand.mkdir(parents=True, exist_ok=True)
        probe = cand / ".write-test"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return cand
    except OSError:
        return Path.home() / "clean-html-reports"


def resolve_output_path(title: str, filename: str | None) -> Path:
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    if filename:
        p = Path(str(filename).strip().strip('"').strip("'")).expanduser()
        if p.suffix.lower() not in (".html", ".htm"):
            p = p.with_name(safe_filename(p.name) + ".html")
        if not p.is_absolute():
            p = output_dir() / p
        return p
    return output_dir() / f"{safe_filename(title)}_{stamp}.html"


def build(payload: Any, overrides: dict | None = None, *, write: bool = True, filename: str | None = None,
          base_dir: Path | None = None, embed_source: bool = True) -> dict:
    """Normalize + render (+ write). Returns a result dict for the tool response."""
    report, notes = normalize_report(payload, overrides)
    source = None
    if embed_source:
        source = dict(payload) if isinstance(payload, dict) else {"blocks": payload}
        for k, v in (overrides or {}).items():
            if v not in (None, "", []):
                source[k] = v
    html = render_html(report, notes, base_dir=base_dir, source=source)
    result: dict[str, Any] = {
        "title": report["title"],
        "template": report["template"],
        "stats": block_stats(report["blocks"]),
        "notes": notes.as_dict(),
        "html": html,
        "bytes": len(html.encode("utf-8")),
    }
    if write:
        path = resolve_output_path(report["title"], filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
        result["path"] = str(path.resolve())
        result["url"] = path.resolve().as_uri()
    return result
