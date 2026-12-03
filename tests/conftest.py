from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _out_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CLEAN_REPORT_OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("CLEAN_REPORT_BASE_DIR", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture()
def workbook(tmp_path: Path) -> Path:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "고객"
    ws.append(["고객 마스터"])  # a title row above the header — common in real files
    ws.append(["고객ID", "고객명", "등급"])
    for i in range(1, 21):
        ws.append([f"C{i:03d}", f"고객{i}", "VIP" if i % 5 == 0 else "일반"])
    ws2 = wb.create_sheet("주문")
    ws2.append(["주문번호", "고객ID", "금액", "상태"])
    for i in range(1, 61):
        ws2.append([f"O{i:04d}", f"C{(i % 20) + 1:03d}", i * 1000, "완료" if i % 3 else "취소"])
    wb.save(tmp_path / "book.xlsx")
    return tmp_path / "book.xlsx"
