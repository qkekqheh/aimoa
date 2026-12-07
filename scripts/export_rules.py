"""체험 화면(web/)이 쓰는 기준 데이터 파일 web/rules.json을 만든다.

  python scripts/export_rules.py

web/engine.js는 계산 방법만 옮긴 것이고, 날짜 기준·문구·별칭 같은 데이터는 손으로 옮겨 적지 않는다.
파이썬 쪽 값을 이 스크립트로 그대로 내보내 쓰기 때문에 두 쪽이 어긋날 수 없다.
ttaemachum/rules.py를 고쳤다면 이 스크립트를 다시 돌리고 scripts/check_web.py로 확인한다.

담는 것
  - ttaemachum.rules의 대문자 상수 전부 (이름 그대로, 파일에 적힌 순서대로)
  - version                : ttaemachum.__version__
  - dates                  : 받는 연도 범위(MIN_YEAR, MAX_YEAR)
  - engine / render / ics  : 각 모듈의 상수(나이 범위, 최근 기간, PRODID 등)
  - tools                  : 선택 인자 별칭 표
  - dispatch               : 꼭 있어야 하는 인자 안내, 도구별 인자 목록(함수 정의에서 읽는다)

같은 입력이면 언제나 같은 파일이 나온다(사전은 적힌 순서 그대로, 집합은 정렬).
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ttaemachum  # noqa: E402
from ttaemachum import dates, dispatch, engine, ics, render, rules, tools  # noqa: E402

OUT = ROOT / "web" / "rules.json"


def plain(value):
    """JSON으로 적을 수 있는 값으로 바꾼다. 튜플 → 배열, 집합 → 정렬한 배열, 사전은 순서 그대로."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise TypeError(f"사전의 키는 문자열이어야 합니다: {key!r}")
        return {key: plain(v) for key, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(plain(v) for v in value)
    raise TypeError(f"JSON으로 내보낼 수 없는 값입니다: {value!r}")


def build() -> dict:
    data = {name: plain(value) for name, value in vars(rules).items()
            if name.isupper() and not name.startswith("_")}
    data["version"] = ttaemachum.__version__
    data["dates"] = plain({"MIN_YEAR": dates.MIN_YEAR, "MAX_YEAR": dates.MAX_YEAR})
    data["engine"] = plain({
        "MAX_AGE_YEARS": engine.MAX_AGE_YEARS,
        "MAX_FUTURE_DAYS": engine.MAX_FUTURE_DAYS,
        "ROTA_IDS": engine.ROTA_IDS,
    })
    data["render"] = plain({
        "RECENT_PAST_DAYS": render.RECENT_PAST_DAYS,
        "PROMOTE_PAST_DAYS": render.PROMOTE_PAST_DAYS,
        "FIRST_LINE_DEADLINE_DAYS": render.FIRST_LINE_DEADLINE_DAYS,
    })
    data["ics"] = plain({"PRODID": ics.PRODID})
    data["tools"] = plain({
        "JE_ALIASES": tools._JE_ALIASES,
        "SCOPE_ALIASES": tools._SCOPE_ALIASES,
        "CATEGORY_ALIASES": tools._CATEGORY_ALIASES,
        "DETAIL_ALIASES": tools._DETAIL_ALIASES,
    })
    data["dispatch"] = plain({
        "REQUIRED": dispatch._REQUIRED,
        "TOOL_ARGS": {name: {"allowed": dispatch._allowed_args(func),
                             "required": dispatch._required_args(func)}
                      for name, func in dispatch.TOOL_FUNCS.items()},
    })
    return data


def main() -> int:
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(text.encode('utf-8')):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
