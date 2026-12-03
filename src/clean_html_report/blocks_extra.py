"""Use-case blocks: diff, compare, relations, decision, questions, excel_profile.

These are where a mid-size model benefits most from the server doing the work:
it names files or lists, the server computes diffs/matches/relationships.
"""

from __future__ import annotations

import difflib
import re
from typing import Any

from .datasource import SourceError, profile_workbook, read_table, resolve_path, select_rows
from .normalize import Notes, _as_list, _bool, _first, _str
from .util import status_tone, to_number

# --------------------------------------------------------------------------- diff


def h_diff(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    left = _first(b, ("left", "before", "old", "original", "a", "source", "base", "asis", "as_is", "legacy"))
    right = _first(b, ("right", "after", "new", "modified", "b", "target", "changed", "tobe", "to_be", "current"))
    lpath = _first(b, ("left_path", "before_path", "old_path", "a_path", "left_file", "file_a", "path_a", "old_file",
                       "source_path"))
    rpath = _first(b, ("right_path", "after_path", "new_path", "b_path", "right_file", "file_b", "path_b", "new_file",
                       "target_path"))
    unified = _first(b, ("diff", "patch", "unified", "unified_diff"))
    left_title = _first(b, ("left_title", "left_label", "before_title", "old_title", "a_title"))
    right_title = _first(b, ("right_title", "right_label", "after_title", "new_title", "b_title"))

    def load(p: Any, side: str) -> str | None:
        try:
            path = resolve_path(str(p))
            raw = path.read_bytes()
            for enc in ("utf-8-sig", "cp949", "utf-16"):
                try:
                    return raw.decode(enc)
                except UnicodeDecodeError:
                    continue
            return raw.decode("utf-8", errors="replace")
        except (SourceError, OSError) as e:
            notes.drop(where, f"{side} file: {e}")
            return None

    if isinstance(left, dict):
        left_title = left_title or _first(left, ("title", "name", "label", "path"))
        lpath = lpath or _first(left, ("path", "file"))
        left = _first(left, ("code", "text", "content"))
    if isinstance(right, dict):
        right_title = right_title or _first(right, ("title", "name", "label", "path"))
        rpath = rpath or _first(right, ("path", "file"))
        right = _first(right, ("code", "text", "content"))
    if lpath:
        left = load(lpath, "left")
        left_title = left_title or str(lpath).replace("\\", "/").split("/")[-1]
    if rpath:
        right = load(rpath, "right")
        right_title = right_title or str(rpath).replace("\\", "/").split("/")[-1]
    if unified is None and left is None and right is None:
        notes.drop(where, "diff needs left/right text, left_path/right_path, or a unified 'diff' string")
        return None
    mode = str(_first(b, ("mode", "view", "layout", "style"), "split")).lower()
    mode = "unified" if mode in ("unified", "inline", "single", "patch") else "split"
    ctxn = to_number(_first(b, ("context", "context_lines")))
    full = _bool(_first(b, ("full", "show_all", "expand")))
    lang = ctx.get("lang", "ko")
    return {"type": "diff", "title": _str(_first(b, ("title", "heading", "name"), "")),
            "left": None if left is None else _str(left), "right": None if right is None else _str(right),
            "unified": _str(unified) if unified else None,
            "left_title": _str(left_title or ("변경 전" if lang == "ko" else "Before")),
            "right_title": _str(right_title or ("변경 후" if lang == "ko" else "After")),
            "language": _str(_first(b, ("language", "lang"), "")), "mode": mode,
            "context": -1 if full else (int(ctxn) if ctxn is not None and ctxn >= 0 else 3),
            "caption": _str(_first(b, ("caption", "note", "description", "summary"), ""))}


# --------------------------------------------------------------------------- compare

_LABELS = {
    "ko": {"same": "일치", "similar": "유사", "diff": "차이", "only_left": "{l}에만", "only_right": "{r}에만",
           "item": "항목", "result": "결과", "match_rate": "일치율", "type": "타입", "note": "비고"},
    "en": {"same": "Match", "similar": "Similar", "diff": "Differs", "only_left": "Only in {l}",
           "only_right": "Only in {r}", "item": "Item", "result": "Result", "match_rate": "Match rate", "type": "Type",
           "note": "Note"},
}
_TONE = {"same": "good", "similar": "warn", "diff": "warn", "only_left": "crit", "only_right": "info"}


def _norm(s: str) -> str:
    return re.sub(r"[\s_\-./()\[\]]+", "", str(s)).lower()


def _side(v: Any, notes: Notes, where: str, side: str) -> tuple[str, list[dict]]:
    """A compare side -> (title, items[{name, type?, note?}])."""
    title = ""
    items: Any = v
    if isinstance(v, dict):
        title = _str(_first(v, ("title", "name", "label", "sheet"), ""))
        src = _first(v, ("source", "path", "file"))
        if src:
            try:
                tbl = read_table(str(src), _first(v, ("sheet", "tab")), header_row=to_number(v.get("header_row")))
                if _bool(_first(v, ("values", "use_values"))) and _first(v, ("column", "col")):
                    col = _first(v, ("column", "col"))
                    cols, rows, ns = select_rows(tbl, [col], max_rows=100000)
                    for n in ns:
                        notes.fix(where, f"{side}: {n}")
                    items = [r[0] for r in rows if r and r[0] not in (None, "")]
                else:
                    items = tbl["columns"]
                title = title or f"{tbl['sheet']}"
            except SourceError as e:
                notes.drop(where, f"{side} source: {e}")
                items = []
        else:
            items = _first(v, ("items", "columns", "values", "list", "fields", "data"), [])
    out = []
    seen: set[str] = set()
    for it in _as_list(items):
        if isinstance(it, dict):
            nm = _first(it, ("name", "column", "field", "key", "label", "title", "id"))
            if nm is None or _str(nm) in seen:
                continue
            seen.add(_str(nm))
            out.append({"name": _str(nm), "type": _str(_first(it, ("type", "dtype", "data_type"), "")),
                        "note": _str(_first(it, ("note", "description", "desc", "comment"), ""))})
        elif it not in (None, "") and _str(it) not in seen:  # values repeat (e.g. IDs in an orders sheet)
            seen.add(_str(it))
            out.append({"name": _str(it), "type": "", "note": ""})
    return title, out


def _match_sets(left: list[dict], right: list[dict], fuzzy: float) -> list[dict]:
    rows: list[dict] = []
    r_used = [False] * len(right)
    r_exact = {}
    r_norm = {}
    for j, r in enumerate(right):
        r_exact.setdefault(r["name"], j)
        r_norm.setdefault(_norm(r["name"]), j)
    pending = []
    for li in left:
        j = r_exact.get(li["name"])
        if j is not None and not r_used[j]:
            r_used[j] = True
            rows.append(_pair(li, right[j], "same"))
            continue
        j = r_norm.get(_norm(li["name"]))
        if j is not None and not r_used[j]:
            r_used[j] = True
            rows.append(_pair(li, right[j], "similar", "표기 차이"))
            continue
        pending.append(li)
        rows.append({"_pending": li})
    # fuzzy pass for what is left
    if fuzzy and fuzzy < 1:
        free = [j for j in range(len(right)) if not r_used[j]]
        for k, row in enumerate(rows):
            if "_pending" not in row:
                continue
            li = row["_pending"]
            cand = {_norm(right[j]["name"]): j for j in free if not r_used[j]}
            m = difflib.get_close_matches(_norm(li["name"]), list(cand), n=1, cutoff=fuzzy)
            if m:
                j = cand[m[0]]
                r_used[j] = True
                score = difflib.SequenceMatcher(None, _norm(li["name"]), m[0]).ratio()
                rows[k] = _pair(li, right[j], "similar", f"{round(score * 100)}% 유사")
    final = []
    for row in rows:
        if "_pending" in row:
            li = row["_pending"]
            final.append({"left": li["name"], "right": None, "status": "only_left", "hint": li.get("note", ""),
                          "lt": li.get("type", ""), "rt": ""})
        else:
            final.append(row)
    for j, r in enumerate(right):
        if not r_used[j]:
            final.append({"left": None, "right": r["name"], "status": "only_right", "hint": r.get("note", ""),
                          "lt": "", "rt": r.get("type", "")})
    return final


def _pair(li: dict, ri: dict, status: str, hint: str = "") -> dict:
    lt, rt = li.get("type", ""), ri.get("type", "")
    if lt and rt and _norm(lt) != _norm(rt):
        status = "diff"
        hint = (hint + " · " if hint else "") + f"타입 {lt} → {rt}"
    return {"left": li["name"], "right": ri["name"], "status": status, "hint": hint, "lt": lt, "rt": rt}


def _status_word(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip().lower()
    table = {"same": "same", "match": "same", "equal": "same", "일치": "same", "동일": "same", "ok": "same",
             "similar": "similar", "유사": "similar", "partial": "similar",
             "diff": "diff", "different": "diff", "mismatch": "diff", "차이": "diff", "불일치": "diff", "변경": "diff",
             "changed": "diff", "only_left": "only_left", "left_only": "only_left", "missing": "only_left",
             "누락": "only_left", "삭제": "only_left", "removed": "only_left", "only_right": "only_right",
             "right_only": "only_right", "new": "only_right", "added": "only_right", "신규": "only_right",
             "추가": "only_right"}
    return table.get(s)


def h_compare(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    lang = ctx.get("lang", "ko")
    L = _LABELS.get(lang, _LABELS["ko"])
    left_raw = _first(b, ("left", "a", "source", "before", "old", "asis", "as_is", "from", "expected", "base"))
    right_raw = _first(b, ("right", "b", "target", "after", "new", "tobe", "to_be", "to", "actual", "other"))
    rows_raw = _first(b, ("rows", "items", "pairs", "mapping", "mappings", "comparisons", "data"))
    lt_title = _first(b, ("left_title", "left_label", "a_title", "source_title", "left_name"))
    rt_title = _first(b, ("right_title", "right_label", "b_title", "target_title", "right_name"))
    rows: list[dict] = []
    mode = "rows"
    if rows_raw is not None and left_raw is None and right_raw is None:
        for k, r in enumerate(_as_list(rows_raw)):
            if isinstance(r, (list, tuple)):
                r = dict(zip(("item", "left", "right", "status", "note"), r))
            if not isinstance(r, dict):
                notes.drop(f"{where}.rows[{k}]", "compare row must be {item, left, right, status?}")
                continue
            item = _first(r, ("item", "name", "key", "field", "label", "column", "항목"))
            lv = _first(r, ("left", "a", "before", "old", "source", "asis", "as_is", "expected", "from"))
            rv = _first(r, ("right", "b", "after", "new", "target", "tobe", "to_be", "actual", "to"))
            st = _status_word(_first(r, ("status", "result", "match", "state")))
            if st is None:
                if lv in (None, "") and rv not in (None, ""):
                    st = "only_right"
                elif rv in (None, "") and lv not in (None, ""):
                    st = "only_left"
                elif _str(lv).strip() == _str(rv).strip():
                    st = "same"
                elif _norm(_str(lv)) == _norm(_str(rv)):
                    st = "similar"
                else:
                    st = "diff"
            rows.append({"item": _str(item) if item is not None else "", "left": None if lv in (None, "") else _str(lv),
                         "right": None if rv in (None, "") else _str(rv), "status": st,
                         "hint": _str(_first(r, ("note", "hint", "comment", "reason", "rule", "비고"), ""))})
    else:
        if left_raw is None or right_raw is None:
            notes.drop(where, "compare needs left + right (lists or {source, sheet}) or rows: [{item, left, right}]")
            return None
        mode = "sets"
        lt2, litems = _side(left_raw, notes, where, "left")
        rt2, ritems = _side(right_raw, notes, where, "right")
        lt_title = lt_title or lt2
        rt_title = rt_title or rt2
        fz = to_number(_first(b, ("fuzzy", "similarity", "threshold", "cutoff")))
        value_mode = any(isinstance(x, dict) and _bool(_first(x, ("values", "use_values"))) for x in (left_raw, right_raw))
        if fz is None:
            fuzzy = 0.0 if value_mode else 0.8  # IDs/codes must match exactly; names may be fuzzy
        else:
            fuzzy = fz / 100 if fz > 1 else fz
        for r in _match_sets(litems, ritems, fuzzy):
            rows.append({"item": "", "left": r["left"], "right": r["right"], "status": r["status"], "hint": r["hint"]})
    if not rows:
        notes.drop(where, "compare has nothing to compare")
        return None
    lt_title = _str(lt_title or "A")
    rt_title = _str(rt_title or "B")
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    if _bool(_first(b, ("only_differences", "diff_only", "hide_same", "differences_only"))):
        rows = [r for r in rows if r["status"] != "same"]
    labels = {k: v.format(l=lt_title, r=rt_title) for k, v in L.items()}
    for r in rows:
        r["label"] = labels[r["status"]]
        r["tone"] = _TONE[r["status"]]
    total = sum(counts.values())
    matched = counts.get("same", 0) + counts.get("similar", 0)
    return {"type": "compare", "title": _str(_first(b, ("title", "heading", "name"), "")), "mode": mode,
            "left_title": lt_title, "right_title": rt_title, "rows": rows, "counts": counts, "total": total,
            "match_rate": round(matched / total * 100, 1) if total else 0.0, "labels": labels,
            "caption": _str(_first(b, ("caption", "note", "description"), ""))}


# --------------------------------------------------------------------------- decision


def h_decision(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    q = _first(b, ("question", "title", "decision", "ask", "heading", "subject", "agenda"))
    opts_raw = _first(b, ("options", "alternatives", "choices", "candidates", "plans", "안"))
    options = []
    rec_name = _first(b, ("recommended", "recommended_option", "recommend", "preferred"))
    for k, o in enumerate(_as_list(opts_raw)):
        if isinstance(o, str):
            o = {"name": o}
        if not isinstance(o, dict):
            continue
        name = _first(o, ("name", "title", "label", "option", "plan"), f"Option {k + 1}")
        facts = []
        for key, lab in (("cost", "비용"), ("effort", "공수"), ("duration", "기간"), ("schedule", "일정"),
                         ("risk", "리스크"), ("impact", "영향")):
            val = o.get(key)
            if val not in (None, ""):
                facts.append({"label": lab if ctx.get("lang", "ko") == "ko" else key.title(), "value": _str(val)})
        extra = _first(o, ("facts", "metrics", "details"))
        if isinstance(extra, dict):
            facts += [{"label": _str(kk), "value": _str(vv)} for kk, vv in extra.items()]
        is_rec = _bool(_first(o, ("recommended", "recommend", "preferred", "best", "chosen")))
        if isinstance(rec_name, str) and rec_name.strip() and (
                rec_name.strip() == _str(name).strip() or rec_name.strip().upper() == chr(65 + k)):
            is_rec = True
        options.append({"key": chr(65 + k) if k < 26 else str(k + 1), "name": _str(name),
                        "summary": _str(_first(o, ("summary", "description", "text", "detail", "details", "content"), "")),
                        "pros": [_str(x) for x in _as_list(_first(o, ("pros", "advantages", "merits", "장점", "benefits")))],
                        "cons": [_str(x) for x in _as_list(_first(o, ("cons", "disadvantages", "drawbacks", "단점", "risks")))],
                        "facts": facts, "recommended": is_rec})
    if not q and not options:
        notes.drop(where, "decision needs a question and options")
        return None
    rec = _first(b, ("recommendation", "proposal", "suggestion", "opinion", "conclusion", "제안"))
    if isinstance(rec_name, str) and rec is None and not any(o["recommended"] for o in options):
        rec = rec_name
    n = len(options)
    return {"type": "decision", "question": _str(q or ""), "options": options,
            "context": _str(_first(b, ("context", "background", "description", "situation", "issue", "배경"), "")),
            "recommendation": _str(rec) if rec else "",
            "deadline": _str(_first(b, ("deadline", "due", "by", "due_date", "until", "기한"), "")),
            "approver": _str(_first(b, ("approver", "decision_maker", "decider", "owner", "to", "결정권자"), "")),
            "requester": _str(_first(b, ("requester", "from", "requested_by", "author", "요청자"), "")),
            "impact": _str(_first(b, ("impact_if_delayed", "impact", "urgency", "영향"), "")),
            "cols": 1 if n <= 1 else (2 if n in (2, 4) else 3)}


# --------------------------------------------------------------------------- questions

_PRIO = {"high": "crit", "h": "crit", "상": "crit", "높음": "crit", "urgent": "crit", "긴급": "crit", "p1": "crit",
         "critical": "crit", "1": "crit", "medium": "warn", "mid": "warn", "m": "warn", "중": "warn", "보통": "warn",
         "normal": "warn", "p2": "warn", "2": "warn", "low": "info", "l": "info", "하": "info", "낮음": "info",
         "p3": "info", "3": "info", "minor": "info"}
_PRIO_LABEL = {"ko": {"crit": "높음", "warn": "보통", "info": "낮음"}, "en": {"crit": "High", "warn": "Medium",
                                                                       "info": "Low"}}


def h_questions(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    raw = _first(b, ("items", "questions", "list", "data", "qs", "qna", "faq"))
    lang = ctx.get("lang", "ko")
    items = []
    for k, it in enumerate(_as_list(raw)):
        if isinstance(it, str):
            it = {"question": re.sub(r"^\s*(Q\d+[.:)]|\d+[.)])\s*", "", it)}
        if not isinstance(it, dict):
            continue
        q = _first(it, ("question", "q", "text", "title", "ask", "질문"))
        if q is None:
            notes.drop(f"{where}.items[{k}]", "question item has no text")
            continue
        pr = _first(it, ("priority", "importance", "urgency", "level", "severity", "우선순위"))
        tone = _PRIO.get(str(pr).strip().lower()) if pr is not None else None
        st = _first(it, ("status", "state"))
        ans = _first(it, ("answer", "a", "response", "reply", "resolution", "답변"))
        items.append({"question": _str(q),
                      "context": _str(_first(it, ("context", "why", "background", "detail", "details", "description",
                                                  "reason", "배경"), "")),
                      "to": _str(_first(it, ("to", "assignee", "target", "owner", "ask_to", "who", "대상", "담당"), "")),
                      "due": _str(_first(it, ("due", "deadline", "by", "기한"), "")),
                      "category": _str(_first(it, ("category", "tag", "topic", "area", "분류"), "")),
                      "prio_tone": tone, "prio": _PRIO_LABEL[lang if lang in _PRIO_LABEL else "ko"].get(tone, "")
                      if tone else "",
                      "status": _str(st) if st else "", "status_tone": status_tone(st) if st else None,
                      "answer": _str(ans) if ans else ""})
    if not items:
        notes.drop(where, "questions block has no items")
        return None
    return {"type": "questions", "title": _str(_first(b, ("title", "heading"), "")), "items": items,
            "answer_slot": _bool(_first(b, ("answer_slot", "blank_answers", "show_answer_box")), True)}


# --------------------------------------------------------------------------- relations


def _endpoint(v: Any, node_ids: set[str]) -> tuple[str, str | None]:
    if isinstance(v, dict):
        n = _first(v, ("node", "sheet", "table", "entity", "id", "name"))
        f = _first(v, ("field", "column", "col", "key"))
        return _str(n), (_str(f) if f else None)
    s = _str(v).strip()
    if s in node_ids:
        return s, None
    if "." in s:
        n, f = s.rsplit(".", 1)
        if n in node_ids or not node_ids:
            return n, f
    return s, None


def h_relations(b: dict, notes: Notes, where: str, ctx: dict) -> dict | None:
    if _first(b, ("src", "image", "url")) and not _first(b, ("nodes", "edges", "relations", "links")):
        from .normalize import h_image

        return h_image(b, notes, where, ctx)
    nodes_raw = _first(b, ("nodes", "entities", "tables", "sheets", "systems", "items", "boxes"))
    edges_raw = _first(b, ("edges", "relations", "relationships", "links", "connections", "joins", "arrows"))
    nodes: dict[str, dict] = {}
    for k, n in enumerate(_as_list(nodes_raw)):
        if isinstance(n, str):
            n = {"id": n}
        if not isinstance(n, dict):
            continue
        nid = _first(n, ("id", "name", "label", "title", "sheet", "table"))
        if nid is None:
            notes.drop(f"{where}.nodes[{k}]", "node has no id/name")
            continue
        fields = []
        for f in _as_list(_first(n, ("fields", "columns", "keys", "attributes", "cols"))):
            if isinstance(f, dict):
                nm = _first(f, ("name", "column", "field", "id"))
                if nm is None:
                    continue
                mark = _first(f, ("key", "mark", "pk_fk", "role", "type_key"))
                mark = ("PK" if _bool(mark) and not isinstance(mark, str) else _str(mark).upper()) if mark else ""
                if _bool(f.get("pk")):
                    mark = "PK"
                elif _bool(f.get("fk")):
                    mark = "FK"
                fields.append({"name": _str(nm), "mark": mark[:2] if mark else ""})
            else:
                s = _str(f)
                m = re.match(r"^\s*(PK|FK|UK|🔑)\s*[:\-]?\s*(.+)$", s, re.I)
                fields.append({"name": m.group(2) if m else s, "mark": ("PK" if m.group(1) == "🔑" else m.group(1).upper())
                               if m else ""})
        nodes[_str(nid)] = {"id": _str(nid), "label": _str(_first(n, ("label", "title", "name"), nid)),
                            "sub": _str(_first(n, ("subtitle", "sub", "description", "desc", "rows", "note", "info"), "")),
                            "group": _str(_first(n, ("group", "category", "kind", "type", "system", "file"), "")),
                            "fields": fields}
    ids = set(nodes)
    edges = []
    for k, e in enumerate(_as_list(edges_raw)):
        if isinstance(e, (list, tuple)) and len(e) >= 2:
            e = {"from": e[0], "to": e[1], "label": e[2] if len(e) > 2 else ""}
        if isinstance(e, str):
            m = re.match(r"^(.+?)\s*(?:->|→|=>|-->)\s*(.+?)(?:\s*[:|]\s*(.+))?$", e)
            if not m:
                notes.drop(f"{where}.edges[{k}]", "edge string must look like 'A -> B : label'")
                continue
            e = {"from": m.group(1), "to": m.group(2), "label": m.group(3) or ""}
        if not isinstance(e, dict):
            continue
        u_raw = _first(e, ("from", "source", "src", "a", "left", "parent", "start"))
        v_raw = _first(e, ("to", "target", "dst", "b", "right", "child", "end"))
        if u_raw is None or v_raw is None:
            notes.drop(f"{where}.edges[{k}]", "edge needs from and to")
            continue
        u, uf = _endpoint(u_raw, ids)
        v, vf = _endpoint(v_raw, ids)
        uf = _str(_first(e, ("from_field", "from_column", "source_column", "from_col", "left_on"), uf or "")) or None
        vf = _str(_first(e, ("to_field", "to_column", "target_column", "to_col", "right_on"), vf or "")) or None
        key = _first(e, ("on", "key", "via", "column", "join_key", "field"))
        if key and not uf and not vf:
            uf = vf = _str(key)
        label = _str(_first(e, ("label", "text", "name", "description", "relation", "desc"), ""))
        card = _str(_first(e, ("cardinality", "card", "type", "kind", "multiplicity"), ""))
        if not label and key:
            label = _str(key)
        text = " · ".join(x for x in (label, card if card.lower() not in ("weak", "dashed", "strong") else "") if x)
        for nid, fld in ((u, uf), (v, vf)):
            if nid not in nodes:
                nodes[nid] = {"id": nid, "label": nid, "sub": "", "group": "", "fields": []}
                ids.add(nid)
            if fld and not any(f["name"] == fld for f in nodes[nid]["fields"]):
                nodes[nid]["fields"].insert(0, {"name": fld, "mark": "FK"})
        weak = _bool(_first(e, ("weak", "dashed", "optional", "inferred"))) or card.lower() in ("weak", "dashed")
        edges.append({"u": u, "v": v, "uf": uf, "vf": vf, "text": text, "kind": "weak" if weak else "strong"})
    # mark fields used by edges as keys if they have no mark yet
    used = {(e["u"], e["uf"]) for e in edges} | {(e["v"], e["vf"]) for e in edges}
    for n in nodes.values():
        for f in n["fields"]:
            if not f["mark"] and (n["id"], f["name"]) in used:
                f["mark"] = "FK"
    if not nodes:
        notes.drop(where, "relations needs nodes and/or edges")
        return None
    d = str(_first(b, ("direction", "layout", "orientation", "rankdir"), "")).upper()
    d = "TB" if d in ("TB", "TD", "VERTICAL", "DOWN", "TOP-DOWN") else ("LR" if d in ("LR", "HORIZONTAL", "RIGHT") else "")
    return {"type": "relations", "title": _str(_first(b, ("title", "heading", "name"), "")),
            "nodes": list(nodes.values()), "edges": edges, "direction": d,
            "caption": _str(_first(b, ("caption", "note", "description"), ""))}


# --------------------------------------------------------------------------- data-backed table


def table_from_source(b: dict, notes: Notes, where: str) -> dict | None:
    src = _first(b, ("source", "path", "file", "xlsx", "csv"))
    try:
        tbl = read_table(str(src), _first(b, ("sheet", "tab", "worksheet")), header_row=to_number(b.get("header_row")))
    except SourceError as e:
        notes.drop(where, f"table source: {e}")
        return None
    cols = _first(b, ("columns", "select", "fields"))
    cols = [(_first(c, ("key", "name", "label")) if isinstance(c, dict) else c) for c in _as_list(cols)] if cols else None
    where_f = _first(b, ("where", "filter", "filters"))
    maxr = to_number(_first(b, ("max_rows", "limit", "rows_limit", "top")))
    sort_by = _first(b, ("sort_by", "order_by", "sort"))
    desc = _bool(_first(b, ("descending", "desc")))
    c, rows, ns = select_rows(tbl, [_str(x) for x in cols] if cols else None,
                              where_f if isinstance(where_f, dict) else None,
                              _str(sort_by) if isinstance(sort_by, str) else None, desc, int(maxr) if maxr else 200)
    for n in ns:
        notes.fix(where, n)
    caption = _str(_first(b, ("caption", "note"), ""))
    if not caption:
        fn = str(tbl["path"]).replace("\\", "/").split("/")[-1]
        caption = f"출처: {fn}" + (f" · {tbl['sheet']}" if tbl["sheet"] != fn.rsplit(".", 1)[0] else "")
        if len(rows) < tbl["total_rows"]:
            caption += f" · {len(rows):,} / {tbl['total_rows']:,}행"
    return {"type": "table", "title": _str(_first(b, ("title", "name", "heading"), "")), "columns": c, "rows": rows,
            "caption": caption, "total_row": False, "compact": _bool(b.get("compact"), len(rows) > 20)}


# --------------------------------------------------------------------------- excel_profile (macro block)


def h_excel_profile(b: dict, notes: Notes, where: str, ctx: dict) -> list | None:
    src = _first(b, ("source", "path", "file", "xlsx", "workbook"))
    if not src:
        notes.drop(where, "excel_profile needs source: path to .xlsx/.csv")
        return None
    sheets = _first(b, ("sheets", "include_sheets"))
    try:
        prof = profile_workbook(str(src), [_str(s) for s in _as_list(sheets)] if sheets else None)
    except SourceError as e:
        notes.drop(where, f"excel_profile: {e}")
        return None
    include = {str(x).lower() for x in _as_list(_first(b, ("include", "sections", "parts")))} or {
        "kpi", "relations", "overview", "common", "columns"}
    fname = prof["path"].replace("\\", "/").split("/")[-1]
    out: list[dict] = []
    sheets_ok = [s for s in prof["sheets"] if not s.get("error")]
    if "kpi" in include:
        out.append({"type": "kpi", "items": [
            {"label": "시트", "value": len(sheets_ok)},
            {"label": "전체 행", "value": sum(s["rows"] for s in sheets_ok)},
            {"label": "전체 컬럼", "value": sum(len(s["columns"]) for s in sheets_ok)},
            {"label": "추정 연관관계", "value": len(prof["relations"]), "note": "값 겹침·컬럼명 기준"}]})
    if "relations" in include and prof["relations"]:
        nodes = []
        for s in sheets_ok:
            keys = []
            for r in prof["relations"]:
                for sh, col in ((r["from_sheet"], r["from_col"]), (r["to_sheet"], r["to_col"])):
                    if sh == s["name"] and col not in keys:
                        keys.append(col)
            fields = [{"name": k, "mark": "PK" if k == s.get("key_guess") else "FK"} for k in keys]
            if s.get("key_guess") and s["key_guess"] not in keys:
                fields.insert(0, {"name": s["key_guess"], "mark": "PK"})
            nodes.append({"id": s["name"], "subtitle": f"{s['rows']:,}행 · {len(s['columns'])}열", "fields": fields})
        edges = [{"from": f"{r['from_sheet']}.{r['from_col']}", "to": f"{r['to_sheet']}.{r['to_col']}",
                  "label": f"{r['cardinality']} · {r['overlap']:g}%", "weak": r["confidence"] == "낮음"}
                 for r in prof["relations"][:24]]
        out.append({"type": "relations", "title": _str(b.get("title") or f"{fname} 시트 연관관계"), "nodes": nodes,
                    "edges": edges, "caption": "화살표: 고유값 쪽(1) → 참조하는 쪽(N). 라벨: 관계 · 값 겹침률. 점선은 신뢰도 낮음."})
    if "overview" in include:
        out.append({"type": "table", "title": "시트 개요", "columns": ["시트", "행 수", "컬럼 수", "추정 키", "주요 컬럼"],
                    "rows": [[s["name"], s["rows"], len(s["columns"]), s.get("key_guess") or "—",
                              ", ".join(c["name"] for c in s["columns"][:6]) + (" …" if len(s["columns"]) > 6 else "")]
                             for s in sheets_ok]})
    if "relations" in include and prof["relations"]:
        out.append({"type": "table", "title": "연관관계 후보", "compact": True,
                    "columns": ["기준 시트.컬럼", "참조 시트.컬럼", "관계", "값 겹침", "컬럼명 일치", "신뢰도"],
                    "rows": [[f"{r['from_sheet']}.{r['from_col']}", f"{r['to_sheet']}.{r['to_col']}", r["cardinality"],
                              f"{r['overlap']:g}%", r["name_match"],
                              {"text": r["confidence"], "badge": {"높음": "good", "중간": "warn", "낮음": "neutral"}[
                                  r["confidence"]]}] for r in prof["relations"]]})
    if "common" in include and prof["common_columns"]:
        names = [s["name"] for s in sheets_ok]
        out.append({"type": "table", "title": "여러 시트에 공통으로 있는 컬럼", "compact": True,
                    "columns": ["컬럼"] + names,
                    "rows": [[c["name"]] + [s in c["sheets"] for s in names] for c in prof["common_columns"][:60]]})
    if "columns" in include:
        for s in sheets_ok[:12]:
            out.append({"type": "table", "title": f"{s['name']} — 컬럼 목록", "compact": True,
                        "columns": ["#", "컬럼", "타입", "채움률", "고유값", "예시"],
                        "rows": [[k + 1, c["name"], c["type"], f"{c['fill_rate']:g}%",
                                  f"{c['distinct']:,}" + (" (고유)" if c["unique"] else ""), ", ".join(c["samples"])]
                                 for k, c in enumerate(s["columns"])]})
    for s in prof["sheets"]:
        if s.get("error"):
            notes.fix(where, f"sheet {s['name']}: {s['error']}")
    from .normalize import normalize_blocks

    return normalize_blocks(out, notes, ctx, where + ".expanded")
