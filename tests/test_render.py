"""Rendering: every template renders, output is self-contained and escaped."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from clean_html_report.mdingest import markdown_to_blocks
from clean_html_report.render import build
from clean_html_report.themes import TEMPLATES

PAYLOAD = {
    "title": "테스트 <script>alert(1)</script>",
    "summary": ["하나", "둘"],
    "blocks": [
        {"type": "heading", "text": "섹션 A"},
        {"type": "kpi", "items": [{"label": "a", "value": 1, "delta": "+1%", "trend": [1, 2, 3]}]},
        {"type": "chart", "chart_type": "bar", "labels": ["x", "y"], "series": [{"name": "s", "data": [1, 2]}]},
        {"type": "chart", "chart_type": "line", "labels": ["x", "y", "z"], "series": [{"name": "s", "data": [1, 2, 3]},
                                                                                       {"name": "t", "data": [2, 1, 0]}]},
        {"type": "chart", "chart_type": "donut", "labels": ["x", "y"], "values": [1, 3]},
        {"type": "chart", "chart_type": "hbar", "labels": ["x", "y"], "values": [5, 3]},
        {"type": "chart", "chart_type": "stacked", "labels": ["x"], "series": [{"name": "a", "data": [1]},
                                                                             {"name": "b", "data": [2]}]},
        {"type": "chart", "chart_type": "segment", "labels": ["x", "y"], "values": [1, 3]},
        {"type": "heading", "text": "섹션 B"},
        {"type": "table", "columns": ["a", "상태"], "rows": [["<b>x</b>", "완료"]]},
        {"type": "heading", "text": "섹션 C"},
        {"type": "markdown", "text": "[link](javascript:alert(1)) and <img src=x onerror=alert(1)>"},
    ],
}


@pytest.mark.parametrize("template", list(TEMPLATES))
@pytest.mark.parametrize("mode", ["light", "dark"])
def test_each_template_renders(template: str, mode: str) -> None:
    res = build(PAYLOAD, {"template": template, "color_mode": mode})
    html = Path(res["path"]).read_text(encoding="utf-8")
    # the embedded JSON source is inert (<script type="application/json">); check the rendered page only
    html = re.sub(r'<script type="application/json" id="report-source">.*?</script>', "", html, flags=re.S)
    assert "\\u003c" not in html
    assert f'data-template="{template}"' in html and f'data-theme="{mode}"' in html
    assert not res["notes"]["dropped"]
    # self-contained: no external fetches
    assert not re.search(r'<(script|link|img)[^>]+(src|href)="https?://', html)
    # escaped user content
    assert "<script>alert(1)</script>" not in html
    assert "<b>x</b>" not in html
    assert 'href="javascript:' not in html
    assert "<img src=x" not in html


def test_markdown_ingest_components() -> None:
    md = """---
template: dashboard
author: 홍길동
---
# 제목
부제입니다

## 지표
```kpi
[{"label": "건수", "value": 3}]
```
```chart
{"type": "line", "labels": ["a", "b"], "series": [{"name": "s", "data": [1, 2]}]}
```
> [!TIP] 팁 제목
> 내용

```python
print("hi")
```
```chart
{broken json
```
"""
    meta, blocks = markdown_to_blocks(md)
    assert meta["title"] == "제목" and meta["subtitle"] == "부제입니다" and meta["template"] == "dashboard"
    types = [b["type"] for b in blocks]
    assert types == ["heading", "kpi", "chart", "callout", "code", "code"]
    assert blocks[2]["chart_type"] == "line"
    assert blocks[3]["variant"] == "success" and blocks[3]["title"] == "팁 제목"
    assert "could not parse" in blocks[5]["caption"]


def test_filename_and_dir(tmp_path: Path) -> None:
    res = build({"title": "a/b:c?", "blocks": []}, filename="sub/my report")
    assert res["path"].endswith("my_report.html") and Path(res["path"]).is_file()
    res2 = build({"title": "a/b:c?", "blocks": []})
    assert Path(res2["path"]).name.startswith("a_b_c")


def test_fonts_embedded_as_subsets(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("fontTools")
    from clean_html_report import fontembed

    res = build({"title": "폰트 확인", "template": "editorial", "headline": "결론 먼저",
                 "blocks": [{"type": "heading", "text": "섹션", "lead": "리드 문장"},
                            {"type": "code", "code": "x = 1"}]})
    html = Path(res["path"]).read_text(encoding="utf-8")
    faces = re.findall(r'@font-face\{font-family:"(CHR [A-Za-z]+)";src:url\(data:font/woff;base64,', html)
    assert faces == ["CHR Sans", "CHR Serif", "CHR Mono"]  # editorial adds the serif
    assert '<p class="rh-headline">결론 먼저</p>' in html and '<p class="sec-lead">리드 문장</p>' in html
    assert "/*@@clean-report-fonts@@*/" not in html
    # the subset only carries what the page uses: far smaller than the full Hangul set
    assert len(html) < 900_000
    assert "폰" in fontembed.visible_text(html)

    monkeypatch.setenv("CLEAN_REPORT_EMBED_FONTS", "0")
    html = Path(build({"title": "끔", "template": "minimal"})["path"]).read_text(encoding="utf-8")
    assert "@font-face" not in html and "/*@@clean-report-fonts@@*/" not in html
