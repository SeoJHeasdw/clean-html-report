"""Dependency-free SVG charts (works offline, prints well, themed via CSS variables).

Follows a quiet data-viz spec: thin marks (bars <= 24px, 4px rounded data-end,
square at the baseline), 2px lines, hairline solid grid, a 2px surface gap between
touching fills, end-dots with a surface ring, selective direct labels, a legend for
>= 2 series, a hover layer (handled by report.js through `data-tip`) and a table view.

Colors come from CSS classes `.s1`..`.s8` (categorical, fixed order) and `.mut`
(de-emphasis), so templates and dark mode restyle charts without touching geometry.
"""

from __future__ import annotations

import json
import math
from typing import Any

from markupsafe import Markup, escape

from .util import fmt_compact, fmt_num, nice_scale, text_width, tick_values, truncate_to

GAP = 2.0
BAR_MAX = 24.0
AX_FONT = 11.0
VAL_FONT = 11.5
MAX_SERIES = 8
MAX_PARTS = 6


def _f(x: float) -> str:
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _tip(title: str, rows: list[tuple[str, str, str, str]]) -> str:
    """data-tip payload: title + rows of (series name, value, color class, key kind)."""
    return str(escape(json.dumps({"t": title, "r": rows}, ensure_ascii=False)))


def vfmt(v: float | None, unit: str = "") -> str:
    if v is None:
        return "–"
    s = fmt_num(v)
    if unit and len(unit) <= 3 and not unit.startswith(("(", "[")):
        s += unit
    return s


def _tick_fmt(v: float, compact: bool) -> str:
    return fmt_compact(v) if compact else fmt_num(v)


def _vbar_path(x: float, y_base: float, y_end: float, w: float, r: float = 4.0) -> str:
    h = abs(y_base - y_end)
    if h < 0.5:
        return ""
    r = max(0.0, min(r, w / 2, h))
    if y_end < y_base:  # grows up
        return (f"M{_f(x)} {_f(y_base)}V{_f(y_end + r)}A{_f(r)} {_f(r)} 0 0 1 {_f(x + r)} {_f(y_end)}"
                f"H{_f(x + w - r)}A{_f(r)} {_f(r)} 0 0 1 {_f(x + w)} {_f(y_end + r)}V{_f(y_base)}Z")
    return (f"M{_f(x)} {_f(y_base)}V{_f(y_end - r)}A{_f(r)} {_f(r)} 0 0 0 {_f(x + r)} {_f(y_end)}"
            f"H{_f(x + w - r)}A{_f(r)} {_f(r)} 0 0 0 {_f(x + w)} {_f(y_end - r)}V{_f(y_base)}Z")


def _hbar_path(x_base: float, x_end: float, y: float, h: float, r: float = 4.0) -> str:
    w = abs(x_end - x_base)
    if w < 0.5:
        return ""
    r = max(0.0, min(r, h / 2, w))
    if x_end > x_base:
        return (f"M{_f(x_base)} {_f(y)}H{_f(x_end - r)}A{_f(r)} {_f(r)} 0 0 1 {_f(x_end)} {_f(y + r)}"
                f"V{_f(y + h - r)}A{_f(r)} {_f(r)} 0 0 1 {_f(x_end - r)} {_f(y + h)}H{_f(x_base)}Z")
    return (f"M{_f(x_base)} {_f(y)}H{_f(x_end + r)}A{_f(r)} {_f(r)} 0 0 0 {_f(x_end)} {_f(y + r)}"
            f"V{_f(y + h - r)}A{_f(r)} {_f(r)} 0 0 0 {_f(x_end + r)} {_f(y + h)}H{_f(x_base)}Z")


def _rounded_rect(x: float, y: float, w: float, h: float, r: float) -> str:
    r = max(0.0, min(r, w / 2, h / 2))
    return (f"M{_f(x + r)} {_f(y)}H{_f(x + w - r)}A{_f(r)} {_f(r)} 0 0 1 {_f(x + w)} {_f(y + r)}"
            f"V{_f(y + h - r)}A{_f(r)} {_f(r)} 0 0 1 {_f(x + w - r)} {_f(y + h)}H{_f(x + r)}"
            f"A{_f(r)} {_f(r)} 0 0 1 {_f(x)} {_f(y + h - r)}V{_f(y + r)}A{_f(r)} {_f(r)} 0 0 1 {_f(x + r)} {_f(y)}Z")


def _label_step(labels: list[str], band: float) -> int:
    widest = max((text_width(lb, AX_FONT) for lb in labels), default=0)
    k = 1
    while band * k < min(widest, 110) + 10 and k < len(labels):
        k += 1
    return k


def _x_labels(labels: list[str], xs: list[float], band: float, y: float) -> list[str]:
    step = _label_step(labels, band)
    out = []
    last = len(labels) - 1
    for i, (lb, x) in enumerate(zip(labels, xs)):
        if i % step and not (i == last and last % step >= step / 2 + 0.5):
            continue
        txt = truncate_to(lb, band * step - 6, AX_FONT)
        out.append(f'<text class="ax" x="{_f(x)}" y="{_f(y)}" text-anchor="middle">{escape(txt)}</text>')
    return out


def _svg(w: float, h: float, body: list[str], label: str, cls: str = "") -> Markup:
    return Markup(
        f'<svg class="chart-svg {cls}" viewBox="0 0 {_f(w)} {_f(h)}" width="100%" role="img" '
        f'aria-label="{escape(label)}" preserveAspectRatio="xMidYMid meet">' + "".join(body) + "</svg>"
    )


def _y_axis(lo: float, hi: float, step: float, left: float, right: float, ymap, compact: bool) -> list[str]:
    out = []
    for t in tick_values(lo, hi, step):
        y = ymap(t)
        cls = "base" if abs(t) < 1e-12 else "grid"
        out.append(f'<line class="{cls}" x1="{_f(left)}" x2="{_f(right)}" y1="{_f(y)}" y2="{_f(y)}"/>')
        out.append(f'<text class="ax" x="{_f(left - 8)}" y="{_f(y + 3.8)}" text-anchor="end">'
                   f'{escape(_tick_fmt(t, compact))}</text>')
    return out


def _reference(ref: dict | None, ymap, left: float, right: float, unit: str, target_word: str) -> list[str]:
    if not ref:
        return []
    y = ymap(ref["value"])
    label = ref.get("label") or f"{target_word} {vfmt(ref['value'], unit)}"
    return [f'<line class="ref" x1="{_f(left)}" x2="{_f(right)}" y1="{_f(y)}" y2="{_f(y)}"/>',
            f'<text class="ref-l" x="{_f(left + 6)}" y="{_f(y - 6)}">{escape(label)}</text>']


# --------------------------------------------------------------------------- data table


def _table(block: dict, first_col: str, share: bool = False) -> dict:
    series = block["series"]
    unit = block.get("unit", "")
    cols = [first_col] + [s["name"] or block.get("title") or "값" for s in series]
    rows = []
    totals = [sum(v for v in s["data"] if v is not None) for s in series]
    for i, lb in enumerate(block["labels"]):
        row = [lb]
        for j, s in enumerate(series):
            v = s["data"][i]
            cell = vfmt(v, unit)
            if share and v is not None and totals[j]:
                cell += f" ({fmt_num(v / totals[j] * 100, 1)}%)"
            row.append(cell)
        rows.append(row)
    return {"columns": cols, "rows": rows}


# --------------------------------------------------------------------------- charts


def _series_cls(j: int) -> str:
    return f"s{min(j, MAX_SERIES - 1) + 1}"


def _bar_like(block: dict, W: float, H: float, strings: dict, stacked: bool) -> dict:
    labels: list[str] = block["labels"]
    series = block["series"]
    unit = block.get("unit", "")
    L, nS = len(labels), len(series)
    hl = set(block.get("highlight") or [])
    ref = block.get("reference")

    if stacked:
        pos_tot = [sum(max(0.0, s["data"][i] or 0) for s in series) for i in range(L)]
        neg_tot = [sum(min(0.0, s["data"][i] or 0) for s in series) for i in range(L)]
        lo, hi = min(neg_tot + [0.0]), max(pos_tot + [0.0])
    else:
        vals = [v for s in series for v in s["data"] if v is not None]
        lo, hi = min(vals + [0.0]), max(vals + [0.0])
    if ref:
        lo, hi = min(lo, ref["value"]), max(hi, ref["value"])
    nlo, nhi, step = nice_scale(lo, hi, 5 if H >= 220 else 4)
    compact = max(abs(nlo), abs(nhi)) >= 10000
    tick_w = max(text_width(_tick_fmt(t, compact), AX_FONT) for t in tick_values(nlo, nhi, step))
    show_vals = block.get("show_values")
    single = nS == 1 or stacked
    top, bottom, left, right = 18.0, 26.0, tick_w + 14, 6.0
    plot_w, plot_h = W - left - right, H - top - bottom
    band = plot_w / L

    def ymap(v: float) -> float:
        return top + (nhi - v) / (nhi - nlo) * plot_h

    y0 = ymap(0.0)
    if stacked:
        bar_w = min(BAR_MAX, band * 0.62)
        group_w = bar_w
    else:
        bar_w = min(BAR_MAX, (band * 0.78 - (nS - 1) * GAP) / nS)
        bar_w = max(bar_w, 2.0)
        group_w = nS * bar_w + (nS - 1) * GAP

    body = _y_axis(nlo, nhi, step, left, W - right, ymap, compact)
    xs = [left + band * (i + 0.5) for i in range(L)]

    # direct value labels: single series (or stack totals), only when they fit
    want_vals = show_vals if show_vals is not None else (single and L <= 16)
    val_txt = []
    if want_vals:
        if stacked:
            tots = [t for t in pos_tot if t]
            if tots and max(tots) - min(tots) <= max(0.5, abs(max(tots)) * 0.005):
                val_txt = []  # every stack sums to the same total (a 100% stack): the labels say nothing
            else:
                val_txt = [vfmt(pos_tot[i], unit) if pos_tot[i] else "" for i in range(L)]
        elif nS == 1:
            val_txt = [vfmt(v, unit) if v is not None else "" for v in series[0]["data"]]
        fits = all(text_width(t, VAL_FONT) <= band - 2 for t in val_txt) if val_txt else False
        if not fits:
            val_txt = []

    for i, lb in enumerate(labels):
        gx = xs[i] - group_w / 2
        rows = []
        marks = []
        if stacked:
            up, down = 0.0, 0.0
            pos_segs = [(j, s["data"][i]) for j, s in enumerate(series) if (s["data"][i] or 0) > 0]
            for k, (j, v) in enumerate(pos_segs):
                yb, ye = ymap(up), ymap(up + v)
                if k > 0:
                    yb -= GAP / 2
                last = k == len(pos_segs) - 1
                if not last:
                    ye += GAP / 2
                path = _vbar_path(gx, yb, ye, bar_w, 4.0 if last else 0.0)
                if path:
                    marks.append(f'<path class="mk {_series_cls(j)}" d="{path}"/>')
                up += v
            for j, s in enumerate(series):
                v = s["data"][i]
                if v is not None and v < 0:
                    path = _vbar_path(gx, ymap(down) + (GAP / 2 if down else 0), ymap(down + v), bar_w, 4.0)
                    if path:
                        marks.append(f'<path class="mk {_series_cls(j)}" d="{path}"/>')
                    down += v
            rows = [(s["name"], vfmt(s["data"][i], unit), _series_cls(j), "bar") for j, s in enumerate(series)
                    if s["data"][i] is not None]
            rows.append((strings["total"], vfmt(pos_tot[i] + neg_tot[i], unit), "", "total"))
        else:
            for j, s in enumerate(series):
                v = s["data"][i]
                if v is None:
                    continue
                cls = _series_cls(j)
                if nS == 1 and hl and lb not in hl:
                    cls = "mut"
                path = _vbar_path(gx + j * (bar_w + GAP), y0, ymap(v), bar_w)
                if path:
                    marks.append(f'<path class="mk {cls}" d="{path}"/>')
                rows.append((s["name"] or block.get("title") or "", vfmt(v, unit), cls, "bar"))
        tip = _tip(lb, rows)
        body.append(f'<g class="hov" tabindex="0" data-tip="{tip}"><rect class="hit" x="{_f(left + band * i)}" '
                    f'y="{_f(top - 12)}" width="{_f(band)}" height="{_f(plot_h + 12)}"/>' + "".join(marks) + "</g>")
        if val_txt and val_txt[i]:
            v = pos_tot[i] if stacked else series[0]["data"][i]
            neg = v is not None and v < 0
            vy = (ymap(v) + 14) if neg else (ymap(v if v is not None else 0) - 6)
            body.append(f'<text class="vl" x="{_f(xs[i])}" y="{_f(vy)}" text-anchor="middle">'
                        f'{escape(val_txt[i])}</text>')

    body += _x_labels(labels, xs, band, H - 8)
    body += _reference(ref, ymap, left, W - right, unit, strings["target"])
    legend = [] if nS == 1 else [{"name": s["name"], "cls": _series_cls(j), "kind": "bar"} for j, s in enumerate(series)]
    return {"svg": _svg(W, H, body, block.get("title") or "chart"), "legend": legend,
            "table": _table(block, strings.get("item", "항목"))}


def _hbar(block: dict, W: float, strings: dict) -> dict:
    labels: list[str] = list(block["labels"])
    series = [dict(s, data=list(s["data"])) for s in block["series"]]
    unit = block.get("unit", "")
    hl = set(block.get("highlight") or [])
    sort = block.get("sort")
    if sort:
        order = sorted(range(len(labels)), key=lambda i: (series[0]["data"][i] is None, series[0]["data"][i] or 0),
                       reverse=(sort == "desc"))
        if sort == "desc":  # keep empties at the end
            order = [i for i in order if series[0]["data"][i] is not None] + [
                i for i in order if series[0]["data"][i] is None]
        labels = [labels[i] for i in order]
        for s in series:
            s["data"] = [s["data"][i] for i in order]
    L, nS = len(labels), len(series)
    vals = [v for s in series for v in s["data"] if v is not None]
    lo, hi = min(vals + [0.0]), max(vals + [0.0])
    nlo, nhi, _ = nice_scale(lo, hi, 4)
    if hi > 0:
        nhi = hi  # bars are fully labelled; no tick axis, so use the data max for the scale
    if lo < 0:
        nlo = lo
    bar_h = min(BAR_MAX if nS == 1 else 16.0, 22.0)
    row_h = nS * bar_h + (nS - 1) * GAP + 14
    label_w = min(max(text_width(lb, 12.5) for lb in labels) + 6, W * 0.34)
    val_w = max(text_width(vfmt(v, unit), VAL_FONT) for v in vals) + 10
    left, right, top = label_w + 12, val_w + 4, 4.0
    plot_w = W - left - right
    H = top * 2 + L * row_h

    def xmap(v: float) -> float:
        return left + (v - nlo) / ((nhi - nlo) or 1) * plot_w

    x0 = xmap(0.0)
    body = [f'<line class="base" x1="{_f(x0)}" x2="{_f(x0)}" y1="{_f(top)}" y2="{_f(H - top)}"/>']
    for i, lb in enumerate(labels):
        y = top + i * row_h + 7
        rows, marks, texts = [], [], []
        for j, s in enumerate(series):
            v = s["data"][i]
            if v is None:
                continue
            cls = _series_cls(j)
            if nS == 1 and hl and lb not in hl:
                cls = "mut"
            by = y + j * (bar_h + GAP)
            path = _hbar_path(x0, xmap(v), by, bar_h)
            if path:
                marks.append(f'<path class="mk {cls}" d="{path}"/>')
            tx = xmap(v) + (6 if v >= 0 else -6)
            texts.append(f'<text class="vl" x="{_f(tx)}" y="{_f(by + bar_h / 2 + 4)}" '
                         f'text-anchor="{"start" if v >= 0 else "end"}">{escape(vfmt(v, unit))}</text>')
            rows.append((s["name"] or block.get("title") or "", vfmt(v, unit), cls, "bar"))
        label_txt = truncate_to(lb, label_w, 12.5)
        body.append(f'<g class="hov" tabindex="0" data-tip="{_tip(lb, rows)}"><rect class="hit" x="0" y="{_f(y - 7)}" '
                    f'width="{_f(W)}" height="{_f(row_h)}"/>' + "".join(marks) + "</g>")
        body.append(f'<text class="lbl" x="{_f(left - 12)}" y="{_f(y + (row_h - 14) / 2 + 4.5)}" text-anchor="end">'
                    f'{escape(label_txt)}</text>')
        body += texts
    legend = [] if nS == 1 else [{"name": s["name"], "cls": _series_cls(j), "kind": "bar"} for j, s in enumerate(series)]
    return {"svg": _svg(W, H, body, block.get("title") or "chart", "hbar"), "legend": legend,
            "table": _table({**block, "labels": labels, "series": series}, strings.get("item", "항목"))}


def _line(block: dict, W: float, H: float, strings: dict, area: bool) -> dict:
    labels: list[str] = block["labels"]
    series = block["series"]
    unit = block.get("unit", "")
    ref = block.get("reference")
    L, nS = len(labels), len(series)
    vals = [v for s in series for v in s["data"] if v is not None]
    lo, hi = min(vals), max(vals)
    if ref:
        lo, hi = min(lo, ref["value"]), max(hi, ref["value"])
    # Lines may zoom (non-zero baseline) when the data sits far from zero; areas never do.
    if area or lo <= 0 or (hi - lo) > 0.6 * abs(hi):
        lo = min(lo, 0.0)
    nlo, nhi, step = nice_scale(lo, hi, 5 if H >= 220 else 4)
    compact = max(abs(nlo), abs(nhi)) >= 10000
    tick_w = max(text_width(_tick_fmt(t, compact), AX_FONT) for t in tick_values(nlo, nhi, step))

    show_vals = block.get("show_values")
    want_end = show_vals if show_vals is not None else nS <= 4
    end_pts = []
    for s in series:
        last = next((k for k in range(L - 1, -1, -1) if s["data"][k] is not None), None)
        end_pts.append(last)
    end_txt = [vfmt(s["data"][k], unit) if k is not None else "" for s, k in zip(series, end_pts)]
    right = (max(text_width(t, VAL_FONT) for t in end_txt) + 14) if want_end else 10.0
    top, bottom, left = 14.0, 26.0, tick_w + 14
    plot_w, plot_h = W - left - right, H - top - bottom
    pad = 8.0
    if L == 1:
        xs = [left + plot_w / 2]
    else:
        xs = [left + pad + i * (plot_w - 2 * pad) / (L - 1) for i in range(L)]
    band = (plot_w - 2 * pad) / max(L - 1, 1)

    def ymap(v: float) -> float:
        return top + (nhi - v) / ((nhi - nlo) or 1) * plot_h

    body = _y_axis(nlo, nhi, step, left, W - right, ymap, compact)
    base_y = ymap(max(nlo, 0.0) if nlo >= 0 else 0.0)
    for j, s in enumerate(series):
        cls = _series_cls(j)
        segs: list[list[tuple[float, float]]] = [[]]
        for i, v in enumerate(s["data"]):
            if v is None:
                if segs[-1]:
                    segs.append([])
                continue
            segs[-1].append((xs[i], ymap(v)))
        segs = [sg for sg in segs if sg]
        if area:
            for sg in segs:
                d = f"M{_f(sg[0][0])} {_f(base_y)}" + "".join(f"L{_f(x)} {_f(y)}" for x, y in sg) + \
                    f"L{_f(sg[-1][0])} {_f(base_y)}Z"
                body.append(f'<path class="area {cls}" d="{d}"/>')
        for sg in segs:
            if len(sg) == 1:
                continue
            d = "M" + "L".join(f"{_f(x)} {_f(y)}" for x, y in sg)
            body.append(f'<path class="ln {cls}" d="{d}"/>')
    # hover layer: crosshair + all-series readout per x
    for i, lb in enumerate(labels):
        x0 = xs[i] - band / 2 if L > 1 else left
        w = band if L > 1 else plot_w
        dots = "".join(
            f'<circle class="hd {_series_cls(j)}" cx="{_f(xs[i])}" cy="{_f(ymap(s["data"][i]))}" r="4"/>'
            for j, s in enumerate(series) if s["data"][i] is not None)
        rows = [(s["name"] or block.get("title") or "", vfmt(s["data"][i], unit), _series_cls(j), "line")
                for j, s in enumerate(series) if s["data"][i] is not None]
        body.append(f'<g class="xb" tabindex="0" data-tip="{_tip(lb, rows)}"><rect class="hit" x="{_f(max(left, x0))}" '
                    f'y="{_f(top)}" width="{_f(min(w, W - right - max(left, x0)))}" height="{_f(plot_h)}"/>'
                    f'<line class="xh" x1="{_f(xs[i])}" x2="{_f(xs[i])}" y1="{_f(top)}" y2="{_f(top + plot_h)}"/>'
                    f'{dots}</g>')
    # end dots + direct end labels (skipped when they would collide)
    ends = []
    for j, (s, k) in enumerate(zip(series, end_pts)):
        if k is None:
            continue
        ex, ey = xs[k], ymap(s["data"][k])
        body.append(f'<circle class="dot {_series_cls(j)}" cx="{_f(ex)}" cy="{_f(ey)}" r="4"/>')
        ends.append((ey, ex, end_txt[j]))
    if want_end and ends:
        ys = sorted(e[0] for e in ends)
        if all(b - a >= 13 for a, b in zip(ys, ys[1:])):
            for ey, ex, t in ends:
                body.append(f'<text class="vl" x="{_f(ex + 9)}" y="{_f(ey + 4)}">{escape(t)}</text>')
    body += _x_labels(labels, xs, band if L > 1 else plot_w, H - 8)
    body += _reference(ref, ymap, left, W - right, unit, strings["target"])
    legend = [] if nS == 1 else [{"name": s["name"], "cls": _series_cls(j), "kind": "area" if area else "line"}
                                 for j, s in enumerate(series)]
    return {"svg": _svg(W, H, body, block.get("title") or "chart"), "legend": legend,
            "table": _table(block, strings.get("item", "항목"))}


def _parts(block: dict, strings: dict) -> tuple[list[str], list[float]]:
    """Single-series parts for donut/segment; folds the tail into 'Other'."""
    labels, data = block["labels"], block["series"][0]["data"]
    pairs = [(lb, v) for lb, v in zip(labels, data) if v is not None and v > 0]
    if len(pairs) > MAX_PARTS:
        head = sorted(pairs, key=lambda p: -p[1])[: MAX_PARTS - 1]
        keep = {id(p) for p in head}
        rest = sum(p[1] for p in pairs if id(p) not in keep)
        pairs = [p for p in pairs if id(p) in keep] + [(strings["other"], rest)]
    return [p[0] for p in pairs], [p[1] for p in pairs]


def _donut(block: dict, strings: dict) -> dict:
    names, vals = _parts(block, strings)
    unit = block.get("unit", "")
    total = sum(vals)
    S = 200.0
    cx = cy = S / 2
    r1, r0 = 94.0, 66.0
    rm = (r1 + r0) / 2
    gap = (GAP / rm) if len(vals) > 1 else 0.0
    body = []
    a = -math.pi / 2
    parts = []
    for j, (nm, v) in enumerate(zip(names, vals)):
        sweep = v / total * 2 * math.pi
        a0, a1 = a + gap / 2, a + sweep - gap / 2
        a += sweep
        share = v / total * 100
        parts.append({"name": nm, "cls": _series_cls(j), "value": vfmt(v, unit), "share": fmt_num(share, 1) + "%"})
        rows = [(nm, vfmt(v, unit), _series_cls(j), "bar"), ("", fmt_num(share, 1) + "%", "", "share")]
        if a1 - a0 >= 2 * math.pi - 1e-6:
            d = (f"M{_f(cx)} {_f(cy - r1)}A{_f(r1)} {_f(r1)} 0 1 1 {_f(cx - 0.01)} {_f(cy - r1)}Z"
                 f"M{_f(cx)} {_f(cy - r0)}A{_f(r0)} {_f(r0)} 0 1 0 {_f(cx + 0.01)} {_f(cy - r0)}Z")
        else:
            large = 1 if (a1 - a0) > math.pi else 0
            p = lambda r, ang: (cx + r * math.cos(ang), cy + r * math.sin(ang))  # noqa: E731
            (x1, y1), (x2, y2) = p(r1, a0), p(r1, a1)
            (x3, y3), (x4, y4) = p(r0, a1), p(r0, a0)
            d = (f"M{_f(x1)} {_f(y1)}A{_f(r1)} {_f(r1)} 0 {large} 1 {_f(x2)} {_f(y2)}"
                 f"L{_f(x3)} {_f(y3)}A{_f(r0)} {_f(r0)} 0 {large} 0 {_f(x4)} {_f(y4)}Z")
        body.append(f'<path class="mk sl {_series_cls(j)}" tabindex="0" fill-rule="evenodd" d="{d}" '
                    f'data-tip="{_tip(nm, rows)}"/>')
    body.append(f'<text class="dn-v" x="{_f(cx)}" y="{_f(cy + 4)}" text-anchor="middle">{escape(vfmt(total, unit))}</text>')
    body.append(f'<text class="dn-l" x="{_f(cx)}" y="{_f(cy + 24)}" text-anchor="middle">{escape(strings["total"])}</text>')
    return {"svg": _svg(S, S, body, block.get("title") or "chart", "donut"), "legend": [], "parts": parts,
            "table": _table(block, strings.get("item", "항목"), share=True)}


def _segment(block: dict, W: float, strings: dict) -> dict:
    names, vals = _parts(block, strings)
    unit = block.get("unit", "")
    total = sum(vals)
    H, top = 28.0, 2.0
    usable = W - GAP * (len(vals) - 1)
    x = 0.0
    body, parts = [], []
    for j, (nm, v) in enumerate(zip(names, vals)):
        w = v / total * usable
        cls = _series_cls(j)
        share = v / total * 100
        share_txt = fmt_num(share, 0 if share >= 10 else 1) + "%"
        rows = [(nm, vfmt(v, unit), cls, "bar"), ("", share_txt, "", "share")]
        body.append(f'<path class="mk {cls}" tabindex="0" d="{_rounded_rect(x, top, max(w, 0.5), H, 4)}" '
                    f'data-tip="{_tip(nm, rows)}"/>')
        printed = text_width(share_txt, 12) + 14 <= w
        if printed:
            body.append(f'<text class="seg-l on-{cls}" x="{_f(x + 8)}" y="{_f(top + H / 2 + 4.3)}">'
                        f'{escape(share_txt)}</text>')
        parts.append({"name": nm, "cls": cls, "value": vfmt(v, unit), "share": share_txt, "printed": printed})
        x += w + GAP
    return {"svg": _svg(W, H + top * 2, body, block.get("title") or "chart", "segment"), "legend": [],
            "parts": parts, "table": _table(block, strings.get("item", "항목"), share=True)}


def render_chart(block: dict, width: float, strings: dict) -> dict:
    """Return {svg, legend, table, parts?, kind} for a normalized chart block."""
    ct = block["chart_type"]
    if len(block["series"]) > MAX_SERIES:
        block = {**block, "series": block["series"][:MAX_SERIES]}
    default_h = 280.0 if width >= 600 else 230.0
    H = float(block.get("height") or default_h)
    W = max(260.0, float(width))
    if ct in ("donut", "segment"):
        if ct == "donut":
            return {**_donut(block, strings), "kind": "donut"}
        return {**_segment(block, W, strings), "kind": "segment"}
    if ct == "hbar":
        return {**_hbar(block, W, strings), "kind": "hbar"}
    if ct in ("line", "area"):
        return {**_line(block, W, H, strings, area=ct == "area"), "kind": ct}
    return {**_bar_like(block, W, H, strings, stacked=ct == "stacked"), "kind": ct}


def sparkline(values: list[float], w: float = 96, h: float = 28) -> Markup:
    """Tiny trend line for KPI tiles: de-emphasis stroke, accent end-dot."""
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return Markup("")
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    pad = 3.0
    pts = [(pad + i * (w - 2 * pad) / (len(vals) - 1), pad + (hi - v) / span * (h - 2 * pad)) for i, v in enumerate(vals)]
    d = "M" + "L".join(f"{_f(x)} {_f(y)}" for x, y in pts)
    ex, ey = pts[-1]
    return Markup(f'<svg class="spark" viewBox="0 0 {_f(w)} {_f(h)}" width="{_f(w)}" height="{_f(h)}" aria-hidden="true">'
                  f'<path class="sp-l" d="{d}"/><circle class="sp-d" cx="{_f(ex)}" cy="{_f(ey)}" r="3"/></svg>')


def tip_attr(title: str, rows: list[Any]) -> str:
    return _tip(title, rows)
