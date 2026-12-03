"""Template registry and UI strings."""

from __future__ import annotations

TEMPLATES: dict[str, dict] = {
    "corporate": {
        "label": "Corporate",
        "ko": "검토·결재 보고서 — 결론 먼저(핵심 메시지·요약), 굵은 구분선 섹션, 카드 없는 표·차트",
        "en": "Review / executive report — answer first (key message, summary), ruled sections, frameless tables & charts",
        "accent": "#1c44b8",
        "fonts": ("sans", "mono"),
        "content_width": 920,
        "toc": "inline",
        "numbered": True,
        "figure_numbers": False,
        "chart_width": "full",
        "best_for": "월간/분기 실적, 경영진 보고, 프로젝트 현황",
    },
    "dashboard": {
        "label": "Dashboard",
        "ko": "운영 대시보드 — 패널 그리드, KPI 스트립, 차트 2~3열 배치 (다크 모드 지원)",
        "en": "Ops dashboard — panel grid, KPI strip, charts two/three-up (dark mode supported)",
        "accent": "#2563eb",
        "fonts": ("sans", "mono"),
        "content_width": 1180,
        "toc": "none",
        "numbered": False,
        "figure_numbers": False,
        "chart_width": "half",
        "best_for": "서비스 모니터링, 주간 지표, 실시간 현황판",
    },
    "technical": {
        "label": "Technical",
        "ko": "기술 검토·코드 대조·장애 보고 — 블루프린트 헤더, 모노 라벨, 코드·다이어그램 강조",
        "en": "Technical review, code comparison, incident — blueprint header, mono labels, code & diagram emphasis",
        "accent": "#0e7490",
        "fonts": ("sans", "mono"),
        "content_width": 940,
        "toc": "inline",
        "numbered": True,
        "figure_numbers": True,
        "chart_width": "full",
        "best_for": "장애 보고서(포스트모템), 기술 검토, 성능 테스트 결과",
    },
    "editorial": {
        "label": "Editorial",
        "ko": "검토서·리서치 — 세리프 제목, 좁은 본문 단·넓은 그림, 좌측 목차, 그림/표 번호",
        "en": "Review paper / research — serif headings, narrow text column with wide figures, sidebar TOC",
        "accent": "#2c4cd0",
        "fonts": ("sans", "serif", "mono"),
        "content_width": 860,
        "toc": "sidebar",
        "numbered": False,
        "figure_numbers": True,
        "chart_width": "full",
        "best_for": "기술 동향 리서치, 아키텍처 검토서, 제안서 본문",
    },
    "minimal": {
        "label": "Minimal",
        "ko": "주간보고·회의록 메모 — 흑백, 인쇄 우선, 촘촘한 표와 체크리스트",
        "en": "Weekly report / minutes memo — monochrome, print-first, dense tables & checklists",
        "accent": "#111827",
        "fonts": ("sans", "mono"),
        "content_width": 820,
        "toc": "none",
        "numbered": True,
        "figure_numbers": False,
        "chart_width": "full",
        "best_for": "주간보고, 회의록, 사내 공유 문서, 인쇄용",
    },
}

TEMPLATE_ALIASES = {
    "business": "corporate", "default": "corporate", "report": "corporate", "executive": "corporate",
    "corp": "corporate", "standard": "corporate", "classic": "corporate",
    "dash": "dashboard", "monitoring": "dashboard", "analytics": "dashboard", "kpi": "dashboard",
    "ops": "dashboard", "metrics": "dashboard",
    "tech": "technical", "incident": "technical", "postmortem": "technical", "engineering": "technical",
    "dev": "technical", "devops": "technical", "sre": "technical",
    "research": "editorial", "article": "editorial", "paper": "editorial", "whitepaper": "editorial",
    "analysis": "editorial", "document": "editorial", "magazine": "editorial", "proposal": "editorial",
    "simple": "minimal", "plain": "minimal", "memo": "minimal", "basic": "minimal", "print": "minimal",
    "weekly": "minimal", "notes": "minimal", "minutes": "minimal", "clean": "minimal",
}

DEFAULT_TEMPLATE = "corporate"


def resolve_template(name: str | None) -> tuple[str, bool]:
    """Return (template_id, was_exact)."""
    if not name:
        return DEFAULT_TEMPLATE, True
    key = str(name).strip().lower().replace(" ", "_").replace("-", "_")
    if key in TEMPLATES:
        return key, True
    if key in TEMPLATE_ALIASES:
        return TEMPLATE_ALIASES[key], False
    for k in TEMPLATES:
        if k in key:
            return k, False
    return DEFAULT_TEMPLATE, False


STRINGS = {
    "ko": {
        "toc": "목차",
        "summary": "핵심 요약",
        "author": "작성",
        "date": "작성일",
        "version": "버전",
        "period": "기간",
        "organization": "조직",
        "view_data": "데이터 표 보기",
        "print": "인쇄 / PDF",
        "generated": "clean-html-report로 생성",
        "unit": "단위",
        "figure": "그림",
        "table": "표",
        "other": "기타",
        "total": "합계",
        "reading_time": "읽는 시간 약 {n}분",
        "callout": {"info": "참고", "good": "완료", "warn": "주의", "crit": "위험", "note": "메모"},
        "done": "완료",
        "todo": "미완료",
        "owner": "담당",
        "due": "기한",
        "yes": "예",
        "no": "아니오",
        "target": "목표",
        "decision": "의사결정 요청",
        "approver": "결정권자",
        "deadline": "결정 기한",
        "requester": "요청",
        "impact": "지연 시 영향",
        "recommended": "권장",
        "recommendation": "제안 의견",
        "identical": "두 코드가 동일합니다.",
        "lines_hidden": "{n}줄 동일 · 생략",
        "hunk": "⋯",
        "answer": "답변",
        "to": "대상",
        "match_rate": "일치율",
        "before": "변경 전",
        "after": "변경 후",
        "total_items": "전체 항목",
    },
    "en": {
        "toc": "Contents",
        "summary": "Executive summary",
        "author": "Author",
        "date": "Date",
        "version": "Version",
        "period": "Period",
        "organization": "Organization",
        "view_data": "View data table",
        "print": "Print / PDF",
        "generated": "Generated with clean-html-report",
        "unit": "Unit",
        "figure": "Figure",
        "table": "Table",
        "other": "Other",
        "total": "Total",
        "reading_time": "{n} min read",
        "callout": {"info": "Note", "good": "Success", "warn": "Caution", "crit": "Danger", "note": "Memo"},
        "done": "Done",
        "todo": "Open",
        "owner": "Owner",
        "due": "Due",
        "yes": "Yes",
        "no": "No",
        "target": "Target",
        "decision": "Decision request",
        "approver": "Decision maker",
        "deadline": "Decide by",
        "requester": "Requested by",
        "impact": "Impact if delayed",
        "recommended": "Recommended",
        "recommendation": "Recommendation",
        "identical": "The two versions are identical.",
        "lines_hidden": "{n} unchanged lines hidden",
        "hunk": "⋯",
        "answer": "Answer",
        "to": "To",
        "match_rate": "Match rate",
        "before": "Before",
        "after": "After",
        "total_items": "Total items",
    },
}


def strings(lang: str) -> dict:
    return STRINGS.get(lang, STRINGS["ko"])
