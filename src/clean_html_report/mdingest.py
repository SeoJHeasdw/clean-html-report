"""Markdown -> raw block list.

Lets a model write the report as plain Markdown (what mid-size models are best at)
while still getting rich components:

* `# Title` (first H1) becomes the report title, `##`/`###` become sections.
* Optional front matter (`---\\ntitle: ...\\ntemplate: dashboard\\n---`).
* GitHub alerts `> [!NOTE]`, `> [!WARNING]` ... become callouts.
* Fenced blocks with a component name and a JSON body become components:

      ```chart
      {"chart_type": "line", "labels": ["1월","2월"], "series": [{"name": "매출", "data": [1, 2]}]}
      ```

  Supported fence names: kpi, chart, table, timeline, callout, checklist, progress, cards, quote,
  image, diff, compare, relations, decision, questions, excel_profile (plus any alias the JSON path accepts).
* Anything else stays Markdown (tables, lists, code, links...).
"""

from __future__ import annotations

import re

from .jsonfix import loads_lenient

COMPONENT_FENCES = {
    "kpi", "kpis", "metrics", "stats", "chart", "graph", "bar", "line", "pie", "donut", "area", "hbar",
    "table", "timeline", "callout", "checklist", "todo", "progress", "cards", "quote", "image", "block",
    "component", "report-block",
    "diff", "compare", "comparison", "relations", "erd", "decision", "questions", "excel_profile", "excel-profile",
}
_LIST_FENCES = {"kpi", "kpis", "metrics", "stats", "timeline", "checklist", "todo", "progress", "cards", "questions"}
_ALERT_RE = re.compile(r"^\s*>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION|INFO|SUCCESS|DANGER)\]\s*(.*)$", re.I)
_ALERT_TONE = {"NOTE": "info", "INFO": "info", "TIP": "success", "SUCCESS": "success", "IMPORTANT": "note",
               "WARNING": "warning", "CAUTION": "danger", "DANGER": "danger"}
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_HR_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_FENCE_RE = re.compile(r"^\s*(```+|~~~+)\s*([\w.+#-]*)\s*(.*)$")


def _front_matter(lines: list[str]) -> tuple[dict, list[str]]:
    if len(lines) < 3 or lines[0].strip() != "---":
        return {}, lines
    for i in range(1, min(len(lines), 60)):
        if lines[i].strip() in ("---", "..."):
            meta: dict = {}
            for ln in lines[1:i]:
                if ":" in ln and not ln.startswith((" ", "\t", "-")):
                    k, v = ln.split(":", 1)
                    v = v.strip().strip('"').strip("'")
                    if v.startswith("[") and v.endswith("]"):
                        v = [x.strip().strip('"').strip("'") for x in v[1:-1].split(",") if x.strip()]
                    meta[k.strip()] = v
            return meta, lines[i + 1:]
    return {}, lines


def markdown_to_blocks(text: str) -> tuple[dict, list]:
    """Return (meta, blocks). `meta` may contain title/subtitle/template/... from front matter or H1."""
    lines = str(text).replace("\r\n", "\n").split("\n")
    meta, lines = _front_matter(lines)
    blocks: list = []
    buf: list[str] = []

    def flush() -> None:
        body = "\n".join(buf).strip("\n")
        if body.strip():
            blocks.append({"type": "markdown", "text": body})
        buf.clear()

    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        fm = _FENCE_RE.match(line)
        if fm:
            fence, lang = fm.group(1), fm.group(2).lower()
            j = i + 1
            body: list[str] = []
            while j < n and not lines[j].strip().startswith(fence[:3]):
                body.append(lines[j])
                j += 1
            if lang in COMPONENT_FENCES:
                raw = "\n".join(body)
                try:
                    obj = loads_lenient(raw)
                    flush()
                    if isinstance(obj, list):
                        obj = {"items": obj, "data": obj}
                    if isinstance(obj, dict):
                        obj = dict(obj)
                        if lang not in ("block", "component", "report-block"):
                            if lang in ("chart", "graph") and "type" in obj and "chart_type" not in obj:
                                obj["chart_type"] = obj["type"]  # ```chart {"type": "line", ...}
                            obj["type"] = lang
                        blocks.append(obj)
                        i = j + 1
                        continue
                except ValueError:
                    pass  # keep it visible as a code block so nothing is silently lost
                flush()
                blocks.append({"type": "code", "language": lang, "code": raw,
                               "caption": f"(could not parse ```{lang} block as JSON)"})
                i = j + 1
                continue
            flush()
            blocks.append({"type": "code", "language": lang, "code": "\n".join(body)})
            i = j + 1
            continue
        am = _ALERT_RE.match(line)
        if am:
            flush()
            kind, title = am.group(1).upper(), am.group(2).strip()
            j = i + 1
            body = []
            while j < n and lines[j].lstrip().startswith(">"):
                body.append(re.sub(r"^\s*>\s?", "", lines[j]))
                j += 1
            blocks.append({"type": "callout", "variant": _ALERT_TONE[kind], "title": title,
                           "text": "\n".join(body).strip()})
            i = j
            continue
        hm = _HEADING_RE.match(line)
        if hm:
            flush()
            blocks.append({"type": "heading", "text": hm.group(2).strip(), "level": len(hm.group(1)),
                           "_md": True})
            i += 1
            continue
        if _HR_RE.match(line) and (not buf or not buf[-1].strip()):
            flush()
            blocks.append({"type": "divider"})
            i += 1
            continue
        buf.append(line)
        i += 1
    flush()

    # Leading H1 = document title (when it is the only H1).
    h1s = [b for b in blocks if b.get("type") == "heading" and b.get("level") == 1]
    if len(h1s) == 1 and blocks and blocks[0] is h1s[0]:
        if not meta.get("title"):
            meta["title"] = h1s[0]["text"]
        blocks.pop(0)
        # The paragraph directly under the title (short, single line) acts as subtitle.
        if blocks and blocks[0].get("type") == "markdown" and not meta.get("subtitle"):
            first = blocks[0]["text"].strip()
            if "\n" not in first and len(first) <= 120 and not first.startswith(("-", "*", "|", ">", "1.")):
                meta["subtitle"] = first.strip("*_ ")
                blocks.pop(0)
    for b in blocks:
        if isinstance(b, dict):
            b.pop("_md", None)
    return meta, blocks
