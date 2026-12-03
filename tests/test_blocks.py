"""Use-case blocks: diff, compare, relations, decision, questions, excel."""

from __future__ import annotations

from pathlib import Path

from clean_html_report.datasource import profile_workbook, read_table
from clean_html_report.diffview import build_diff
from clean_html_report.normalize import normalize_report
from clean_html_report.render import build


def blocks(*bs, **top):
    report, notes = normalize_report({"title": "t", "blocks": list(bs), **top})
    return report["blocks"], notes


def test_diff_from_text_and_files(tmp_path: Path) -> None:
    d = build_diff("a\nb\nc\n", "a\nB\nc\nd\n")
    kinds = [r["k"] for r in d["rows"]]
    assert kinds == ["eq", "chg", "eq", "add"] and d["added"] == 2 and d["removed"] == 1
    (tmp_path / "x.sql").write_text("select 1;\n", encoding="cp949")
    (tmp_path / "y.sql").write_text("select 2;\n", encoding="utf-8")
    bs, notes = blocks({"type": "code_compare", "left_path": "x.sql", "right_path": "y.sql"})
    assert bs[0]["type"] == "diff" and bs[0]["left_title"] == "x.sql" and not notes.dropped


def test_diff_collapses_context() -> None:
    a = "\n".join(f"line{i}" for i in range(50))
    b = a.replace("line25", "LINE25")
    d = build_diff(a, b, context=2)
    assert [r["k"] for r in d["rows"]].count("skip") == 2
    assert len(d["rows"]) == 2 + 2 + 1 + 2


def test_unified_diff_input() -> None:
    patch = "--- a/f.py\n+++ b/f.py\n@@ -1,3 +1,3 @@\n a\n-b\n+B\n c\n"
    d = build_diff(None, None, unified=patch)
    assert d["left_name"] == "a/f.py" and [r["k"] for r in d["rows"]] == ["eq", "chg", "eq"]


def test_compare_sets() -> None:
    bs, _ = blocks({"type": "compare",
                    "left": {"title": "A", "items": ["고객ID", "이름", "전화번호", {"name": "등급", "type": "text"}]},
                    "right": {"title": "B", "items": ["고객_ID", "이름", {"name": "등급", "type": "int"}, "이메일"]}})
    b = bs[0]
    st = {(r["left"], r["right"]): r["status"] for r in b["rows"]}
    assert st[("이름", "이름")] == "same"
    assert st[("고객ID", "고객_ID")] == "similar"
    assert st[("등급", "등급")] == "diff"
    assert st[("전화번호", None)] == "only_left"
    assert st[(None, "이메일")] == "only_right"
    assert b["labels"]["only_left"] == "A에만"


def test_compare_rows_auto_status() -> None:
    bs, _ = blocks({"type": "mapping", "rows": [
        {"item": "고객ID", "asis": "CUST_ID", "tobe": "CUST_ID"},
        {"item": "이름", "asis": "NM", "tobe": "CUST_NM"},
        ["전화", "TEL", None]]})
    assert [r["status"] for r in bs[0]["rows"]] == ["same", "diff", "only_left"]


def test_compare_from_workbook_columns(workbook: Path) -> None:
    bs, notes = blocks({"type": "compare", "left": {"source": str(workbook), "sheet": "고객"},
                        "right": {"source": str(workbook), "sheet": "주문"}})
    b = bs[0]
    assert b["left_title"] == "고객" and any(r["status"] == "same" and r["left"] == "고객ID" for r in b["rows"])


def test_relations_endpoints_and_auto_nodes() -> None:
    bs, _ = blocks({"type": "erd", "edges": ["고객.고객ID -> 주문.고객ID : 1:N",
                                             {"from": "상품", "to": "주문", "on": "상품코드"}]})
    b = bs[0]
    ids = {n["id"] for n in b["nodes"]}
    assert ids == {"고객", "주문", "상품"}
    order = next(n for n in b["nodes"] if n["id"] == "주문")
    assert {f["name"] for f in order["fields"]} == {"고객ID", "상품코드"}


def test_decision_and_questions() -> None:
    bs, _ = blocks(
        {"type": "decision_request", "question": "어느 안?", "options": ["A안", {"name": "B안", "pros": "빠름"}],
         "recommended": "B안"},
        {"type": "question_list", "questions": ["Q1. 기준일은?", {"q": "코드표?", "priority": "상", "to": "현업"}]})
    dec, qs = bs
    assert [o["recommended"] for o in dec["options"]] == [False, True]
    assert dec["options"][1]["pros"] == ["빠름"]
    assert qs["items"][0]["question"] == "기준일은?"
    assert qs["items"][1]["prio_tone"] == "crit"


def test_excel_profile_and_table_source(workbook: Path) -> None:
    prof = profile_workbook(str(workbook))
    names = [s["name"] for s in prof["sheets"]]
    assert names == ["고객", "주문"]
    cust = prof["sheets"][0]
    assert [c["name"] for c in cust["columns"]] == ["고객ID", "고객명", "등급"]  # title row skipped
    assert cust["key_guess"] == "고객ID"
    rel = prof["relations"][0]
    assert (rel["from_sheet"], rel["from_col"], rel["to_sheet"], rel["to_col"]) == ("고객", "고객ID", "주문", "고객ID")
    assert rel["cardinality"] == "1:N"

    tbl = read_table(str(workbook), "주문")
    assert tbl["total_rows"] == 60
    bs, notes = blocks({"type": "table", "source": str(workbook), "sheet": "주문", "columns": ["주문번호", "상태"],
                        "where": {"상태": "취소"}, "max_rows": 5})
    t = bs[0]
    assert [c["label"] for c in t["columns"]] == ["주문번호", "상태"] and len(t["rows"]) == 5
    assert any("showing first 5" in n for n in notes.fixed)

    bs, notes = blocks({"type": "excel_profile", "source": str(workbook)})
    types = [b["type"] for b in bs]
    assert types[:2] == ["kpi", "relations"] and "table" in types and not notes.dropped


def test_missing_file_is_reported_not_raised() -> None:
    bs, notes = blocks({"type": "diff", "left_path": "nope.py", "right_path": "nope2.py"},
                       {"type": "table", "source": "missing.xlsx"})
    assert notes.dropped and len(notes.dropped) >= 2


def test_full_render_contains_components(workbook: Path) -> None:
    res = build({"title": "전체", "template": "technical", "blocks": [
        {"type": "excel_profile", "source": str(workbook)},
        {"type": "diff", "left": "a\nb", "right": "a\nc"},
        {"type": "decision", "question": "q", "options": ["x", "y"]},
        {"type": "questions", "items": ["q1"]},
    ]})
    html = Path(res["path"]).read_text(encoding="utf-8")
    for needle in ('class="chart-svg rel-svg"', 'class="blk diff', 'class="blk dec', 'class="qs"',
                   'id="report-source"'):
        assert needle in html, needle
