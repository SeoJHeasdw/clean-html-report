"""End-to-end: launch the server over stdio like opencode does, list tools, call them."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def _text(result) -> str:
    return "\n".join(getattr(c, "text", "") for c in result.content)


async def _session_run(tmp_path: Path, fn):
    env = {**os.environ, "CLEAN_REPORT_OUTPUT_DIR": str(tmp_path), "PYTHONPATH": str(ROOT / "src")}
    params = StdioServerParameters(command=sys.executable, args=["-m", "clean_html_report"], env=env, cwd=str(tmp_path))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await fn(session)


def test_stdio_roundtrip(tmp_path: Path) -> None:
    async def flow(session: ClientSession):
        tools = await session.list_tools()
        names = {t.name for t in tools.tools}
        assert {"render_report", "render_markdown_report", "validate_report", "report_guide",
                "analyze_excel", "read_table", "get_report_source"} <= names
        tool = next(t for t in tools.tools if t.name == "render_report")
        schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema")
        assert schema["required"] == ["title", "blocks"]

        # the mistake mid-size models make most: blocks sent as a JSON *string*, with a trailing comma
        blocks = '[{"type":"heading","text":"개요"},{"type":"kpi","items":[{"label":"건수","value":12}]},]'
        res = await session.call_tool("render_report", {"title": "stdio 테스트", "blocks": blocks,
                                                         "template": "dashboard"})
        out = _text(res)
        assert "OK — report saved." in out, out
        path = Path(out.split("path: ")[1].splitlines()[0])
        assert path.is_file() and path.parent == tmp_path

        src = _text(await session.call_tool("get_report_source", {"path": str(path)}))
        assert json.loads(src)["title"] == "stdio 테스트"

        md = "# 마크다운 보고서\n부제\n\n## 섹션\n\n| 항목 | 상태 |\n|---|---|\n| A | 완료 |\n"
        out2 = _text(await session.call_tool("render_markdown_report", {"markdown": md, "template": "minimal"}))
        assert "OK — report saved." in out2, out2

        g = _text(await session.call_tool("report_guide", {"topic": "blocks"}))
        assert "chart_type" in g
        return True

    assert anyio.run(_session_run, tmp_path, flow)
