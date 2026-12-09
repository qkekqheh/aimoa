"""일정 계산 엔진.

생년월일 하나로 접종·검진·지원금 일정을 만든다. 저장하는 것은 없다(상태 없음).
같은 입력이면 언제나 같은 결과가 나온다. '오늘'이 필요한 계산은 기준일(as_of)을 받는다.
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field
from datetime import date, timedelta

from . import rules
from .dates import (
    ONE_DAY, DateInputError, add_months, add_years, iso, month_end,
    month_start, parse_date, today_kst,
)

MAX_AGE_YEARS = 13        # 만 13세 생일부터는 대상이 아니다(다루는 범위: 출생 ~ 만 12세)
MAX_FUTURE_DAYS = 300     # 출산 예정일은 이만큼 뒤까지만 받는다
ROTA_IDS = ("rv1", "rv2", "rv3")


class InputError(ValueError):
    """이용자에게 그대로 보여 줄 수 있는 입력 오류. hint는 어떻게 고치면 되는지."""

    def __init__(self, message: str, hint: str | None = None):
        super().__init__(message)
        self.hint = hint or ("아이 생년월일을 2025-06-15 같은 형식으로 알려 주세요. "
                             "기준일을 함께 말한다면 같은 형식으로 알려 주세요.")


@dataclass
class Item:
    id: str
    category: str                 # "접종" | "검진" | "지원금"
    kind: str                     # "action"(기간 안에 할 일) | "deadline"(넘기면 손해) | "period"(지급 기간 안내)
    title: str                    # 짧은 이름: "DTaP 1차", "영유아 건강검진 2차"
    subject: str                  # 감염병·제도 이름
    label: str                    # 공식 시기 표현: "생후 2개월"
    start: date | None
    end: date | None
    notes: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    stage: str = "preschool"
    show_end: bool = True         # 종료일을 근거 있는 날짜로 말할 수 있는지
    order: int = 0                # 표에 보여 줄 순서(같은 날 시작하는 항목끼리)
    done: bool = False            # 이용자가 맞았다고(받았다고) 알려 준 항목
    waiting: str = ""             # 앞 차수를 아직 맞지 않아 날짜가 정해지지 않은 항목(예: "1차 맞고 1개월 뒤")

    def status(self, as_of: date) -> tuple[str, int | None]:
        """("예정"|"지금"|"지남"|"확인", 일수).

        예정=시작까지 남은 날, 지금=끝까지 남은 날, 지남=끝난 뒤 지난 날.
        종료일을 근거 있게 말할 수 없는 항목은 '지남' 대신 '확인'을 돌려주고 일수를 세지 않는다.
        """
        if self.start and as_of < self.start:
            return "예정", (self.start - as_of).days
        if self.end is None:
            return "지금", None
        if as_of <= self.end:
            return "지금", (self.end - as_of).days if self.show_end else None
        if not self.show_end:
            return "확인", None
        return "지남", (as_of - self.end).days

    def to_dict(self, as_of: date) -> dict:
        state, days = self.status(as_of)
        return {
            "id": self.id,
            "category": self.category,
            "kind": self.kind,
            "title": self.title,
            "subject": self.subject,
            "when": self.label,
            "start": iso(self.start),
            "end": iso(self.end) if self.show_end else None,
            "status": state,
            "days": days,
            "notes": list(self.notes),
            "sources": list(self.sources),
            "done": self.done,
        }


# ─────────────────────────────────────────────────────────────
# 입력 확인
# ─────────────────────────────────────────────────────────────
def resolve_inputs(birth_date: str, as_of: str | None = None, approx_ok: bool = False) -> tuple[date, date, bool]:
    """(생년월일, 기준일, 출산 예정일 여부)를 돌려준다.

    approx_ok: 개월 수로만 답이 정해지는 도구(분유량·우는 아기·육아대백과·성장·밤 진료)는
    '15개월'처럼 나이만 말해도 대략의 생년월일로 계산한다. 기한·금액 도구는 생년월일을 다시 묻는다.
    """
    from .dates import age_only, birth_from_age
    try:
        ref = parse_date(as_of, "기준일") if as_of else today_kst()
        age = age_only(birth_date)
        if age and approx_ok:
            birth = birth_from_age(age[0], age[1], ref)
        elif approx_ok and (ym := re.fullmatch(r"\s*(\d{4})\s*(?:년|-|\.|/)\s*(\d{1,2})\s*(?:월)?\s*(?:생|에\s*태어났\w*|출생)?\s*", str(birth_date or ""))) \
                and 1 <= int(ym.group(2)) <= 12:
            birth = date(int(ym.group(1)), int(ym.group(2)), 15)   # 연·월만: 개월 수로 정해지는 답이라 그 달 가운데로 본다
        else:
            birth = parse_date(birth_date, "생년월일")
    except DateInputError as exc:
        raise InputError(str(exc)) from exc
    if birth > ref + timedelta(days=MAX_FUTURE_DAYS):
        raise InputError(
            f"{birth.isoformat()}은(는) 기준일({ref.isoformat()})에서 너무 먼 미래입니다. "
            "출산 예정일은 약 10개월 뒤까지만 계산할 수 있습니다.",
            "출산 예정일이나 생년월일을 다시 확인해 알려 주세요.")
    if add_years(birth, MAX_AGE_YEARS) <= ref:
        raise InputError(
            f"생년월일 {birth.isoformat()}은(는) 기준일({ref.isoformat()})에 이미 만 {MAX_AGE_YEARS}세 이상이라 "
            "계산 범위를 벗어납니다. 이 도구는 출생부터 만 12세까지의 일정을 다룹니다.",
            "만 12세 이하 아이의 생년월일을 알려 주세요.")
    return birth, ref, birth > ref


# ─────────────────────────────────────────────────────────────
# 기간 계산
# ─────────────────────────────────────────────────────────────
def window(birth: date, timing: tuple) -> tuple[date, date | None, bool]:
    """공식 시기 표현을 (시작일, 종료일, 종료일을 날짜로 말할 수 있는지)로 바꾼다.

    근거: 2026년 국가예방접종 지침 '접종 시기 기준'
      - 주: 1주=7일. '생후 4주 이내'는 출생일을 포함해 28일째까지
      - 개월: O개월은 O개월이 되는 날부터 (O+1)개월이 되기 전날까지
      - 세: 4~6세는 4세 생일부터 6세 생일 전날까지(지침 예시)
    """
    kind = timing[0]
    if kind == "w":
        return birth, birth + timedelta(days=7 * timing[1] - 1), True
    if kind == "d":
        return birth + timedelta(days=timing[1]), birth + timedelta(days=timing[2]), True
    if kind == "m":
        return add_months(birth, timing[1]), add_months(birth, timing[2] + 1) - ONE_DAY, True
    if kind == "y":
        first, last = timing[1], timing[2]
        if first == last:
            # 한 해만 적힌 항목('만 6세'): 지침에 계산 예시가 없어 시작일만 근거 있는 날짜로 본다
            return add_years(birth, first), add_years(birth, first + 1) - ONE_DAY, False
        upto = last + 1 if rules.YEAR_RANGE_END_INCLUSIVE else last
        return add_years(birth, first), add_years(birth, upto) - ONE_DAY, True
    if kind == "from_m":
        return add_months(birth, timing[1]), None, False
    if kind == "cohort_year":
        return date(birth.year + timing[1], 1, 1), None, False
    raise ValueError(f"알 수 없는 시기 형식: {timing!r}")


# ─────────────────────────────────────────────────────────────
# 항목 만들기
# ─────────────────────────────────────────────────────────────
def vaccine_items(birth: date, je_vaccine: str = "inactivated", rota_doses: int = 0,
                  scope: str = "preschool") -> list[Item]:
    items: list[Item] = []
    for index, v in enumerate(rules.VACCINES):
        if scope != "all" and v["stage"] != "preschool":
            continue
        only = v.get("only") or {}
        if "je" in only and only["je"] != je_vaccine:
            continue
        if "rota" in only and rota_doses == 2:
            continue                      # 2회 접종 백신이면 3차는 없다
        start, end, end_known = window(birth, v["timing"])
        notes = list(v.get("notes", []))
        if v["id"] == "rv3" and rota_doses == 3:
            notes = []                    # 3회 백신이라고 알려 준 경우 조건 설명은 뺀다
        if v["timing"][0] == "y" and v["timing"][1] != v["timing"][2]:
            notes.append(rules.YEAR_RANGE_NOTE)
        name = rules.DISPLAY_NAME.get(v["vaccine"], v["vaccine"])
        items.append(Item(
            id=v["id"], category="접종", kind="action",
            title=f'{name} {v["dose"]}', subject=v["disease"], label=v["label"],
            start=start, end=end, notes=notes, sources=list(rules.VACCINE_SOURCES),
            stage=v["stage"], show_end=end_known and not v.get("approx", False), order=index,
        ))
    # 로타바이러스 1차를 시작할 수 있는 마지막 날 (넘기면 접종 자체를 시작할 수 없다)
    earliest = birth + timedelta(days=rules.ROTA_FIRST_DOSE_MIN_DAYS)
    items.append(Item(
        id="rv_start_limit", category="접종", kind="deadline",
        title="로타바이러스 1차를 시작할 수 있는 마지막 날", subject="로타바이러스",
        label="생후 14주 6일까지",
        start=birth, end=birth + timedelta(days=rules.ROTA_FIRST_DOSE_MAX_DAYS),
        notes=[f"로타바이러스 백신은 생후 6주({earliest.isoformat()})부터 맞을 수 있고, 생후 14주 6일까지 1차를 "
               f"시작해 생후 8개월 0일({rota_complete_by(birth).isoformat()})까지 마쳐야 합니다."],
        sources=["NIP_GUIDE"], order=len(rules.VACCINES),
    ))
    return items


def rota_complete_by(birth: date) -> date:
    """로타바이러스 백신을 맞을 수 있는 마지막 날(생후 8개월 0일)."""
    return add_months(birth, rules.ROTA_COMPLETE_BY_MONTHS)


def checkup_items(birth: date) -> list[Item]:
    items = []
    for index, c in enumerate(rules.CHECKUPS):
        start, end, _ = window(birth, c["timing"])
        name = "영유아 건강검진" if c["kind"] == "건강검진" else "영유아 구강검진"
        items.append(Item(
            id=c["id"], category="검진", kind="deadline",
            title=f'{name} {c["round"]}', subject=name, label=c["label"],
            start=start, end=end, sources=list(rules.CHECKUP_SOURCES), order=index,
        ))
    return items


def _month_index(birth: date, months: int) -> date:
    """태어난 달을 0으로 세어 months번째 달의 1일. 날짜(일)에 영향받지 않는다."""
    return add_months(month_start(birth), months)


def benefit_items(birth: date, birth_order: int = 1, as_of: date | None = None) -> list[Item]:
    """출생신고·지원금 항목.

    - 출생 관련 기한, 부모급여, 첫만남이용권은 현행 금액으로 안내할 수 있는 출생아에게만 만든다.
    - as_of를 주면 끝난 지 1년이 넘은 기한은 뺀다(지난 일을 길게 늘어놓지 않기 위해).
    - 2027-01-21 이후 출생아는 60일 신청 기한이 없다(개정 아동수당법).
    """
    b = rules.BENEFIT
    items: list[Item] = []
    current_rules = birth >= parse_date(b["birth_benefits_from"])
    new_law = birth >= parse_date(b["new_law_from"])
    new_law_note = rules.NEW_LAW_NOTE

    def keep(end: date) -> bool:
        return as_of is None or end >= as_of - timedelta(days=b["deadline_keep_days"])

    if current_rules:
        # 출생신고: 출생 후 1개월 이내, 출생일부터 센다(가족관계등록법 제37조·제44조)
        end = add_months(birth, b["birth_report_months"]) - ONE_DAY
        if keep(end):
            items.append(Item(
                id="birth_report", category="지원금", kind="deadline",
                title="출생신고", subject="출생신고", label="출생 후 1개월 이내",
                start=birth, end=end,
                notes=["출생신고 기간은 태어난 날부터 셉니다. 표의 날짜가 마지막 날입니다."],
                sources=["FAMILY_ACT"], order=0,
            ))
        # 아동수당·부모급여 소급 신청: 출생일 포함 60일 이내 (2027-01-21 전 출생아)
        end = birth + timedelta(days=b["retro_apply_days"] - 1)
        if not new_law and keep(end):
            late = end + ONE_DAY
            if as_of is not None and as_of >= late:
                # 기한이 이미 지났다: 놓친 금액보다 지금 할 일을 말한다
                # 그래도 할 수 있는 일: 이번 달 안에 신청하면 이번 달 치부터 받는다(다음 달로 넘기면 한 달 치가 더 빠진다)
                import calendar
                last = date(as_of.year, as_of.month, calendar.monthrange(as_of.year, as_of.month)[1])
                age_m = (as_of.year - birth.year) * 12 + as_of.month - birth.month
                pay_m = b["parent_pay_0"] if age_m < 12 else (b.get("parent_pay_1") or 500_000) if age_m < 24 else 0
                more = (pay_m + b["child_allowance"]) // 10000
                loss_note = (f"기한이 지났으니 아직 신청하지 않았다면 이번 달 말일({last.isoformat()}) 전에 신청하세요. "
                             f"신청한 달 치부터 나오므로, 다음 달로 넘기면 {as_of.strftime('%Y-%m')}분 "
                             f"{'부모급여·' if pay_m else ''}아동수당 {more}만원이 더 빠집니다.")
            else:
                # 기한 다음 날 신청하면 신청한 달 치부터 받으므로, 태어난 달부터 그 전달까지가 빠진다
                lost = [_month_index(birth, k)
                        for k in range((late.year - birth.year) * 12 + late.month - birth.month)]
                pay, allowance = len(lost) * b["parent_pay_0"], len(lost) * b["child_allowance"]
                loss_note = (f"기한 다음 날({late.isoformat()}) 신청하면 "
                             f"{'·'.join(m.strftime('%Y-%m') for m in lost)}분 부모급여 {pay // 10000}만원과 "
                             f"아동수당 {allowance // 10000}만원, 모두 {(pay + allowance) // 10000}만원을 "
                             "받지 못합니다(기본 금액 기준).")
            items.append(Item(
                id="retro_apply", category="지원금", kind="deadline",
                title="아동수당·부모급여 신청(태어난 달부터 받는 기한)", subject="아동수당·부모급여",
                label="출생일 포함 60일 이내", start=birth, end=end,
                notes=["아동수당·부모급여는 표의 날짜까지 신청하면 태어난 달 치부터 받습니다. "
                       "넘기면 신청한 달 치부터 받습니다. " + loss_note],
                sources=["CHILD_ACT", "BOKJIRO_PARENT"], order=1,
            ))
        # 부모급여
        pay_sources = ["CHILD_ACT", "CHILD_DECREE", "BOKJIRO_PARENT"] + (["CHILD_ACT_2027"] if new_law else [])
        items.append(Item(
            id="parent_pay_0", category="지원금", kind="period",
            title=f'부모급여 월 {b["parent_pay_0"] // 10000}만원', subject="부모급여",
            label="0~11개월", start=birth, end=month_end(_month_index(birth, 11)),
            notes=[f'부모급여는 매월 {b["pay_day"]}일에 나옵니다. 0세 때 어린이집을 다니면 보육료를 뺀 차액'
                   "(2026년 기준 월 41만 6천원)을 현금으로 받습니다."] + ([new_law_note] if new_law else []),
            sources=pay_sources, order=2,
        ))
        items.append(Item(
            id="parent_pay_1", category="지원금", kind="period",
            title=f'부모급여 월 {b["parent_pay_1"] // 10000}만원', subject="부모급여",
            label="12~23개월", start=_month_index(birth, 12), end=month_end(_month_index(birth, 23)),
            notes=["1세 때 어린이집을 다니면 부모급여 대신 보육료를 지원받아 현금 차액이 없습니다(2026년 기준)."],
            sources=pay_sources, order=3,
        ))
    # 아동수당: 13세 생일이 속한 달의 전달까지
    if birth.year >= b["child_allowance_first_birth_year"]:
        until = month_end(_month_index(birth, 12 * b["child_allowance_until_age"] - 1))
        items.append(Item(
            id="child_allowance", category="지원금", kind="period",
            title=f'아동수당 월 {b["child_allowance"] // 10000}만원', subject="아동수당",
            label="만 13세 생일이 속한 달의 전달까지", start=birth, end=until,
            notes=["아동수당은 2026년에 9세 미만까지 지급하고 해마다 한 살씩 넓혀 2030년부터 13세 미만까지 지급합니다. "
                   + (f'{b["child_allowance_first_birth_year"]}년에 태어난 아이는 특례로 2026년부터 2029년까지 '
                      "나이와 관계없이 매달 받습니다. "
                      if birth.year == b["child_allowance_first_birth_year"] else "")
                   + "비수도권·인구감소지역은 금액이 더해집니다."],
            sources=["CHILD_ACT", "CHILD_DECREE"], order=4,
        ))
    if current_rules:
        # 첫만남이용권
        amount = b["first_meet_first"] if birth_order <= 1 else b["first_meet_later"]
        order_text = "첫째" if birth_order <= 1 else "둘째 이후"
        end = add_years(birth, b["first_meet_use_years"]) - ONE_DAY
        if keep(end):
            note = ("첫만남이용권은 기한이 지나면 남은 금액을 쓸 수 없습니다. "
                    "표의 날짜는 태어난 날부터 세어 2년이 되는 날입니다.")
            if new_law:
                note += rules.NEW_LAW_FIRST_MEET_NOTE
            items.append(Item(
                id="first_meet", category="지원금", kind="deadline",
                title=f"첫만남이용권 {amount // 10000}만원({order_text}) 사용 기한", subject="첫만남이용권",
                label="출생한 날부터 2년이 되는 날까지", start=birth, end=end, notes=[note],
                sources=["CHILD_ACT", "CHILD_DECREE"] + (["CHILD_ACT_2027"] if new_law else []), order=5,
            ))
    return items


def all_items(birth: date, *, je_vaccine: str = "inactivated", rota_doses: int = 0,
              birth_order: int = 1, scope: str = "preschool", as_of: date | None = None,
              categories: tuple[str, ...] = ("접종", "검진", "지원금")) -> list[Item]:
    items: list[Item] = []
    if "접종" in categories:
        items += vaccine_items(birth, je_vaccine, rota_doses, scope)
    if "검진" in categories:
        items += checkup_items(birth)
    if "지원금" in categories:
        items += benefit_items(birth, birth_order, as_of)
    return items


# 앞 차수를 맞은 날에 따라 시기가 정해지는 접종: (뒤 차수, 앞 차수, 짧은 안내)
SERIES_AFTER = {"ijev2": ("ijev1", "1차 맞고 1개월 뒤"), "ijev3": ("ijev1", "1차 맞고 1년 뒤"),
                "ljev2": ("ljev1", "1차 맞고 12개월 뒤"), "hepa2": ("hepa1", "1차 맞고 6개월 뒤부터")}


def hold_series(items: list[Item]) -> list[Item]:
    """앞 차수를 아직 맞지 않은 뒤 차수는 '지금'으로 보이지 않게 표시한다(1·2차가 함께 '지금'으로 보여 헷갈리던 문제)."""
    by_id = {i.id: i for i in items}
    for it in items:
        dep = SERIES_AFTER.get(it.id)
        it.waiting = ""
        if dep and dep[0] in by_id and not by_id[dep[0]].done and not it.done:
            it.waiting = dep[1]
    return items


def flu_season_note(birth: date, as_of: date) -> str | None:
    """지금 진행 중인 인플루엔자 절기 안내(대상일 때만)."""
    for s in rules.FLU_SEASONS:
        start, end = parse_date(s["start"]), parse_date(s["end"])
        born_from, born_to = parse_date(s["born_from"]), parse_date(s["born_to"])
        if start <= as_of <= end and born_from <= birth <= born_to \
                and add_months(birth, 6) <= as_of:
            return s["text"]
    return None


# ─────────────────────────────────────────────────────────────
# 묶기: 같은 날 같은 기간인 접종은 한 번 방문으로 묶는다
# ─────────────────────────────────────────────────────────────
def group_visits(items: list[Item]) -> list[dict]:
    groups: dict[tuple, dict] = {}
    for it in items:
        key = (it.category, it.kind, it.start, it.end, it.label)
        g = groups.setdefault(key, {"category": it.category, "kind": it.kind, "label": it.label,
                                     "start": it.start, "end": it.end,
                                     "show_end": it.show_end, "items": []})
        g["items"].append(it)
    return sorted(groups.values(),
                  key=lambda g: (g["start"] or date.max, min(i.order for i in g["items"]),
                                 g["end"] or date.max, g["label"]))
