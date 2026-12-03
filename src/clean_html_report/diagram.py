"""Relationship diagram (sheets/tables/systems as boxes, keys as labelled arrows).

A small layered layout: longest-path layering (cycles broken by DFS), barycenter
ordering to reduce crossings, ER-style field rows so an edge can attach to the
exact key column. Left-to-right by default; switches to top-to-bottom when that
fits the page better.
"""

from __future__ import annotations

import json

from markupsafe import Markup, escape

from .util import text_width, truncate_to

NODE_MIN_W, NODE_MAX_W = 150.0, 250.0
HEAD_H, HEAD_H_SUB, ROW_H = 34.0, 48.0, 21.0
MAX_FIELDS = 9


def _f(x: float) -> str:
    s = f"{x:.1f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _mono_w(s: str, size: float = 12.0) -> float:
    return sum(size * (0.98 if ord(ch) > 0x1100 else 0.6) for ch in s)


def _layers(ids: list[str], edges: list[dict]) -> dict[str, int]:
    succ: dict[str, list[str]] = {i: [] for i in ids}
    for e in edges:
        if e["u"] != e["v"]:
            succ[e["u"]].append(e["v"])
    # DFS to drop back edges (cycle breaking)
    state: dict[str, int] = {}
    dag: dict[str, list[str]] = {i: [] for i in ids}

    def dfs(u: str) -> None:
        state[u] = 1
        for v in succ[u]:
            if state.get(v) == 1:
                continue  # back edge
            dag[u].append(v)
            if v not in state:
                dfs(v)
        state[u] = 2

    for i in ids:
        if i not in state:
            dfs(i)
    layer = {i: 0 for i in ids}
    order = []
    seen: set[str] = set()

    def topo(u: str) -> None:
        seen.add(u)
        for v in dag[u]:
            if v not in seen:
                topo(v)
        order.append(u)

    for i in ids:
        if i not in seen:
            topo(i)
    for u in reversed(order):
        for v in dag[u]:
            layer[v] = max(layer[v], layer[u] + 1)
    return layer


def _order(layers: list[list[str]], edges: list[dict]) -> None:
    preds: dict[str, list[str]] = {}
    succs: dict[str, list[str]] = {}
    for e in edges:
        preds.setdefault(e["v"], []).append(e["u"])
        succs.setdefault(e["u"], []).append(e["v"])
    for _ in range(4):
        for li in range(1, len(layers)):
            pos = {n: k for k, n in enumerate(layers[li - 1])}
            layers[li].sort(key=lambda n: (sum(pos[p] for p in preds.get(n, []) if p in pos) /
                                           max(1, sum(1 for p in preds.get(n, []) if p in pos)))
                            if any(p in pos for p in preds.get(n, [])) else 1e9)
        for li in range(len(layers) - 2, -1, -1):
            pos = {n: k for k, n in enumerate(layers[li + 1])}
            layers[li].sort(key=lambda n: (sum(pos[s] for s in succs.get(n, []) if s in pos) /
                                           max(1, sum(1 for s in succs.get(n, []) if s in pos)))
                            if any(s in pos for s in succs.get(n, [])) else 1e9)


def render_relations(block: dict, width: float, uid: str) -> Markup:
    nodes = {n["id"]: dict(n) for n in block["nodes"]}
    ids = list(nodes)
    edges = [e for e in block["edges"] if e["u"] in nodes and e["v"] in nodes]
    groups: list[str] = []
    for n in nodes.values():
        g = n.get("group") or ""
        if g and g not in groups:
            groups.append(g)
        n["gi"] = (groups.index(g) % 6) + 1 if g else 1
        fields = n.get("fields", [])
        shown = fields[:MAX_FIELDS]
        n["shown"] = shown
        n["more"] = len(fields) - len(shown)
        fw = max([_mono_w(f["name"]) + (30 if f.get("mark") else 18) for f in shown] + [0])
        tw = max(text_width(n["label"], 13.5) + 28, text_width(n.get("sub", ""), 11) + 28)
        n["w"] = max(NODE_MIN_W, min(NODE_MAX_W, max(fw + 14, tw)))
        head = HEAD_H_SUB if n.get("sub") else HEAD_H
        n["head"] = head
        n["h"] = head + (len(shown) + (1 if n["more"] else 0)) * ROW_H + (8 if shown else 0)

    layer = _layers(ids, edges)
    n_layers = max(layer.values(), default=0) + 1
    layers: list[list[str]] = [[] for _ in range(n_layers)]
    for i in ids:
        layers[layer[i]].append(i)
    _order(layers, edges)

    label_w = max([text_width(e["text"], 11) + 20 for e in edges if e["text"]] + [0])
    gap_x = max(70.0, min(170.0, label_w + 36))
    gap_y = 22.0
    pad = 6.0

    def lr() -> tuple[float, float]:
        x = pad
        H = 0.0
        for col in layers:
            cw = max(nodes[i]["w"] for i in col)
            hcol = sum(nodes[i]["h"] for i in col) + gap_y * (len(col) - 1)
            H = max(H, hcol)
            for i in col:
                nodes[i]["x"] = x
            x += cw + gap_x
        for col in layers:
            hcol = sum(nodes[i]["h"] for i in col) + gap_y * (len(col) - 1)
            y = pad + (H - hcol) / 2
            for i in col:
                nodes[i]["y"] = y
                y += nodes[i]["h"] + gap_y
        return x - gap_x + pad, H + 2 * pad

    def tb() -> tuple[float, float]:
        y = pad
        W = 0.0
        for row in layers:
            rw = sum(nodes[i]["w"] for i in row) + 28 * (len(row) - 1)
            W = max(W, rw)
        for row in layers:
            rh = max(nodes[i]["h"] for i in row)
            rw = sum(nodes[i]["w"] for i in row) + 28 * (len(row) - 1)
            x = pad + (W - rw) / 2
            for i in row:
                nodes[i]["x"], nodes[i]["y"] = x, y
                x += nodes[i]["w"] + 28
            y += rh + 64
        return W + 2 * pad, y - 64 + pad

    direction = block.get("direction")
    W, H = lr()
    if direction == "LR" and W > width * 1.6:
        direction = None  # honouring LR here would shrink the text below ~60%: let the layout choose
    if direction != "LR" and (direction == "TB" or W > width * 1.12):
        W2, H2 = tb()
        if direction == "TB" or W2 / width < W / width * 0.8:
            W, H = W2, H2
            mode = "TB"
        else:
            W, H = lr()
            mode = "LR"
    else:
        mode = "LR"

    def anchor_y(n: dict, field: str | None) -> float:
        if field:
            for k, f in enumerate(n["shown"]):
                if f["name"] == field:
                    return n["y"] + n["head"] + 4 + k * ROW_H + ROW_H / 2
        return n["y"] + n["head"] / 2

    body: list[str] = [
        f'<defs><marker id="ah-{uid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path class="ah" d="M0 0L10 5L0 10z"/></marker></defs>'
    ]
    edge_svg, label_svg = [], []
    for e in edges:
        u, v = nodes[e["u"]], nodes[e["v"]]
        if mode == "LR":
            y1, y2 = anchor_y(u, e.get("uf")), anchor_y(v, e.get("vf"))
            if layer[e["v"]] > layer[e["u"]]:
                x1, x2 = u["x"] + u["w"], v["x"] - 2
                dx = max(30.0, (x2 - x1) / 2)
                c1, c2 = (x1 + dx, y1), (x2 - dx, y2)
            elif layer[e["v"]] == layer[e["u"]]:
                x1, x2 = u["x"] + u["w"], v["x"] + v["w"] + 2
                c1, c2 = (x1 + 60, y1), (x2 + 60, y2)
            else:
                x1, x2 = u["x"], v["x"] + v["w"] + 2
                c1, c2 = (x1 - 60, y1), (x2 + 60, y2)
        else:
            x1, y1 = u["x"] + u["w"] / 2, u["y"] + u["h"]
            x2, y2 = v["x"] + v["w"] / 2, v["y"] - 2
            if y2 <= y1:
                y1, y2 = u["y"], v["y"] + v["h"] + 2
            dy = max(26.0, abs(y2 - y1) / 2) * (1 if y2 > y1 else -1)
            c1, c2 = (x1, y1 + dy), (x2, y2 - dy)
        d = f"M{_f(x1)} {_f(y1)}C{_f(c1[0])} {_f(c1[1])} {_f(c2[0])} {_f(c2[1])} {_f(x2)} {_f(y2)}"
        tip = escape(json.dumps({"t": f"{u['label']} → {v['label']}",
                                 "r": [["", e["text"] or "", "", "line"]] if e["text"] else []}, ensure_ascii=False))
        mx = (x1 + 3 * c1[0] + 3 * c2[0] + x2) / 8
        my = (y1 + 3 * c1[1] + 3 * c2[1] + y2) / 8
        lab = ""
        if e["text"]:
            t = truncate_to(e["text"], 150, 11)
            tw = text_width(t, 11) + 14
            lab = (f'<g class="el"><rect x="{_f(mx - tw / 2)}" y="{_f(my - 10)}" width="{_f(tw)}" height="20" rx="10"/>'
                   f'<text x="{_f(mx)}" y="{_f(my + 4)}" text-anchor="middle">{escape(t)}</text></g>')
        edge_svg.append(f'<g class="eg" tabindex="0" data-tip="{tip}"><path class="edge k-{e["kind"]}" d="{d}" '
                        f'marker-end="url(#ah-{uid})"/>{lab}</g>')
    for i in ids:
        n = nodes[i]
        x, y, w, h = n["x"], n["y"], n["w"], n["h"]
        parts = [f'<g class="node g{n["gi"]}">',
                 f'<rect class="box" x="{_f(x)}" y="{_f(y)}" width="{_f(w)}" height="{_f(h)}" rx="9"/>',
                 f'<rect class="hd" x="{_f(x + 1)}" y="{_f(y + 1)}" width="{_f(w - 2)}" height="{_f(n["head"] - 1)}" rx="8"/>']
        if n["shown"]:
            parts.append(f'<rect class="hd" x="{_f(x + 1)}" y="{_f(y + n["head"] - 9)}" width="{_f(w - 2)}" height="8"/>')
            parts.append(f'<line class="sep" x1="{_f(x)}" x2="{_f(x + w)}" y1="{_f(y + n["head"])}" y2="{_f(y + n["head"])}"/>')
        parts.append(f'<text class="nt" x="{_f(x + 14)}" y="{_f(y + 22)}">{escape(truncate_to(n["label"], w - 24, 13.5))}</text>')
        if n.get("sub"):
            parts.append(f'<text class="ns" x="{_f(x + 14)}" y="{_f(y + 38)}">{escape(truncate_to(n["sub"], w - 24, 11))}</text>')
        for k, f in enumerate(n["shown"]):
            fy = y + n["head"] + 4 + k * ROW_H
            key = bool(f.get("mark"))
            if key:
                parts.append(f'<rect class="frow key" x="{_f(x + 1)}" y="{_f(fy)}" width="{_f(w - 2)}" height="{_f(ROW_H)}"/>')
                parts.append(f'<text class="kmark" x="{_f(x + 12)}" y="{_f(fy + 14.5)}">{escape(f["mark"][:2])}</text>')
            fx = x + (32 if key else 14)
            parts.append(f'<text class="fd{" key" if key else ""}" x="{_f(fx)}" y="{_f(fy + 15)}">'
                         f'{escape(truncate_to(f["name"], w - (fx - x) - 10, 12.5))}</text>')
        if n["more"]:
            fy = y + n["head"] + 4 + len(n["shown"]) * ROW_H
            parts.append(f'<text class="ns" x="{_f(x + 14)}" y="{_f(fy + 15)}">+{n["more"]}</text>')
        parts.append("</g>")
        label_svg.append("".join(parts))
    body += label_svg + edge_svg  # edges on top so labels stay readable
    return Markup(f'<svg class="chart-svg rel-svg" viewBox="0 0 {_f(W)} {_f(H)}" width="100%" '
                  f'style="max-width:{_f(max(W, 10))}px" role="img" aria-label="{escape(block.get("title") or "diagram")}">'
                  + "".join(body) + "</svg>")
