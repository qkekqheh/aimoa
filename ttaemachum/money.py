"""부모급여와 육아휴직 급여 계산.

기준(2026-11-29 확인)
- 부모급여(보건복지부, 복지로 「2026년 부모급여 지원 안내」): 만 0세(0~11개월) 월 100만원, 만 1세(12~23개월) 월 50만원.
  어린이집을 이용하면 보육료 바우처를 빼고 차액을 현금으로: 0세 = 바우처 58만 4천원 + 현금 41만 6천원,
  1세 = 1세반 바우처 51만 5천원(현금 차액 없음), 0세반에 다니는 1세는 바우처 58만 4천원.
- 육아휴직 급여(고용보험법 시행령 제95조, 2026-09-18 시행본): 1~3개월 월 통상임금 100%(상한 250만원),
  4~6개월 100%(상한 200만원), 7개월째부터 80%(상한 160만원), 하한은 모두 70만원.
- 6+6 부모육아휴직(같은 영 제95조의3 제1항): 자녀 출생 후 18개월이 될 때까지 부모가 모두 육아휴직을 하면
  첫 6개월은 각자 통상임금 100%, 상한은 첫째·둘째 달 250만원, 셋째 달 300만원, 넷째 달 350만원, 다섯째 달 400만원,
  여섯째 달 450만원(부모가 각각 쓴 개월 수만큼). 7개월째부터는 80%(상한 160만원).
- 한부모(같은 조 제3항): 1~3개월 상한 300만원, 4~6개월 200만원, 7개월째부터 80%·160만원.
- 고용보험에 가입한 근로자 기준이다. 공무원 육아휴직수당은 다른 규정을 따른다(이 계산에 넣지 않음).
- 세전 금액이다. 실제 지급액은 고용센터(고용24)에서 확정한다.
"""
from __future__ import annotations

from datetime import date

from .care import months_old

SOURCE_IDS_ALLOWANCE = ["bokjiro_parent_pay"]
SOURCE_IDS_LEAVE = ["law_eis_95", "law_eis_95_3"]

ALLOWANCE = {0: 1_000_000, 1: 500_000}
VOUCHER = {"0세반": 584_000, "1세반": 515_000}
FLOOR = 700_000
GENERAL = [(3, 1.0, 2_500_000), (6, 1.0, 2_000_000), (None, 0.8, 1_600_000)]   # (몇 개월째까지, 비율, 상한)
SINGLE = [(3, 1.0, 3_000_000), (6, 1.0, 2_000_000), (None, 0.8, 1_600_000)]
SIX_SIX_CAPS = [2_500_000, 2_500_000, 3_000_000, 3_500_000, 4_000_000, 4_500_000]


def won(x: int) -> str:
    man, rest = divmod(int(x), 10_000)
    if rest == 0:
        return f"{man:,}만원"
    tail = f"{rest // 1000}천원" if rest % 1000 == 0 else f"{rest:,}원"
    return f"{man:,}만 {tail}" if man else tail


def parent_allowance(birth: date, ref: date, daycare: bool | None) -> dict:
    m = months_old(birth, ref)
    age = 0 if m < 12 else 1 if m < 24 else None
    out = {"months": m, "age": age, "monthly": None, "cash": None, "voucher": None, "months_left": 0, "total_left": 0}
    if age is None:
        return out
    out["monthly"] = ALLOWANCE[age]
    if daycare:
        if age == 0:
            out["voucher"], out["cash"] = VOUCHER["0세반"], ALLOWANCE[0] - VOUCHER["0세반"]
        else:
            out["voucher"], out["cash"] = VOUCHER["1세반"], 0
    else:
        out["cash"] = ALLOWANCE[age]
    left0 = max(0, 12 - m) if m < 12 else 0
    left1 = 12 if m < 12 else max(0, 24 - m)
    out["months_left"] = left0 + left1                       # 이번 달 포함
    out["total_left"] = left0 * ALLOWANCE[0] + left1 * ALLOWANCE[1]
    return out


def _general_month(k: int, wage: int, table) -> int:
    for upto, rate, cap in table:
        if upto is None or k <= upto:
            return max(FLOOR, min(int(wage * rate), cap))
    raise AssertionError


def leave_pay(wage: int, months: int, partner_months: int | None = None, single_parent: bool = False,
              child_under_18m: bool = True) -> dict:
    """월별 육아휴직 급여(세전). partner_months를 주면 6+6 특례를 견준다."""
    table = SINGLE if single_parent else GENERAL
    general = [_general_month(k, wage, table) for k in range(1, months + 1)]
    six = None
    if partner_months and not single_parent and child_under_18m:
        n = min(months, partner_months, 6)
        six = []
        for k in range(1, months + 1):
            if k <= n:
                six.append(max(FLOOR, min(wage, SIX_SIX_CAPS[k - 1])))
            else:
                six.append(_general_month(k, wage, GENERAL))
        six = {"shared_months": n, "monthly": six, "total": sum(six)}
    skip = None
    if partner_months and six is None:                 # 배우자도 쉰다고 했는데 6+6을 못 붙이는 까닭
        skip = ("한부모 특례로 계산했어요(6+6은 부모가 모두 휴직할 때)" if single_parent else
                "6+6 부모육아휴직제는 아이가 생후 18개월이 되기 전에 부모가 모두 육아휴직을 해야 해요. "
                "지금은 18개월이 지나 일반 기준으로 계산했어요")
    return {"wage": wage, "months": months, "single_parent": single_parent,
            "monthly": general, "total": sum(general), "six_six": six, "six_six_skip": skip}


# ── 공무원 육아휴직수당 ─────────────────────────────────────
# 공무원수당 등에 관한 규정 제11조의3(국가), 지방공무원 수당 등에 관한 규정 제11조의2(지방) — 두 조문 내용이 같다(2026-11-29 확인).
# 월봉급액 기준: 1~6개월 100%(상한 1~3개월 250만원, 4~6개월 200만원), 7개월째 이후 80%(상한 160만원), 하한 70만원.
# 같은 자녀에 부모가 모두 육아휴직하고 두 번째로 휴직한 사람이 공무원이면: 1~6개월 100%, 상한 2개월째까지 250만원·3개월째 300만원·
#   4개월째 350만원·5개월째 400만원·6개월째 450만원, 7개월째부터는 일반 기준.
# 한부모: 1~3개월 상한 300만원, 4개월째부터 일반 기준.
# 지급 기간: 최초 1년. 부모가 모두 각각 3개월 이상 휴직, 한부모, 장애 자녀의 부모는 18개월.
SOURCE_IDS_SERVANT = ["law_servant_11_3", "law_local_servant_11_2"]
SERVANT_SECOND_CAPS = [2_500_000, 2_500_000, 3_000_000, 3_500_000, 4_000_000, 4_500_000]


def servant_leave_pay(salary: int, months: int, partner_months: int | None = None, single_parent: bool = False) -> dict:
    extended = single_parent or bool(partner_months and partner_months >= 3 and months >= 3)
    limit = 18 if extended else 12
    paid = min(months, limit)
    table = SINGLE if single_parent else GENERAL
    general = [_general_month(k, salary, table) for k in range(1, paid + 1)]
    second = None
    if partner_months and not single_parent:
        second = [max(FLOOR, min(salary, SERVANT_SECOND_CAPS[k - 1])) if k <= 6 else _general_month(k, salary, GENERAL)
                  for k in range(1, paid + 1)]
        second = {"monthly": second, "total": sum(second)}
    return {"wage": salary, "months": months, "paid_months": paid, "limit": limit, "single_parent": single_parent,
            "monthly": general, "total": sum(general), "second": second, "servant": True}
