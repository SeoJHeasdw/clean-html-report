"""Read tabular files (xlsx / csv / tsv / json) and profile Excel workbooks.

The server reads files itself so the model never has to copy hundreds of cells
(or a whole source file) into a tool call — copying is where mid-size models
make mistakes. Excel support needs `openpyxl` (pip install "clean-html-report[excel]").
"""

from __future__ import annotations

import csv
import datetime as _dt
import difflib
import io
import json
import os
import re
from pathlib import Path
from typing import Any

MAX_SCAN_ROWS = 20000


class SourceError(ValueError):
    pass


def base_dir() -> Path:
    d = os.environ.get("CLEAN_REPORT_BASE_DIR")
    return Path(d).expanduser() if d else Path.cwd()


def resolve_path(p: str) -> Path:
    s = str(p).strip().strip('"').strip("'")
    if s.startswith("file://"):
        s = s[7:]
        if re.match(r"^/[A-Za-z]:", s):  # file:///C:/...
            s = s[1:]
    path = Path(s).expanduser()
    if not path.is_absolute():
        path = (base_dir() / path).resolve()
    if not path.exists():
        raise SourceError(f"file not found: {path}")
    return path


def _cell(v: Any) -> Any:
    if isinstance(v, _dt.datetime):
        return v.strftime("%Y-%m-%d %H:%M") if (v.hour or v.minute) else v.strftime("%Y-%m-%d")
    if isinstance(v, (_dt.date, _dt.time)):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return int(v)
    if isinstance(v, str):
        return v.strip()
    return v


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp949", "euc-kr", "utf-16"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _header_index(rows: list[list]) -> int:
    """Pick the header row: the first of the top 10 rows with the most filled text cells."""
    best, best_i = -1, 0
    for i, r in enumerate(rows[:10]):
        filled = sum(1 for v in r if v not in (None, ""))
        texty = sum(1 for v in r if isinstance(v, str) and v)
        score = filled + texty
        if filled and score > best:
            best, best_i = score, i
        if filled >= 2 and texty == filled and i < 3:
            return i
    return best_i


def _trim(rows: list[list]) -> list[list]:
    rows = [list(r) for r in rows if any(v not in (None, "") for v in r)]
    if not rows:
        return rows
    width = max(max((j + 1 for j, v in enumerate(r) if v not in (None, "")), default=0) for r in rows)
    return [(r + [None] * width)[:width] for r in rows]


def sheet_names(path: Path) -> list[str]:
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        wb = _open_wb(path)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()
    return [path.stem]


def _open_wb(path: Path):
    try:
        import openpyxl  # noqa: PLC0415
    except ImportError as e:  # pragma: no cover - depends on install
        raise SourceError("Reading .xlsx needs openpyxl: pip install openpyxl") from e
    return openpyxl.load_workbook(path, read_only=True, data_only=True)


def _xlsx_rows(path: Path, sheet: str | int | None, limit: int) -> tuple[str, list[list]]:
    wb = _open_wb(path)
    try:
        names = wb.sheetnames
        if sheet is None or sheet == "":
            name = names[0]
        elif isinstance(sheet, int) or (isinstance(sheet, str) and sheet.isdigit() and sheet not in names):
            idx = int(sheet)
            idx = idx - 1 if idx >= 1 else idx  # 1-based is what humans say; 0 also works
            if not 0 <= idx < len(names):
                raise SourceError(f"sheet index {sheet} out of range; sheets: {names}")
            name = names[idx]
        elif sheet in names:
            name = str(sheet)
        else:
            close = difflib.get_close_matches(str(sheet), names, n=1, cutoff=0.6)
            low = {n.lower().strip(): n for n in names}
            name = low.get(str(sheet).lower().strip()) or (close[0] if close else None)
            if name is None:
                raise SourceError(f"sheet '{sheet}' not found; sheets: {names}")
        ws = wb[name]
        rows = []
        for i, r in enumerate(ws.iter_rows(values_only=True)):
            if i >= limit:
                break
            rows.append([_cell(v) for v in r])
        return name, rows
    finally:
        wb.close()


def read_table(source: str, sheet: str | int | None = None, header_row: int | None = None,
               limit: int = MAX_SCAN_ROWS) -> dict:
    """Return {"columns": [...], "rows": [[...]], "sheet": name, "path": str, "total_rows": n}."""
    path = resolve_path(source)
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        name, rows = _xlsx_rows(path, sheet, limit + 12)
    elif ext in (".csv", ".tsv", ".txt"):
        text = _read_text(path)
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;|")
        except csv.Error:
            dialect = csv.excel_tab if ext == ".tsv" else csv.excel
        rows = [[_cell(_num(v)) for v in r] for r in csv.reader(io.StringIO(text), dialect)]
        name = path.stem
    elif ext == ".json":
        data = json.loads(_read_text(path))
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [data])
        keys: list[str] = []
        for r in data:
            if isinstance(r, dict):
                keys += [k for k in r if k not in keys]
        rows = [keys] + [[r.get(k) if isinstance(r, dict) else None for k in keys] for r in data]
        name = path.stem
    elif ext == ".xls":
        raise SourceError("legacy .xls is not supported; save the file as .xlsx (or CSV) and retry")
    else:
        raise SourceError(f"unsupported file type '{ext}' (use .xlsx, .csv, .tsv or .json)")
    rows = _trim(rows)
    if not rows:
        return {"columns": [], "rows": [], "sheet": name, "path": str(path), "total_rows": 0}
    h = (header_row - 1) if header_row and header_row >= 1 else _header_index(rows)
    header = rows[h]
    cols, seen = [], {}
    for j, c in enumerate(header):
        lab = str(c).strip() if c not in (None, "") else f"열{j + 1}"
        if lab in seen:
            seen[lab] += 1
            lab = f"{lab}_{seen[lab]}"
        else:
            seen[lab] = 1
        cols.append(lab)
    body = rows[h + 1:]
    return {"columns": cols, "rows": body[:limit], "sheet": name, "path": str(path), "total_rows": len(body)}


def _num(v: str) -> Any:
    s = v.strip()
    if re.fullmatch(r"-?\d{1,15}", s) and not (len(s) > 1 and s.startswith("0")):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


def select_rows(tbl: dict, columns: list[str] | None = None, where: dict | None = None,
                sort_by: str | None = None, descending: bool = False, max_rows: int = 200) -> tuple[list, list, list]:
    """Filter/select/sort a read_table() result. Returns (columns, rows, notes)."""
    notes: list[str] = []
    cols = tbl["columns"]
    rows = tbl["rows"]

    def col_index(name: str) -> int | None:
        if name in cols:
            return cols.index(name)
        low = {c.lower().replace(" ", ""): i for i, c in enumerate(cols)}
        k = str(name).lower().replace(" ", "")
        if k in low:
            return low[k]
        close = difflib.get_close_matches(str(name), cols, n=1, cutoff=0.75)
        return cols.index(close[0]) if close else None

    if where:
        for k, v in where.items():
            i = col_index(k)
            if i is None:
                notes.append(f"filter column '{k}' not found; ignored")
                continue
            wanted = {str(x).strip() for x in (v if isinstance(v, list) else [v])}
            rows = [r for r in rows if str(r[i] if r[i] is not None else "").strip() in wanted]
    if sort_by:
        i = col_index(sort_by)
        if i is None:
            notes.append(f"sort column '{sort_by}' not found; ignored")
        else:
            rows = sorted(rows, key=lambda r: (r[i] is None, r[i] if isinstance(r[i], (int, float)) else str(r[i] or "")),
                          reverse=descending)
    if columns:
        idx = []
        for c in columns:
            i = col_index(c)
            if i is None:
                notes.append(f"column '{c}' not found (available: {', '.join(cols[:30])})")
            else:
                idx.append(i)
        if idx:
            cols = [cols[i] for i in idx]
            rows = [[r[i] for i in idx] for r in rows]
    total = len(rows)
    if total > max_rows:
        notes.append(f"showing first {max_rows} of {total} rows")
        rows = rows[:max_rows]
    return cols, rows, notes


# --------------------------------------------------------------------------- profiling


def _norm(name: str) -> str:
    return re.sub(r"[\s_\-./()\[\]]+", "", str(name)).lower()


_KEYISH = re.compile(r"(id|code|key|no|num|번호|코드|아이디|키|사번|계정|번)$", re.I)
_SEQISH = re.compile(r"^(no|순번|번호|seq|index|idx|row|#|연번)$", re.I)


def _ctype(values: list) -> str:
    vals = [v for v in values if v not in (None, "")]
    if not vals:
        return "빈 컬럼"
    n = len(vals)
    ints = sum(isinstance(v, int) and not isinstance(v, bool) for v in vals)
    nums = sum(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals)
    dates = sum(isinstance(v, str) and bool(re.match(r"^\d{4}-\d{2}-\d{2}", v)) for v in vals)
    if dates / n >= 0.8:
        return "날짜"
    if ints / n >= 0.9:
        return "정수"
    if nums / n >= 0.9:
        return "숫자"
    return "텍스트"


def profile_columns(tbl: dict) -> list[dict]:
    out = []
    n = len(tbl["rows"])
    for j, c in enumerate(tbl["columns"]):
        vals = [r[j] for r in tbl["rows"]]
        filled = [v for v in vals if v not in (None, "")]
        keys = {str(v) for v in filled}
        samples: list[str] = []
        for v in filled:
            s = str(v)
            if s not in samples:
                samples.append(s if len(s) <= 24 else s[:23] + "…")
            if len(samples) >= 3:
                break
        out.append({
            "name": c,
            "type": _ctype(vals),
            "filled": len(filled),
            "fill_rate": round(len(filled) / n * 100, 1) if n else 0.0,
            "distinct": len(keys),
            "unique": bool(filled) and len(keys) == len(filled),
            "samples": samples,
            "_values": keys,
        })
    return out


def profile_workbook(source: str, sheets: list[str] | None = None, max_rows: int = 5000) -> dict:
    """Sheets, columns and candidate relationships (join keys) across sheets."""
    path = resolve_path(source)
    names = sheet_names(path) if path.suffix.lower() in (".xlsx", ".xlsm") else [None]
    if sheets:
        names = [s for s in names if s in sheets] or names
    out_sheets = []
    for nm in names:
        try:
            tbl = read_table(str(path), nm, limit=max_rows)
        except SourceError as e:
            out_sheets.append({"name": nm, "error": str(e), "columns": [], "rows": 0})
            continue
        cols = profile_columns(tbl)
        out_sheets.append({"name": tbl["sheet"], "rows": tbl["total_rows"], "columns": cols,
                           "truncated": tbl["total_rows"] > max_rows})
    relations = _find_relations(out_sheets)
    common = _common_columns(out_sheets)
    for s in out_sheets:  # pick a primary-key guess per sheet
        pk = next((c["name"] for c in s["columns"] if c["unique"] and c["fill_rate"] == 100 and
                   (_KEYISH.search(c["name"]) or c["type"] in ("텍스트", "정수")) and not _SEQISH.match(c["name"])),
                  None)
        s["key_guess"] = pk
    return {"path": str(path), "sheets": out_sheets, "relations": relations, "common_columns": common}


def _common_columns(sheets: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for s in sheets:
        for c in s["columns"]:
            k = _norm(c["name"])
            if not k:
                continue
            e = seen.setdefault(k, {"name": c["name"], "sheets": []})
            if s["name"] not in e["sheets"]:
                e["sheets"].append(s["name"])
    return [e for e in seen.values() if len(e["sheets"]) >= 2]


def _find_relations(sheets: list[dict]) -> list[dict]:
    cands = []
    for s in sheets:
        for c in s["columns"]:
            vals = c.get("_values") or set()
            if c["distinct"] < 3 or c["type"] in ("빈 컬럼", "날짜"):
                continue
            if c["type"] == "숫자":
                continue
            keyish = bool(_KEYISH.search(c["name"])) or c["unique"]
            if _SEQISH.match(c["name"]):
                continue
            cands.append((s["name"], c, vals, keyish))
    rels = []
    for i in range(len(cands)):
        for j in range(i + 1, len(cands)):
            sa, ca, va, ka = cands[i]
            sb, cb, vb, kb = cands[j]
            if sa == sb or not (ka or kb):
                continue
            name_eq = _norm(ca["name"]) == _norm(cb["name"])
            name_sim = name_eq or difflib.SequenceMatcher(None, _norm(ca["name"]), _norm(cb["name"])).ratio() >= 0.85
            inter = len(va & vb)
            if not inter and not name_eq:
                continue
            contain = inter / min(len(va), len(vb)) if va and vb else 0.0
            if contain < 0.5 and not (name_sim and contain >= 0.1):
                continue
            # direction: unique side is the "one" side
            if ca["unique"] and not cb["unique"]:
                frm, to, card = (sa, ca), (sb, cb), "1:N"
            elif cb["unique"] and not ca["unique"]:
                frm, to, card = (sb, cb), (sa, ca), "1:N"
            elif ca["unique"] and cb["unique"]:
                frm, to, card = (sa, ca), (sb, cb), "1:1"
            else:
                frm, to, card = (sa, ca), (sb, cb), "N:M"
            conf = min(1.0, contain * (1.0 if name_sim else 0.8) + (0.15 if name_eq else 0))
            rels.append({"from_sheet": frm[0], "from_col": frm[1]["name"], "to_sheet": to[0], "to_col": to[1]["name"],
                         "overlap": round(contain * 100, 1), "name_match": name_eq, "cardinality": card,
                         "confidence": "높음" if conf >= 0.8 else ("중간" if conf >= 0.5 else "낮음"),
                         "_score": conf})
    rels.sort(key=lambda r: -r["_score"])
    # keep the best relation per sheet pair+column pair, cap the list
    out, seen = [], set()
    for r in rels:
        k = (r["from_sheet"], r["from_col"], r["to_sheet"], r["to_col"])
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    for r in out:
        r.pop("_score", None)
    return out[:40]


def strip_private(profile: dict) -> dict:
    """Drop internal value sets before returning JSON to the model."""
    out = dict(profile)
    out["sheets"] = [{**s, "columns": [{k: v for k, v in c.items() if not k.startswith("_")} for c in s["columns"]]}
                     for s in profile["sheets"]]
    return out
