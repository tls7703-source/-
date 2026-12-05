"""온라인 셀러 정산 계산기 (포트폴리오용 샘플).

주문 CSV(상품명, 판매가, 수량, 원가, 수수료율, 광고비, 배송비 ...)를 읽어
상품별 순이익/이익률을 계산하고, 엑셀 수식이 살아있는 리포트를 만든다.
적자 상품은 빨간색으로 표시한다.

사용법:
    python settlement.py --make-sample sample_orders.csv
    python settlement.py --in sample_orders.csv --out settlement.xlsx
"""
from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

COLUMNS = ["상품명", "판매가", "수량", "원가", "수수료율", "광고비", "배송비"]
OUT_HEADERS = COLUMNS + ["매출", "수수료", "순이익", "이익률"]


def make_sample(path: str, seed: int = 7) -> None:
    random.seed(seed)
    names = ["무선 마우스", "노트북 거치대", "USB-C 허브", "키보드 팜레스트", "모니터 받침대", "LED 스탠드"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for n in names:
            price = random.choice([12900, 19900, 24900, 34900])
            w.writerow([n, price, random.randint(5, 80), int(price * random.uniform(0.45, 0.85)),
                        0.055, random.choice([0, 30000, 80000, 150000]), random.choice([0, 2500, 3000])])


def read_orders(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = []
        for r in csv.DictReader(f):
            rows.append({
                "상품명": r["상품명"],
                "판매가": int(float(r["판매가"])),
                "수량": int(float(r["수량"])),
                "원가": int(float(r["원가"])),
                "수수료율": float(r["수수료율"]),
                "광고비": int(float(r["광고비"])),
                "배송비": int(float(r["배송비"])),
            })
        return rows


def calc(r: dict) -> dict:
    revenue = r["판매가"] * r["수량"]
    fee = int(revenue * r["수수료율"] + 0.5)  # 엑셀 ROUND와 같은 반올림(0.5는 올림)
    profit = revenue - r["원가"] * r["수량"] - fee - r["광고비"] - r["배송비"] * r["수량"]
    margin = profit / revenue if revenue else 0.0
    return {"매출": revenue, "수수료": fee, "순이익": profit, "이익률": margin}


def write_excel(rows: list[dict], out: str) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "정산"
    ws.append(OUT_HEADERS)
    for i, r in enumerate(rows, start=2):
        # 엑셀 수식으로 넣어서 고객이 값을 바꾸면 자동 재계산되게 한다.
        ws.append([
            r["상품명"], r["판매가"], r["수량"], r["원가"], r["수수료율"], r["광고비"], r["배송비"],
            f"=B{i}*C{i}",
            f"=ROUND(H{i}*E{i},0)",
            f"=H{i}-D{i}*C{i}-I{i}-F{i}-G{i}*C{i}",
            f"=IF(H{i}=0,0,J{i}/H{i})",
        ])
    last = len(rows) + 1
    total = last + 1
    ws.cell(total, 1, "합계").font = Font(bold=True)
    for col in ("H", "I", "J", "F"):
        ws[f"{col}{total}"] = f"=SUM({col}2:{col}{last})"
        ws[f"{col}{total}"].font = Font(bold=True)
    ws[f"K{total}"] = f"=IF(H{total}=0,0,J{total}/H{total})"
    ws[f"K{total}"].font = Font(bold=True)

    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(horizontal="center")
    for row in ws.iter_rows(min_row=2, max_row=total):
        for c in row:
            if c.column_letter in "BDFGHIJ" and c.column_letter != "E":
                c.number_format = "#,##0"
    for r in range(2, total + 1):
        ws[f"E{r}"].number_format = "0.0%"
        ws[f"K{r}"].number_format = "0.0%"
    ws.conditional_formatting.add(
        f"J2:K{last}", CellIsRule(operator="lessThan", formula=["0"], fill=PatternFill("solid", bgColor="FFC7CE"))
    )
    for i, w in enumerate([18, 10, 8, 10, 10, 10, 10, 12, 10, 12, 10], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "B2"
    wb.save(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--make-sample")
    ap.add_argument("--in", dest="inp")
    ap.add_argument("--out", default="settlement.xlsx")
    a = ap.parse_args()
    if a.make_sample:
        make_sample(a.make_sample)
        print(f"샘플 생성: {a.make_sample}")
        return
    if not a.inp:
        ap.error("--in 또는 --make-sample 필요")
    rows = read_orders(a.inp)
    write_excel(rows, a.out)
    total = sum(calc(r)["순이익"] for r in rows)
    loss = [r["상품명"] for r in rows if calc(r)["순이익"] < 0]
    print(f"{len(rows)}개 상품 → {a.out} / 총 순이익 {total:,}원 / 적자 상품: {loss or '없음'}")


if __name__ == "__main__":
    main()
