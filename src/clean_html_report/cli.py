"""Command line: `clean-html-report` (MCP stdio server) plus offline helpers for testing/review."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _cmd_render(args: argparse.Namespace) -> int:
    from .jsonfix import loads_lenient
    from .mdingest import markdown_to_blocks
    from .render import build

    src = Path(args.input)
    text = src.read_text(encoding="utf-8")
    import os

    os.environ.setdefault("CLEAN_REPORT_BASE_DIR", str(src.parent.resolve()))  # relative data paths
    if src.suffix.lower() in (".md", ".markdown", ".txt"):
        meta, blocks = markdown_to_blocks(text)
        payload = {**meta, "blocks": blocks}
    else:
        payload = loads_lenient(text)
    over = {}
    if args.template:
        over["template"] = args.template
    if args.dark:
        over["color_mode"] = "dark"
    res = build(payload, over, filename=args.output, base_dir=src.parent.resolve())
    print(res["path"])
    for k in ("fixed", "dropped"):
        for n in res["notes"][k]:
            print(f"  [{k}] {n}", file=sys.stderr)
    if args.open:
        import webbrowser

        webbrowser.open(res["url"])
    return 0


def _cmd_guide(args: argparse.Namespace) -> int:
    from .guide import guide

    print(guide(args.topic))
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    from .datasource import profile_workbook, strip_private

    print(json.dumps(strip_private(profile_workbook(args.path)), ensure_ascii=False, indent=1, default=str))
    return 0


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="clean-html-report", description=__doc__)
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("serve", help="run the MCP server (default)")
    s.add_argument("--transport", default="stdio", choices=["stdio", "sse", "streamable-http"])
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    r = sub.add_parser("render", help="render a report JSON or Markdown file to HTML")
    r.add_argument("input")
    r.add_argument("-o", "--output", help="output .html path")
    r.add_argument("-t", "--template")
    r.add_argument("--dark", action="store_true")
    r.add_argument("--open", action="store_true", help="open in the default browser")
    g = sub.add_parser("guide", help="print the guide the model sees")
    g.add_argument("topic", nargs="?", default="overview")
    a = sub.add_parser("analyze", help="profile an .xlsx/.csv file (JSON)")
    a.add_argument("path")
    args = p.parse_args(argv)
    if args.cmd == "render":
        raise SystemExit(_cmd_render(args))
    if args.cmd == "guide":
        raise SystemExit(_cmd_guide(args))
    if args.cmd == "analyze":
        raise SystemExit(_cmd_analyze(args))
    from .server import run

    if args.cmd == "serve":
        run(args.transport, args.host, args.port)
    else:
        run()


if __name__ == "__main__":
    main()
