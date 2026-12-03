"""Generate the fictional sample workbook used by the examples (deterministic)."""

from __future__ import annotations

import datetime as dt
import random
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill

HERE = Path(__file__).resolve().parent
rnd = random.Random(7)

REGIONS = ["서울", "경기", "부산", "대구", "인천", "광주", "대전"]
GRADES = [("G1", "일반"), ("G2", "실버"), ("G3", "골드"), ("G4", "VIP")]
CATS = [("C10", "가전"), ("C20", "생활"), ("C30", "식품"), ("C40", "패션")]


def header(ws, cols):
    ws.append(cols)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDE6F5")


def main() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "고객마스터"
    ws.append(["고객 마스터 (2026-09-30 기준)"])
    header(ws, ["고객ID", "고객명", "등급코드", "지역", "가입일", "전화번호"])
    for i in range(1, 241):
        ws.append([f"CU{i:05d}", f"고객{i:03d}", rnd.choice(GRADES)[0], rnd.choice(REGIONS),
                   dt.date(2019, 1, 1) + dt.timedelta(days=rnd.randint(0, 2400)), f"010-{rnd.randint(1000,9999)}-{rnd.randint(1000,9999)}"])

    ws = wb.create_sheet("상품")
    header(ws, ["상품코드", "상품명", "카테고리코드", "단가"])
    for i in range(1, 61):
        ws.append([f"P{i:04d}", f"상품 {i}", rnd.choice(CATS)[0], rnd.randrange(5000, 300000, 500)])

    ws = wb.create_sheet("주문내역")
    header(ws, ["주문번호", "고객ID", "상품코드", "주문일", "수량", "금액", "상태"])
    for i in range(1, 1201):
        qty = rnd.randint(1, 5)
        st = rnd.choices(["완료", "취소", "반품", "배송중"], weights=[80, 8, 4, 8])[0]
        cust = f"CU{rnd.randint(1, 236):05d}" if i % 97 else f"CU{rnd.randint(300, 320):05d}"  # a few orphans
        ws.append([f"OR{i:06d}", cust, f"P{rnd.randint(1, 60):04d}",
                   dt.date(2026, 1, 1) + dt.timedelta(days=rnd.randint(0, 272)), qty, qty * rnd.randrange(5000, 300000, 500), st])

    ws = wb.create_sheet("코드_등급")
    header(ws, ["등급코드", "등급명"])
    for g in GRADES:
        ws.append(list(g))
    ws = wb.create_sheet("코드_카테고리")
    header(ws, ["카테고리코드", "카테고리명"])
    for c in CATS:
        ws.append(list(c))

    ws = wb.create_sheet("TO-BE_고객")
    header(ws, ["고객_ID", "고객명", "회원등급", "지역코드", "가입일자", "휴대폰번호", "마케팅동의여부", "탈퇴여부"])
    wb.save(HERE / "sales_migration.xlsx")
    print(HERE / "sales_migration.xlsx")


if __name__ == "__main__":
    main()
