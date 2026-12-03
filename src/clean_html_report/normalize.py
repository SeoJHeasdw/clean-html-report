"""Turn loosely-structured, model-generated report JSON into a canonical model.

Design rule: *never fail the whole render because of one sloppy block*.
Every correction is recorded in `Notes` so the tool response can tell the model
what was auto-fixed (informational) versus what was dropped (worth fixing).
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Any, Callable

from .jsonfix import loads_lenient
from .themes import TEMPLATES, resolve_template
from .util import (
    parse_hex,
    slugify,
    status_of,
    status_tone,
    strip_status_emoji,
    to_number,
)

# --------------------------------------------------------------------------- notes


class Notes:
    def __init__(self) -> None:
        self.fixed: list[str] = []
        self.dropped: list[str] = []

    def fix(self, where: str, msg: str) -> None:
        self.fixed.append(f"{where}: {msg}")

    def drop(self, where: str, msg: str) -> None:
        self.dropped.append(f"{where}: {msg}")

    def as_dict(self) -> dict:
        return {"fixed": self.fixed, "dropped": self.dropped}


# --------------------------------------------------------------------------- aliases

TYPE_ALIASES: dict[str, str] = {}


def _alias(canon: str, *names: str) -> None:
    TYPE_ALIASES[canon] = canon
    for n in names:
        TYPE_ALIASES[n] = canon


_alias("heading", "h", "h1", "h2", "h3", "h4", "header", "title", "section_title", "subheading", "subtitle_block")
_alias("markdown", "paragraph", "text", "p", "md", "body", "content", "prose", "html", "rich_text", "description")
_alias("kpi", "kpis", "metric", "metrics", "stat", "stats", "numbers", "scorecard", "kpi_cards", "stat_cards",
       "kpi_row", "figures", "summary_cards")
_alias("chart", "graph", "plot", "bar", "bar_chart", "barchart", "column_chart", "line", "line_chart", "linechart",
       "area", "area_chart", "pie", "pie_chart", "donut", "doughnut", "donut_chart", "hbar", "horizontal_bar",
       "stacked_bar", "stacked", "visualization", "viz")
_alias("table", "data_table", "datatable", "grid", "tabular", "matrix")
_alias("callout", "alert", "note", "warning", "info", "tip", "notice", "admonition", "box", "highlight",
       "important", "caution", "danger", "success", "banner", "message")
_alias("checklist", "todo", "todos", "tasks", "task_list", "action_items", "actions", "checkbox", "check_list",
       "next_steps", "action_plan")
_alias("list", "bullets", "bullet_list", "ul", "ol", "ordered_list", "unordered_list", "items", "bullet_points",
       "key_points", "points")
_alias("timeline", "events", "history", "schedule", "milestones", "roadmap", "chronology", "steps", "process",
       "phases")
_alias("code", "codeblock", "code_block", "snippet", "sql", "log", "logs", "json", "yaml", "shell", "terminal",
       "console", "pre")
_alias("quote", "blockquote", "citation", "testimonial", "pull_quote", "pullquote")
_alias("progress", "progress_bar", "progress_bars", "progressbar", "goals", "gauge", "meter", "meters",
       "completion", "bars")
_alias("cards", "card", "features", "findings", "insights", "card_grid", "tiles", "highlights", "feature_list",
       "comparison", "pros_cons", "swot", "options")
_alias("image", "img", "figure", "picture", "photo", "screenshot", "diagram")
_alias("divider", "hr", "separator", "rule", "line_break", "spacer", "break", "page_break")
_alias("section", "group", "chapter", "part", "container")

CHART_TYPE_ALIASES = {
    "bar": "bar", "column": "bar", "columns": "bar", "vbar": "bar", "vertical": "bar", "vertical_bar": "bar",
    "bar_chart": "bar", "grouped": "bar", "grouped_bar": "bar", "histogram": "bar", "barchart": "bar",
    "column_chart": "bar", "combo": "bar", "mixed": "bar",
    "hbar": "hbar", "horizontal": "hbar", "horizontal_bar": "hbar", "barh": "hbar", "ranking": "hbar",
    "rank": "hbar", "bar_horizontal": "hbar", "horizontalbar": "hbar",
    "stacked": "stacked", "stacked_bar": "stacked", "stack": "stacked", "stacked_column": "stacked",
    "stackedbar": "stacked",
    "line": "line", "lines": "line", "line_chart": "line", "trend": "line", "timeseries": "line",
    "time_series": "line", "linechart": "line", "spline": "line", "scatter": "line",
    "area": "area", "area_chart": "area", "filled": "area", "stacked_area": "area",
    "pie": "donut", "donut": "donut", "doughnut": "donut", "ring": "donut", "pie_chart": "donut",
    "donut_chart": "donut",
    "segment": "segment", "segmented": "segment", "segmented_bar": "segment", "composition": "segment",
    "share": "segment", "proportion": "segment", "breakdown": "segment", "100%": "segment",
}

WIDTH_ALIASES = {
    "full": "full", "100%": "full", "wide": "full", "1": "full", "1/1": "full", "col-12": "full", "12": "full",
    "half": "half", "50%": "half", "1/2": "half", "col-6": "half", "6": "half", "0.5": "half", "2": "half",
    "third": "third", "33%": "third", "1/3": "third", "col-4": "third", "4": "third", "3": "third",
    "two-thirds": "two-thirds", "two_thirds": "two-thirds", "2/3": "two-thirds", "66%": "two-thirds",
    "67%": "two-thirds", "col-8": "two-thirds", "8": "two-thirds",
}

TEXT_KEYS = ("text", "content", "body", "markdown", "md", "value", "description", "message", "paragraph", "html",
             "detail", "details")
TITLE_KEYS = ("title", "heading", "name", "label", "header", "caption_title")


def _first(d: dict, keys: tuple[str, ...] | list[str], default: Any = None) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def _str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, list):
        return "\n".join(f"- {_str(x)}" for x in v)
    if isinstance(v, dict):
        t = _first(v, TEXT_KEYS + TITLE_KEYS)
        return _str(t) if t is not None else ", ".join(f"{k}: {_str(x)}" for k, x in v.items())
    return str(v)


def _as_list(v: Any) -> list:
    if v is None:
        return []
    if isinstance(v, str):
        try:
            p = loads_lenient(v)
            if isinstance(p, list):
                return p
        except ValueError:
            pass
        return [line for line in (x.strip() for x in v.splitlines()) if line]
    if isinstance(v, dict):
        return [v]
    if isinstance(v, (list, tuple)):
        return list(v)
    return [v]


def _bool(v: Any, default: bool = False) -> bool:
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    s = str(v).strip().lower()
    if s in {"true", "yes", "y", "1", "on", "o", "예", "네", "done", "x", "[x]", "완료", "checked"}:
        return True
    if s in {"false", "no", "n", "0", "off", "아니오", "", "[ ]"}:
        return False
    return default


# --------------------------------------------------------------------------- block handlers

Handler = Callable[[dict, Notes, str, dict], Any]


def h_heading(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    text = _first(b, ("text", "title", "heading", "content", "value", "name", "label"))
    if not text:
        notes.drop(where, "heading has no text")
        return None
    t = str(b.get("type", "")).lower()
    level = to_number(b.get("level"))
    if level is None and len(t) == 2 and t[0] == "h" and t[1].isdigit():
        level = int(t[1])
    level = int(level) if level else 1
    level = max(1, min(3, level))
    out = {"type": "heading", "text": _str(text).strip().lstrip("#").strip(), "level": level}
    lead = _first(b, ("lead", "takeaway", "message", "so_what", "key_message", "subtitle", "description", "summary"))
    if lead and _str(lead).strip() and _str(lead).strip() != out["text"]:
        out["lead"] = _str(lead).strip()
    return out


def h_markdown(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    text = _first(b, TEXT_KEYS)
    title = _first(b, ("title", "heading"))
    if text is None and title is None:
        notes.drop(where, "text block has no 'text'")
        return None
    out = _str(text) if text is not None else ""
    if isinstance(text, list):
        out = "\n".join(f"- {_str(x)}" for x in text)
    if title and str(b.get("type", "")).lower() not in {"heading"}:
        out = f"**{_str(title)}**\n\n{out}" if out else f"**{_str(title)}**"
    return {"type": "markdown", "text": out}


def _parse_delta(delta: Any, good: str, unit: str | None) -> tuple[str | None, str, str]:
    """-> (display, direction up|down|flat, tone good|crit|neutral)"""
    if delta is None or delta == "":
        return None, "flat", "neutral"
    if isinstance(delta, (int, float)) and not isinstance(delta, bool):
        num = float(delta)
        disp = ("+" if num > 0 else "") + (f"{num:,.2f}".rstrip("0").rstrip(".") if not num.is_integer()
                                            else f"{int(num):,}")
        if unit:
            disp += unit
    else:
        disp = str(delta).strip()
        num = to_number(disp)
        low = disp.lower()
        if any(k in disp for k in ("▼", "↓", "감소", "하락")) or low.startswith("down"):
            num = -abs(num) if num else -1.0
        elif any(k in disp for k in ("▲", "↑", "증가", "상승")) or low.startswith("up"):
            num = abs(num) if num else 1.0
    if num is None or num == 0:
        direction = "flat"
    else:
        direction = "up" if num > 0 else "down"
    disp = disp.lstrip("▲▼↑↓ ").strip() if disp else disp
    if direction == "flat":
        tone = "neutral"
    elif good == "none":
        tone = "neutral"
    else:
        tone = "good" if direction == good else "crit"
    return disp, direction, tone


def _good_dir(it: dict) -> str:
    g = _first(it, ("good", "better", "good_direction", "direction_good", "positive"))
    if g is None:
        if _bool(it.get("lower_is_better")) or it.get("higher_is_better") is False or _bool(it.get("inverse")):
            return "down"
        return "up"
    s = str(g).strip().lower()
    if s in {"down", "lower", "low", "decrease", "less", "감소", "낮음", "-"}:
        return "down"
    if s in {"none", "neutral", "na", "n/a"}:
        return "none"
    return "up"


def h_kpi(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    raw_items = _first(b, ("items", "metrics", "kpis", "stats", "data", "values", "cards", "numbers"))
    if raw_items is None and _first(b, ("value",)) is not None:
        raw_items = [b]  # a single KPI described inline
    if isinstance(raw_items, dict):
        # {"매출": "12억", "이익": "3억"} or a single item
        if any(k in raw_items for k in ("value", "label")):
            raw_items = [raw_items]
        else:
            raw_items = [{"label": k, "value": v} for k, v in raw_items.items()]
    items = []
    for j, it in enumerate(_as_list(raw_items)):
        w = f"{where}.items[{j}]"
        if not isinstance(it, dict):
            s = _str(it)
            if ":" in s:
                k, v = s.split(":", 1)
                it = {"label": k.strip(), "value": v.strip()}
            else:
                notes.drop(w, "KPI item must be an object with label and value")
                continue
        label = _first(it, ("label", "name", "title", "metric", "kpi", "key"))
        value = _first(it, ("value", "val", "current", "amount", "number", "count", "score", "actual"))
        if value is None and label is None:
            notes.drop(w, "KPI item has neither label nor value")
            continue
        unit = _first(it, ("unit", "suffix", "units"))
        unit = _str(unit) if unit is not None else ""
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            from .util import fmt_num

            disp = fmt_num(float(value))
        else:
            disp = _str(value) if value is not None else "–"
        if unit and disp.endswith(unit):
            unit = ""
        good = _good_dir(it)
        delta_raw = _first(it, ("delta", "change", "diff", "variation", "delta_value", "growth", "yoy", "mom",
                                "qoq", "vs", "trend_value"))
        trend_raw = _first(it, ("trend", "spark", "sparkline", "history", "series", "values", "data"))
        if isinstance(delta_raw, (list, tuple)) and trend_raw is None:
            trend_raw, delta_raw = delta_raw, None
        if isinstance(trend_raw, str) and to_number(trend_raw) is not None and delta_raw is None:
            # model put "+3%" into `trend`
            delta_raw, trend_raw = trend_raw, None
        elif isinstance(trend_raw, str) and trend_raw.lower() in {"up", "down", "flat", "상승", "하락", "증가", "감소"}:
            if delta_raw is None:
                delta_raw = trend_raw
            trend_raw = None
        delta_unit = _first(it, ("delta_unit",))
        d_disp, d_dir, d_tone = _parse_delta(delta_raw, good, _str(delta_unit) if delta_unit else None)
        trend = None
        if isinstance(trend_raw, (list, tuple)):
            nums = [to_number(x) for x in trend_raw]
            nums = [x for x in nums if x is not None]
            trend = nums if len(nums) >= 2 else None
        status = _first(it, ("status", "state", "tone", "color"))
        items.append({
            "label": _str(label) if label is not None else "",
            "value": disp,
            "unit": unit,
            "delta": d_disp,
            "delta_dir": d_dir,
            "delta_tone": d_tone,
            "delta_label": _str(_first(it, ("delta_label", "period", "compare", "comparison", "vs_label",
                                            "baseline", "since"), "")),
            "trend": trend,
            "note": _str(_first(it, ("note", "description", "caption", "sub", "subtitle", "detail", "target"), "")),
            "tone": status_tone(status) if status else None,
        })
    if not items:
        notes.drop(where, "KPI block has no valid items (use items: [{label, value, delta?}])")
        return None
    title = _first(b, ("title", "heading"))
    return {"type": "kpi", "title": _str(title) if title else "", "items": items}


def _chart_from_records(records: list, notes: Notes, where: str) -> tuple[list, list] | None:
    """[{label/x/name: .., value/y: ..}, ...] or [{month: 1, 서울: 3, 부산: 4}, ...] -> labels, series."""
    recs = [r for r in records if isinstance(r, dict)]
    if not recs:
        return None
    keys: list[str] = []
    for r in recs:
        for k in r:
            if k not in keys:
                keys.append(k)
    label_key = next((k for k in ("label", "x", "name", "category", "date", "month", "period", "time", "key",
                                  "group", "item") if k in keys), None)
    if label_key is None:
        # first key whose values are mostly non-numeric
        for k in keys:
            if sum(to_number(r.get(k)) is None for r in recs) >= len(recs) / 2:
                label_key = k
                break
    if label_key is None:
        label_key = keys[0]
    value_keys = [k for k in keys if k != label_key and any(to_number(r.get(k)) is not None for r in recs)]
    if not value_keys:
        return None
    labels = [_str(r.get(label_key)) for r in recs]
    series = []
    for k in value_keys:
        name = "" if k in ("value", "y", "v", "count", "amount") and len(value_keys) == 1 else k
        series.append({"name": name, "data": [r.get(k) for r in recs]})
    return labels, series


def h_chart(b: dict, notes: Notes, where: str, ctx: dict) -> Any:
    t_block = str(b.get("type", "")).strip().lower().replace("-", "_").replace(" ", "_")
    if isinstance(b.get("chart"), dict):  # {"type": "chart", "chart": {...}} nesting
        b = {**b, **b["chart"]}
    ct_raw = _first(b, ("chart_type", "chartType", "graph_type", "subtype", "kind"))
    if ct_raw is None and t_block not in ("chart", "graph", "plot", "visualization", "viz"):
        ct_raw = t_block
    if ct_raw is None:
        cand = _first(b, ("variant", "style", "chart", "type_of_chart"))
        if isinstance(cand, str) and cand.strip().lower().replace("-", "_").replace(" ", "_") in CHART_TYPE_ALIASES:
            ct_raw = cand
    ct_key = str(ct_raw or "bar").strip().lower().replace("-", "_").replace(" ", "_")
    chart_type = CHART_TYPE_ALIASES.get(ct_key)
    if chart_type is None:
        chart_type = next((v for k, v in CHART_TYPE_ALIASES.items() if k in ct_key), "bar")
        notes.fix(where, f"unknown chart_type '{ct_raw}', using '{chart_type}'")
    if _bool(b.get("stacked")) and chart_type == "bar":
        chart_type = "stacked"
    if _bool(b.get("horizontal")) and chart_type == "bar":
        chart_type = "hbar"

    data = b.get("data")
    if isinstance(data, str):
        try:
            data = loads_lenient(data)
        except ValueError:
            pass
    if isinstance(data, dict) and any(k in data for k in ("labels", "series", "datasets", "values")):
        b = {**b, **data}
        data = b.get("data") if not isinstance(b.get("data"), dict) else None

    labels = _first(b, ("labels", "categories", "x", "x_labels", "xLabels", "xAxis", "x_axis", "keys"))
    if isinstance(labels, dict):
        labels = _first(labels, ("data", "categories", "labels", "values"))
    series_raw = _first(b, ("series", "datasets", "dataset", "y_series", "lines", "bars"))
    labels_l: list[str] = [_str(x) for x in _as_list(labels)] if labels is not None else []
    series: list[dict] = []

    if series_raw is not None:
        if isinstance(series_raw, dict):
            # {"서울": [..], "부산": [..]}  or a single series object
            if any(k in series_raw for k in ("data", "values")):
                series_raw = [series_raw]
            else:
                series_raw = [{"name": k, "data": v} for k, v in series_raw.items()]
        for j, s in enumerate(_as_list(series_raw)):
            if isinstance(s, dict):
                vals = _first(s, ("data", "values", "y", "points", "value"))
                if isinstance(vals, dict):  # {"1월": 3, "2월": 4}
                    if not labels_l:
                        labels_l = [_str(k) for k in vals]
                    vals = [vals.get(k, vals.get(lbl)) for k, lbl in zip(vals, labels_l)]
                elif isinstance(vals, list) and vals and all(isinstance(p, dict) for p in vals):
                    rec = _chart_from_records(vals, notes, where)
                    if rec:
                        if not labels_l:
                            labels_l = rec[0]
                        vals = rec[1][0]["data"]
                name = _first(s, ("name", "label", "title", "series", "key"), "")
                series.append({"name": _str(name), "data": _as_list(vals)})
            elif isinstance(s, (list, tuple)):
                series.append({"name": "", "data": list(s)})
            else:
                n = to_number(s)
                if n is not None:  # series: [1,2,3] (a flat list of numbers = one series)
                    if not series or series[-1].get("_flat") is not True:
                        series.append({"name": "", "data": [], "_flat": True})
                    series[-1]["data"].append(n)
        for s in series:
            s.pop("_flat", None)
    if not series:
        vals = _first(b, ("values", "y", "y_values", "counts", "numbers"))
        if vals is None:
            vals = data
        if isinstance(vals, dict):
            # {"A": 1, "B": 2} or {"A": [..], "B": [..]} (multi-series keyed by name)
            if all(isinstance(v, (list, tuple)) for v in vals.values()):
                series = [{"name": _str(k), "data": list(v)} for k, v in vals.items()]
            else:
                if not labels_l:
                    labels_l = [_str(k) for k in vals]
                series = [{"name": _str(_first(b, ("series_name", "name", "metric"), "")),
                           "data": [vals.get(k) for k in vals]}]
        elif isinstance(vals, list) and vals and all(isinstance(p, dict) for p in vals):
            rec = _chart_from_records(vals, notes, where)
            if rec:
                if not labels_l:
                    labels_l = rec[0]
                series = rec[1]
        elif isinstance(vals, list) and vals and all(isinstance(p, (list, tuple)) and len(p) == 2 for p in vals):
            if not labels_l:
                labels_l = [_str(p[0]) for p in vals]
            series = [{"name": "", "data": [p[1] for p in vals]}]
        elif isinstance(vals, list):
            series = [{"name": _str(_first(b, ("series_name", "name", "metric"), "")), "data": vals}]

    if not series:
        notes.drop(where, "chart has no data. Use labels: [..] + series: [{name, data: [numbers]}]")
        return None

    # numeric coercion + alignment
    bad = 0
    for s in series:
        nums = []
        for x in s["data"]:
            n = to_number(x)
            if n is None and x not in (None, "", "-"):
                bad += 1
            nums.append(n)
        s["data"] = nums
    if bad:
        notes.fix(where, f"{bad} non-numeric value(s) treated as empty")
    n_points = max(len(s["data"]) for s in series)
    if not labels_l:
        labels_l = [str(i + 1) for i in range(n_points)]
        if n_points > 1:
            notes.fix(where, "no labels given; used 1..N")
    L = len(labels_l)
    for s in series:
        if len(s["data"]) != L:
            notes.fix(where, f"series '{s['name'] or 'value'}' has {len(s['data'])} values for {L} labels; aligned")
            s["data"] = (s["data"] + [None] * L)[:L]
    series = [s for s in series if any(v is not None for v in s["data"])]
    if not series:
        notes.drop(where, "chart values are all empty/non-numeric")
        return None
    for j, s in enumerate(series):
        if not s["name"] and len(series) > 1:
            s["name"] = f"Series {j + 1}"

    ref_raw = _first(b, ("reference", "target", "threshold", "goal", "baseline", "sla", "reference_line"))
    reference = None
    if ref_raw is not None:
        if isinstance(ref_raw, dict):
            rv = to_number(_first(ref_raw, ("value", "y", "v")))
            rl = _str(_first(ref_raw, ("label", "name", "title"), ""))
        else:
            rv, rl = to_number(ref_raw), ""
        if rv is not None:
            reference = {"value": rv, "label": rl}

    hl = _first(b, ("highlight", "highlights", "emphasis", "focus"))
    highlight = [_str(x) for x in _as_list(hl)] if hl is not None else []

    sort = b.get("sort")
    sort_v = None
    if sort is not None:
        s_ = str(sort).lower()
        sort_v = "asc" if s_ in {"asc", "ascending", "오름차순"} else ("desc" if _bool(sort, True) else None)

    # single bar = stat tile, not a chart
    if L == 1 and len(series) == 1 and chart_type in ("bar", "hbar"):
        notes.fix(where, "single-value bar chart converted to a KPI tile")
        return {"type": "kpi", "title": "", "items": [{
            "label": _str(_first(b, ("title",), labels_l[0])), "value": _fmt_val(series[0]["data"][0]),
            "unit": _str(b.get("unit") or ""), "delta": None, "delta_dir": "flat", "delta_tone": "neutral",
            "delta_label": "", "trend": None, "note": labels_l[0] if b.get("title") else "", "tone": None}]}

    height = to_number(b.get("height"))
    return {
        "type": "chart",
        "chart_type": chart_type,
        "title": _str(_first(b, ("title", "name", "heading"), "")),
        "subtitle": _str(_first(b, ("subtitle", "description", "sub_title"), "")),
        "labels": labels_l,
        "series": series,
        "unit": _str(_first(b, ("unit", "units", "y_unit", "suffix", "y_label", "ylabel", "yAxisLabel"), "")),
        "caption": _str(_first(b, ("caption", "source", "note", "footnote"), "")),
        "highlight": highlight,
        "sort": sort_v,
        "show_values": b.get("show_values", b.get("labels_on_bars", b.get("data_labels"))),
        "height": int(height) if height and 120 <= height <= 800 else None,
        "reference": reference,
    }


def _fmt_val(v: float | None) -> str:
    from .util import fmt_num

    return fmt_num(v)


def _cell(v: Any) -> dict:
    """Normalize a table cell into {text, tone?, href?, strong?, raw}."""
    if isinstance(v, dict):
        text = _first(v, ("text", "value", "label", "content", "v"), "")
        tone = status_tone(_first(v, ("badge", "status", "tone", "color", "state")))
        if tone is None and _first(v, ("badge",)):
            tone = "neutral"
        return {"text": _str(text) if not isinstance(text, (int, float)) or isinstance(text, bool) else text,
                "tone": tone, "badge": bool(_first(v, ("badge", "status", "tone", "state"))),
                "href": _first(v, ("href", "link", "url")), "strong": _bool(_first(v, ("bold", "strong", "emphasis")))}
    if isinstance(v, bool):
        return {"text": "✓" if v else "—", "tone": "good" if v else None, "bool": True}
    if v is None:
        return {"text": ""}
    if isinstance(v, (list, tuple)):
        return {"text": ", ".join(_str(x) for x in v)}
    return {"text": v if isinstance(v, (int, float)) else str(v)}


def h_table(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    if _first(b, ("source", "xlsx", "csv")) or (isinstance(b.get("path"), str) and _first(b, ("rows", "data")) is None):
        from .blocks_extra import table_from_source

        loaded = table_from_source(b, notes, where)
        if loaded is None:
            return None
        b = loaded  # plain columns/rows from the file, normalized below like any table
    cols_raw = _first(b, ("columns", "headers", "header", "cols", "fields", "head"))
    rows_raw = _first(b, ("rows", "data", "body", "records", "items", "values"))
    if isinstance(rows_raw, str):
        try:
            rows_raw = loads_lenient(rows_raw)
        except ValueError:
            # A markdown table passed as text: let the markdown renderer handle it.
            if "|" in rows_raw:
                notes.fix(where, "table given as markdown text; rendered as markdown table")
                return {"type": "markdown", "text": rows_raw}
            rows_raw = [[rows_raw]]
    if rows_raw is None:
        md = _first(b, ("markdown", "text", "content"))
        if isinstance(md, str) and "|" in md:
            notes.fix(where, "table given as markdown text; rendered as markdown table")
            return {"type": "markdown", "text": md}
        notes.drop(where, "table has no rows. Use columns: [..] + rows: [[..], ..]")
        return None
    if isinstance(rows_raw, dict):
        # {"col": [..], "col2": [..]} column-oriented, or {"row label": {...}}
        if all(isinstance(v, (list, tuple)) for v in rows_raw.values()):
            keys = list(rows_raw)
            n = max(len(v) for v in rows_raw.values())
            rows_raw = [{k: (rows_raw[k][i] if i < len(rows_raw[k]) else None) for k in keys} for i in range(n)]
        elif all(isinstance(v, dict) for v in rows_raw.values()):
            rows_raw = [{"": k, **v} for k, v in rows_raw.items()]
        else:
            rows_raw = [{"항목" if ctx.get("lang") == "ko" else "Item": k, "값" if ctx.get("lang") == "ko" else "Value": v}
                        for k, v in rows_raw.items()]
    rows_l = _as_list(rows_raw)

    columns: list[dict] = []
    for c in _as_list(cols_raw) if cols_raw is not None else []:
        if isinstance(c, dict):
            columns.append({"label": _str(_first(c, ("label", "title", "name", "header", "text", "key", "field"), "")),
                            "key": _first(c, ("key", "field", "accessor", "id", "name")),
                            "align": _first(c, ("align", "alignment"))})
        else:
            columns.append({"label": _str(c), "key": _str(c), "align": None})

    rows: list[list] = []
    if rows_l and all(isinstance(r, dict) for r in rows_l) and not all(
            set(r.keys()) <= {"cells", "values", "row", "data", "status", "tone", "highlight"} for r in rows_l):
        # list of records
        if not columns:
            keys: list[str] = []
            for r in rows_l:
                for k in r:
                    if k not in keys:
                        keys.append(k)
            columns = [{"label": k, "key": k, "align": None} for k in keys]
        for r in rows_l:
            row = []
            for j, c in enumerate(columns):
                key = c.get("key") if c.get("key") in r else (c["label"] if c["label"] in r else None)
                if key is None and j < len(r):
                    key = list(r.keys())[j] if c.get("key") is None else None
                row.append(r.get(key) if key is not None else None)
            rows.append(row)
    else:
        for r in rows_l:
            if isinstance(r, dict):
                r = _first(r, ("cells", "values", "row", "data"), [])
            if isinstance(r, (list, tuple)):
                rows.append(list(r))
            else:
                rows.append([r])
    if not rows:
        notes.drop(where, "table has no rows")
        return None
    width = max(len(r) for r in rows)
    if not columns:
        # Use first row as header if it looks like one (all strings, no numbers).
        first = rows[0]
        if len(rows) > 1 and all(isinstance(x, str) and to_number(x) is None for x in first):
            columns = [{"label": _str(x), "key": None, "align": None} for x in first]
            rows = rows[1:]
            notes.fix(where, "no columns given; used first row as header")
        else:
            columns = [{"label": "", "key": None, "align": None} for _ in range(width)]
    if len(columns) < width:
        notes.fix(where, f"rows have {width} cells but {len(columns)} columns; added empty headers")
        columns += [{"label": "", "key": None, "align": None} for _ in range(width - len(columns))]
    n = len(columns)
    fixed_rows = 0
    out_rows = []
    for r in rows:
        if len(r) != n:
            fixed_rows += 1
            r = (r + [None] * n)[:n]
        out_rows.append([_cell(x) for x in r])
    if fixed_rows:
        notes.fix(where, f"{fixed_rows} row(s) had a wrong cell count; padded/trimmed to {n}")
    return {
        "type": "table",
        "title": _str(_first(b, ("title", "name", "heading"), "")),
        "caption": _str(_first(b, ("caption", "source", "note", "footnote"), "")),
        "columns": [{"label": c["label"], "align": (str(c["align"]).lower() if c.get("align") else None)}
                    for c in columns],
        "rows": out_rows,
        "total_row": _bool(_first(b, ("total_row", "totals", "summary_row", "has_total", "footer_row"))),
        "compact": _bool(b.get("compact")),
    }


def h_callout(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    t = str(b.get("type", "")).lower()
    v = _first(b, ("variant", "tone", "level", "severity", "kind", "style", "status", "color", "callout_type"))
    key = str(v or t).strip().lower()
    tone = {
        "info": "info", "note": "note", "memo": "note", "tip": "good", "success": "good", "good": "good",
        "important": "note", "warning": "warn", "warn": "warn", "caution": "warn", "danger": "crit",
        "error": "crit", "critical": "crit", "alert": "warn", "notice": "info", "highlight": "note",
        "callout": "info", "box": "note", "banner": "info", "message": "info",
    }.get(key) or status_tone(key) or "info"
    if tone == "neutral":
        tone = "note"
    text = _first(b, TEXT_KEYS + ("items", "points"))
    title = _first(b, ("title", "heading", "label"))
    if text is None and title is None:
        notes.drop(where, "callout has no text")
        return None
    if isinstance(text, list):
        text = "\n".join(f"- {_str(x)}" for x in text)
    return {"type": "callout", "tone": tone, "title": _str(title) if title else "", "text": _str(text)}


_CHECK_RE = re.compile(r"^\s*(?:[-*]\s*)?\[( |x|X|v|✓)\]\s*(.*)$")


def h_checklist(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    raw = _first(b, ("items", "tasks", "todos", "actions", "list", "data", "text", "content"))
    items = []
    for j, it in enumerate(_as_list(raw)):
        if isinstance(it, dict):
            text = _first(it, ("text", "task", "title", "item", "name", "label", "action", "content"))
            if text is None:
                notes.drop(f"{where}.items[{j}]", "checklist item has no text")
                continue
            st = _first(it, ("status", "state"))
            done = _bool(_first(it, ("done", "checked", "completed", "complete", "is_done")), False)
            if not done and st is not None and status_of(st) == "good":
                done = True
            items.append({"text": _str(text), "done": done,
                          "owner": _str(_first(it, ("owner", "assignee", "who", "담당", "person", "responsible"), "")),
                          "due": _str(_first(it, ("due", "deadline", "date", "when", "기한", "due_date"), "")),
                          "status": _str(st) if st and status_of(st) not in (None, "good") else ""})
        else:
            s = _str(it)
            m = _CHECK_RE.match(s)
            if m:
                items.append({"text": m.group(2), "done": m.group(1) != " ", "owner": "", "due": "", "status": ""})
            else:
                items.append({"text": s.lstrip("-* ").strip(), "done": False, "owner": "", "due": "", "status": ""})
    if not items:
        notes.drop(where, "checklist has no items")
        return None
    return {"type": "checklist", "title": _str(_first(b, ("title", "heading"), "")), "items": items}


def h_list(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    raw = _first(b, ("items", "points", "bullets", "list", "values", "data", "text", "content"))
    items = _as_list(raw)
    if not items:
        notes.drop(where, "list has no items")
        return None
    t = str(b.get("type", "")).lower()
    ordered = _bool(b.get("ordered"), t in ("ol", "ordered_list", "numbered", "steps"))
    lines = []
    for j, it in enumerate(items):
        if isinstance(it, dict):
            title = _first(it, TITLE_KEYS)
            text = _first(it, TEXT_KEYS)
            s = (f"**{_str(title)}** — {_str(text)}" if title and text else _str(title or text))
            sub = _first(it, ("items", "children", "sub", "subitems"))
        else:
            s, sub = _str(it).lstrip("-*• ").strip(), None
        lines.append(f"{j + 1}. {s}" if ordered else f"- {s}")
        for x in _as_list(sub):
            lines.append(f"   - {_str(x)}")
    text = "\n".join(lines)
    title = _first(b, ("title", "heading"))
    if title:
        text = f"**{_str(title)}**\n\n{text}"
    return {"type": "markdown", "text": text}


def h_timeline(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    raw = _first(b, ("items", "events", "milestones", "steps", "phases", "data", "entries"))
    if isinstance(raw, dict):
        raw = [{"time": k, "title": v} for k, v in raw.items()]
    items = []
    for j, it in enumerate(_as_list(raw)):
        if isinstance(it, dict):
            time = _first(it, ("time", "date", "when", "timestamp", "at", "period", "datetime", "phase", "step",
                               "start"))
            title = _first(it, ("title", "event", "name", "label", "heading", "summary"))
            text = _first(it, ("text", "description", "detail", "details", "content", "body", "note", "action"))
            if title is None and text is None:
                notes.drop(f"{where}.items[{j}]", "timeline item has no title/text")
                continue
            st = _first(it, ("status", "state", "tone", "severity", "type"))
            items.append({"time": _str(time) if time is not None else "", "title": _str(title) if title else "",
                          "text": _str(text) if text else "", "tone": status_tone(st) if st else None,
                          "status": _str(st) if st and status_tone(st) else ""})
        else:
            s = _str(it)
            m = re.match(r"^\s*([0-9][0-9:\-./ ]{2,}[0-9]|\d{1,2}:\d{2})\s*[-—–:|]?\s*(.+)$", s)
            items.append({"time": m.group(1) if m else "", "title": m.group(2) if m else s, "text": "", "tone": None,
                          "status": ""})
    if not items:
        notes.drop(where, "timeline has no items")
        return None
    return {"type": "timeline", "title": _str(_first(b, ("title", "heading"), "")), "items": items}


def h_code(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    code = _first(b, ("code", "content", "text", "source", "body", "value", "log", "logs", "sql", "query"))
    if code is None:
        notes.drop(where, "code block has no 'code'")
        return None
    if isinstance(code, (dict, list)):
        import json as _json

        code = _json.dumps(code, ensure_ascii=False, indent=2)
        lang = "json"
    else:
        t = str(b.get("type", "")).lower()
        lang = _first(b, ("language", "lang", "syntax", "format"), t if t in ("sql", "json", "yaml", "shell") else "")
    return {"type": "code", "code": _str(code).rstrip("\n"), "language": _str(lang),
            "title": _str(_first(b, ("title", "filename", "file", "name"), "")),
            "caption": _str(_first(b, ("caption", "note"), ""))}


def h_quote(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    text = _first(b, ("text", "quote", "content", "body", "value", "message"))
    if text is None:
        notes.drop(where, "quote has no text")
        return None
    return {"type": "quote", "text": _str(text),
            "author": _str(_first(b, ("author", "by", "name", "speaker", "who"), "")),
            "source": _str(_first(b, ("source", "role", "title", "cite", "affiliation"), ""))}


def h_progress(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    raw = _first(b, ("items", "bars", "goals", "data", "values", "metrics"))
    if raw is None and _first(b, ("value", "percent", "progress")) is not None:
        raw = [b]
    if isinstance(raw, dict):
        raw = [{"label": k, "value": v} for k, v in raw.items()]
    items = []
    for j, it in enumerate(_as_list(raw)):
        if not isinstance(it, dict):
            notes.drop(f"{where}.items[{j}]", "progress item must be {label, value, max?}")
            continue
        val = to_number(_first(it, ("value", "current", "actual", "progress", "percent", "pct", "done")))
        mx = to_number(_first(it, ("max", "target", "total", "goal", "of")))
        if val is None:
            notes.drop(f"{where}.items[{j}]", "progress item has no numeric value")
            continue
        raw_val = _first(it, ("value", "current", "actual", "progress", "percent", "pct", "done"))
        is_pct = mx is None
        if mx is None or mx == 0:
            mx = 100.0
        pct = max(0.0, min(100.0, val / mx * 100))
        unit = _str(_first(it, ("unit", "suffix"), ""))
        from .util import fmt_num

        if is_pct:
            display = f"{fmt_num(val)}%" if not unit else f"{fmt_num(val)}{unit}"
        else:
            display = f"{fmt_num(val)}{unit} / {fmt_num(mx)}{unit}"
        if isinstance(raw_val, str) and is_pct and "%" not in raw_val and to_number(raw_val) is not None:
            display = f"{fmt_num(val)}%"
        st = _first(it, ("status", "tone", "state", "color"))
        items.append({"label": _str(_first(it, ("label", "name", "title", "metric", "goal_name", "task"), "")),
                      "pct": round(pct, 1), "display": display, "tone": status_tone(st) if st else None,
                      "note": _str(_first(it, ("note", "description", "detail", "caption"), ""))})
    if not items:
        notes.drop(where, "progress block has no valid items")
        return None
    return {"type": "progress", "title": _str(_first(b, ("title", "heading"), "")), "items": items}


def h_cards(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    raw = _first(b, ("items", "cards", "features", "findings", "insights", "options", "data", "list", "points"))
    t = str(b.get("type", "")).lower()
    if raw is None and t in ("pros_cons", "comparison", "swot"):
        raw = [{"title": k, "text": v} for k, v in b.items() if k not in ("type", "title", "width", "columns")]
    if isinstance(raw, dict):
        raw = [{"title": k, "text": v} for k, v in raw.items()]
    items = []
    for j, it in enumerate(_as_list(raw)):
        if isinstance(it, dict):
            title = _first(it, ("title", "name", "heading", "label", "header"))
            text = _first(it, ("text", "description", "content", "body", "detail", "details", "summary", "items",
                               "points"))
            if isinstance(text, list):
                text = "\n".join(f"- {_str(x)}" for x in text)
            if title is None and text is None:
                notes.drop(f"{where}.items[{j}]", "card has no title/text")
                continue
            st = _first(it, ("status", "tone", "severity", "priority", "level"))
            items.append({"title": _str(title) if title is not None else "", "text": _str(text) if text else "",
                          "tag": _str(_first(it, ("tag", "label", "badge", "category", "kicker", "eyebrow"), ""))
                          if title is not None and _first(it, ("tag", "badge", "category", "kicker", "eyebrow"))
                          else "",
                          "value": _str(_first(it, ("value", "metric", "number", "stat"), "")),
                          "icon": _str(_first(it, ("icon", "emoji"), "")),
                          "tone": status_tone(st) if st else None, "status": _str(st) if st else ""})
        else:
            items.append({"title": "", "text": _str(it), "tag": "", "value": "", "icon": "", "tone": None,
                          "status": ""})
    if not items:
        notes.drop(where, "cards block has no items")
        return None
    cols = to_number(b.get("columns"))
    return {"type": "cards", "title": _str(_first(b, ("title", "heading"), "")), "items": items,
            "columns": int(cols) if cols and 1 <= cols <= 4 else None}


def h_image(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    src = _first(b, ("src", "path", "url", "file", "image", "href", "data_uri"))
    if not src:
        notes.drop(where, "image has no 'src' (file path, URL or data: URI)")
        return None
    return {"type": "image", "src": _str(src), "alt": _str(_first(b, ("alt", "title", "caption"), "")),
            "caption": _str(_first(b, ("caption", "title", "description"), "")),
            "max_width": to_number(b.get("max_width") or b.get("width_px"))}


def h_divider(b: dict, notes: Notes, where: str, ctx: dict) -> dict:
    return {"type": "divider"}


def h_section(b: dict, notes: Notes, where: str, ctx: dict) -> list:
    """A nested section -> heading + its normalized children (one level deeper)."""
    out: list = []
    level = int(to_number(b.get("level")) or ctx.get("section_level", 1))
    title = _first(b, ("title", "heading", "name", "label"))
    if title:
        out.append({"type": "heading", "text": _str(title), "level": max(1, min(3, level))})
    text = _first(b, ("text", "content", "body", "summary", "description", "markdown"))
    children = _first(b, ("blocks", "children", "items", "elements", "components"))
    if isinstance(text, list) and children is None:
        children, text = text, None
    if text:
        out.extend(normalize_blocks([{"type": "markdown", "text": text}], notes, ctx, where))
    sub_ctx = {**ctx, "section_level": min(3, level + 1)}
    if children:
        out.extend(normalize_blocks(_as_list(children), notes, sub_ctx, where + ".blocks"))
    for key in ("sections", "subsections"):
        if b.get(key):
            out.extend(normalize_blocks(
                [{"type": "section", **s} if isinstance(s, dict) else s for s in _as_list(b[key])],
                notes, sub_ctx, f"{where}.{key}"))
    if not out:
        notes.drop(where, "section is empty")
    return out


HANDLERS: dict[str, Handler] = {
    "heading": h_heading, "markdown": h_markdown, "kpi": h_kpi, "chart": h_chart, "table": h_table,
    "callout": h_callout, "checklist": h_checklist, "list": h_list, "timeline": h_timeline, "code": h_code,
    "quote": h_quote, "progress": h_progress, "cards": h_cards, "image": h_image, "divider": h_divider,
    "section": h_section,
}

from . import blocks_extra as _bx  # noqa: E402  (registers the use-case blocks)

_alias("diff", "code_diff", "codediff", "code_compare", "code_comparison", "patch", "diff_view", "side_by_side",
       "source_diff", "file_diff")
_alias("compare", "comparison", "compare_list", "match", "matching", "reconcile", "reconciliation", "vs", "versus",
       "mapping", "column_mapping", "column_compare", "columns_compare", "gap", "gap_analysis", "list_compare",
       "set_compare", "대조", "비교")
_alias("relations", "relation", "relationship", "relationships", "diagram", "er", "erd", "er_diagram", "flow",
       "flowchart", "architecture", "dependency", "dependencies", "lineage", "data_flow", "network", "links",
       "sheet_relations", "joins", "graph_diagram")
_alias("decision", "decision_request", "decision_needed", "approval", "approval_request", "options_analysis",
       "decide", "의사결정")
_alias("questions", "question", "question_list", "qna", "q&a", "faq", "open_questions", "inquiries", "질문",
       "questionnaire")
_alias("excel_profile", "excel", "excel_overview", "workbook", "workbook_profile", "sheet_profile", "data_profile",
       "excel_analysis", "xlsx", "spreadsheet")
HANDLERS.update({"diff": _bx.h_diff, "compare": _bx.h_compare, "relations": _bx.h_relations,
                 "decision": _bx.h_decision, "questions": _bx.h_questions, "excel_profile": _bx.h_excel_profile})

BLOCK_TYPES = [k for k in HANDLERS if k not in ("section", "list")]


def canonical_type(t: Any) -> str | None:
    if t is None:
        return None
    key = str(t).strip().lower().replace("-", "_").replace(" ", "_")
    if key in TYPE_ALIASES:
        return TYPE_ALIASES[key]
    if key.endswith("s") and key[:-1] in TYPE_ALIASES:
        return TYPE_ALIASES[key[:-1]]
    for suffix in ("_block", "block", "_chart", "_card", "_box", "_section"):
        if key.endswith(suffix) and key[: -len(suffix)] in TYPE_ALIASES:
            return TYPE_ALIASES[key[: -len(suffix)]]
    return None


def _infer_type(b: dict) -> str | None:
    k = set(b)
    if k & {"left_path", "right_path", "before_path", "after_path", "diff", "patch", "unified_diff"}:
        return "diff"
    if k & {"nodes", "edges", "relations", "relationships"}:
        return "relations"
    if "options" in k and k & {"question", "recommendation", "approver", "deadline"}:
        return "decision"
    if "questions" in k:
        return "questions"
    if (k & {"left", "before", "old"}) and (k & {"right", "after", "new"}):
        lv = b.get("left", b.get("before", b.get("old")))
        return "compare" if isinstance(lv, (list, dict)) else "diff"
    if k & {"series", "datasets", "chart_type", "chartType"}:
        return "chart"
    if k & {"rows", "columns", "headers"}:
        return "table"
    if "code" in k:
        return "code"
    if k & {"src", "image", "url"} and not k & {"text", "content"}:
        return "image"
    if k & {"events", "milestones"}:
        return "timeline"
    if k & {"tasks", "todos"}:
        return "checklist"
    if "quote" in k:
        return "quote"
    if "level" in k:
        return "heading"
    if "items" in k:
        items = b["items"] if isinstance(b["items"], list) else []
        if items and all(isinstance(x, dict) and "value" in x for x in items):
            return "kpi"
        if items and all(isinstance(x, dict) and ("time" in x or "date" in x) for x in items):
            return "timeline"
        return "list"
    if k & {"blocks", "children", "sections"}:
        return "section"
    if k & set(TEXT_KEYS):
        return "markdown"
    if k & {"title", "heading"} and len(k) <= 2:
        return "heading"
    return None


def normalize_blocks(raw_blocks: Any, notes: Notes, ctx: dict, path: str = "blocks") -> list[dict]:
    from .mdingest import markdown_to_blocks

    out: list[dict] = []
    if isinstance(raw_blocks, str):
        try:
            raw_blocks = loads_lenient(raw_blocks)
        except ValueError:
            notes.fix(path, "blocks was not JSON; treated it as markdown text")
            _, md_blocks = markdown_to_blocks(raw_blocks)
            return normalize_blocks(md_blocks, notes, ctx, path)
    if isinstance(raw_blocks, dict):
        if "type" in raw_blocks or len(raw_blocks) <= 2:
            raw_blocks = [raw_blocks]
        else:  # {"intro": "...", "results": {...}} -> sections
            raw_blocks = [{"type": "section", "title": k, "blocks": v if isinstance(v, list) else [v]}
                          for k, v in raw_blocks.items()]
    for i, b in enumerate(_as_list(raw_blocks)):
        where = f"{path}[{i}]"
        if isinstance(b, str):
            _, md_blocks = markdown_to_blocks(b)
            out.extend(normalize_blocks(md_blocks, notes, ctx, where) if any(
                isinstance(x, dict) and x.get("type") != "markdown" for x in md_blocks) else
                [{"type": "markdown", "text": b}])
            continue
        if isinstance(b, list):
            out.extend(normalize_blocks(b, notes, ctx, where))
            continue
        if not isinstance(b, dict):
            if b is not None:
                out.append({"type": "markdown", "text": _str(b)})
            continue
        if not b:
            continue
        raw_t = _first(b, ("type", "block", "kind", "block_type", "blockType", "component", "element"))
        t = canonical_type(raw_t)
        if t is None and raw_t is None and len(b) == 1:
            (k, v), = b.items()
            t = canonical_type(k)
            if t:
                if isinstance(v, dict):
                    b = {"type": k, **v}
                elif isinstance(v, list):
                    b = {"type": k, "items": v, "data": v}
                else:
                    b = {"type": k, "text": v}
        if t is None:
            t = _infer_type(b)
            if raw_t is not None and t:
                notes.fix(where, f"unknown type '{raw_t}', treated as '{t}'")
        if t is None:
            txt = _first(b, TEXT_KEYS + TITLE_KEYS)
            if txt is not None:
                notes.fix(where, f"unknown block type '{raw_t}'; rendered its text as markdown")
                out.append({"type": "markdown", "text": _str(txt)})
            else:
                notes.drop(where, f"unknown block type '{raw_t}' with no text")
            continue
        if t == "heading" and b.get("type") and str(b.get("type")).lower() in ("section", "chapter") and (
                b.get("blocks") or b.get("children") or b.get("content")):
            t = "section"
        try:
            res = HANDLERS[t](b, notes, where, ctx)
        except Exception as e:  # noqa: BLE001 - never crash the whole report
            txt = _first(b, TEXT_KEYS + TITLE_KEYS)
            notes.drop(where, f"could not read {t} block ({type(e).__name__}: {e})")
            res = {"type": "markdown", "text": _str(txt)} if txt else None
        if res is None:
            continue
        for r in res if isinstance(res, list) else [res]:
            if not isinstance(r, dict):
                continue
            if "width" not in r:
                w = _first(b, ("width", "span", "size", "layout", "col", "cols")) if r.get("type") != "heading" else None
                if w is not None:
                    wk = WIDTH_ALIASES.get(str(w).strip().lower())
                    if wk:
                        r["width"] = wk
            out.append(r)
    return out


# --------------------------------------------------------------------------- post-processing

_HEADING_LINE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_NUMBERED = re.compile(r"^\s*(?:\d+(?:\.\d+)*[.)]?|[IVX]+\.|[가-하]\.|\(\d+\)|제\s*\d+\s*[장절])\s+")


def _split_markdown_headings(blocks: list[dict]) -> list[dict]:
    """Lift `## heading` lines out of markdown blocks so they get TOC entries & styling."""
    out: list[dict] = []
    for b in blocks:
        if b["type"] != "markdown" or "#" not in b["text"]:
            out.append(b)
            continue
        buf: list[str] = []
        in_fence = False
        for line in b["text"].splitlines():
            if line.strip().startswith(("```", "~~~")):
                in_fence = not in_fence
            m = None if in_fence else _HEADING_LINE.match(line)
            if m:
                if "".join(buf).strip():
                    out.append({**b, "text": "\n".join(buf).strip("\n")})
                buf = []
                out.append({"type": "heading", "text": m.group(2), "level": min(3, len(m.group(1))),
                            "_md_level": len(m.group(1))})
            else:
                buf.append(line)
        if "".join(buf).strip():
            out.append({**b, "text": "\n".join(buf).strip("\n")})
    return out


def _fix_heading_levels(blocks: list[dict], notes: Notes) -> None:
    hs = [b for b in blocks if b["type"] == "heading"]
    if not hs:
        return
    min_level = min(b["level"] for b in hs)
    if min_level > 1:
        for b in hs:
            b["level"] = max(1, b["level"] - (min_level - 1))
    # a level-3 directly after a level-1 becomes level-2
    prev = 0
    for b in hs:
        if b["level"] > prev + 1:
            b["level"] = prev + 1
        prev = b["level"]
        b.pop("_md_level", None)


def _assign_ids(blocks: list[dict], numbered: bool) -> list[dict]:
    seen: set[str] = set()
    hs = [b for b in blocks if b["type"] == "heading"]
    already = sum(bool(_NUMBERED.match(b["text"])) for b in hs)
    use_numbers = numbered and already < max(1, len(hs) // 2)
    counters = [0, 0, 0]
    toc = []
    for b in hs:
        lvl = b["level"]
        counters[lvl - 1] += 1
        for k in range(lvl, 3):
            counters[k] = 0
        num = ".".join(str(c) for c in counters[:lvl]) if use_numbers else ""
        b["num"] = num
        base = slugify(b["text"])
        sid, k = base, 2
        while sid in seen:
            sid, k = f"{base}-{k}", k + 1
        seen.add(sid)
        b["id"] = sid
        if lvl <= 2:
            toc.append({"id": sid, "text": b["text"], "level": lvl, "num": num})
    return toc


def _layout_widths(blocks: list[dict], default_chart_width: str) -> None:
    """Apply template defaults and promote orphan half/third blocks to fill the row."""
    for b in blocks:
        if b["type"] in ("heading", "divider"):
            b["width"] = "full"
        elif "width" not in b:
            b["width"] = default_chart_width if b["type"] == "chart" else "full"
    # walk rows
    units = {"full": 6, "half": 3, "third": 2, "two-thirds": 4}
    i = 0
    while i < len(blocks):
        if blocks[i]["width"] == "full":
            i += 1
            continue
        row = []
        used = 0
        j = i
        while j < len(blocks) and blocks[j]["width"] != "full" and used + units[blocks[j]["width"]] <= 6:
            used += units[blocks[j]["width"]]
            row.append(blocks[j])
            j += 1
            if used == 6:
                break
        if used < 6:
            # stretch: a single orphan becomes full; two thirds become halves
            if len(row) == 1:
                row[0]["width"] = "full"
            elif len(row) == 2:
                for r in row:
                    r["width"] = "half"
            elif len(row) == 3 and used < 6:
                for r in row:
                    r["width"] = "third"
        i = j if j > i else i + 1


# --------------------------------------------------------------------------- top level

TOP_ALIASES = {
    "title": ("title", "report_title", "name", "heading", "subject"),
    "subtitle": ("subtitle", "sub_title", "tagline", "description", "subheading"),
    "author": ("author", "authors", "writer", "owner", "by", "prepared_by", "작성자"),
    "organization": ("organization", "org", "company", "department", "team", "dept", "division", "client"),
    "date": ("date", "created", "created_at", "report_date", "published", "updated", "as_of"),
    "period": ("period", "range", "date_range", "quarter", "reporting_period", "timeframe"),
    "version": ("version", "rev", "revision", "doc_version"),
    "status": ("status", "state", "doc_status", "classification"),
    "tags": ("tags", "keywords", "labels", "categories"),
    "headline": ("headline", "key_message", "bottom_line", "conclusion", "verdict", "takeaway", "one_liner",
                 "핵심메시지", "결론"),
    "summary": ("summary", "executive_summary", "exec_summary", "overview", "abstract", "tldr", "tl_dr",
                "key_points", "key_takeaways", "highlights_summary"),
    "meta": ("meta", "metadata", "info", "properties", "details", "facts"),
    "footer": ("footer", "confidential", "classification_footer", "footnote", "disclaimer"),
    "template": ("template", "theme", "style", "layout", "design"),
    "accent": ("accent", "accent_color", "color", "primary_color", "brand_color", "theme_color"),
    "color_mode": ("color_mode", "mode", "dark_mode", "dark", "appearance"),
    "language": ("language", "lang", "locale"),
    "toc": ("toc", "table_of_contents", "show_toc"),
    "numbered": ("numbered", "number_headings", "numbered_headings", "numbering"),
    "blocks": ("blocks", "content", "body", "elements", "components", "items", "sections", "children"),
}


def normalize_report(raw: Any, overrides: dict | None = None) -> tuple[dict, Notes]:
    """Normalize a whole report payload. `overrides` are explicit tool args (win over raw)."""
    notes = Notes()
    if isinstance(raw, str):
        try:
            raw = loads_lenient(raw)
        except ValueError:
            from .mdingest import markdown_to_blocks

            meta, blocks = markdown_to_blocks(raw)
            raw = {**meta, "blocks": blocks}
            notes.fix("report", "payload was not JSON; treated it as markdown")
    if isinstance(raw, list):
        raw = {"blocks": raw}
    if not isinstance(raw, dict):
        raw = {}
    if isinstance(raw.get("report"), dict) and len(raw) <= 2:
        raw = {**raw["report"], **{k: v for k, v in raw.items() if k != "report"}}
    merged = dict(raw)
    for k, v in (overrides or {}).items():
        if v is not None and v != "" and v != []:
            merged[k] = v

    def get(key: str) -> Any:
        return _first(merged, TOP_ALIASES[key])

    template, exact = resolve_template(get("template"))
    if not exact:
        notes.fix("template", f"'{get('template')}' is not a template id; using '{template}'")
    tcfg = TEMPLATES[template]
    lang = str(get("language") or "ko").lower()[:2]
    lang = lang if lang in ("ko", "en") else "ko"
    ctx = {"lang": lang, "template": template, "section_level": 1}

    raw_blocks = get("blocks")
    if raw_blocks is None:
        raw_blocks = []
    if merged.get("sections") and raw_blocks is merged.get("sections"):
        raw_blocks = [{"type": "section", **s} if isinstance(s, dict) and "type" not in s else s
                      for s in _as_list(merged["sections"])]
    elif merged.get("sections") and raw_blocks is not merged.get("sections"):
        raw_blocks = _as_list(raw_blocks) + [{"type": "section", **s} if isinstance(s, dict) else s
                                             for s in _as_list(merged["sections"])]
    blocks = normalize_blocks(raw_blocks, notes, ctx)
    blocks = _split_markdown_headings(blocks)

    title = get("title")
    if not title:
        first_h = next((b for b in blocks if b["type"] == "heading"), None)
        if first_h is not None and blocks.index(first_h) == 0 and sum(
                b["type"] == "heading" and b["level"] == first_h["level"] for b in blocks) == 1:
            title = first_h["text"]
            blocks.remove(first_h)
        else:
            title = "보고서" if lang == "ko" else "Report"
            notes.fix("title", f"no title given; used '{title}'")
    _fix_heading_levels(blocks, notes)

    numbered = merged.get("numbered")
    numbered = tcfg["numbered"] if numbered is None else _bool(numbered, tcfg["numbered"])
    toc_entries = _assign_ids(blocks, numbered)
    toc_cfg = get("toc")
    toc_mode = tcfg["toc"]
    if toc_cfg is not None:
        if not _bool(toc_cfg, True):
            toc_mode = "none"
        elif toc_mode == "none":
            toc_mode = "inline"
    top_sections = sum(1 for t in toc_entries if t.get("level", 1) == 1)
    # an inline TOC takes the first screen, which belongs to the answer: only for long reports or when asked
    if toc_mode == "inline" and top_sections < (3 if toc_cfg is not None else 6):
        toc_mode = "none"
    if toc_mode == "sidebar" and len(toc_entries) < 3:
        toc_mode = "none"
    if not toc_entries:
        toc_mode = "none"

    _layout_widths(blocks, tcfg["chart_width"])

    summary = get("summary")
    if isinstance(summary, (list, tuple)):
        summary = "\n".join(f"- {_str(x)}" for x in summary)
    elif isinstance(summary, dict):
        summary = "\n".join(f"- **{k}**: {_str(v)}" for k, v in summary.items())

    meta = get("meta")
    meta_items: list[dict] = []
    if isinstance(meta, dict):
        meta_items = [{"label": _str(k), "value": _str(v)} for k, v in meta.items() if v not in (None, "")]
    elif isinstance(meta, list):
        for m in meta:
            if isinstance(m, dict):
                lab = _first(m, ("label", "key", "name", "title"))
                val = _first(m, ("value", "text", "content"))
                if lab is not None:
                    meta_items.append({"label": _str(lab), "value": _str(val)})
            elif isinstance(m, str) and ":" in m:
                k, v = m.split(":", 1)
                meta_items.append({"label": k.strip(), "value": v.strip()})

    accent_raw = get("accent")
    accent = parse_hex(accent_raw) if accent_raw else None
    if accent_raw and not accent:
        notes.fix("accent", f"'{accent_raw}' is not a hex color; using template default")
    accent = accent or tcfg["accent"]

    cm = get("color_mode")
    if isinstance(cm, bool):
        color_mode = "dark" if cm else "light"
    else:
        color_mode = "dark" if str(cm or "").strip().lower() in ("dark", "night", "true", "다크") else "light"

    tags = get("tags")
    tags_l = [_str(t) for t in _as_list(tags)] if tags else []
    date = get("date") or _dt.date.today().isoformat()
    author = get("author")
    if isinstance(author, list):
        author = ", ".join(_str(a) for a in author)

    report = {
        "title": _str(title).strip(),
        "subtitle": _str(get("subtitle") or ""),
        "author": _str(author or ""),
        "organization": _str(get("organization") or ""),
        "date": _str(date),
        "period": _str(get("period") or ""),
        "version": _str(get("version") or ""),
        "status": _str(get("status") or ""),
        "tags": tags_l,
        "headline": _str(get("headline") or "").strip(),
        "summary": _str(summary or ""),
        "meta": meta_items,
        "footer": _str(get("footer") or ""),
        "template": template,
        "accent": accent,
        "color_mode": color_mode,
        "language": lang,
        "toc_mode": toc_mode,
        "toc": toc_entries,
        "numbered": numbered,
        "blocks": blocks,
    }
    if not blocks and not report["summary"]:
        notes.drop("blocks", "report has no content blocks")
    return report, notes


def block_stats(blocks: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for b in blocks:
        out[b["type"]] = out.get(b["type"], 0) + 1
    return out
