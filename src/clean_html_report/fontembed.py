"""Embed only the glyphs a report uses, so it looks the same on every PC, offline.

Windows PCs rarely have Pretendard installed and fall back to Malgun Gothic, which makes the same report look
dated. The package ships three OFL variable fonts (Pretendard, Hahmlet, JetBrains Mono); each render subsets
them to the characters in the page (typically 600-1,000 Hangul syllables, ~100-200 KB) and inlines them as
base64 @font-face rules (woff/zlib: standard library only, no brotli). Needs fontTools; without it the page
falls back to system fonts. Disable with CLEAN_REPORT_EMBED_FONTS=0.
"""

from __future__ import annotations

import base64
import functools
import html as _html
import io
import logging
import lzma
import os
import re
import string
from importlib import resources

# role -> (file, css family, weight range)
CREDITS = {
    "sans": "Pretendard (c) Kil Hyung-jin",
    "serif": "Hahmlet (c) The Hahmlet Project Authors",
    "mono": "JetBrains Mono (c) The JetBrains Mono Project Authors",
}
FONTS = {
    "sans": ("PretendardVariable.ttf.xz", "CHR Sans", "45 930"),
    "serif": ("HahmletVariable.ttf.xz", "CHR Serif", "100 900"),
    "mono": ("JetBrainsMonoVariable.ttf.xz", "CHR Mono", "100 800"),
}

# characters the templates and charts draw themselves (arrows, status shapes, separators, numerals)
BASE_CHARS = (string.ascii_letters + string.digits + string.punctuation + " "
              + "·•–—…‘’“”«»→←↔↑↓▲▼△▽◆◇○●□■✓✔✕×−±≤≥≠≈%‰°′″№€£¥₩"
              + "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
              + "가나다라마바사아자차카타파하월일년주시분초건개명원억만천백회차표그림참고합계기타평균")

_STRIP = re.compile(r"<(script|style)\b.*?</\1\s*>|<[^>]+>", re.S | re.I)


def enabled() -> bool:
    return os.environ.get("CLEAN_REPORT_EMBED_FONTS", "1").strip().lower() not in ("0", "false", "no", "off")


def available() -> bool:
    try:
        from fontTools import subset  # noqa: F401
    except ImportError:
        return False
    return True


def visible_text(html: str) -> str:
    return _html.unescape(_STRIP.sub(" ", html))


@functools.lru_cache(maxsize=4)
def _sfnt(name: str) -> bytes:
    """Fonts ship as xz-compressed TTF: decompressing takes ~0.1 s, unlike woff2 (brotli + glyf transform)."""
    return lzma.decompress((resources.files("clean_html_report") / "fonts" / name).read_bytes())


@functools.lru_cache(maxsize=32)
def _subset(name: str, chars: str, family: str = "") -> bytes:
    from fontTools import subset
    from fontTools.ttLib import TTFont

    logging.getLogger("fontTools").setLevel(logging.ERROR)  # the subsetter logs every table at INFO
    font = TTFont(io.BytesIO(_sfnt(name)))
    opts = subset.Options()
    opts.layout_features = list(opts.layout_features) + ["tnum", "lnum", "pnum", "case", "zero"]
    opts.hinting = False
    opts.notdef_outline = True
    opts.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]  # 13/14: license text and URL
    sub = subset.Subsetter(opts)
    sub.populate(unicodes=sorted({ord(c) for c in chars}))
    sub.subset(font)
    if family:
        # A subset is a Modified Version under the OFL, which may not carry a Reserved Font Name
        # ("Pretendard"): rename it. The copyright notice (nameID 0) and license stay.
        ps = family.replace(" ", "")
        names = font["name"]
        orig = [str(n) for n in (names.getName(16, 3, 1, 0x409), names.getName(1, 3, 1, 0x409)) if n]
        olds = sorted({o for o in orig} | {o.replace(" ", "") for o in orig}, key=len, reverse=True)
        for rec in names.names:
            if rec.nameID in (0, 13, 14):  # copyright, license, license URL: keep as published
                continue
            if rec.nameID in (1, 4, 16, 18, 21):
                rec.string = family
            elif rec.nameID == 3:
                rec.string = f"{ps}-subset"
            elif rec.nameID in (6, 20):
                rec.string = ps
            elif rec.nameID == 2:
                rec.string = "Regular"
            else:  # variable-font instance names etc.
                text = str(rec)
                for o in olds:
                    text = text.replace(o, ps if " " not in o else family)
                rec.string = text
    font.flavor = "woff"
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def font_css(text: str, roles: tuple[str, ...] = ("sans", "mono")) -> str:
    """@font-face rules for `roles`, each subset to the characters in `text`. '' when unavailable/disabled."""
    if not enabled() or not available():
        return ""
    chars = "".join(sorted(set(text) | set(BASE_CHARS)))
    rules = []
    for role in roles:
        file, family, weights = FONTS[role]
        try:
            data = _subset(file, chars, family)
        except Exception:  # a broken font must never break the report
            continue
        b64 = base64.b64encode(data).decode("ascii")
        rules.append(f'@font-face{{font-family:"{family}";src:url(data:font/woff;base64,{b64}) format("woff");'
                     f"font-weight:{weights};font-style:normal;font-display:block}}")
    if not rules:
        return ""
    credit = "; ".join(CREDITS[r] for r in roles if r in CREDITS)
    return (f"/* Fonts: {credit}. SIL Open Font License 1.1. Subset to this page's characters and renamed "
            f"(CHR *) as the OFL asks of modified versions. */\n" + "\n".join(rules))

