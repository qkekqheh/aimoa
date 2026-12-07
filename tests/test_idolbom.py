from ttaemachum import idolbom as I
from ttaemachum import tools as T


def test_official_table_consistent():
    # 표의 정부지원액 = 이용요금 × 지원 비율(반올림 오차 3원 이내), 본인부담은 표 그대로
    for t, (a, b) in I.SUPPORT.items():
        wa, wb = I.SUPPORT_WON_BASIC[t]
        assert abs(I.RATE["basic"] * a - wa) <= 3 and abs(I.RATE["basic"] * b - wb) <= 3
    assert I.hourly("basic", "가", 0)["self"] == 1918 and I.hourly("basic", "나", 1)["self"] == 6394
    assert I.hourly("comprehensive", "가", 0)["self"] == 5748 and I.hourly("comprehensive", "라", 1)["self"] == 15340


def test_income_type_and_month_cost():
    assert I.income_type(3, 4_020_000) == "가" and I.income_type(3, 4_020_001) == "나" and I.income_type(4, 17_000_000) == "마"
    r = T.get_idolbom("2025-06-15", household_size="3인", monthly_income="700만원", hours="60시간", as_of="2026-12-01")
    assert r["type"] == "다" and "537,120원" in r["markdown"]
    r = T.get_idolbom("2025-06-15", household_size=4, monthly_income="450만", hours=80, children=2, as_of="2026-12-01")
    assert r["type"] == "가" and "1,726원" in r["markdown"]            # 다자녀: 본인부담 1,918원의 10% 추가 지원


def test_age_limits():
    assert "생후 3개월부터" in T.get_idolbom("2026-10-15", as_of="2026-12-01")["markdown"]
    assert "36개월 이하만" in T.get_idolbom("2022-01-01", service="영아종일제", as_of="2026-12-01")["markdown"]


def test_recall_helper_never_invents_result():
    r = T.check_recall("○○ 카시트 ABC-100")
    assert r["ok"] and r["live"] is False and "consumer.go.kr" in r["markdown"] and "safetykorea.kr" in r["markdown"]
    assert "리콜 대상입니다" not in r["markdown"] and "리콜되지 않았" not in r["markdown"]
