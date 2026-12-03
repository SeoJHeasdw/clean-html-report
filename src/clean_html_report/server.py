"""MCP server (stdio by default). Works with mcp 1.x (FastMCP) and 2.x (MCPServer)."""

from __future__ import annotations

import json
import os
import re
import webbrowser
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

from .datasource import SourceError, profile_workbook, read_table as _read_table, select_rows, strip_private
from .guide import BLOCKS_SHORT, guide
from .jsonfix import loads_lenient
from .mdingest import markdown_to_blocks
from .normalize import normalize_report
from .render import build
from .themes import TEMPLATES

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server  # type: ignore
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server  # type: ignore

INSTRUCTIONS = (
    "Use these tools whenever the user wants a report, summary document, analysis write-up, comparison, "
    "decision request or question list as a file. You provide content as JSON blocks (or Markdown); the server "
    "does all design — never write HTML/CSS yourself. For Excel/CSV/code files pass file PATHS so the server reads "
    "them (analyze_excel, read_table, table.source, diff.left_path, compare.left.source, excel_profile). "
    "Write the answer first: `headline` = the one-sentence conclusion, `summary` = 3-5 findings, and give each "
    "section heading a `lead` sentence that states what that section shows (a claim, not a topic). "
    "After rendering, give the user the saved file path. If unsure about a block's shape, call report_guide."
)

mcp = _Server(name="clean-html-report", instructions=INSTRUCTIONS)

Blocks = Annotated[list[dict[str, Any]] | str, Field(
    description="JSON array of block objects, each with a 'type' (see tool description).")]
Template = Annotated[str, Field(description="corporate | dashboard | technical | editorial | minimal")]
Summary = Annotated[list[str] | str | None, Field(
    description="3-5 key findings as a list of strings (or markdown). Shown as the executive summary box.")]
Headline = Annotated[str, Field(
    description="One or two sentences: the conclusion / recommendation the reader must take away. "
                "Shown large on the cover, before everything else.")]
Filename = Annotated[str, Field(
    description="Optional output file name or full path (.html). Default: <title>_<timestamp>.html in the reports folder.")]
OpenBrowser = Annotated[bool | None, Field(description="Open the report in the default browser after saving.")]
Meta = Annotated[dict[str, Any] | list[Any] | None, Field(
    description='Extra header facts, e.g. {"대상 파일": "orders.xlsx", "고객사": "A사"}.')]
ColorMode = Annotated[str, Field(description="light | dark (dark suits the dashboard template)")]

TEMPLATE_LINE = " | ".join(f"{k} ({v['best_for']})" for k, v in TEMPLATES.items())


def _tool(fn=None, **kw):
    """Register a plain-text tool on either SDK generation."""

    def deco(f):
        try:
            return mcp.tool(structured_output=False, **kw)(f)
        except TypeError:  # older 1.x without structured_output
            return mcp.tool(**kw)(f)

    return deco(fn) if fn else deco


def _auto_open() -> bool:
    return os.environ.get("CLEAN_REPORT_OPEN", "").strip().lower() in ("1", "true", "yes", "on")


def _format_result(res: dict, opened: bool) -> str:
    stats = ", ".join(f"{k} {v}" for k, v in res["stats"].items())
    lines = [
        "OK — report saved.",
        f"path: {res['path']}",
        f"url: {res['url']}",
        f"template: {res['template']} · blocks: {stats or 'none'} · {res['bytes'] // 1024} KB",
    ]
    if opened:
        lines.append("opened in the default browser.")
    fixed, dropped = res["notes"]["fixed"], res["notes"]["dropped"]
    if fixed:
        lines.append(f"\nAuto-fixed ({len(fixed)}) — informational, no action needed:")
        lines += [f"- {x}" for x in fixed[:20]]
        if len(fixed) > 20:
            lines.append(f"- … {len(fixed) - 20} more")
    if dropped:
        lines.append(f"\nDROPPED ({len(dropped)}) — this content is NOT in the report. Fix and call again only if it matters:")
        lines += [f"- {x}" for x in dropped[:20]]
    lines.append("\nNext: tell the user the file path. Do not re-render unless content was dropped or the user asks for changes.")
    return "\n".join(lines)


def _maybe_open(res: dict, open_browser: bool | None) -> bool:
    want = _auto_open() if open_browser is None else bool(open_browser)
    if not want:
        return False
    try:
        return bool(webbrowser.open(res["url"]))
    except Exception:  # noqa: BLE001
        return False


def _meta_overrides(**kw: Any) -> dict:
    return {k: v for k, v in kw.items() if v not in (None, "", [], {})}


@_tool(description=(
    "Render a polished HTML report file from content blocks and return its saved path. "
    "Pass content only; layout/design is automatic.\n"
    f"template: {TEMPLATE_LINE}.\n"
    "headline: the conclusion in one or two sentences (shown first, large).\n"
    "summary: 3-5 key findings (list of strings or markdown) shown as an executive summary.\n"
    "Give heading blocks a \"lead\": one sentence stating what the section shows.\n"
    "meta: extra header facts, e.g. {\"고객사\": \"..\", \"대상 파일\": \"..\"}.\n"
    "blocks: JSON array of blocks.\n" + BLOCKS_SHORT
))
def render_report(
    title: str,
    blocks: Blocks,
    template: Template = "corporate",
    subtitle: str = "",
    headline: Headline = "",
    summary: Summary = None,
    author: str = "",
    organization: str = "",
    date: str = "",
    period: str = "",
    version: str = "",
    status: str = "",
    tags: list[str] | str | None = None,
    meta: Meta = None,
    footer: str = "",
    accent_color: str = "",
    color_mode: ColorMode = "light",
    language: str = "ko",
    filename: Filename = "",
    open_browser: OpenBrowser = None,
) -> str:
    try:
        payload = {"blocks": blocks}
        over = _meta_overrides(title=title, template=template, subtitle=subtitle, headline=headline, summary=summary,
                               author=author,
                               organization=organization, date=date, period=period, version=version, status=status,
                               tags=tags, meta=meta, footer=footer, accent=accent_color, color_mode=color_mode,
                               language=language)
        res = build(payload, over, filename=filename or None)
    except Exception as e:  # noqa: BLE001
        return f"ERROR — report not rendered: {type(e).__name__}: {e}\nCall report_guide('blocks') for block shapes."
    return _format_result(res, _maybe_open(res, open_browser))


@_tool(description=(
    "Render an HTML report from Markdown (easiest path). '# Title' = report title, '##' = sections. "
    "Supports tables, lists, code, GitHub alerts (> [!NOTE] / > [!WARNING]) and fenced JSON component blocks "
    "named kpi / chart / table / timeline / callout / checklist / progress / cards / diff / compare / relations / "
    "decision / questions / excel_profile, e.g. ```chart {\"chart_type\":\"line\",\"labels\":[..],\"series\":[..]}```. "
    f"template: {TEMPLATE_LINE}. Returns the saved file path."
))
def render_markdown_report(
    markdown: str,
    title: str = "",
    template: str = "",
    subtitle: str = "",
    headline: Headline = "",
    summary: Summary = None,
    author: str = "",
    organization: str = "",
    date: str = "",
    period: str = "",
    status: str = "",
    tags: list[str] | str | None = None,
    meta: Meta = None,
    footer: str = "",
    accent_color: str = "",
    color_mode: ColorMode = "light",
    language: str = "ko",
    filename: Filename = "",
    open_browser: OpenBrowser = None,
) -> str:
    try:
        fm, blocks = markdown_to_blocks(markdown)
        payload = {**fm, "blocks": blocks}
        over = _meta_overrides(title=title, template=template, subtitle=subtitle, headline=headline, summary=summary,
                               author=author,
                               organization=organization, date=date, period=period, status=status, tags=tags,
                               meta=meta, footer=footer, accent=accent_color,
                               color_mode=color_mode if color_mode != "light" else None, language=language)
        res = build(payload, over, filename=filename or None)
    except Exception as e:  # noqa: BLE001
        return f"ERROR — report not rendered: {type(e).__name__}: {e}"
    return _format_result(res, _maybe_open(res, open_browser))


@_tool(description=(
    "Check report blocks without writing a file. Returns what would be auto-fixed or dropped. "
    "Optional — render_report already tolerates small mistakes."
))
def validate_report(title: str, blocks: Blocks, template: Template = "corporate") -> str:
    report, notes = normalize_report({"blocks": blocks}, {"title": title, "template": template})
    stats: dict[str, int] = {}
    for b in report["blocks"]:
        stats[b["type"]] = stats.get(b["type"], 0) + 1
    out = [f"valid: {not notes.dropped} · template: {report['template']} · blocks: "
           + ", ".join(f"{k} {v}" for k, v in stats.items())]
    if notes.fixed:
        out.append("auto-fixed:\n" + "\n".join(f"- {x}" for x in notes.fixed))
    if notes.dropped:
        out.append("dropped:\n" + "\n".join(f"- {x}" for x in notes.dropped))
    return "\n".join(out)


@_tool(description=(
    "How to use this server: block shapes, chart options, templates, Markdown syntax, Excel and code workflows. "
    "topic: overview | blocks | charts | templates | markdown | excel | code | example | all"
))
def report_guide(topic: str = "overview") -> str:
    return guide(topic)


@_tool(description=(
    "Profile an Excel (.xlsx) or CSV file: sheets, row counts, columns with type/fill-rate/distinct/sample values, "
    "a primary-key guess per sheet, columns shared by several sheets, and candidate relationships between sheets "
    "(join keys found by value overlap and column names). Use before writing a data/migration/relationship report. "
    "To put the full profile into a report, add the block {\"type\":\"excel_profile\",\"source\":\"<path>\"}."
))
def analyze_excel(path: str, sheets: list[str] | None = None, max_rows: int = 5000) -> str:
    try:
        prof = strip_private(profile_workbook(path, sheets, max_rows=max_rows))
    except SourceError as e:
        return f"ERROR: {e}"
    except Exception as e:  # noqa: BLE001
        return f"ERROR: {type(e).__name__}: {e}"
    lines = [f"file: {prof['path']}", f"sheets: {len(prof['sheets'])}"]
    for s in prof["sheets"]:
        if s.get("error"):
            lines.append(f"\n[{s['name']}] ERROR {s['error']}")
            continue
        lines.append(f"\n[{s['name']}] rows={s['rows']}{' (scanned first ' + str(max_rows) + ')' if s.get('truncated') else ''}"
                     f" cols={len(s['columns'])} key_guess={s.get('key_guess') or '-'}")
        for c in s["columns"]:
            lines.append(f"  - {c['name']} | {c['type']} | fill {c['fill_rate']:g}% | distinct {c['distinct']}"
                         f"{' (unique)' if c['unique'] else ''} | e.g. {', '.join(c['samples'])}")
    if prof["common_columns"]:
        lines.append("\ncolumns in several sheets:")
        lines += [f"  - {c['name']}: {', '.join(c['sheets'])}" for c in prof["common_columns"][:40]]
    if prof["relations"]:
        lines.append("\nrelationship candidates (from -> to):")
        lines += [f"  - {r['from_sheet']}.{r['from_col']} -> {r['to_sheet']}.{r['to_col']} | {r['cardinality']} | "
                  f"overlap {r['overlap']:g}% | name match {r['name_match']} | confidence {r['confidence']}"
                  for r in prof["relations"]]
    else:
        lines.append("\nno relationship candidates found")
    lines.append(f'\nReport block: {{"type":"excel_profile","source":{json.dumps(prof["path"], ensure_ascii=False)}}}')
    return "\n".join(lines)


@_tool(description=(
    "Read rows from an .xlsx/.csv/.tsv/.json file so you can reason about exact values. "
    "columns: subset to return; where: exact-match filter like {\"상태\": \"오류\"} or {\"코드\": [\"A\",\"B\"]}; "
    "sort_by / descending; max_rows (default 30). Returns a Markdown table. "
    "To SHOW extracted rows in a report, use a table block with \"source\" instead of copying values."
))
def read_table(path: str, sheet: str = "", columns: list[str] | None = None, where: dict[str, Any] | None = None,
               sort_by: str = "", descending: bool = False, max_rows: int = 30) -> str:
    try:
        tbl = _read_table(path, sheet or None)
    except SourceError as e:
        return f"ERROR: {e}"
    cols, rows, notes = select_rows(tbl, columns, where, sort_by or None, descending, max(1, min(max_rows, 500)))

    def cell(v: Any) -> str:
        return "" if v is None else re.sub(r"\s+", " ", str(v)).replace("|", "\\|")

    out = [f"sheet: {tbl['sheet']} · total rows: {tbl['total_rows']} · returned: {len(rows)}"]
    out += [f"note: {n}" for n in notes]
    out.append("| " + " | ".join(cell(c) for c in cols) + " |")
    out.append("|" + "---|" * len(cols))
    out += ["| " + " | ".join(cell(v) for v in r) + " |" for r in rows]
    return "\n".join(out)


@_tool(description=(
    "Return the original JSON content of a report generated by this server (embedded in the HTML), "
    "so you can edit it and call render_report again (e.g. 'change only the chart')."
))
def get_report_source(path: str) -> str:
    p = Path(str(path).strip().strip('"'))
    if not p.is_file():
        return f"ERROR: file not found: {p}"
    html = p.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'<script type="application/json" id="report-source">(.*?)</script>', html, re.S)
    if not m:
        return "ERROR: this HTML has no embedded report source (not generated by clean-html-report?)"
    try:
        data = loads_lenient(m.group(1).replace("<\\/", "</"))
    except ValueError as e:
        return f"ERROR: {e}"
    return json.dumps(data, ensure_ascii=False, indent=1)


def run(transport: str = "stdio", host: str = "127.0.0.1", port: int = 8765) -> None:
    if transport == "stdio":
        mcp.run()
    else:
        try:
            mcp.run(transport=transport, host=host, port=port)  # mcp 2.x
        except TypeError:  # mcp 1.x: host/port live on settings
            mcp.settings.host, mcp.settings.port = host, port
            mcp.run(transport=transport)
