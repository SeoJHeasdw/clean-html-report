"""The leniency layer: sloppy, model-shaped input must still produce a sensible report."""

from __future__ import annotations

from clean_html_report.jsonfix import loads_lenient
from clean_html_report.normalize import normalize_report


def norm(payload, **over):
    report, notes = normalize_report(payload, over or None)
    return report, notes


def test_lenient_json_variants() -> None:
    assert loads_lenient('```json\n{"a": 1,}\n```') == {"a": 1}
    assert loads_lenient("{'a': True, 'b': None}") == {"a": True, "b": None}
    assert loads_lenient('Here you go: [1, 2, 3] hope it helps') == [1, 2, 3]
    assert loads_lenient("{“a”: “b”}") == {"a": "b"}


def test_type_aliases_and_inference() -> None:
    r, _ = norm({"title": "t", "blocks": [
        {"type": "bar_chart", "labels": ["a", "b"], "values": [1, 2]},
        {"type": "Metrics", "items": [{"name": "x", "val": 3}]},
        {"type": "alert", "level": "danger", "message": "boom"},
        {"rows": [[1, 2]], "columns": ["a", "b"]},
        {"paragraph": "single-key block"},
        {"type": "todo", "items": ["[x] done", "[ ] open"]},
    ]})
    types = [b["type"] for b in r["blocks"]]
    assert types == ["chart", "kpi", "callout", "table", "markdown", "checklist"]
    assert r["blocks"][0]["chart_type"] == "bar"
    assert r["blocks"][2]["tone"] == "crit"
    assert [i["done"] for i in r["blocks"][5]["items"]] == [True, False]


def test_chart_shapes() -> None:
    shapes = [
        {"labels": ["1월", "2월"], "series": [{"name": "A", "data": [1, 2]}]},
        {"labels": ["1월", "2월"], "datasets": [{"label": "A", "data": ["1", "2"]}]},  # Chart.js + strings
        {"data": {"1월": 1, "2월": 2}},
        {"data": [{"month": "1월", "A": 1}, {"month": "2월", "A": 2}]},
        {"data": [["1월", 1], ["2월", 2]]},
        {"labels": ["1월", "2월"], "series": {"A": [1, 2]}},
        {"chart": {"type": "line", "labels": ["1월", "2월"], "values": [1, 2]}},
    ]
    for s in shapes:
        r, notes = norm({"title": "t", "blocks": [{"type": "chart", **s}]})
        b = r["blocks"][0]
        assert b["type"] == "chart", (s, notes.as_dict())
        assert b["labels"] == ["1월", "2월"], s
        assert b["series"][0]["data"] == [1.0, 2.0], s


def test_chart_misalignment_is_fixed_not_fatal() -> None:
    r, notes = norm({"title": "t", "blocks": [
        {"type": "chart", "chart_type": "line", "labels": ["a", "b", "c"], "series": [{"name": "s", "data": [1, "n/a"]}]}]})
    assert r["blocks"][0]["series"][0]["data"] == [1.0, None, None]
    assert notes.fixed and not notes.dropped


def test_single_bar_becomes_kpi_and_bad_chart_is_dropped() -> None:
    r, notes = norm({"title": "t", "blocks": [
        {"type": "chart", "title": "합계", "labels": ["전체"], "values": [42]},
        {"type": "chart", "title": "empty"},
    ]})
    assert [b["type"] for b in r["blocks"]] == ["kpi"]
    assert len(notes.dropped) == 1


def test_sections_and_headings() -> None:
    r, _ = norm({"report_title": "보고서", "sections": [
        {"title": "개요", "content": "본문 **강조**"},
        {"title": "상세", "blocks": [{"type": "markdown", "text": "## 내부 제목\n내용"}],
         "subsections": [{"title": "하위", "text": "x"}]},
    ]})
    hs = [(b["text"], b["level"], b["num"]) for b in r["blocks"] if b["type"] == "heading"]
    assert hs[0] == ("개요", 1, "1")
    assert ("상세", 1, "2") in hs
    assert any(t == "내부 제목" and lvl == 2 for t, lvl, _ in hs)
    assert r["title"] == "보고서"
    assert r["toc_mode"] == "none"  # two sections: a contents list would only repeat the headings


def test_inline_toc_threshold_and_lead() -> None:
    six = [{"type": "heading", "text": f"절 {i}"} for i in range(6)]
    assert norm({"title": "t", "blocks": six})[0]["toc_mode"] == "inline"
    assert norm({"title": "t", "blocks": six[:5]})[0]["toc_mode"] == "none"
    assert norm({"title": "t", "toc": True, "blocks": six[:3]})[0]["toc_mode"] == "inline"
    r, _ = norm({"title": "t", "key_message": "결론부터", "blocks": [
        {"type": "heading", "text": "A", "takeaway": "A는 끝났습니다"},
        {"type": "heading", "text": "B", "summary": "B"}]})
    assert r["headline"] == "결론부터"
    assert r["blocks"][0]["lead"] == "A는 끝났습니다"
    assert not r["blocks"][1].get("lead")  # same as the heading text


def test_heading_levels_shift_up() -> None:
    r, _ = norm({"title": "t", "blocks": [{"type": "h2", "text": "A"}, {"type": "h3", "text": "B"}]})
    assert [b["level"] for b in r["blocks"]] == [1, 2]


def test_table_records_and_header_row() -> None:
    r, _ = norm({"title": "t", "blocks": [
        {"type": "table", "rows": [{"이름": "a", "값": 1}, {"이름": "b", "값": 2, "비고": "x"}]},
        {"type": "table", "rows": [["이름", "값"], ["a", 1]]},
    ]})
    t1, t2 = r["blocks"]
    assert [c["label"] for c in t1["columns"]] == ["이름", "값", "비고"]
    assert [c["label"] for c in t2["columns"]] == ["이름", "값"] and len(t2["rows"]) == 1


def test_orphan_half_width_is_promoted() -> None:
    r, _ = norm({"title": "t", "template": "dashboard", "blocks": [
        {"type": "chart", "labels": ["a", "b"], "values": [1, 2]},
        {"type": "chart", "labels": ["a", "b"], "values": [1, 2]},
        {"type": "chart", "labels": ["a", "b"], "values": [1, 2]},
        {"type": "markdown", "text": "x"},
    ]})
    assert [b["width"] for b in r["blocks"]] == ["half", "half", "full", "full"]


def test_template_alias_and_accent() -> None:
    r, notes = norm({"title": "t", "blocks": [], "template": "Incident", "accent_color": "teal"})
    assert r["template"] == "technical" and r["accent"] == "#0f766e"
    r, notes = norm({"title": "t", "blocks": [], "template": "unknown-thing", "accent": "not-a-color"})
    assert r["template"] == "corporate" and len(notes.fixed) == 2


def test_kpi_delta_direction_and_good_down() -> None:
    r, _ = norm({"title": "t", "blocks": [{"type": "kpi", "items": [
        {"label": "오류율", "value": "0.4%", "delta": "-0.1%p", "good": "down"},
        {"label": "매출", "value": 10, "delta": -3},
        {"label": "건수", "value": 5, "trend": "+2"}]}]})
    a, b, c = r["blocks"][0]["items"]
    assert (a["delta_dir"], a["delta_tone"]) == ("down", "good")
    assert (b["delta_dir"], b["delta_tone"], b["delta"]) == ("down", "crit", "-3")
    assert c["delta"] == "+2"


def test_blocks_as_markdown_string() -> None:
    r, notes = norm({"title": "t", "blocks": "## 제목\n본문\n\n> [!WARNING]\n> 조심"})
    assert [b["type"] for b in r["blocks"]] == ["heading", "markdown", "callout"]
