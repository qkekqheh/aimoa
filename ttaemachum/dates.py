"""날짜 계산 도우미.

모든 날짜 계산은 여기서만 한다. 언어모델이 날짜를 직접 계산하지 않도록
도구가 결과 날짜를 만들어 돌려주는 것이 이 에이전트의 핵심 설계다.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta, timezone

# 한국 표준시(UTC+9). 한국은 서머타임이 없어 고정 오프셋으로 충분하다.
KST = timezone(timedelta(hours=9), name="KST")

ONE_DAY = timedelta(days=1)


def kst_str(fmt: str = "%Y-%m-%d", ts: float | None = None) -> str:
    """서버 시간대(컨테이너는 보통 UTC)와 상관없이 한국 시각 문자열."""
    import time as _t
    return datetime.fromtimestamp(_t.time() if ts is None else ts, KST).strftime(fmt)


def today_kst() -> date:
    """서버가 어느 나라에 있든 '오늘'은 한국 날짜로 본다."""
    return datetime.now(KST).date()


def add_months(d: date, months: int) -> date:
    """d에 months개월을 더한다.

    해당 일이 없는 달이면(예: 8월 31일 + 6개월, 2월 29일 + 1년) 다음 달 1일로 넘긴다.
    '생후 O개월이 되는 날'을 하루라도 이르게 잡지 않기 위해서다. 접종에는 최소 접종 연령이 있어
    시작일은 늦는 쪽이 안전하고, 기한은 이 날짜의 전날로 계산하므로 그 달 말일이 된다.
    """
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    last = calendar.monthrange(y, m)[1]
    if d.day <= last:
        return date(y, m, d.day)
    return date(y + (m // 12), m % 12 + 1, 1)


def add_years(d: date, years: int) -> date:
    return add_months(d, 12 * years)


def month_start(d: date) -> date:
    return date(d.year, d.month, 1)


def month_end(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


class DateInputError(ValueError):
    """사용자가 준 날짜를 해석할 수 없을 때."""


# 받는 연도 범위. 이 밖의 날짜는 계산 도중 오류가 나지 않도록 입력 단계에서 돌려보낸다.
MIN_YEAR, MAX_YEAR = 1900, 2200


def parse_date(text: str, field: str = "날짜") -> date:
    """'2025-06-15', '2025.6.15', '20250615', '2025년 6월 15일' 형식을 받는다."""
    if isinstance(text, date):
        return text
    if text is None:
        raise DateInputError(f"{field}가 비어 있습니다. 예: 2025-06-15")
    raw = str(text).strip()
    if age_only(raw):
        raise DateInputError(
            f"'{raw}'처럼 개월 수만으로는 날짜(접종·지원금 기한)를 계산할 수 없어요. "
            f"{field}을 알려 주세요. 예: 2025-06-15")
    rel = {"재작년": -2, "작년": -1, "지난해": -1, "올해": 0, "금년": 0, "내년": 1}
    mrel = re.match(r"^\s*(재작년|작년|지난해|올해|금년|내년)\s*", raw)
    if mrel:                                                             # '작년 6월 15일' → 연도를 채운다(한국 시각 기준)
        raw = f"{today_kst().year + rel[mrel.group(1)]}년 " + raw[mrel.end():]
    txt = re.sub(r"T\d{1,2}:\d{2}.*$", "", raw)                       # 2025-06-15T00:00:00
    txt = re.sub(r"\s*[(（][월화수목금토일]요?일?[)）]\s*$", "", txt)   # 2025-06-15 (일)
    txt = re.sub(r"\s*(에\s*)?(태어났\w*|태어남|출생|생|일생|예정)\s*$", "", txt)
    txt = re.sub(r"(일)생$", r"\1", txt)
    m3 = re.fullmatch(r"(\d{2,4})\s+(\d{1,2})\s+(\d{1,2})", txt.strip())
    if m3:                                                               # 2025 6 15
        txt = "-".join(m3.groups())
    cleaned = (
        txt.replace("년", "-").replace("월", "-").replace("일", "")
        .replace(".", "-").replace("/", "-").replace(" ", "")
    ).strip("-")
    parts: list[str]
    if cleaned.isdigit() and len(cleaned) == 8:
        parts = [cleaned[:4], cleaned[4:6], cleaned[6:]]
    else:
        parts = [p for p in cleaned.split("-") if p]
    if len(parts) == 2 and all(p.isdigit() for p in parts):
        if len(parts[0]) == 4:
            raise DateInputError(f"{field} '{raw}'에 날짜(며칠)가 빠져 있어요. 며칠에 태어났는지도 알려 주세요. 예: 2025-06-15")
        raise DateInputError(f"{field} '{raw}'에 연도가 빠져 있어요. 몇 년인지도 알려 주세요. 예: 2025-06-15")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise DateInputError(
            f"{field} '{raw}'을(를) 날짜로 읽을 수 없습니다. 예: 2025-06-15"
        )
    if len(parts[0]) == 2:
        # 아이 날짜만 다루므로 두 자리 연도는 20YY로 읽는다('25.6.15' → 2025-06-15). 서기 25년으로 읽지 않는다.
        parts[0] = "20" + parts[0]
    if len(parts[0]) != 4:
        raise DateInputError(f"{field} '{raw}'의 연도를 네 자리로 적어 주세요. 예: 2025-06-15")
    try:
        result = date(int(parts[0]), int(parts[1]), int(parts[2]))
    except (ValueError, OverflowError) as exc:
        raise DateInputError(
            f"{field} '{raw}'은(는) 없는 날짜입니다. 예: 2025-06-15"
        ) from exc
    if not MIN_YEAR <= result.year <= MAX_YEAR:
        raise DateInputError(
            f"{field} '{raw}'은(는) 계산할 수 있는 범위({MIN_YEAR}~{MAX_YEAR}년)를 벗어납니다. 예: 2025-06-15")
    return result


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def age_text(birth: date, on: date) -> str:
    """기준일의 나이를 '생후 17개월 13일, 만 1세'처럼 적는다."""
    if on < birth:
        return f"출생 {(birth - on).days}일 전"
    months = (on.year - birth.year) * 12 + (on.month - birth.month)
    if add_months(birth, months) > on:
        months -= 1
    days = (on - add_months(birth, months)).days
    years = months // 12
    if months < 1:
        return f"생후 {(on - birth).days}일"
    if years >= 6:
        return f"만 {years}세, 생후 {months}개월"
    return f"생후 {months}개월 {days}일, 만 {years}세"


_AGE = re.compile(r"^\s*(?:생후\s*)?(\d{1,3})\s*(개월|달|주|일)\s*(?:째|차|된|됐어요|아기|아이|이에요|예요)?\s*$")


_YEARS = re.compile(r"^\s*(?:만\s*)?(\d{1,2})\s*(?:살|세)\s*(?:이에요|예요|아이|아기)?\s*$")
_DOL = {"돌": 12, "첫돌": 12, "두돌": 24, "세돌": 36, "네돌": 48}


def age_only(text) -> tuple[int, str] | None:
    """'15개월', '생후 3주', '생후 20일'처럼 나이만 말한 경우 (숫자, 단위)를 돌려준다. 날짜면 None.
    '5살'·'만 5세'는 그 나이의 가운데(5년 6개월), '돌'·'두 돌'은 12·24개월로 읽는다."""
    if text is None or isinstance(text, date):
        return None
    t = str(text).strip()
    y = _YEARS.match(t)
    if y and 1 <= int(y.group(1)) <= 12:
        return int(y.group(1)) * 12 + 6, "개월"
    d = re.sub(r"\s|(이에요|예요|쯤|무렵|아기|아이|지났어요|됐어요)$", "", t)
    if d in _DOL:
        return _DOL[d], "개월"
    m = _AGE.match(t)
    if not m:
        return None
    unit = {"달": "개월"}.get(m.group(2), m.group(2))
    return int(m.group(1)), unit


def birth_from_age(n: int, unit: str, ref: date) -> date:
    """나이만 알 때 쓰는 대략의 생년월일(개월은 그 달의 중간, 주는 그 주의 중간)."""
    if unit == "개월":
        return add_months(ref, -n) - timedelta(days=15)
    if unit == "주":
        return ref - timedelta(days=n * 7 + 3)
    return ref - timedelta(days=n)
