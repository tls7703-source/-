# freelance/ — 소규모 자동화 의뢰용 포트폴리오

크몽/Upwork 등에서 소규모 자동화 의뢰를 받을 때 보여줄 샘플과 상품 초안입니다.
(이 저장소의 `app.py`와는 별개)

```
freelance/
├─ gigs/kmong_gig_drafts.md      크몽 상품 3종 초안
├─ price_monitor/                가격 수집 → 엑셀, 이전 실행과 변동 비교
│   ├─ price_monitor.py
│   └─ sample/page.html          오프라인 테스트용 HTML
├─ settlement/                   셀러 정산·순이익 계산 엑셀(수식 포함)
│   └─ settlement.py
└─ requirements.txt
```

## 실행
```bash
pip install -r requirements.txt

# 1) 가격 모니터 (오프라인 테스트)
python price_monitor/price_monitor.py --html-file price_monitor/sample/page.html --out report.xlsx
# 실제 수집(데모 사이트 books.toscrape.com, 네트워크 필요)
python price_monitor/price_monitor.py --pages 3 --out report.xlsx

# 2) 정산 계산기
python settlement/settlement.py --make-sample orders.csv
python settlement/settlement.py --in orders.csv --out settlement.xlsx
```

## 검증 상태
- 가격 모니터: 로컬 HTML 파싱과 이전 가격 대비 변동 표시를 테스트했습니다.
  **실사이트 수집은 이 환경의 네트워크 제한 때문에 아직 테스트하지 못했습니다.** 내 컴퓨터에서 `--pages 3`으로 한 번 실행해 확인하세요.
- 정산 계산기: 샘플 데이터로 생성한 엑셀을 LibreOffice로 열어 수식 결과가 파이썬 계산과 일치하는지 확인했습니다.

## 주의
- 크롤링 의뢰는 대상 사이트의 이용약관/robots.txt를 먼저 확인하세요. 개인정보 수집 의뢰는 받지 않는 게 안전합니다.
- 고객 파일에는 개인정보가 섞일 수 있으니 납품 후 삭제하세요.
