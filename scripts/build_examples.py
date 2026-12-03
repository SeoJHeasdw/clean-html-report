"""Render every file in examples/ to examples/output/*.html and, with --shots, capture the README screenshots.

    python scripts/build_examples.py            # HTML only
    python scripts/build_examples.py --shots    # + docs/screenshots/*.png (needs Node + Playwright)

Screenshots: <name>.png is the first screen (1280x900 viewport, 2x), <name>-full.png the whole page (1x).
02_dashboard is also rendered in dark mode as 02_dashboard_rag_ops-dark.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from clean_html_report.cli import main as cli  # noqa: E402

EXAMPLES = ROOT / "examples"
OUT = EXAMPLES / "output"
SHOTS = ROOT / "docs" / "screenshots"
DARK = {"02_dashboard_rag_ops"}


def render(src: Path, out: Path, dark: bool = False) -> None:
    argv = ["render", str(src), "-o", str(out)] + (["--dark"] if dark else [])
    try:
        cli(argv)
    except SystemExit as e:
        if e.code:
            raise


def shoot(html: Path, png: Path, full: bool, width: int = 1280, scale: float = 1.0) -> None:
    cmd = ["node", str(ROOT / "scripts" / "screenshot.cjs"), str(png), str(html), "--width", str(width), "--scale", str(scale)]
    if not full:
        cmd += ["--height", "900"]
    subprocess.run(cmd, check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", action="store_true", help="also write docs/screenshots/*.png")
    ap.add_argument("--only", help="substring filter on example file names")
    ap.add_argument("--scale", type=float, default=2.0, help="device scale of the first-screen shots")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    jobs = []
    for src in sorted(EXAMPLES.glob("0*.*")):
        if src.suffix not in (".json", ".md") or (a.only and a.only not in src.name):
            continue
        jobs.append((src, src.stem, False))
        if src.stem in DARK:
            jobs.append((src, src.stem + "-dark", True))
    for src, name, dark in jobs:
        out = OUT / f"{name}.html"
        render(src, out, dark)
        if a.shots:
            shoot(out, SHOTS / f"{name}.png", full=False, scale=a.scale)
            shoot(out, SHOTS / f"{name}-full.png", full=True, scale=1.0)
            print(f"  shots: {name}.png, {name}-full.png")


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
