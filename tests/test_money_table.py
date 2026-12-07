"""지원금·급여 계산을 경계값 표로 고정한다(2026년 기준, 손으로 계산한 값)."""
import pytest

from ttaemachum import tools as t
from ttaemachum.dispatch import run_text

A = "2026-12-07"


@pytest.mark.parametrize("birth,monthly,months_left,total_left", [
    ("2026-10-01", 1_000_000, 22, 16_000_000),   # 0세: 남은 10개월×100만 + 12개월×50만
    ("2025-12-08", 1_000_000, 13, 7_000_000),    # 내일이 첫돌: 아직 0세
    ("2025-12-07", 500_000, 12, 6_000_000),      # 오늘 첫돌: 1세
    ("2024-12-08", 500_000, 1, 500_000),         # 내일 두 돌: 마지막 달
    ("2024-12-07", None, 0, 0),                  # 오늘 두 돌: 대상 아님
])
def test_parent_pay_boundaries(birth, monthly, months_left, total_left):
    a = t.get_parent_pay(birth, as_of=A)["allowance"]
    assert (a["monthly"], a["months_left"], a["total_left"]) == (monthly, months_left, total_left)


def test_daycare_0_and_1():
    a0 = t.get_parent_pay("2026-10-01", daycare=True, as_of=A)["allowance"]
    assert (a0["voucher"], a0["cash"]) == (584_000, 416_000)        # 2026 0세반 부모보육료 58만 4천원
    a1 = t.get_parent_pay("2025-09-01", daycare=True, as_of=A)["allowance"]
    assert (a1["voucher"], a1["cash"]) == (515_000, 0)               # 1세반 51만 5천원, 현금 없음


@pytest.mark.parametrize("answer,want", [("어린이집 다녀요", 0), ("아직 집에서 봐요", 500_000), ("3월부터 보내요", 0)])
def test_daycare_sentence_answers(answer, want):
    r = t.get_parent_pay("2025-09-01", daycare=answer, as_of=A)
    assert r["ok"] and r["allowance"]["cash"] == want


@pytest.mark.parametrize("wage,months,single,total", [
    (300, 12, False, 23_100_000),   # 250×3 + 200×3 + 160×6
    (150, 12, False, 16_200_000),   # 150×6 + 120×6
    (50, 12, False, 8_400_000),     # 하한 70만원
    (300, 18, False, 32_700_000),
    (300, 3, False, 7_500_000),
    (300, 12, True, 24_600_000),    # 한부모 1~3개월 상한 300
])
def test_leave_totals(wage, months, single, total):
    lv = t.get_parent_pay("2026-10-01", monthly_wage=wage * 10_000, leave_months=months, single_parent=single, as_of=A)["leave"]
    assert lv["total"] == total


def test_six_six_and_its_limit():
    lv = t.get_parent_pay("2025-09-01", monthly_wage=3_000_000, partner_leave_months=6, as_of=A)["leave"]
    assert lv["six_six"]["total"] == 26_600_000                    # 250,250,300,300,300,300 + 160×6
    old = t.get_parent_pay("2025-03-01", monthly_wage=3_000_000, partner_leave_months=6, as_of=A)
    assert old["leave"]["six_six"] is None and "18개월" in old["markdown"]


@pytest.mark.parametrize("birth,report,apply60", [
    ("2026-11-20", "2026-12-19", "2027-01-18"),   # 출생일부터 센다(가족관계등록법 제37조)
    ("2026-01-31", "2026-02-28", "2026-03-31"),   # 해당 날이 없으면 그 달 말일
    ("2025-12-31", "2026-01-30", "2026-02-28"),
])
def test_birth_deadlines(birth, report, apply60):
    its = {i["title"]: i["end"] for i in t.get_benefit_deadlines(birth, birth)["items"]}
    assert its["출생신고"] == report
    assert its["아동수당·부모급여 신청(태어난 달부터 받는 기한)"] == apply60


def test_no_60_day_limit_after_2027_01_21():
    titles = [i["title"] for i in t.get_benefit_deadlines("2028-02-29", "2028-03-01")["items"]]
    assert not any("60일" in x or "태어난 달부터 받는 기한" in x for x in titles)


def test_wage_text_forms():
    for w in ("300만원", "3,000,000", "300만 원", 3_000_000):
        out, err = run_text("get_parent_pay", {"birth_date": "2026-10-01", "monthly_wage": w, "as_of": A})
        assert not err and "2,310만원" in out, w


@pytest.mark.parametrize("as_of,want", [("2026-12-07", "2026-12-24"), ("2026-10-01", "2026-10-23"), ("2026-12-26", "2027-01-25")])
def test_parent_pay_next_pay_day(as_of, want):
    from datetime import date
    from ttaemachum.render import _next_pay_day
    assert _next_pay_day(date.fromisoformat(as_of)).isoformat() == want
