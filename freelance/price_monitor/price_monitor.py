"""가격 모니터 → 엑셀 리포트 (포트폴리오용 샘플).

여러 페이지의 상품 목록을 수집해 엑셀로 저장하고,
이전 실행 결과(JSON)와 비교해 가격이 변한 상품을 표시한다.

데모 대상: https://books.toscrape.com/ (크롤링 연습용으로 공개된 샌드박스 사이트)
실제 의뢰에서는 대상 사이트의 약관/robots.txt를 확인하고, 가능하면 공식 API를 쓴다.

사용법:
    python price_monitor.py --pages 3 --out report.xlsx
    python price_monitor.py --html-file sample/page.html --out report.xlsx   # 오프라인 테스트
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = "https://books.toscrape.com/catalogue/"
FIRST_PAGE = BASE + "page-1.html"
HEADERS = {"User-Agent": "price-monitor-demo/1.0 (+portfolio sample)"}
RATING = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
STATE_FILE = Path("last_run.json")


def parse_products(html: str) -> list[dict]:
    """HTML 한 페이지에서 상품 정보를 추출한다 (네트워크 없이 테스트 가능)."""
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for card in soup.select("article.product_pod"):
        title = card.h3.a["title"]
        price = float(re.sub(r"[^\d.]", "", card.select_one(".price_color").text))
        stars = next((RATING[c] for c in card.select_one("p.star-rating")["class"] if c in RATING), 0)
        in_stock = "in stock" in card.select_one(".availability").text.lower()
        rows.append({"title": title, "price": price, "rating": stars, "in_stock": in_stock})
    return rows


def fetch_pages(pages: int, delay: float = 1.0) -> list[dict]:
    """여러 페이지를 정중하게(딜레이 포함) 가져온다."""
    items: list[dict] = []
    with requests.Session() as s:
        s.headers.update(HEADERS)
        for n in range(1, pages + 1):
            r = s.get(f"{BASE}page-{n}.html", timeout=15)
            if r.status_code == 404:
                break
            r.raise_for_status()
            items.extend(parse_products(r.text))
            time.sleep(delay)
    return items


def diff_with_previous(items: list[dict], state_file: Path = STATE_FILE) -> list[dict]:
    """이전 실행과 비교해 prev_price / change 필드를 채운다."""
    prev = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    for it in items:
        old = prev.get(it["title"])
        it["prev_price"] = old
        it["change"] = None if old is None else round(it["price"] - old, 2)
    state_file.write_text(
        json.dumps({i["title"]: i["price"] for i in items}, ensure_ascii=False), encoding="utf-8"
    )
    return items


def write_excel(items: list[dict], out: str) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "가격 리포트"
    headers = ["상품명", "현재가(£)", "이전가(£)", "변동", "평점", "재고"]
    ws.append(headers)
    for it in items:
        ws.append([
            it["title"], it["price"], it["prev_price"], it["change"],
            it["rating"], "있음" if it["in_stock"] else "품절",
        ])

    head_fill = PatternFill("solid", fgColor="1F4E78")
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = head_fill
        c.alignment = Alignment(horizontal="center")
    down, up = PatternFill("solid", fgColor="C6EFCE"), PatternFill("solid", fgColor="FFC7CE")
    for row in ws.iter_rows(min_row=2):
        change = row[3].value
        if change:
            for c in row:
                c.fill = down if change < 0 else up
    for i, w in enumerate([55, 12, 12, 10, 8, 8], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    meta = wb.create_sheet("정보")
    meta.append(["생성 시각", datetime.now().strftime("%Y-%m-%d %H:%M")])
    meta.append(["수집 상품 수", len(items)])
    meta.append(["가격 하락", sum(1 for i in items if i["change"] and i["change"] < 0)])
    meta.append(["가격 상승", sum(1 for i in items if i["change"] and i["change"] > 0)])
    meta.column_dimensions["A"].width = 16
    wb.save(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=3)
    ap.add_argument("--out", default="report.xlsx")
    ap.add_argument("--html-file", help="네트워크 없이 로컬 HTML로 테스트")
    ap.add_argument("--state", default=str(STATE_FILE))
    a = ap.parse_args()

    if a.html_file:
        items = parse_products(Path(a.html_file).read_text(encoding="utf-8"))
    else:
        items = fetch_pages(a.pages)
    items = diff_with_previous(items, Path(a.state))
    write_excel(items, a.out)
    print(f"{len(items)}개 상품 → {a.out}")


if __name__ == "__main__":
    main()
