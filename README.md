# clean-html-report

opencode 같은 에이전트가 **내용(JSON 블록 또는 Markdown)만 넘기면**, 디자인이 끝난 **단일 HTML 보고서 파일**을 만들어 주는 로컬 MCP 서버입니다.

중형 모델(예: nemotron 계열)은 도구 호출 JSON은 안정적으로 만들지만, HTML/CSS를 직접 짜면 결과물이 투박해집니다. 그래서 역할을 나눴습니다.

| 모델이 하는 일 | 서버가 하는 일 |
|---|---|
| 결론, 요약, 섹션, 표·차트에 들어갈 숫자를 JSON으로 작성 | 레이아웃, 타이포그래피, SVG 차트, 상태 배지, 코드 diff, 관계도, 폰트 임베딩 |
| 엑셀·코드 **파일 경로**만 전달 | 파일을 직접 읽어 프로파일링, 비교, 표 추출 |

- **오프라인 단일 파일**: CDN, 외부 스크립트, 웹폰트 요청이 없습니다. 메일 첨부나 사내망 공유에도 그대로 열립니다.
- **어느 PC에서나 같은 모양**: 보고서에 실제로 쓰인 글자만 잘라낸 폰트(Pretendard, Hahmlet, JetBrains Mono)를 파일에 넣습니다. 보고서 1개당 약 200~470KB입니다. 폰트가 없는 Windows PC에서도 맑은 고딕으로 바뀌지 않습니다.
- **관대한 입력 처리**: 깨진 JSON(따옴표, 끝 쉼표, 주석), 필드 이름 변형(`chart_type`/`kind`/`type`, `rows`/`data`/`records`…), 문자열로 넘어온 배열을 자동으로 고칩니다. 고친 내용과 버린 내용은 결과 메시지로 알려 줍니다.
- **인쇄·PDF**: A4 인쇄 스타일이 들어 있습니다. 브라우저에서 인쇄하거나 PDF로 저장하면 됩니다.

---

## 템플릿 갤러리

> 이미지는 `examples/`의 예제를 그대로 렌더링한 첫 화면(1280×900)입니다. 이미지를 누르면 전체 페이지를 볼 수 있습니다.
> 다시 만들기: `python scripts/build_examples.py --shots`

### corporate: 검토·결재 보고서 (기본)
결론(핵심 메시지)과 요약을 맨 앞에 둡니다. 섹션은 굵은 구분선으로 열고, 표와 차트는 카드 없이 선으로만 나눕니다. 박스로 감싸는 것은 의사결정 요청뿐입니다.
예제: 엑셀 이관 사전 점검(시트 연관관계, 참조 무결성, AS-IS/TO-BE 컬럼 대조, 이관 방식 결정 요청)

[![corporate](docs/screenshots/01_corporate_excel_migration.png)](docs/screenshots/01_corporate_excel_migration-full.png)

### dashboard: 운영 대시보드 (라이트/다크)
회색 바탕 위에 1px 테두리 패널을 2~3열로 배치하고, 그림자는 쓰지 않습니다. 같은 줄의 패널은 높이를 맞추고, 섹션 제목을 작게 해서 숫자가 먼저 보이게 했습니다.

[![dashboard](docs/screenshots/02_dashboard_rag_ops.png)](docs/screenshots/02_dashboard_rag_ops-full.png)
[![dashboard dark](docs/screenshots/02_dashboard_rag_ops-dark.png)](docs/screenshots/02_dashboard_rag_ops-dark-full.png)

### technical: 코드 대조·기술 검토·장애 보고
네이비 블루프린트 헤더를 쓰고, 숫자·코드·섹션 번호에는 모노 글꼴을 씁니다. 그림은 도면 틀(점선) 안에 넣고, 코드 블록은 어두운 배경입니다.
예제: 레거시 ↔ 신규 Java 코드 대조(나란히 보는 diff, 메서드별 동작 대조, 금액 영향, 질문, 머지 체크리스트)

[![technical](docs/screenshots/03_technical_code_compare.png)](docs/screenshots/03_technical_code_compare-full.png)

### editorial: 검토서·리서치
제목·소제목·요약·인용은 세리프(함렛)로 씁니다. 본문 폭은 680px로 좁혀 읽기 쉽게 하고, 그림과 표는 860px로 넓게 둡니다. 목차는 왼쪽 여백에 두고, 표는 위·아래·머리 3줄만 긋는 논문식(booktabs)입니다.

[![editorial](docs/screenshots/04_editorial_agentic_rag_review.png)](docs/screenshots/04_editorial_agentic_rag_review-full.png)

### minimal: 주간보고·회의록 메모
흑백 기본에, 상태 색만 남겼습니다. 머리말은 메모 양식(작성/작성일/기간)이고 그 아래에 결론 한 줄을 둡니다. 사무실 흑백 프린터로 뽑아도 읽히게 만들었습니다.
예제: Markdown 하나로 작성(` ```kpi `, ` ```questions `, ` ```timeline ` 펜스 블록 사용)

[![minimal](docs/screenshots/05_minimal_weekly_questions.png)](docs/screenshots/05_minimal_weekly_questions-full.png)

### 디자인 원칙 (벤치마킹 반영)
1. **첫 화면이 답이다**: `headline`(결론 1~2문장)과 `summary`(3~5개 발견)를 표지에 둡니다. 컨설팅 보고서의 액션 타이틀 방식입니다.
2. **결론형 섹션 제목**: 제목 블록의 `lead`에 "이 섹션이 보여 주는 결론"을 한 문장으로 씁니다. 예: "PoC 결과" → "복합 질의 정답률은 61% → 83%로 올랐지만 비용은 2.8배가 됐습니다."
3. **박스 대신 선과 여백**: 모든 블록을 둥근 카드로 감싸지 않습니다. 틀은 의사결정, 선택지, 코드처럼 그 자체가 하나의 대상인 블록에만 씁니다. 대시보드는 예외로, 패널 자체가 그리드 역할을 합니다.
4. **강조색은 하나, 상태색은 의미로만**: 상태(완료/지연/위험…)는 색과 함께 모양(●▲◆○)과 글자로도 표시해서, 색만으로 구분하지 않습니다.
5. **템플릿마다 정체성이 다르다**: 색만 바꾼 스킨이 아니라 레이아웃, 글꼴, 선 규칙이 서로 다릅니다.

---

## 설치 (Windows)

Python **3.12** 사용을 권장합니다. 3.15는 아직 `pydantic-core` 같은 의존성의 바이너리 휠이 없을 수 있습니다.

```powershell
# 1) 원하는 위치에 소스를 둡니다 (예: C:\tools\clean-html-report)
cd C:\tools\clean-html-report
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install .

# 2) 동작 확인: 예제를 HTML로 만들어 브라우저로 엽니다
.venv\Scripts\clean-html-report render examples\05_minimal_weekly_questions.md --open
```

**인터넷이 막힌 PC (오프라인 설치)**: 인터넷이 되는 PC에서 휠을 모아 옮깁니다.

```powershell
# 인터넷 되는 PC (Windows, Python 3.12)
py -3.12 -m pip wheel . -w wheels          # 이 패키지 + 모든 의존성 휠
# wheels 폴더와 소스를 대상 PC로 복사한 뒤
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --no-index --find-links wheels clean-html-report
```

의존성은 `mcp`, `jinja2`, `markdown-it-py`, `openpyxl`, `fonttools`입니다. 모두 pip로 설치되고, Node나 브라우저는 필요 없습니다.

## opencode 연결

`opencode.json`의 `mcp` 항목에 로컬 서버로 등록합니다. 프로젝트 루트에 두거나 전역 설정 파일에 넣습니다. 전역 설정 위치는 opencode 문서에서 확인해 주세요. 예시 파일은 [`opencode/opencode.json`](opencode/opencode.json)에 있습니다.

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "clean-html-report": {
      "type": "local",
      "command": ["C:/tools/clean-html-report/.venv/Scripts/clean-html-report.exe"],
      "environment": {
        "CLEAN_REPORT_OUTPUT_DIR": "C:/reports",
        "CLEAN_REPORT_OPEN": "1"
      },
      "enabled": true,
      "timeout": 20000
    }
  }
}
```

- 필드 구성(`type: "local"`, `command` 배열, `environment`, `enabled`, `timeout`)은 opencode SDK의 `McpLocalConfig` 타입과 맞춰 확인했습니다.
- `timeout`은 서버에서 도구 목록을 받아 오는 제한 시간(ms)입니다. 기본값은 5초입니다. 첫 실행은 Python이 바이트코드를 만드느라 느릴 수 있어 20초로 두었습니다.
- 실행 파일 대신 `["C:/tools/clean-html-report/.venv/Scripts/python.exe", "-m", "clean_html_report"]`로 실행해도 됩니다.
- 다른 MCP 클라이언트(Claude Desktop, Cursor 등)도 같은 명령으로 stdio 서버를 띄우면 됩니다. HTTP가 필요하면 `clean-html-report serve --transport streamable-http --port 8765`를 씁니다.

**모델에게 주면 좋은 지시 (시스템 프롬프트나 AGENTS.md)**
```text
보고서·분석 결과·비교표·의사결정 요청·질문 목록을 파일로 만들 때는 clean-html-report 도구를 쓴다.
HTML/CSS를 직접 쓰지 않는다. 엑셀/코드는 파일 경로를 넘긴다.
headline에 결론 한두 문장, summary에 숫자가 들어간 발견 3~5개, 각 heading에는 lead(그 섹션의 결론 한 문장)를 쓴다.
렌더링이 끝나면 저장 경로를 알려 준다.
```

---

## 도구 (MCP tools)

| 도구 | 용도 |
|---|---|
| `render_report` | 제목 + 블록 배열(JSON)로 보고서를 만들고 저장 경로를 돌려줍니다. 주요 인자: `template`, `headline`, `summary`, `meta`, `status` 등 |
| `render_markdown_report` | Markdown 하나로 보고서를 만듭니다. 가장 쉬운 경로이며, ` ```chart `, ` ```kpi ` 같은 JSON 펜스 블록도 씁니다 |
| `analyze_excel` | xlsx/csv를 프로파일링합니다. 시트, 행 수, 컬럼 타입/채움률/고유값, PK 추정, 시트 간 연결 후보(값 겹침과 이름 유사도) |
| `read_table` | 시트에서 특정 컬럼과 조건(`where`)으로 행을 읽어 Markdown 표로 돌려줍니다. 정확한 값으로 판단할 때 씁니다 |
| `validate_report` | 파일을 쓰지 않고, 자동으로 고쳐질 것과 버려질 것만 미리 봅니다 |
| `report_guide` | 블록 형태, 차트 옵션, 템플릿, 엑셀·코드 작업 흐름 안내(모델용) |
| `get_report_source` | 만든 HTML에 들어 있는 원본 JSON을 꺼냅니다. "차트만 바꿔 줘" 같은 수정 후 다시 렌더링할 때 씁니다 |

## 블록 치트시트

모든 블록은 `{"type": "...", ...}` 형태입니다. `"width": "half" | "third" | "two-thirds"`를 주면 나란히 배치됩니다.

| type | 예시 | 비고 |
|---|---|---|
| `heading` | `{"type":"heading","text":"참조 무결성","lead":"주문 10건이 고객마스터에 없어 적재에 실패합니다."}` | 번호·목차 자동, `level` 1~3 |
| `markdown` | `{"type":"markdown","text":"**굵게**, 목록, 표"}` | 한글 뒤 `**강조**`도 정상 처리 |
| `kpi` | `{"type":"kpi","items":[{"label":"매출","value":"12.4억","delta":"+8%","trend":[3,4,5,7]}]}` | `good:"down"`이면 감소가 초록 |
| `chart` | `{"type":"chart","chart_type":"bar","labels":["1월","2월"],"series":[{"name":"매출","data":[10,12]}]}` | bar, hbar, stacked, line, area, donut, segment |
| `table` | `{"type":"table","columns":["항목","상태"],"rows":[["API","완료"]]}` | `source`로 엑셀에서 바로 읽기 가능. 상태어는 자동 배지 |
| `compare` | `{"type":"compare","left":{"source":"a.xlsx","sheet":"고객"},"right":{...}}` | 컬럼 목록, 값 목록, 행 단위 AS-IS/TO-BE 대조, 일치율 |
| `diff` | `{"type":"diff","left_path":"old/A.java","right_path":"new/A.java"}` | 나란히 보기, 단어 단위 강조, 동일 구간 접기 |
| `relations` | `{"type":"relations","nodes":[...],"edges":["고객.고객ID -> 주문.고객ID : 1:N"]}` | ERD·흐름도, 자동 배치 |
| `excel_profile` | `{"type":"excel_profile","source":"C:/data/book.xlsx"}` | 시트 개요, 관계도, 컬럼 목록을 계산해서 그림 |
| `decision` | `{"type":"decision","question":"..?","options":[{"name":"A안","pros":[],"cons":[],"recommended":true}]}` | 결정권자, 기한, 지연 시 영향, 제안 의견 |
| `questions` | `{"type":"questions","items":[{"question":"..?","to":"재무팀","priority":"high"}]}` | 답변 칸 자동, 답이 있으면 표시 |
| `callout` / `checklist` / `timeline` / `progress` / `cards` / `code` / `quote` / `image` / `divider` | | `report_guide("blocks")` 참고 |

## 자주 쓰는 흐름

**엑셀: 시트 관계, 비교, 추출, 컬럼 나열**
1. `analyze_excel("C:/data/book.xlsx")`로 시트, 컬럼, 연결 후보를 확인합니다.
2. 필요하면 `read_table`로 실제 값을 확인합니다.
3. `render_report`에 `excel_profile`(개요·관계도·컬럼 목록), `compare`(시트 간 키 값 대조, AS-IS/TO-BE 컬럼), `table`(`source` + `where`로 추출) 블록을 넣고, 해석은 `headline`/`summary`/`callout`에 씁니다.

**코드 대조**
`diff`에 두 파일 경로를 넘기고, 메서드별 동작 차이는 `compare`의 `rows`로, 위험은 `callout`(danger)으로, 남은 확인 사항은 `questions` + `checklist`로 씁니다. 예제 03을 참고하세요.

**의사결정 요청 · 질문 리스트**
`decision` 블록 하나에 선택지, 장단점, 비용/기간/위험, 권장안, 결정 기한이 다 들어갑니다. 회의 전에 돌릴 질문은 `questions` 블록으로 대상, 우선순위, 기한과 함께 정리합니다.

## 환경 변수

| 변수 | 기본값 | 설명 |
|---|---|---|
| `CLEAN_REPORT_OUTPUT_DIR` | `./reports` (쓰기 불가면 `~/clean-html-reports`) | 보고서 저장 폴더 |
| `CLEAN_REPORT_OPEN` | 꺼짐 | `1`이면 렌더링 후 기본 브라우저로 엽니다 |
| `CLEAN_REPORT_BASE_DIR` | 현재 폴더 | 블록의 상대 경로(`source`, `left_path`…)를 해석하는 기준 폴더 |
| `CLEAN_REPORT_EMBED_FONTS` | 켜짐 | `0`이면 폰트를 넣지 않고 시스템 폰트를 씁니다(파일이 약 170KB, editorial은 약 400KB 줄어듦) |

## 명령줄 (테스트·리뷰용)

```powershell
clean-html-report render report.json -t dashboard --dark --open   # JSON/Markdown → HTML
clean-html-report analyze C:\data\book.xlsx                        # 엑셀 프로파일(JSON)
clean-html-report guide blocks                                     # 모델이 보는 가이드 출력
clean-html-report serve                                            # MCP 서버 (stdio, 기본 동작)
```

## 템플릿 리뷰 요청

스크린샷이나 `examples/output/*.html`을 보시고 아래 내용을 알려 주시면 반영하겠습니다.
- 템플릿별로 어느 보고서에 쓸지, 이름과 용도 구분이 맞는지
- 표지 구성(결론 한 줄 → 메타 정보 → 핵심 요약 순서)이 사내 보고 관행과 맞는지
- 회사 강조색(`accent_color`), 로고 자리, 머리말·꼬리말 문구 같은 사내 규칙
- 인쇄(A4)했을 때 깨지는 부분
- 모델이 자주 틀리는 블록 형태(관대한 입력 처리에 더 넣을 별칭)

## 개발

```bash
pip install -e .[dev]
pytest -q                                  # 정규화, 렌더링, 블록, MCP stdio 왕복 테스트
python scripts/build_examples.py --shots   # 예제 HTML과 README 스크린샷 다시 만들기 (Node + Playwright 필요)
```

## 라이선스

- 코드: MIT
- 내장 폰트: SIL Open Font License 1.1. 원본 라이선스 전문은 `src/clean_html_report/fonts/OFL-*.txt`에 있습니다.
  - [Pretendard](https://github.com/orioncactus/pretendard) (본문)
  - [Hahmlet](https://github.com/hyper-type/hahmlet) (editorial 제목)
  - [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) (코드·숫자)

  OFL은 폰트를 문서에 넣어 배포하는 것을 허용합니다. 보고서에는 쓰인 글자만 잘라 넣습니다.
