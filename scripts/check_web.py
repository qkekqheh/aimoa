"""체험 화면(web/)의 자바스크립트 계산이 파이썬 계산과 글자 하나까지 같은지 확인한다.

  python scripts/check_web.py            # 기본 3,000여 건
  python scripts/check_web.py 20000      # 건수를 늘려서

하는 일
  1. 생년월일·기준일·선택 인자를 여러 가지로 섞어 입력을 만든다(난수 씨앗 고정 → 매번 같은 입력).
  2. 파이썬(ttaemachum.dispatch.run_text)으로 기대 결과를 만든다.
  3. node로 web/engine.js를 같은 입력에 돌려 결과를 비교한다(web/check.js).
"""
import json
import pathlib
import random
import subprocess
import sys
import tempfile
from datetime import date, timedelta

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ttaemachum.dispatch import run_text  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
rng = random.Random(20261128)

EDGE_BIRTHS = [
    "2024-02-29", "2020-02-29", "2016-02-29", "2025-01-31", "2025-03-31", "2025-05-31", "2025-08-31",
    "2025-10-31", "2025-12-31", "2026-01-29", "2026-01-30", "2026-01-31", "2026-08-31", "2026-11-30",
    "2017-01-01", "2017-12-31", "2016-12-31", "2018-01-01", "2023-12-31", "2024-01-01", "2027-01-20",
    "2027-01-21", "2026-04-25", "2026-11-20", "2025-06-15", "2027-03-02", "2012-01-01", "2026-08-31",
    "2026-09-01", "2014-06-30", "2015-03-01", "2013-12-15",
]
EDGE_ASOF = ["2026-12-15", "2026-11-28", "2026-12-31", "2027-01-01", "2027-01-20", "2027-01-21",
             "2027-02-28", "2027-03-01", "2028-02-29", "2026-09-21", "2027-04-30", "2027-05-01"]
BAD_DATES = ["어제", "", "2025-13-01", "2025-02-30", "25-06-15", "2025/06", "abc", "2025-06-15T00:00",
             "작년 크리스마스", "20251301", "0000-00-00", "9999-12-15", "1899-12-31", "1900-01-01",
             "2200-12-31", "2201-01-01", "99999999999-01-01", "0025-06-15", "250615", "2025-6-15", "2025-06-015"]
ALT_FORMATS = ["%Y.%-m.%-d", "%Y%m%d", "%Y년 %-m월 %-d일", "%Y/%m/%d", " %Y-%m-%d "]


DONE_OPTS = ["생후 6개월까지", "6개월 접종까지 다 맞았어요", "12개월", "18개월까지", "2개월", "36개월", "0개월",
             "B형간염, BCG", "DTaP 3차", "건강검진 2차", "5가 2차", "펜탁심 3차", "일본뇌염 2차", "독감", "로타 1차",
             "로타 3회", "콧물약", "1차", "B형간염 다 맞았어요", "구강검진", "dtap-ipv/hib 3차", "A형간염",
             "MMR, 수두", "건강검진, 구강검진 1차", "", " , ", "Tdap", "HPV", "검진 5차", ["B형간염", "BCG"],
             "테트락심 4차；", "결핵、폐렴구균 2차", "Hib 4차 완료", "일본뇌염 생백신 2차", "홍역 2차",
             "수두 빼고 다 맞았어요", "MMR 안 맞았어요", "독감은 아직", "B형간염 1,2차 맞았어요", "B형간염 1차, 2차",
             "15가 2차", "치과 검진", "A형 독감", "Hepatitis B 3차", "돌 전 접종은 다 맞았어요", "돌 접종까지",
             "DPT 3차", "프리베나", "120000개월", "DTaP 99999차", "펜탁심 3차", "6가 3차", "수두는", "B형간염이"]
DETAIL_OPTS = ["full", "short", "짧게", "간단히", "자세히", "전체", "요약", "길게", ""]
DOSE_NAMES = ["B형간염", "DTaP", "폴리오", "Hib", "폐렴구균", "로타", "MMR", "A형간염", "일본뇌염", "건강검진", "구강검진"]


def random_done():
    if rng.random() < 0.6:
        return rng.choice(DONE_OPTS)
    parts = []
    for _ in range(rng.randrange(1, 4)):
        r = rng.random()
        if r < 0.4:
            parts.append(f"{rng.choice(DOSE_NAMES)} {rng.randrange(0, 7)}차")
        elif r < 0.6:
            parts.append(f"생후 {rng.randrange(0, 40)}개월까지")
        else:
            parts.append(rng.choice(DOSE_NAMES))
    return ", ".join(parts)


def rand_date(lo: date, hi: date) -> date:
    return lo + timedelta(days=rng.randrange((hi - lo).days + 1))


def pick_as_of() -> date:
    if rng.random() < 0.3:
        return date.fromisoformat(rng.choice(EDGE_ASOF))
    return rand_date(date(2026, 1, 1), date(2029, 12, 31))


def pick_birth(as_of: date) -> date:
    r = rng.random()
    if r < 0.2:
        return date.fromisoformat(rng.choice(EDGE_BIRTHS))
    if r < 0.3:                                   # 출산 예정일(앞날)과 범위 밖
        return as_of + timedelta(days=rng.randrange(0, 340))
    if r < 0.6:                                   # 영아
        return as_of - timedelta(days=rng.randrange(0, 800))
    if r < 0.63:                                  # 나이가 범위를 넘는 경우
        return as_of - timedelta(days=rng.randrange(4700, 5200))
    return as_of - timedelta(days=rng.randrange(0, 4760))


def fmt(d: date) -> str:
    if rng.random() < 0.08:
        return d.strftime(rng.choice(ALT_FORMATS))
    return d.isoformat()


def maybe(args: dict, key: str, values, p: float = 0.5) -> None:
    if rng.random() < p:
        args[key] = rng.choice(values)


def make_case() -> tuple[str, dict]:
    as_of = pick_as_of()
    birth = pick_birth(as_of)
    args: dict = {"birth_date": fmt(birth), "as_of": fmt(as_of)}
    if rng.random() < 0.03:
        args["birth_date"] = rng.choice(BAD_DATES)
    if rng.random() < 0.02:
        args["as_of"] = rng.choice(BAD_DATES[2:])
    tool = rng.choice(["get_due_now", "get_due_now", "get_child_schedule", "get_benefit_deadlines",
                       "get_next_dose", "export_calendar", "export_calendar_ics"])
    opts_je = ["inactivated", "live", "생백신", "불활성화", "사백신", "LIVE", "mrna"]
    opts_rota = [0, 2, 3, "2", "3", 1, 4, "모름"]
    opts_order = [1, 2, 3, "2", 0, -1, "둘째", 5]
    opts_cat = ["all", "vaccine", "checkup", "benefit", "접종", "검진", "지원금", "예방접종", "전체", "기타"]
    if tool in ("get_due_now", "get_child_schedule", "export_calendar", "export_calendar_ics") and rng.random() < 0.3:
        args["done"] = random_done()
    if tool in ("get_due_now", "get_child_schedule"):
        maybe(args, "detail", DETAIL_OPTS, 0.25)
    if tool != "export_calendar_ics":
        maybe(args, "format", ["text", "markdown", "TEXT"], 0.15)
    if tool == "get_due_now":
        maybe(args, "days_ahead", [7, 14, 30, 60, 90, 180, 365, 5, 400, "30", "한 달", 0])
        maybe(args, "category", opts_cat, 0.4)
        maybe(args, "je_vaccine", opts_je, 0.3)
        maybe(args, "rota_doses", opts_rota, 0.3)
        maybe(args, "birth_order", opts_order, 0.3)
    elif tool == "get_child_schedule":
        maybe(args, "scope", ["preschool", "all", "전체", "취학전", "취학 전", "12세", "성인"], 0.5)
        maybe(args, "category", opts_cat, 0.4)
        maybe(args, "je_vaccine", opts_je, 0.3)
        maybe(args, "rota_doses", opts_rota, 0.3)
        maybe(args, "birth_order", opts_order, 0.3)
    elif tool == "get_benefit_deadlines":
        maybe(args, "birth_order", opts_order, 0.6)
    elif tool == "get_next_dose":
        args["vaccine"] = rng.choice(["hepa", "je_inactivated", "je_live", "flu", "hepa", "flu",
                                      "A형간염", "일본뇌염", "독감", "인플루엔자", "dtap", "MMR", "폐렴구균",
                                      "일본뇌염 생백신", "HepA", ""])
        r = rng.random()
        if r < 0.75:
            first = birth + timedelta(days=rng.randrange(150, 1500))
        elif r < 0.85:
            first = birth + timedelta(days=rng.randrange(-30, 200))
        elif r < 0.95:
            first = as_of + timedelta(days=rng.randrange(-400, 60))
        else:
            first = None
        if first is None:
            args["first_dose_date"] = rng.choice(BAD_DATES)
        else:
            args["first_dose_date"] = fmt(first)
    else:
        maybe(args, "months_ahead", [1, 3, 6, 12, 24, 36, 0, 40, "12", "일 년"], 0.6)
        maybe(args, "je_vaccine", opts_je, 0.3)
        maybe(args, "rota_doses", opts_rota, 0.3)
        maybe(args, "birth_order", opts_order, 0.3)
        if tool == "export_calendar_ics":
            tool, args["format"] = "export_calendar", "ics"
        if rng.random() < 0.3:
            args["_base_url"] = "https://example.invalid"
    if rng.random() < 0.02:
        args.pop("birth_date", None)
    return tool, args


def main() -> int:
    cases = []
    for _ in range(N):
        tool, args = make_case()
        base_url = args.pop("_base_url", None)
        text, failed = run_text(tool, args, base_url)
        cases.append({"tool": tool, "args": args, "base_url": base_url, "text": text, "failed": failed})
    kinds: dict[str, int] = {}
    for c in cases:
        key = c["tool"] + (" (오류)" if c["failed"] else "")
        kinds[key] = kinds.get(key, 0) + 1
    print("입력 %d건:" % len(cases), ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())))
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "cases.json"
        path.write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
        return subprocess.run(["node", str(ROOT / "web" / "check.js"), str(path)]).returncode


if __name__ == "__main__":
    sys.exit(main())
