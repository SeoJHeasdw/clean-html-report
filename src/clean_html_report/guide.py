"""Guide text served by the `report_guide` tool (and embedded, compressed, in tool descriptions)."""

from __future__ import annotations

from .themes import TEMPLATES

BLOCKS_SHORT = """\
Block types (each block is a JSON object with "type"):
- heading     {"type":"heading","text":"참조 무결성","lead":"주문 10건이 고객마스터에 없어 적재에 실패합니다.","level":1}
              level 1=section, 2=subsection; lead = one sentence stating what the section shows
- markdown    {"type":"markdown","text":"**bold**, lists, `code`, | tables |"}
- kpi         {"type":"kpi","items":[{"label":"매출","value":"12.4억","delta":"+8%","delta_label":"전월 대비","trend":[3,4,5,7]}]}
- chart       {"type":"chart","chart_type":"bar|hbar|stacked|line|area|donut|segment","title":"..","labels":["1월","2월"],"series":[{"name":"매출","data":[10,12]}],"unit":"억"}
- table       {"type":"table","columns":["항목","상태"],"rows":[["API","완료"],["DB","지연"]]}   or {"type":"table","source":"C:/data/a.xlsx","sheet":"고객","columns":["ID","이름"],"where":{"상태":"활성"},"max_rows":50}
- callout     {"type":"callout","variant":"info|success|warning|danger|note","title":"..","text":".."}
- checklist   {"type":"checklist","items":[{"text":"..","done":true,"owner":"..","due":".."}]}
- timeline    {"type":"timeline","items":[{"time":"09:12","title":"..","text":"..","status":"완료"}]}
- progress    {"type":"progress","items":[{"label":"이관","value":72},{"label":"테스트","value":18,"max":40}]}
- cards       {"type":"cards","items":[{"title":"..","text":"..","tag":"..","status":"위험"}]}
- code        {"type":"code","language":"sql","code":"SELECT 1"}
- diff        {"type":"diff","left_path":"old/a.py","right_path":"new/a.py"}  or "left":"<code>","right":"<code>"
- compare     {"type":"compare","left":{"title":"A시트","items":["고객ID","이름"]},"right":{"title":"B시트","items":["고객_ID","성명"]}}
              or left/right {"source":"a.xlsx","sheet":"고객"} (compares column lists) or "rows":[{"item":"..","left":"..","right":".."}]
- relations   {"type":"relations","nodes":[{"id":"고객","fields":["고객ID"]}],"edges":[{"from":"고객.고객ID","to":"주문.고객ID","label":"1:N"}]}
- decision    {"type":"decision","question":"..?","options":[{"name":"A안","pros":[".."],"cons":[".."],"cost":"..","recommended":true}],"deadline":"..","approver":".."}
- questions   {"type":"questions","items":[{"question":"..?","context":"..","to":"..","priority":"high"}]}
- excel_profile {"type":"excel_profile","source":"C:/data/book.xlsx"}  -> sheet overview, relation diagram, column lists (computed)
- quote, image {"src":"path.png"}, divider
Optional on any block: "width":"half"|"third"|"two-thirds" to place blocks side by side."""

OVERVIEW = """\
clean-html-report renders a polished, single-file HTML report. You provide CONTENT as JSON blocks
(or Markdown); the server does all layout, typography, charts and colors. Never write HTML/CSS.

Workflow
1. Choose a template (see below).
2. Call render_report(title, blocks, template, ...)  — or render_markdown_report(markdown, ...).
3. Tell the user the returned file path. Do NOT re-render unless something was DROPPED or the user asks.

Good reports
- Answer first. `headline` = the conclusion in one or two sentences (what to decide / what is true),
  shown large on the cover. `summary` = 3–5 findings with numbers. Then the evidence.
- Structure with heading blocks (level 1 = section). TOC and numbering are automatic.
- Give each heading a `lead`: a full sentence with the section's conclusion, e.g.
  text "PoC 결과", lead "복합 질의 정답률은 61% → 83%로 올랐지만 비용은 2.8배가 됐습니다."
  A topic ("결과 분석") is not a lead; a claim the reader could disagree with is.
- Captions say what to notice ("5주차는 이틀치입니다"), not what the chart is.
- Put numbers in kpi / chart / table blocks instead of prose. 3–6 KPIs is ideal.
- Status words in table cells (완료, 진행중, 지연, 실패, 정상, 위험, OK, FAIL, Done...) become colored badges.
- Files: pass PATHS and let the server read them — diff.left_path/right_path, table.source,
  compare.left.source, excel_profile.source. Never paste long file contents into the call.
- Use Windows paths with forward slashes ("C:/work/a.xlsx") or escaped backslashes ("C:\\\\work\\\\a.xlsx").

Templates
""" + "\n".join(f"- {k}: {v['ko']}  (추천: {v['best_for']})" for k, v in TEMPLATES.items())

CHARTS = """\
chart block
  chart_type: bar (compare categories) | hbar (rankings, long labels) | stacked (composition per category)
              | line (trend) | area (single trend) | donut (share, <=6 parts) | segment (share as one bar)
  labels: ["1월","2월","3월"]                         x-axis categories
  series: [{"name":"서울","data":[10,12,15]}, ...]    one object per series, numbers only (max 8)
  unit: "%" | "ms" | "건" | "억원"                     shown in header; short units are appended to values
  optional: title, subtitle, caption, highlight:["3월"] (emphasise one bar), sort:"desc" (hbar),
            reference:{"value":99.9,"label":"SLA"} (target line), height (px), width:"half"
Also accepted: {"data":{"A":1,"B":2}}, Chart.js style {"labels":[..],"datasets":[{"label":..,"data":[..]}]},
records {"data":[{"month":"1월","서울":3,"부산":4}]}.
Tips: one series -> no legend needed; >6 donut parts fold into "기타"; never mix two units in one chart."""

MARKDOWN = """\
render_markdown_report(markdown) accepts normal Markdown plus:
- First "# Title" line becomes the report title; the next short line becomes the subtitle.
- "## Section" / "### Subsection" become numbered sections with a TOC.
- Front matter: ---\\ntemplate: dashboard\\nauthor: 홍길동\\nheadline: 결론 한 문장\\n---
- GitHub alerts become callouts:  > [!NOTE] / > [!TIP] / > [!WARNING] / > [!CAUTION]
- Fenced JSON blocks named after a block type become components:
  ```kpi
  [{"label":"처리 건수","value":"1,284","delta":"+12%"}]
  ```
  ```chart
  {"chart_type":"line","labels":["1월","2월"],"series":[{"name":"응답시간","data":[120,95]}],"unit":"ms"}
  ```
  ```compare
  {"left":{"title":"AS-IS","items":["a","b"]},"right":{"title":"TO-BE","items":["a","c"]}}
  ```
  Works for: kpi, chart, table, timeline, callout, checklist, progress, cards, diff, compare,
  relations, decision, questions, excel_profile.
- Markdown tables with status words get badges automatically."""

EXCEL = """\
Excel / CSV workflow (the server reads the files; you never copy cells by hand)
1. analyze_excel(path)                 -> sheets, columns, types, fill rates, key guesses, relation candidates
2. read_table(path, sheet, columns, where, max_rows) -> exact rows when you need values to reason about
3. Build the report:
   - {"type":"excel_profile","source":path}                          overview + relation diagram + column lists
   - {"type":"relations", ...}                                       your own curated relationship diagram
   - {"type":"compare","left":{"source":path,"sheet":"A"},"right":{"source":path,"sheet":"B"}}
                                                                     column-list comparison (match / similar / only-in)
   - {"type":"compare","left":{"source":p,"sheet":"A","column":"고객ID","values":true}, "right":{...}}
                                                                     compare the VALUES of one column (e.g. missing IDs)
   - {"type":"table","source":path,"sheet":"고객","columns":[..],"where":{"등급":"VIP"},"max_rows":50}
                                                                     extraction table
4. Add your interpretation in summary / markdown / callout / decision / questions blocks."""

CODE = """\
Code comparison
- {"type":"diff","left_path":"legacy/Order.java","right_path":"new/Order.java","language":"java"}
  The server diffs the files (side-by-side, changed words highlighted, unchanged runs collapsed).
- Inline text also works: {"type":"diff","left":"...","right":"...","left_title":"AS-IS","right_title":"TO-BE"}
- A unified diff (git diff output) works: {"type":"diff","diff":"--- a/x\\n+++ b/x\\n@@ ..."}
- "mode":"unified" for a single column; "full":true to show every line.
- Pair it with a compare block (function/endpoint lists), a questions block (open points) and a decision block."""

EXAMPLE = """\
Minimal render_report call:
{
  "title": "2026년 3분기 데이터 이관 점검",
  "template": "corporate",
  "headline": "이관은 가능합니다. 누락 컬럼 3개의 기본값과 이관 방식만 10/15까지 정하면 됩니다.",
  "summary": ["고객 시트와 주문 시트는 고객ID로 1:N 연결", "컬럼 42개 중 37개 일치, 3개 누락", "이관 방식 결정 필요"],
  "blocks": [
    {"type": "heading", "text": "현황", "lead": "컬럼 88%가 그대로 맞고, 남은 3개는 원천 데이터가 없습니다.", "level": 1},
    {"type": "kpi", "items": [
      {"label": "대상 시트", "value": 6}, {"label": "컬럼 일치율", "value": "88%", "delta": "+5%p"},
      {"label": "누락 컬럼", "value": 3, "good": "down"}]},
    {"type": "chart", "chart_type": "bar", "title": "시트별 행 수", "labels": ["고객", "주문", "상품"],
     "series": [{"name": "행 수", "data": [1200, 8400, 310]}], "width": "half"},
    {"type": "table", "title": "이슈", "columns": ["항목", "상태", "담당"],
     "rows": [["코드 매핑", "완료", "김"], ["날짜 포맷", "진행중", "이"]], "width": "half"},
    {"type": "heading", "text": "결정 요청", "lead": "무중단이 필요하면 단계 이관뿐입니다.", "level": 1},
    {"type": "decision", "question": "이관 방식을 결정해 주세요", "options": [
      {"name": "일괄 이관", "pros": ["단순"], "cons": ["다운타임 4h"]},
      {"name": "단계 이관", "pros": ["무중단"], "cons": ["2주 추가"], "recommended": true}],
      "deadline": "10/15", "approver": "PM"}
  ]
}"""

TOPICS = {
    "overview": OVERVIEW,
    "blocks": BLOCKS_SHORT,
    "charts": CHARTS,
    "markdown": MARKDOWN,
    "excel": EXCEL,
    "code": CODE,
    "example": EXAMPLE,
    "templates": "\n".join(f"{k}: {v['ko']} — {v['en']}. 추천: {v['best_for']}" for k, v in TEMPLATES.items()),
}


def guide(topic: str | None = None) -> str:
    t = (topic or "overview").strip().lower()
    if t in ("all", "*", "full"):
        return "\n\n".join(f"## {k}\n{v}" for k, v in TOPICS.items())
    if t not in TOPICS:
        t = next((k for k in TOPICS if k in t or t in k), "overview")
    body = TOPICS[t]
    if t == "overview":
        body += "\n\n" + BLOCKS_SHORT + "\n\nMore: report_guide(topic) with topic = " + ", ".join(TOPICS)
    return body
