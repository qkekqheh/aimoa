"""아이돌봄서비스(2026): 시간당 이용요금·소득유형별 정부지원·본인부담 계산.

출처(공식 누리집에 실린 2026년 표를 그대로 옮김)
- 이용요금·유형별 정부지원/본인부담: 대구광역시 「아이돌봄 지원사업 운영」(2026년 아이돌봄서비스 이용요금표)
- 소득기준(가구원수별 기준 중위소득 금액)·다자녀 추가지원·정부지원 시간·신청 방법: 인천광역시 「아이돌봄서비스」
유형은 실제로는 주민센터 소득조사(소득인정액)로 정해진다. 여기서는 알려 준 월 소득으로 '예상' 유형만 보여 준다.
"""
from __future__ import annotations

from datetime import date

YEAR = 2026
RATE = {"basic": 12790, "comprehensive": 16620, "sick": 15340, "agency": 19530}   # 원/시간
RATE_NAME = {"basic": "시간제 기본형·영아종일제", "comprehensive": "시간제 종합형", "sick": "질병감염아동", "agency": "기관연계"}

# 일반가정 기본형(12,790원) 정부지원 비율: A형(2019.1.1. 이후 출생) / B형(2018.12.31. 이전 출생)
SUPPORT = {"가": (0.85, 0.80), "나": (0.60, 0.50), "다": (0.30, 0.25), "라": (0.15, 0.10), "마": (0.0, 0.0)}
# 표에 적힌 시간당 정부지원액(원) — 비율로 계산한 값과 맞는지 테스트로 확인한다
SUPPORT_WON_BASIC = {"가": (10872, 10232), "나": (7674, 6396), "다": (3838, 3198), "라": (1920, 1280), "마": (0, 0)}
LIMIT = {"가": 0.75, "나": 1.20, "다": 1.50, "라": 2.50}       # 기준 중위소득 대비

# 2026 가구원수별 월 소득 기준(원). 표 금액 그대로(반올림된 값).
INCOME = {
    3: (5359036, 4020000, 6431000, 8039000, 13398000),
    4: (6494738, 4872000, 7794000, 9743000, 16237000),
    5: (7556719, 5668000, 9069000, 11336000, 18892000),
    6: (8555952, 6417000, 10268000, 12834000, 21390000),
    7: (9515150, 7137000, 11419000, 14273000, 23788000),
    8: (10474348, 7856000, 12570000, 15712000, 26186000),
}
HOURS = {"time": "연 960시간 이내(1회 2시간 이상)", "infant": "월 80~200시간(1일 3시간 이상)"}
MULTI_CHILD = 0.10          # 12세 이하 2자녀 이상(가~라형): 본인부담금의 10% 추가 지원
SOURCES = [
    ("성평등가족부 아이돌봄서비스 기준(대구광역시 누리집 게시)", "아이돌봄 지원사업 운영 — 2026년 아이돌봄서비스 이용요금표", "https://www.daegu.go.kr/woman/index.do?menu_id=00933197"),
    ("성평등가족부 아이돌봄서비스 기준(인천광역시 누리집 게시)", "아이돌봄서비스 — 2026년 정부지원 소득기준·신청 방법", "https://www.incheon.go.kr/welfare/WE0903052"),
]


def age_group(birth: date) -> int:
    """0 = A형(2019.1.1. 이후 출생), 1 = B형(2018.12.31. 이전 출생)."""
    return 0 if birth >= date(2019, 1, 1) else 1


def income_type(size: int, monthly: int) -> str | None:
    row = INCOME.get(size)
    if not row:
        return None
    for name, cut in zip("가나다라", row[1:]):
        if monthly <= cut:
            return name
    return "마"


def hourly(kind: str, t: str, grp: int, children: int = 1) -> dict:
    rate = RATE[kind]
    gov = round(rate * SUPPORT[t][grp]) if kind in ("basic", "comprehensive") else 0
    if kind in ("basic", "comprehensive") and t != "마":
        gov = SUPPORT_WON_BASIC[t][grp]                  # 종합형도 정부지원액은 기본형과 같다(표)
    self_pay = rate - gov
    extra = round(self_pay * MULTI_CHILD) if children >= 2 and t in "가나다라" else 0
    return {"rate": rate, "gov": gov, "self": self_pay - extra, "multi_extra": extra}
