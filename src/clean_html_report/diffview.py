"""Server-side code comparison (difflib) with intra-line highlights and collapsed context."""

from __future__ import annotations

import difflib
import re

from markupsafe import Markup, escape

MAX_LINES = 4000


_TOKEN = re.compile(r"\w+|\s+|[^\w\s]")


def _intraline(a: str, b: str) -> tuple[Markup, Markup]:
    """Highlight changed tokens (words, runs of spaces, single symbols), not scattered characters."""
    ta, tb = _TOKEN.findall(a), _TOKEN.findall(b)
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    ops = sm.get_opcodes()
    # tiny "equal" islands (a lone "." or space) between two changes read as noise: fold them into the change
    merged: list[list] = []
    for op, i1, i2, j1, j2 in ops:
        if (op == "equal" and merged and merged[-1][0] != "equal" and "".join(ta[i1:i2]).strip() in ("", ".", ",", "(", ")")
                and i2 - i1 <= 1 and (i2, j2) != (len(ta), len(tb))):
            op = "replace"
        if merged and op != "equal" and merged[-1][0] != "equal":
            merged[-1][2], merged[-1][4] = i2, j2
            merged[-1][0] = "replace"
        else:
            merged.append([op, i1, i2, j1, j2])
    la, lb = [], []
    for op, i1, i2, j1, j2 in merged:
        sa, sb = escape("".join(ta[i1:i2])), escape("".join(tb[j1:j2]))
        if op == "equal":
            la.append(sa)
            lb.append(sb)
        else:
            if i2 > i1:
                la.append(Markup("<del>") + sa + Markup("</del>"))
            if j2 > j1:
                lb.append(Markup("<ins>") + sb + Markup("</ins>"))
    return Markup("").join(la), Markup("").join(lb)


def _pair_lines(a: list[str], b: list[str], cutoff: float = 0.5) -> list[tuple[int, int]]:
    """Monotonic pairing of similar lines between two replaced runs (LCS over a similarity matrix)."""
    if len(a) == 1 and len(b) == 1:
        return [(0, 0)]  # one line replaced by one line: they correspond, however different
    if len(a) * len(b) > 40000:
        return [(k, k) for k in range(min(len(a), len(b)))]
    sim = [[difflib.SequenceMatcher(None, x.strip(), y.strip(), autojunk=False).ratio() for y in b] for x in a]
    n, m = len(a), len(b)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            take = sim[i][j] + best[i + 1][j + 1] if sim[i][j] >= cutoff else -1.0
            best[i][j] = max(take, best[i + 1][j], best[i][j + 1])
    pairs, i, j = [], 0, 0
    while i < n and j < m:
        if sim[i][j] >= cutoff and abs(best[i][j] - (sim[i][j] + best[i + 1][j + 1])) < 1e-9:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif best[i + 1][j] >= best[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs


def _rows_from_opcodes(a: list[str], b: list[str]) -> list[dict]:
    rows: list[dict] = []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                rows.append({"k": "eq", "ln": i1 + k + 1, "rn": j1 + k + 1, "l": escape(a[i1 + k]),
                             "r": escape(b[j1 + k])})
        elif op == "delete":
            for k in range(i1, i2):
                rows.append({"k": "del", "ln": k + 1, "rn": None, "l": escape(a[k]), "r": None})
        elif op == "insert":
            for k in range(j1, j2):
                rows.append({"k": "add", "ln": None, "rn": k + 1, "l": None, "r": escape(b[k])})
        else:  # replace: pair lines that really correspond (monotonic best match), spill the rest
            pairs = _pair_lines(a[i1:i2], b[j1:j2])
            pi = pj = 0
            for (pa, pb) in pairs + [(i2 - i1, j2 - j1)]:
                while pi < pa:
                    rows.append({"k": "del", "ln": i1 + pi + 1, "rn": None, "l": escape(a[i1 + pi]), "r": None})
                    pi += 1
                while pj < pb:
                    rows.append({"k": "add", "ln": None, "rn": j1 + pj + 1, "l": None, "r": escape(b[j1 + pj])})
                    pj += 1
                if pa < i2 - i1 and pb < j2 - j1:
                    hl, hr = _intraline(a[i1 + pa], b[j1 + pb])
                    rows.append({"k": "chg", "ln": i1 + pa + 1, "rn": j1 + pb + 1, "l": hl, "r": hr})
                    pi, pj = pa + 1, pb + 1
    return rows


_HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def _rows_from_unified(text: str) -> tuple[list[dict], str, str]:
    rows: list[dict] = []
    left_name = right_name = ""
    ln = rn = 0
    dels: list[tuple[int, str]] = []
    adds: list[tuple[int, str]] = []

    def flush() -> None:
        n = max(len(dels), len(adds))
        for k in range(n):
            d = dels[k] if k < len(dels) else None
            a = adds[k] if k < len(adds) else None
            if d and a:
                hl, hr = _intraline(d[1], a[1])
                rows.append({"k": "chg", "ln": d[0], "rn": a[0], "l": hl, "r": hr})
            elif d:
                rows.append({"k": "del", "ln": d[0], "rn": None, "l": escape(d[1]), "r": None})
            elif a:
                rows.append({"k": "add", "ln": None, "rn": a[0], "l": None, "r": escape(a[1])})
        dels.clear()
        adds.clear()

    started = False
    for line in text.splitlines():
        if line.startswith("--- ") and not started:
            left_name = line[4:].split("\t")[0].strip()
            continue
        if line.startswith("+++ ") and not started:
            right_name = line[4:].split("\t")[0].strip()
            continue
        m = _HUNK.match(line)
        if m:
            flush()
            if rows:
                rows.append({"k": "skip", "n": None})
            ln, rn = int(m.group(1)), int(m.group(2))
            started = True
            continue
        if not started:
            continue
        if line.startswith("-"):
            dels.append((ln, line[1:]))
            ln += 1
        elif line.startswith("+"):
            adds.append((rn, line[1:]))
            rn += 1
        elif line.startswith("\\"):
            continue
        else:
            flush()
            body = line[1:] if line.startswith(" ") else line
            rows.append({"k": "eq", "ln": ln, "rn": rn, "l": escape(body), "r": escape(body)})
            ln += 1
            rn += 1
    flush()
    return rows, left_name, right_name


def _collapse(rows: list[dict], context: int) -> list[dict]:
    if context < 0:
        return rows
    changed = [i for i, r in enumerate(rows) if r["k"] not in ("eq", "skip")]
    if not changed:
        return rows
    keep = [False] * len(rows)
    for i in changed:
        for k in range(max(0, i - context), min(len(rows), i + context + 1)):
            keep[k] = True
    out: list[dict] = []
    i = 0
    while i < len(rows):
        if keep[i] or rows[i]["k"] == "skip":
            out.append(rows[i])
            i += 1
            continue
        j = i
        while j < len(rows) and not keep[j] and rows[j]["k"] != "skip":
            j += 1
        if j - i <= 2:  # hiding one or two lines saves nothing and costs a click
            out.extend(rows[i:j])
        else:
            out.append({"k": "skip", "n": j - i})
        i = j
    return out


def build_diff(left: str | None, right: str | None, unified: str | None = None, context: int = 3) -> dict:
    """Return {rows, added, removed, changed, left_name, right_name, identical, truncated}."""
    left_name = right_name = ""
    truncated = False
    if unified:
        rows, left_name, right_name = _rows_from_unified(unified)
    else:
        a = (left or "").replace("\r\n", "\n").split("\n")
        b = (right or "").replace("\r\n", "\n").split("\n")
        if a and a[-1] == "":
            a.pop()
        if b and b[-1] == "":
            b.pop()
        if len(a) > MAX_LINES or len(b) > MAX_LINES:
            truncated = True
            a, b = a[:MAX_LINES], b[:MAX_LINES]
        rows = _rows_from_opcodes(a, b)
    added = sum(r["k"] == "add" for r in rows) + sum(r["k"] == "chg" for r in rows)
    removed = sum(r["k"] == "del" for r in rows) + sum(r["k"] == "chg" for r in rows)
    identical = not any(r["k"] in ("add", "del", "chg") for r in rows)
    rows = _collapse(rows, context)
    return {"rows": rows, "added": added, "removed": removed, "identical": identical, "left_name": left_name,
            "right_name": right_name, "truncated": truncated}


def unified_rows(rows: list[dict]) -> list[dict]:
    """Split-view rows -> unified-view rows (a changed line becomes a -/+ pair)."""
    out = []
    for r in rows:
        if r["k"] == "chg":
            out.append({"k": "del", "ln": r["ln"], "rn": None, "t": r["l"], "sg": "-"})
            out.append({"k": "add", "ln": None, "rn": r["rn"], "t": r["r"], "sg": "+"})
        elif r["k"] == "del":
            out.append({"k": "del", "ln": r["ln"], "rn": None, "t": r["l"], "sg": "-"})
        elif r["k"] == "add":
            out.append({"k": "add", "ln": None, "rn": r["rn"], "t": r["r"], "sg": "+"})
        elif r["k"] == "eq":
            out.append({"k": "eq", "ln": r["ln"], "rn": r["rn"], "t": r["l"], "sg": " "})
        else:
            out.append(r)
    return out
