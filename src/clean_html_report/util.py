"""Small helpers: number parsing/formatting, text measurement, status words, colors."""

from __future__ import annotations

import math
import re
from typing import Any

# --------------------------------------------------------------------------- numbers

_NUM_RE = re.compile(r"[-+]?(?:\d[\d,]*\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_MULT = {
    "k": 1e3, "K": 1e3, "천": 1e3,
    "m": 1e6, "M": 1e6, "mn": 1e6,
    "b": 1e9, "B": 1e9, "bn": 1e9,
    "만": 1e4, "억": 1e8, "조": 1e12,
}


def to_number(v: Any) -> float | None:
    """Best-effort conversion of model-provided values to float.

    Accepts 12, "12", "1,234", "12.5%", "+3.2", "1.2K", "3억", "₩1,200", {"value": 3}.
    Returns None when nothing numeric can be found.
    """
    if v is None:
        return None
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    if isinstance(v, dict):
        for k in ("value", "y", "v", "count", "amount", "val"):
            if k in v:
                return to_number(v[k])
        return None
    if isinstance(v, str):
        s = v.strip().replace("−", "-")  # unicode minus
        if not s or s.lower() in {"-", "—", "n/a", "na", "null", "none", "nan"}:
            return None
        m = _NUM_RE.search(s)
        if not m:
            return None
        num_txt = m.group(0).replace(",", "")
        try:
            f = float(num_txt)
        except ValueError:
            return None
        # a leading ▼ / "-" handled by sign; treat "▼3" as negative
        prefix = s[: m.start()]
        if "▼" in prefix or "↓" in prefix:
            f = -abs(f)
        rest = s[m.end():].strip()
        for suf, mult in _MULT.items():
            if rest.startswith(suf) and (len(rest) == len(suf) or not rest[len(suf)].isalpha()):
                f *= mult
                break
        return f if math.isfinite(f) else None
    return None


def is_numeric_text(v: Any) -> bool:
    """True when a table cell *looks* numeric (so the column should right-align)."""
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return True
    if not isinstance(v, str):
        return False
    s = v.strip()
    if not s or len(s) > 24:
        return False
    # Allow currency/units around a number, but not words.
    if not _NUM_RE.search(s):
        return False
    stripped = _NUM_RE.sub("", s, count=1)
    stripped = re.sub(r"[\s%‰₩$€£¥+▲▼↑↓()~]|ms|s|원|건|명|개|회|일|시간|분|초|배|점|GB|MB|KB|TB|x|X|%p|p", "", stripped)
    return len(stripped) <= 1


def fmt_num(v: float | None, decimals: int | None = None) -> str:
    """1234.5 -> '1,234.5'; 12.0 -> '12'; keeps at most 2 decimals by default."""
    if v is None:
        return "–"
    if decimals is None:
        a = abs(v)
        decimals = 0 if a >= 100 or float(v).is_integer() else (1 if a >= 10 else 2)
    s = f"{v:,.{decimals}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if s in {"-0", "-0.0"}:
        s = "0"
    return s


def fmt_compact(v: float) -> str:
    """Axis-style compact numbers: 12000 -> '12K', 3_400_000 -> '3.4M'."""
    a = abs(v)
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return fmt_num(v / div, 1 if (a / div) < 10 and not float(v / div).is_integer() else 0) + suf
    return fmt_num(v)


def nice_scale(lo: float, hi: float, ticks: int = 5) -> tuple[float, float, float]:
    """Return (nice_lo, nice_hi, step) covering [lo, hi] with ~`ticks` intervals."""
    if lo == hi:
        if lo == 0:
            return 0.0, 1.0, 0.2
        pad = abs(lo) * 0.1
        lo, hi = lo - pad, hi + pad
    span = hi - lo
    raw = span / max(ticks, 1)
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if step >= raw:
            break
    nlo = math.floor(lo / step + 1e-9) * step
    nhi = math.ceil(hi / step - 1e-9) * step
    return nlo, nhi, step


def tick_values(lo: float, hi: float, step: float) -> list[float]:
    out, v, guard = [], lo, 0
    while v <= hi + step * 1e-6 and guard < 50:
        out.append(round(v, 10))
        v += step
        guard += 1
    return out


# --------------------------------------------------------------------------- text

def _is_wide(ch: str) -> bool:
    o = ord(ch)
    return (
        0x1100 <= o <= 0x11FF or 0x2E80 <= o <= 0xA4CF or 0xAC00 <= o <= 0xD7A3
        or 0xF900 <= o <= 0xFAFF or 0xFE30 <= o <= 0xFE4F or 0xFF00 <= o <= 0xFF60
        or 0xFFE0 <= o <= 0xFFE6 or 0x1F300 <= o <= 0x1FAFF
    )


def text_width(s: str, size: float = 12.0) -> float:
    """Rough rendered width of a string in px for a sans font (CJK-aware)."""
    w = 0.0
    for ch in str(s):
        if _is_wide(ch):
            w += size * 0.98
        elif ch in "il.,:;|!'`":
            w += size * 0.28
        elif ch == " ":
            w += size * 0.3
        elif ch.isupper() or ch in "mwMW%@&":
            w += size * 0.7
        elif ch.isdigit():
            w += size * 0.58
        else:
            w += size * 0.54
    return w


def truncate_to(s: str, max_w: float, size: float = 12.0) -> str:
    s = str(s)
    if text_width(s, size) <= max_w:
        return s
    ell = "…"
    budget = max_w - text_width(ell, size)
    out = ""
    for ch in s:
        if text_width(out + ch, size) > budget:
            break
        out += ch
    return (out.rstrip() + ell) if out else ell


_SLUG_RE = re.compile(r"[^\w\-가-힣]+", re.UNICODE)


def slugify(s: str, fallback: str = "section") -> str:
    s = _SLUG_RE.sub("-", str(s).strip().lower()).strip("-")
    return s[:60] or fallback


def safe_filename(s: str, fallback: str = "report") -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(s)).strip()
    s = re.sub(r"\s+", "_", s)
    return s[:80].strip("._") or fallback


# --------------------------------------------------------------------------- status

STATUS_WORDS: dict[str, set[str]] = {
    "good": {
        "완료", "정상", "성공", "달성", "통과", "해결", "해결됨", "승인", "양호", "운영중", "운영 중", "적용", "적용완료",
        "가동", "충족", "준수", "배포완료", "개선",
        "done", "ok", "pass", "passed", "success", "succeeded", "completed", "complete", "resolved",
        "healthy", "online", "active", "approved", "green", "met", "on track", "achieved", "up", "live",
    },
    "warn": {
        "진행중", "진행 중", "지연", "주의", "경고", "보류", "검토중", "검토 중", "대기", "부분", "부분달성", "모니터링",
        "in progress", "pending", "warning", "warn", "delayed", "review", "in review", "at risk", "degraded",
        "yellow", "wip", "partial", "on hold", "monitoring", "minor",
    },
    "crit": {
        "실패", "장애", "위험", "오류", "미달", "중단", "긴급", "차단", "심각", "미준수", "다운",
        "fail", "failed", "failure", "error", "critical", "blocked", "down", "high risk", "red", "outage",
        "major", "sev1", "sev-1", "p1", "missed", "breach",
    },
    "info": {
        "예정", "계획", "신규", "미정", "착수", "준비", "준비중", "준비 중",
        "planned", "todo", "to do", "new", "info", "scheduled", "not started", "open", "draft", "초안",
    },
}
_STATUS_LOOKUP = {w: k for k, ws in STATUS_WORDS.items() for w in ws}
_STATUS_ALIASES = {
    "success": "good", "positive": "good", "good": "good", "ok": "good", "green": "good",
    "warning": "warn", "warn": "warn", "caution": "warn", "yellow": "warn", "amber": "warn",
    "danger": "crit", "error": "crit", "critical": "crit", "crit": "crit", "negative": "crit", "red": "crit",
    "bad": "crit", "fail": "crit",
    "info": "info", "note": "info", "blue": "info", "primary": "info",
    "neutral": "neutral", "default": "neutral", "gray": "neutral", "grey": "neutral", "muted": "neutral",
}
_EMOJI_STATUS = {"✅": "good", "✔": "good", "🟢": "good", "⚠": "warn", "🟡": "warn", "🟠": "warn",
                 "❌": "crit", "🔴": "crit", "⛔": "crit", "🔵": "info", "⏳": "warn"}


def status_of(word: Any) -> str | None:
    """Map a free-text status word (ko/en) or emoji to good|warn|crit|info, else None."""
    if word is None or isinstance(word, (int, float, bool)):
        return None
    s = str(word).strip()
    if not s or len(s) > 24:
        return None
    for emo, st in _EMOJI_STATUS.items():
        if s.startswith(emo):
            rest = s[len(emo):].strip().lstrip("️").strip()
            return _STATUS_LOOKUP.get(rest.lower(), st)
    hit = _STATUS_LOOKUP.get(s.lower())
    if hit or len(s) > 10 or not _HANGUL_END.search(s):
        return hit
    # short Korean phrases that end in a status word: "원인 분석중", "배포 완료", "2차 지연", "12월 예정"
    for suffix, st in _KO_SUFFIX_STATUS:
        if s.endswith(suffix) and len(s) > len(suffix):
            return st
    return None


_HANGUL_END = re.compile(r"[가-힣]$")
_KO_SUFFIX_STATUS = (("완료", "good"), ("실패", "crit"), ("지연", "warn"), ("보류", "warn"), ("예정", "info"),
                     ("진행중", "warn"), ("분석중", "warn"), ("검토중", "warn"), ("확인중", "warn"), ("조사중", "warn"),
                     ("대응중", "warn"), ("작업중", "warn"), ("개발중", "warn"), ("테스트중", "warn"))


def status_tone(v: Any) -> str | None:
    """Explicit tone names ("success", "danger", ...) or status words -> tone."""
    if v is None:
        return None
    s = str(v).strip().lower()
    return _STATUS_ALIASES.get(s) or status_of(s)


def strip_status_emoji(s: str) -> str:
    for emo in _EMOJI_STATUS:
        if s.startswith(emo):
            return s[len(emo):].lstrip("️").strip()
    return s


# --------------------------------------------------------------------------- color

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
NAMED_ACCENTS = {
    "navy": "#1e3a8a", "blue": "#1d4ed8", "indigo": "#4338ca", "violet": "#6d28d9", "purple": "#7e22ce",
    "teal": "#0f766e", "cyan": "#0e7490", "green": "#15803d", "emerald": "#047857", "red": "#b91c1c",
    "crimson": "#9f1239", "burgundy": "#881337", "orange": "#c2410c", "amber": "#b45309", "brown": "#7c2d12",
    "black": "#111827", "gray": "#374151", "grey": "#374151", "slate": "#334155", "pink": "#be185d",
}


def parse_hex(c: Any) -> str | None:
    if not c:
        return None
    s = str(c).strip()
    if s.lower() in NAMED_ACCENTS:
        return NAMED_ACCENTS[s.lower()]
    m = _HEX_RE.match(s)
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return "#" + h.lower()


def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(h: str) -> float:
    r, g, b = _rgb(h)
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def mix(a: str, b: str, t: float) -> str:
    """Mix a toward b by t (0..1)."""
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    r, g, bl = (ra + (rb - ra) * t, ga + (gb - ga) * t, ba + (bb - ba) * t)
    return "#" + "".join(f"{round(x * 255):02x}" for x in (r, g, bl))


def readable_on(bg: str, target: float = 4.5, toward: str = "#000000") -> str:
    """Darken/lighten `bg` toward `toward` until it reaches `target` contrast against white/black."""
    ref = "#ffffff" if toward == "#000000" else "#191919"
    c, t = bg, 0.0
    while contrast(c, ref) < target and t < 1:
        t += 0.05
        c = mix(bg, toward, t)
    return c


def ink_for(bg: str) -> str:
    """White or near-black text, whichever reads better on `bg`."""
    return "#ffffff" if contrast(bg, "#ffffff") >= 3.6 else "#0b0b0b"
