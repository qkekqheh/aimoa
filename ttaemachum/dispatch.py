"""도구 이름과 인자를 받아 '에이전트에게 돌려줄 글'을 만든다.

SDK 서버, 의존성 없는 처리기, 명령줄 도구가 모두 이 함수 하나를 거친다.
그래서 어느 길로 불러도 같은 입력이면 같은 글이 나온다.
"""
from __future__ import annotations

import json
import re
import os

from . import tools
from .render import to_plain

# 답의 기본 형식. 빌더 대화 화면이 표를 그리지 못하면 ANSWER_FORMAT=text로 바꾼다(지침은 그대로 둔다).
DEFAULT_FORMAT = (os.environ.get("ANSWER_FORMAT") or "markdown").strip().lower()

TOOL_FUNCS = {
    "get_due_now": tools.get_due_now,
    "get_child_schedule": tools.get_child_schedule,
    "get_benefit_deadlines": tools.get_benefit_deadlines,
    "get_next_dose": tools.get_next_dose,
    "export_calendar": tools.export_calendar,
    "get_local_benefits": tools.get_local_benefits,
    "get_childcare_list": tools.get_childcare_list,
    "get_kindergarten": tools.get_kindergarten,
    "get_feeding_guide": tools.get_feeding_guide,
    "get_crying_check": tools.get_crying_check,
    "get_parenting_guide": tools.get_parenting_guide,
    "get_briefing": tools.get_briefing,
    "get_growth_check": tools.get_growth_check,
    "get_parent_pay": tools.get_parent_pay,
    "get_night_care": tools.get_night_care,
    "get_how_to": tools.get_how_to,
    "family_remember": tools.family_remember,
    "family_record": tools.family_record,
    "family_briefing": tools.family_briefing,
    "family_alerts": tools.family_alerts,
    "family_show": tools.family_show,
    "family_forget": tools.family_forget,
    "baby_log": tools.baby_log,
    "baby_today": tools.baby_today,
    "baby_stats": tools.baby_stats,
    "baby_visit_summary": tools.baby_visit_summary,
    "baby_growth": tools.baby_growth,
    "get_idolbom": tools.get_idolbom,
    "check_recall": tools.check_recall,
    "baby_undo": tools.baby_undo,
    "place_report": tools.place_report,
    "get_med_dose": tools.get_med_dose,
    "baby_edit": tools.baby_edit,
    "family_share": tools.family_share,
    "family_join": tools.family_join,
}


class UnknownTool(KeyError):
    pass


# 꼭 있어야 하는 인자: 이름 → (이용자에게 보일 말, 고치는 법)
_REQUIRED = {
    "birth_date": ("생년월일", "아이 생년월일을 2025-06-15 같은 형식으로 알려 주세요."),
    "vaccine": ("백신 이름", "A형간염, 일본뇌염(불활성화·생백신), 인플루엔자 중 어느 백신인지 알려 주세요."),
    "first_dose_date": ("1차 접종일", "1차를 맞은 날을 2026-08-03 같은 형식으로 알려 주세요."),
    "region": ("사는 지역", "사는 시·군·구를 알려 주세요. 예: 수원시, 서울 마포구"),
    "sex": ("성별", "남아인지 여아인지 알려 주세요."),
    "user_key": ("누구의 기록인지", "처음이면 아이 생년월일을 알려 주시고 기억에 동의해 주세요(기억 코드를 만들어 드려요). 코드가 있으면 \"내 코드 TT-…\"라고 알려 주세요."),
    "done": ("맞은 접종·검진", "맞은 접종이나 받은 검진을 '6개월 접종 다 맞았어요'처럼 알려 주세요."),
}


_ARG_LABEL = {"place_name": "병원·약국 이름", "place": "병원·약국 이름", "product": "제품 이름", "medicine": "약 이름", "kind": "무엇을 기록할지",
              "code": "가족 코드", "task": "무엇을 하려는지", "topic": "궁금한 주제", "status": "문을 열었는지 닫았는지"}


def _coerce(tool_name: str, kwargs: dict) -> dict:
    """모델이 형식이 다른 값을 넣어도 멈추지 않게: 숫자 칸의 글자는 숫자로 읽고(못 읽으면 빼서 기본값), 글자 칸의 숫자는 글자로."""
    from .spec import TOOLS, tool_params
    tool = next((x for x in TOOLS if x["name"] == tool_name), None)
    if not tool:
        return kwargs
    kinds = {n: k for n, k, _, _ in tool_params(tool)}
    out = {}
    for k, v in kwargs.items():
        if isinstance(v, str):                 # 제어 문자·글자 방향 뒤집기 문자·태그 모양은 지우고, 아주 긴 글은 자른다(답에 되풀이될 수 있으므로)
            v = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", v)
            v = re.sub(r"<[^<>]{0,80}>|\$\{[^}]{0,80}\}|\{\{[^}]{0,80}\}\}", "", v)
            if len(v) > 500:
                v = v[:500]
        kind = kinds.get(k)
        if kind in ("integer", "number"):
            if isinstance(v, bool) or isinstance(v, (list, dict)):
                continue
            if isinstance(v, str):
                unit = ("kg" if k.endswith("_kg") else "℃" if k.endswith("_c") or k.startswith("temp") else
                        "mL" if "ml" in k else "cm" if k.endswith("_cm") else "시간" if "hours" in k else
                        "개월" if "months" in k else None)
                if unit:                              # '11키로', '38도5부', '101F', '3500g', '120미리'까지 읽는다
                    from .tools import _clean_number
                    from .engine import InputError as _IE
                    try:
                        cleaned = _clean_number(v, k, unit)
                    except _IE:
                        out[k] = v                    # '11~12kg' 같은 범위는 도구가 한 숫자로 다시 묻게 그대로 넘긴다
                        continue
                    m = re.fullmatch(r"-?\d+(?:\.\d+)?", cleaned)
                    if m:
                        v = cleaned
                if isinstance(v, str):
                    m = re.search(r"-?\d+(?:\.\d+)?", v)
                    if not m:
                        continue
                    v = float(m.group(0))
            try:
                v = int(v) if kind == "integer" else float(v)
            except (TypeError, ValueError, OverflowError):
                continue
            if v != v or v in (float("inf"), float("-inf")):
                continue
        elif kind == "string" and not isinstance(v, str):
            if isinstance(v, (list, dict)):
                continue
            v = str(v)
        elif kind == "boolean" and not isinstance(v, bool):
            v = str(v).strip().lower() in ("true", "1", "예", "네", "yes", "y")
        out[k] = v
    return out


def _required_args(func) -> tuple[str, ...]:
    code = func.__code__
    names = code.co_varnames[:code.co_argcount]
    return names[:len(names) - len(func.__defaults__ or ())]


def _allowed_args(func) -> tuple[str, ...]:
    code = func.__code__
    return tuple(a for a in code.co_varnames[:code.co_argcount] if a != "base_url")


ERRORS: dict[str, int] = {}


def _log_error(tool_name: str, exc: Exception) -> None:
    """운영 기록: 어느 도구에서 어떤 종류의 오류가 났는지만 남긴다(입력값·아이 정보는 남기지 않는다).
    표준 오류 출력으로 내보내 빌더의 모니터링(컨테이너 로그)에서 보이고, /health 의 errors 칸에 개수가 쌓인다."""
    import sys
    import traceback
    key = f"{tool_name}:{type(exc).__name__}"
    ERRORS[key] = ERRORS.get(key, 0) + 1
    tb = traceback.extract_tb(exc.__traceback__)
    where = f"{tb[-1].filename.rsplit('/', 1)[-1]}:{tb[-1].lineno}" if tb else "?"
    print(f"[aimoa-error] tool={tool_name} type={type(exc).__name__} at={where} count={ERRORS[key]}", file=sys.stderr, flush=True)


_BLANK_WORDS = {"null", "none", "undefined", "nil", "n/a", "na", "nan", "inf", "-inf", "infinity"}


def _blank(v) -> bool:
    """모델이 빈 값을 'null'·'undefined' 같은 글자로 넘겨도 빈 값으로 본다(답에 그대로 찍히지 않게)."""
    if v is None:
        return True
    if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
        return True
    if isinstance(v, str):
        return v.strip() == "" or v.strip().lower() in _BLANK_WORDS
    if isinstance(v, (list, dict)) and not v:
        return True
    return False


def run_raw(tool_name: str, arguments: dict | None, base_url: str | None = None) -> dict:
    """입력의 지시처럼 보이는 문구를 지우고 실행한 뒤, 결과 글에서도 한 번 더 지운다(프롬프트 주입 방어)."""
    from .safety_text import clean_any, clean_input
    args = {k: clean_input(v) for k, v in (arguments or {}).items()} if isinstance(arguments, dict) else arguments
    return clean_any(_run_raw(tool_name, args, base_url))


def _run_raw(tool_name: str, arguments: dict | None, base_url: str | None = None) -> dict:
    """도구를 실행해 dict(구조화된 결과)를 돌려준다. 모르는 인자는 버린다."""
    func = TOOL_FUNCS.get(tool_name)
    if func is None:
        raise UnknownTool(tool_name)
    args = dict(arguments or {})
    kwargs = {k: args[k] for k in _allowed_args(func) if k in args and not _blank(args[k])}
    kwargs = _coerce(tool_name, kwargs)
    for name, (label, hint) in _REQUIRED.items():
        if name in _required_args(func) and name not in kwargs:
            return {"ok": False, "error": f"{label}이(가) 필요합니다.", "how_to_fix": hint}
    missing = [a for a in _required_args(func) if a not in kwargs]
    if missing:                                     # 표에 없는 필수 인자도 무엇이 빠졌는지 말한다
        label = _ARG_LABEL.get(missing[0], missing[0])
        return {"ok": False, "error": f"{label}이(가) 필요합니다.", "how_to_fix": f"{label}을(를) 알려 주세요."}
    if func is tools.export_calendar:
        kwargs["base_url"] = base_url
    try:
        return func(**kwargs)
    except Exception as exc:    # 예상하지 못한 계산 오류도 안내 문장으로 돌려준다(어느 길로 불러도 멈추지 않게)
        _log_error(tool_name, exc)
        if isinstance(exc, OSError) and (tool_name.startswith(("family_", "baby_")) or tool_name == "place_report"):
            return {"ok": False, "error": "지금은 기록을 저장하거나 불러올 수 없어요(서버 저장소 문제).",
                    "how_to_fix": "기록 없이도 아이 생년월일을 말해 주시면 접종·지원금·아플 때 안내는 모두 그대로 받을 수 있어요."}
        if isinstance(exc, (OSError, TimeoutError)):
            return {"ok": False, "error": "공공 자료를 불러오는 중 문제가 생겼어요.",
                    "how_to_fix": "잠시 뒤 같은 질문을 다시 해 주세요. 급하면 119."}
        return {"ok": False, "error": "처리하는 중 문제가 생겼어요.",
                "how_to_fix": "같은 질문을 한 번 더 해 주시거나, 생년월일(2025-06-15처럼)·지역 같은 값을 다시 알려 주세요."}


_JOSA = re.compile(r"(은\(는\)|을\(를\)|이\(가\)|과\(와\))")


def fix_josa(text: str) -> str:
    """'2025-06-15은(는)' 같은 자리표시 조사를 앞말에 맞게 고른다(따옴표·괄호는 건너뛰고 본다)."""
    from .tools import _josa
    def pick(m):
        before = text[:m.start()].rstrip("'\"’”)」』 ")
        word = re.split(r"[\s(]", before)[-1] if before else ""
        a, b = {"은(는)": ("은", "는"), "을(를)": ("을", "를"), "이(가)": ("이", "가"), "과(와)": ("과", "와")}[m.group(1)]
        return _josa(word, a, b) if word else a
    return _JOSA.sub(pick, text)


def tidy(md: str) -> str:
    """같은 줄이 두 번 나오면(표·제목·빈 줄 빼고) 뒤의 것을 지우고, 빈 줄은 한 줄로 줄인다."""
    out, seen = [], set()
    for line in md.split("\n"):
        key = line.strip()
        if key.startswith("### "):
            seen = set()                                  # 같은 줄 지우기는 한 섹션 안에서만(쌍둥이처럼 아이마다 같은 줄은 남긴다)
        if key and not key.startswith(("|", "#", "**근거", "### ")) and len(key) > 20:
            if key in seen:
                continue
            seen.add(key)
        if not key and out and not out[-1].strip():
            continue
        if line.count("**") % 2:                          # 공공데이터 글에 섞인 '**'가 굵은 글씨를 깨뜨리지 않게
            line = line.replace(" ** ", " · ")
            if line.count("**") % 2:
                i = line.rfind("**")
                line = line[:i] + line[i + 2:]
        out.append(line)
    return fix_josa("\n".join(out).strip()) + "\n"


BRIEF_DROP_LINES = {   # 짧게 볼 때 빼는 설명 줄(급할 때 읽을 것만 남긴다, '자세히 보여 줘'에는 그대로)
    "get_night_care": ("- **소아 병상**", "- 응급실 실시간 병상은", "- 가 보셨다면"),
}
BRIEF_KEEP = {"get_crying_check": {"### 열이 날 때 집에서 (질병관리청)": ("체중에 맞춰", "간격을 두고", "설명서 보는 법", "잘 떨어지지 않거나")}}
BRIEF_DROP = {"baby_stats": ("### 날짜별 표",),
                 # 짧게(기본) 볼 때 빼는 섹션 — '자세히 보여 줘'(detail=full)에서는 모두 나온다
    "get_due_now": ("### 알아둘 점",),
    "get_crying_check": ("### 달래는 방법 (아이사랑)",),
}


_CALL_119 = "판단이 어려우면 119에 전화해 상담받을 수 있어요(24시간, 필요하면 구급차). "


def _alarm(tool_name: str, args: dict | None) -> bool:
    """짧게 볼 때 119 안내를 보일지: 부모가 위험 신호를 말했거나, 체온이 높거나, 3개월 미만 열일 때만.
    콧물·이유식처럼 가벼운 질문에 119가 먼저 보이면 놀란다(사용자 의견, 2026-12-07)."""
    a = args or {}
    from . import redflags
    said = " ".join(str(v) for k, v in a.items() if isinstance(v, str) and k in ("topic", "signs", "kind", "note", "value", "task"))
    if said and redflags.level(said):
        return True
    try:
        temp = float(re.sub(r"[^0-9.]", "", str(a.get("temperature_c") or "")) or 0)
    except ValueError:
        temp = 0
    if temp >= 39:
        return True
    if temp >= 38:
        from .dates import age_only, parse_date, today_kst
        try:
            ag = age_only(a.get("birth_date"))
            if ag:
                months = ag[0] if ag[1] == "개월" else ag[0] * 12 if ag[1] in ("살", "세") else 0 if ag[1] in ("일", "주") else 99
            else:
                b = parse_date(str(a.get("birth_date")), "생년월일")
                ref = parse_date(str(a["as_of"]), "기준일") if a.get("as_of") else today_kst()
                months = (ref.year - b.year) * 12 + ref.month - b.month - (ref.day < b.day)
            if months < 3:
                return True
        except Exception:
            pass
    return False


_ORGS = ("질병관리청", "식품의약품안전처", "보건복지부", "국립중앙의료원", "건강보험심사평가원", "국민건강보험공단", "한국사회보장정보원",
         "복지로", "정부24", "고용노동부", "행정안전부", "성평등가족부", "여성가족부", "교육부", "법원행정처", "한국소비자원", "아이사랑", "어린이집정보공개포털")


def _org(src: str) -> str:
    for o in _ORGS:
        if o in src:
            return o
    return re.split(r"\s*「", src, 1)[0].replace(" 국가건강정보포털", "").replace("(공공데이터포털)", "").strip()


def _temp_site_note(md: str, temp) -> str:
    """경계쯤의 체온이면, 잰 곳마다 열의 기준이 다르다는 한 줄을 덧붙인다(질병관리청 열의 기준)."""
    try:
        t = float(re.sub(r"[^0-9.]", "", str(temp or "")) or 0)
    except ValueError:
        return md
    if t > 50:                                       # 화씨
        t = (t - 32) * 5 / 9
    if not 37.0 <= t < 38.5:
        return md
    note = "- 열의 기준은 잰 곳마다 달라요: 겨드랑이 37.2℃, 귀·입 37.8℃, 항문 38.0℃ 이상이면 열이에요(질병관리청)."
    i = md.find("### 이어서")
    return (md[:i] + note + "\n\n" + md[i:]) if i >= 0 else md.rstrip() + "\n\n" + note + "\n"


_KEEP_TONE = ("get_parenting_guide", "get_med_dose", "get_crying_check", "get_night_care", "get_feeding_guide", "get_growth_check")
_EASY_KEEP = ("※ ", "- 걱정되는 점", "- 판단이 어려우면", "- 밤·휴일", "- 📅", "- 만드는 법", "- 더 볼 수 있어요", "태어나기 전이라",
              "**오늘 진료가 필요한 신호**", "> ")


_NEXT_ASK = {   # 주제마다 이어서 물어볼 만한 말(같은 꼬리말이 반복되지 않게)
    "fever": ('"챔프시럽 몇 ml? 15개월 11kg"', "몸무게에 맞는 해열제 1회 양을 찾아 줘요"),
    "cold": ('"지금 진료하는 병원 알려 줘"', "밤·휴일에 문 연 곳을 찾아 줘요"),
    "stool": ('"지금 진료하는 병원 알려 줘"', "밤·휴일에 문 연 곳을 찾아 줘요"),
    "norovirus": ('"지금 진료하는 병원 알려 줘"', "밤·휴일에 문 연 곳을 찾아 줘요"),
    "solid_food": ('"이유식 만드는 법"', "손질·보관·준비물을 알려 줘요"),
    "solid_making": ('"이유식 얼마나 먹여?"', "이 나이의 횟수와 양을 알려 줘요"),
    "breastfeed": ('"분유 얼마나 먹여?"', "몸무게에 맞는 하루 양을 알려 줘요"),
    "development": ('"지금 챙길 일 알려 줘"', "이 나이의 검진·접종 기한을 보여 줘요"),
    "vaccine_day": ('"다음 접종 언제야?"', "다음 접종일을 계산해 줘요"),
    "vaccine_reaction": ('"다음 접종 언제야?"', "다음 접종일을 계산해 줘요"),
}


def _easy_tail(md: str, key: str) -> str:
    """육아대백과 짧은 답의 꼬리말을 한 줄로, 이어서 물어볼 말은 주제에 맞게."""
    md = re.sub(r"(?m)^- 걱정되는 점은 영유아 건강검진이나 소아청소년과에서 상담하세요\. 밤·휴일에 문 연 병원은 '지금 진료하는 병원 알려 줘'로 찾아 드려요\.$",
                "- 걱정되면 소아청소년과나 영유아 건강검진에서 상담하세요.", md)
    nxt = _NEXT_ASK.get(key)
    if nxt:
        md = re.sub(r'(?m)^- "육아대백과에 뭐가 있어\?" — .*$', f"- {nxt[0]} — {nxt[1]}", md)
    else:
        md = re.sub(r'(?ms)^### 이어서 물어볼 수 있어요\n- "육아대백과에 뭐가 있어\?" — [^\n]*\n\n?', "", md)
    md = re.sub(r"(?m)^\(생후 (\d+개월)(?: \d+일)?\(만 \d+세\) · \d{4}-\d{2}-\d{2} 기준\)$", r"(\1 아이 기준)", md)
    md = re.sub(r"(?m)^\(생후 (\d+일) · \d{4}-\d{2}-\d{2} 기준\)$", r"(생후 \1 아기 기준)", md)
    return md


def easy_guide(md: str, key: str, months: int | None, asked: str | None) -> str:
    """육아대백과 짧은 답: 원문 대신 '쉽게 보기' 핵심 줄(원문 사실만 다시 쓴 것)을 보여 준다.
    119 신호·진료 신호·우리 안내 줄과 출처는 그대로 둔다. 원문은 '자세히 보여 줘'(detail=full)."""
    from . import guide_easy
    easy = guide_easy.lines_for(key, months, asked)
    if not easy:
        return md
    first_aid = key in ("choking", "poison", "burn", "bite", "head", "febrile_seizure", "swallow")
    lines = md.split("\n")
    out, i, placed = [], 0, False
    while i < len(lines) and not lines[i].startswith(("### ", "**먼저")):
        out.append(lines[i]); i += 1
    def place():
        if months is None and key == "choking":       # 나이를 모르면 돌 전·돌 지난 아이 순서를 둘 다, 순서 그대로
            rows = guide_easy.EASY["choking"]
            allage = [r[2] for r in rows if r[0] == 0 and r[1] is None]
            return ([f"**먼저**: {allage[0]}", "",
                     "### 돌 전 아기(1세 미만)", *[f"- {r[2]}" for r in rows if r[1] == 12], "",
                     "### 돌 지난 아이(1세 이상)", *[f"- {r[2]}" for r in rows if r[0] == 12], ""] +
                    ([f"- {x}" for x in allage[1:]] + [""] if len(allage) > 1 else []))
        return ([f"**먼저**: {easy[0]}", ""] +
                ([("### 이렇게 하세요" if first_aid else "### 꼭 알아 둘 것"), *[f"- {x}" for x in easy[1:]], ""] if len(easy) > 1 else []))
    keep_sec = False
    while i < len(lines):
        l = lines[i]
        if l.startswith("### "):
            keep_sec = "119" in l or l.startswith(("### 이어서 물어볼 수 있어요", "### 준비물 체크리스트"))
            if not placed and not ("119" in l):
                out += place(); placed = True
            if keep_sec:
                out.append(l)
        elif l.startswith("**먼저"):
            if not placed:
                out += place(); placed = True
        elif l.startswith(("**근거", "**출처")):
            out += lines[i:]
            break
        elif keep_sec or l.startswith(_EASY_KEEP) or not l.strip():
            out.append(l)
        i += 1
    if not placed:
        out += place()
    return "\n".join(out)


_BENEFIT_KEEP = ("- 어디서:", "- 지자체가 따로")


def benefit_brief(md: str) -> str:
    """지원금 기한 첫 화면: 맨 위 '지금 바로'와 기한 표, 신청하는 곳만. 긴 설명 줄은 '자세히 보여 줘'로."""
    out, cut = [], 0
    for l in md.split("\n"):
        if l.startswith("- ") and not l.startswith("- **") and not l.startswith("- 출생 순위") \
                and not l.startswith(_BENEFIT_KEEP) and not l.startswith('- "'):
            cut += 1
            continue
        out.append(l)
    md = "\n".join(out)
    if cut:
        md = re.sub(r"(?m)^(- 지자체가 따로[^\n]*)$", r'\1\n- 지급일·어린이집 다닐 때 금액·자세한 기준은 "자세히 보여 줘"', md, count=1)
    return re.sub(r"\n{3,}", "\n\n", md)


def due_brief(md: str) -> str:
    """'지금 챙길 일' 첫 화면: 지금 맞을 것은 마감이 가까운 순 3개·곧 시작 2개만, 지원금은 빼고, 지난 일은 한 줄로(자세히 보기에는 모두)."""
    lines = md.split("\n")
    out, i = [], 0
    def left(l):
        m = re.search(r"\((\d+)일 남음\)", l)
        return int(m.group(1)) if m else (0 if "오늘까지" in l else 99999)
    while i < len(lines):
        l = lines[i]
        now_sec = l.startswith("### 지금 권장 기간인")
        soon_sec = l.startswith("### 앞으로") and "시작하는 일" in l
        if now_sec or soon_sec:
            i += 1
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(lines[i]); i += 1
            cap = 3 if now_sec else 2
            if now_sec:
                items.sort(key=left)
            out.append("### 지금 맞을 수 있는 접종·검진" if now_sec else "### 곧 시작해요")
            if len(items) <= cap + 1:
                out += items
            else:
                out += items[:cap] + [f"- 그 밖에 {len(items) - cap}건은 \"자세히 보여 줘\"로 볼 수 있어요"]
            if any("건강검진" in x for x in items):     # 질병관리청 '영유아 건강검진' 안내
                out.append("- 검진 전에 문진표·발달선별검사지를 건강iN 누리집이나 The건강보험 앱에서 집에서 미리 써 가면 좋아요(질병관리청 안내).")
            continue
        if l.startswith(("### 지금 받을 수 있는 지원금", "### 받게 될 지원금")):
            i += 1
            while i < len(lines) and lines[i].startswith("- "):
                i += 1
            continue
        if l.startswith("### 기간이 지난 일"):
            i += 1
            n_past = 0
            while i < len(lines) and lines[i].startswith("- "):
                m = re.search(r"앞선 항목 (\d+)건", lines[i])
                n_past += int(m.group(1)) if m else (lines[i].split(" — ")[0].count(" · ") + 1 if "기간이 끝났어요" in lines[i] else 0)
                i += 1
            if n_past:
                out += ["### 지난 접종·검진",
                        f"- 맞은 접종을 아직 몰라서, 권장 시기가 지난 {n_past}건을 따로 모아 두었어요. 이미 맞았다면 \"지금까지 다 맞았어\"라고 한 번만 알려 주시면 빼고 보여 드려요.",
                        "- 아직이라면 처음부터 다시 맞지 않고 늦어진 차수부터 이어서 맞아요. 목록은 \"자세히 보여 줘\"로 볼 수 있어요."]
            continue
        out.append(l); i += 1
    return "\n".join(out)


def brief(md: str, tool_name: str, args: dict | None = None) -> str:
    """휴대폰 한 화면을 넘지 않게: 출처는 맨 끝 한 줄로 짧게, 덜 급한 섹션과 걱정을 키우는 119 안내는 뺀다(자세히 보기에는 남는다)."""
    lines = md.split("\n")
    alarm = _alarm(tool_name, args) or _first_aid_page(lines, emergency=True)
    out, skip, src, sec, refs = [], False, [], "", []
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.strip() == "**근거**":
            i += 1
            while i < len(lines) and lines[i].startswith("- "):
                m = re.match(r"- (.+?「[^」]+」)", lines[i])
                if m:
                    src.append(m.group(1))
                elif "원문" not in lines[i] and "공공누리" not in lines[i]:
                    t = re.sub(r"\s*\(?\s*https?://[^\s)]+\s*\)?", "", lines[i][2:])
                    src.append(re.sub(r"\s*[(\[]\s*$", "", t).strip())
                i += 1
            continue
        if l.startswith("### 더 알아보기"):            # 참고 링크는 짧게 볼 때 한 줄로 접어 맨 끝(근거 위)에 둔다
            i += 1
            while i < len(lines) and lines[i].startswith("- "):
                m = re.search(r"- (.+?) 「([^」]+)」.*\((https?://[^)]+)\)", lines[i])
                if m:
                    org = m.group(1).replace("서울대학교병원 N의학정보", "서울대병원")
                    refs.append(f"{org} [「{m.group(2)}」]({m.group(3)})")
                i += 1
            continue
        if not alarm and l.startswith("> 🚨") and "그때 119" in l:      # 아무 신호도 말하지 않았으면 경고 상자는 자세히 보기로
            i += 1
            continue
        if l.startswith("근거: "):                    # 도구가 직접 쓴 근거 줄도 기관 이름만 남긴다
            src += [o for o in _ORGS if o in l]
            i += 1
            continue
        if not alarm and tool_name != "get_parenting_guide" and l.startswith("- ") and "바로 119" in l:
            i += 1
            continue
        if not alarm:
            l = l.replace(_CALL_119, "").replace("일반 문의는 질병관리청 1339(24시간). ", "")
            l = l.replace(", 갈지 판단이 어려우면 119 전화 상담(24시간)", "").replace(" 갈지 판단이 어려우면 119 전화 상담(24시간).", "")
            l = l.replace("체온을 재 보고, 아래 '그때 119' 신호가 있는지 보세요.", "체온을 재 보세요.")
            if l.strip() in ("- 줄인 글이에요. 전체는 \"자세히 보여 줘\"라고 하세요.",):
                i += 1
                continue
        if l.startswith("### "):
            skip = l.strip() in BRIEF_DROP.get(tool_name, ())
            skip119 = not alarm and "119" in l and not _first_aid_page(lines)
            if skip119:                              # 119 신호 목록만 건너뛰고, 목록이 끝나면(빈 줄·다른 줄) 다시 싣는다
                i += 1
                while i < len(lines) and lines[i].startswith("- "):
                    i += 1
                continue
        if l.startswith("### "):
            sec = l.strip()
        if not skip and not (l.startswith("- ") and sec in BRIEF_KEEP.get(tool_name, {})
                             and not any(w in l for w in BRIEF_KEEP[tool_name][sec])):
            out.append(l)
        i += 1
    out = [l for l in out if not l.startswith(BRIEF_DROP_LINES.get(tool_name, ("\x00",)))]
    out = _lead_first(out)
    out = _cap_follow_ups(out, 1)
    from .guide import FIRST_AID
    first_aid = tool_name == "get_parenting_guide" and any(out and out[0].startswith(f"## 육아대백과: {t['title']}") for t in FIRST_AID.values())
    if tool_name in SECTION_CAP and not first_aid:           # 응급처치 순서는 줄이면 안 된다(가슴 밀어내기가 잘린다)
        out = _cap_sections(out, SECTION_CAP[tool_name])
    out = [l for l in out if l.strip() != "- 줄인 글이에요. 전체는 \"자세히 보여 줘\"라고 하세요."]
    while len(out) > 1 and not out[-1].strip() and not out[-2].strip():
        out.pop()
    if src:                                          # 출처는 공공누리 출처표시 의무라 남기되, 기관 이름만 짧게(문서명·주소·참고 링크는 자세히 보기)
        out += ["", "출처: " + " · ".join(dict.fromkeys(_org(x) for x in src))]
    out = [re.sub(r"\s*\(자세한 출처는 \"자세히 보여 줘\"\)", "", l) for l in out]
    return _gloss(_wide_tables_to_list("\n".join(out)))


_GLOSS = {"DTaP": "디프테리아·파상풍·백일해", "Tdap": "파상풍·디프테리아·백일해", "Hib": "b형 헤모필루스 인플루엔자",
          "MMR": "홍역·유행성이하선염·풍진", "RSV": "호흡기세포융합바이러스"}


def _wide_tables_to_list(md: str) -> str:
    """휴대폰에서 칸이 4개 이상인 표는 좁고 화면낭독기로 읽기 어렵다: 짧게 볼 때는 목록으로 바꾼다."""
    lines, out, i = md.split("\n"), [], 0
    while i < len(lines):
        l = lines[i]
        cells = [c.strip() for c in l.strip().strip("|").split("|")] if l.startswith("|") else []
        if len(cells) >= 4 and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            head = cells
            labeled = any(re.search(r"백분위|본인부담|정부지원|중위소득", h) for h in head)
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                row = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rest = [(h, v) for h, v in zip(head[1:], row[1:]) if v and v != "-"]
                body = " · ".join(f"{h} {v}" if labeled else v for h, v in rest)
                out.append(f"- **{row[0]}** — {body}" if body else f"- **{row[0]}**")
                i += 1
            continue
        out.append(l); i += 1
    return "\n".join(out)


def _gloss(md: str) -> str:
    """영어 약어는 처음 한 번만 우리말을 붙인다(조부모·처음 돌보는 분도 읽기 쉽게)."""
    for k, v in _GLOSS.items():
        m = re.search(rf"(?<![A-Za-z]){k}(?![A-Za-z(])(?!\s*\()", md)
        if m and v not in md:
            md = md[:m.end()] + f"({v})" + md[m.end():]
    return md


_EMERGENCY_AID = ("choking", "poison", "burn", "swallow")   # 물림·머리 부딪힘은 가벼운 경우가 많아, 위험 신호를 말했을 때만 119


def _first_aid_page(lines: list[str], emergency: bool = False) -> bool:
    from .guide import FIRST_AID
    keys = _EMERGENCY_AID if emergency else tuple(FIRST_AID)
    return bool(lines) and any(lines[0].startswith(f"## 육아대백과: {FIRST_AID[k]['title']}") for k in keys if k in FIRST_AID)


_HEAD_INFO = re.compile(r"- (생년월일|기준일|체온|지역|태어난 날|찾는 말|자료): ")


def _lead_first(lines: list[str]) -> list[str]:
    """결론 한 줄을 제목 바로 아래로: 생년월일·기준일 같은 머리 정보는 한 줄로 접고 결론 뒤로 보낸다."""
    if not lines or not lines[0].startswith("## "):
        return lines
    j = 1
    head = []
    while j < len(lines) and _HEAD_INFO.match(lines[j]):
        head.append(lines[j][2:]); j += 1
    lead_i = next((k for k in range(j, min(len(lines), j + 6)) if lines[k].startswith(("**먼저", "**한눈에"))), None)
    rest = lines[j:]
    lead = []
    if lead_i is not None:
        lead = [lines[lead_i].replace("**먼저 챙길 일**:", "**먼저**:")]
        rest = lines[j:lead_i] + lines[lead_i + 1:]
    def _nice(h: str) -> str:                       # '기준일: 2026-12-08 (생후 17개월 23일, 만 1세)' → '생후 17개월 23일(만 1세) · 2026-12-08 기준'
        m = re.match(r"기준일: (\S+) \((.+)\)$", h)
        if m:
            age = re.sub(r"^(생후 [^,]+), (만 \d+세)$", r"\1(\2)", m.group(2))
            return f"{age} · {m.group(1)} 기준"
        return h
    small = [" · ".join(_nice(h) for h in head if not h.startswith(("생년월일", "자료")))] if head else []
    while rest and not rest[0].strip():
        rest = rest[1:]
    out = [lines[0], ""] + (lead + [""] if lead else []) + ([f"({small[0]})", ""] if small and small[0] else []) + rest
    return out


# 휴대폰 한 화면: 긴 백과 글은 소제목마다 앞의 몇 줄만(나머지는 "자세히 보여 줘")
SECTION_CAP = {"get_parenting_guide": 3}
_NO_CAP = ("### 준비물 체크리스트", "### 이어서 물어볼 수 있어요", "### 꼭 알아 둘 것", "### 이렇게 하세요")


def _cap_sections(lines: list[str], n: int) -> list[str]:
    out, sec, kept, cut = [], None, 0, False
    for l in lines:
        if l.startswith("### "):
            sec, kept = l.strip(), 0
        elif not l.strip() and kept:
            sec = None                                # 빈 줄 뒤(안내·119 줄)는 줄이지 않는다
        elif l.startswith("- ") and sec and not sec.startswith(_NO_CAP) and not any(w in l for w in ("119", "1339", "⚠️")):
            kept += 1
            if kept > n:
                cut = True
                continue
        out.append(l)
    if cut:
        i = next((k for k, l in enumerate(out) if l.startswith("### 이어서 물어볼")), len(out))
        out[i:i] = ["- 줄인 글이에요. 전체는 \"자세히 보여 줘\"라고 하세요.", ""]
    return out


def _cap_follow_ups(lines: list[str], n: int) -> list[str]:
    out, inside, kept = [], False, 0
    for l in lines:
        if l.startswith("### "):
            inside = l.strip() == "### 이어서 물어볼 수 있어요"; kept = 0
        elif inside and l.startswith("- "):
            kept += 1
            if kept > n:
                continue
        out.append(l)
    return out


_RED_SKIP = {"family_alerts", "export_calendar", "family_forget", "get_childcare_list", "get_kindergarten", "get_local_benefits",
             "get_parent_pay", "get_idolbom", "get_benefit_deadlines", "get_how_to"}


def _red_net(tool_name: str, arguments: dict | None, text: str) -> str:
    """안전망: 어떤 도구로 들어온 말이든 '그때 119' 신호가 보이고 답에 119 안내가 없으면 맨 위에 붙인다."""
    if tool_name in _RED_SKIP or not arguments:
        return text
    from . import redflags
    said = " ".join(str(v) for k, v in arguments.items() if isinstance(v, str) and k not in ("user_key", "format", "detail", "birth_date", "as_of", "now", "at", "region", "child"))
    add = redflags.lines(said)
    has119 = re.search(r"(?<![\d-])119(?!\d)", text[:600])        # 병원 전화번호 끝자리 '3119'는 119 안내가 아니다
    if not add or (has119 and redflags.level(said) != "now") or ("바로 119에 전화" in text):
        return text
    return "\n".join(add) + "\n\n" + text


# 마음·학대·삼킴 안전망: 어떤 도구로 들어온 말이든, 이 말이 보이면 도구 답보다 먼저 도움받을 곳을 붙인다.
# 번호 출처: 보건복지부 자살예방상담전화 109·정신건강위기상담전화 1577-0199(정책브리핑 korea.kr),
# 아동학대 신고 112(국가아동권리보장원), 이물질 삼킴(공정거래위원회·한국소비자원 소비자안전주의보 2026-02).
_SELF = re.compile(r"죽고\s*싶|자살|극단적|사라지고\s*싶|살기\s*싫|살고\s*싶지\s*않|자해|같이\s*죽|끝내고\s*싶")
_HARM = re.compile(r"(아이|아기|애기|애)(를|한테|에게)?\s*(때리|때렸|던지|던졌|해치|해칠|세게\s*흔들|흔들어\s*버리)|(때릴|해칠|던질|흔들)\s*것\s*같|(때릴|해칠)\s*까\s*봐|화가\s*나서\s*(때|흔들|소리)|참을\s*수가?\s*없")
_LOW = re.compile(r"산후\s*우울|육아\s*우울|우울(해|하|증|감)|눈물만|아무것.?\s*하기\s*싫|너무\s*(지쳐|지쳤|힘들어\s*죽)|번아웃|(육아|애\s*보기|아기\s*보기)[^.]{0,6}(힘들|지쳐|지쳤)|못\s*버티|(마음|정신|내가|제가)[^.]{0,6}(너무\s*)?(힘들|지쳐|지쳤|버거|한계)")
_SWALLOW = re.compile(r"(동전|자석|건전지|배터리|구슬|단추|핀|못|세제|락스|담배|약을?\s*(통째|여러|많이)|어른\s*약)[^.]{0,12}(삼켰|삼킨|먹었|먹은|넘겼|입에\s*넣)|병째\s*(마셨|먹었)|(엄마|아빠|할머니)\s*약을?\s*(먹었|삼켰)|"
                      r"(삼켰|삼킨|먹었|먹은)[^.]{0,8}(동전|자석|건전지|배터리|구슬|단추|세제|락스|담배)")
_CHEM = re.compile(r"세제|락스|담배|어른\s*약|(엄마|아빠|할머니)\s*약|약을?\s*(통째|여러|많이)|병째")


def _care_net(arguments: dict | None, text: str) -> str:
    if not arguments:
        return text
    said = " ".join(str(v) for k, v in arguments.items() if isinstance(v, str) and k not in ("user_key", "format", "detail", "birth_date", "as_of", "now", "at", "region", "child"))
    if not said.strip():
        return text
    box = []
    if _SELF.search(said):
        box = ["> 💛 **지금 많이 힘드시죠. 혼자 버티지 마세요.**",
               "> - 자살예방상담전화 **109** (24시간, 무료) · 정신건강위기상담전화 **1577-0199** (24시간)",
               "> - 지금 위험하면 **119**"]
    elif _HARM.search(said):
        box = ["> 💛 **아이와 잠깐 떨어져 숨을 고르세요.** 아이를 안전한 곳에 눕히고 다른 방에서 몇 분 쉬어도 괜찮아요.",
               "> - 마음이 버거우면 정신건강위기상담전화 **1577-0199** (24시간) · 자살예방상담전화 **109** (24시간)",
               "> - 아이가 다쳤으면 **119**, 아이가 위험한 상황이면 **112**(아동학대 신고·상담)"]
    elif _LOW.search(said):
        box = ["> 💛 **많이 지치셨네요.** 육아 우울은 흔하고, 도움을 받으면 나아져요.",
               "> - 정신건강위기상담전화 **1577-0199** (24시간, 가까운 정신건강복지센터로 연결) · 사는 곳 보건소에서도 상담받을 수 있어요",
               "> - 나쁜 생각이 들면 자살예방상담전화 **109** (24시간)"]
    if _SWALLOW.search(said):
        sw = (["> 🚨 **억지로 토하게 하거나 손가락을 넣어 빼내지 마세요.** 숨쉬기 힘들어하면 바로 **119**.",
               "> - 세제·담배·어른 약을 먹었으면 숨쉬기가 괜찮아도 **119**에 전화해 지금 무엇을 해야 하는지 물어보세요. 먹은 물건이나 통을 챙겨 가세요."]
              if _CHEM.search(said) else
              ["> 🚨 **억지로 토하게 하거나 손가락을 넣어 빼내지 마세요**(식도를 다칠 수 있어요). 숨쉬기 힘들어하면 바로 **119**.",
               "> - 자석·동전·건전지 같은 물건이면 숨쉬기가 괜찮아도 **바로 병원(응급실)** 으로 가세요. 자석·동전 모양 건전지는 특히 서두르세요.",
               "> - (한국소비자원·공정거래위원회 안전주의보)"])
        box = box + ([""] if box else []) + sw
    if not box:
        return text
    return "\n".join(l for l in box) + "\n\n" + text


_MONTH_ONLY = re.compile(r"\s*(?:(\d{4})|(\d{2}))\s*(?:년|-|\.|/)\s*(\d{1,2})\s*(?:월)?\s*(?:생|에\s*태어났\w*|출생)?\s*")
_MONTH_ONLY_TOOLS = {"get_due_now", "get_child_schedule", "get_benefit_deadlines", "get_local_benefits", "get_childcare_list",
                     "get_kindergarten", "get_briefing", "get_parent_pay", "get_how_to", "get_idolbom", "export_calendar"}


def _month_only(tool_name: str, arguments) -> tuple[int, int] | None:
    """기한 도구에 '2025년 6월생'처럼 연·월만 왔으면 (연, 월). 아이를 기억하는 도구(family_remember)는 정확한 날짜를 다시 묻는다."""
    if tool_name not in _MONTH_ONLY_TOOLS or not isinstance(arguments, dict):
        return None
    m = _MONTH_ONLY.fullmatch(str(arguments.get("birth_date") or ""))
    if not m or not 1 <= int(m.group(3)) <= 12:
        return None
    y = int(m.group(1) or ("20" + m.group(2)))
    return (y, int(m.group(3))) if 1990 <= y <= 2100 else None


def run_text(tool_name: str, arguments: dict | None, base_url: str | None = None) -> tuple[str, bool]:
    """도구를 실행해 (글, 오류 여부)를 돌려준다. format 인자에 따라 글의 모양이 달라진다."""
    from .safety_text import clean, clean_input
    if isinstance(arguments, dict):                  # 이용자 입력의 지시처럼 보이는 문구는 도구가 쓰기 전에 지운다
        arguments = {k: clean_input(v) for k, v in arguments.items()}
    month_only = _month_only(tool_name, arguments)
    if month_only:                                   # '2025년 6월생': 그 달 1일로 계산하고(기한이 늦게 보이지 않게) 맨 위에 알린다
        arguments = {**arguments, "birth_date": f"{month_only[0]:04d}-{month_only[1]:02d}-01"}
    text, err = _run_text(tool_name, arguments, base_url)
    if month_only and not err:
        y, m = month_only
        note = (f"📅 며칠생인지 몰라 **{y}년 {m}월 1일생**으로 계산했어요. 기한은 실제보다 며칠 이르게 보일 수 있고(넉넉히 챙기도록), "
                f"접종은 병원 예진 때 생년월일로 다시 확인해요. 며칠생인지 알려 주시면 정확히 다시 계산해 드려요.")
        text = note + "\n\n" + text.lstrip("\n")   # 맨 첫 줄에 한 번만(모델이 같은 말을 되풀이하지 않게)
    fmt = str((arguments or {}).get("format") or DEFAULT_FORMAT).lower()
    if fmt in ("json", "ics"):
        return clean(text), err
    out = _care_net(arguments, _red_net(tool_name, arguments, text))
    if fmt == "text":                                # 안전망·처음 안내·오류 안내까지 글자 모드로(마크다운 기호가 남지 않게)
        out = to_plain(out)
    return clean(out), err                           # 공공 API 글(병원 공지·복지 설명)에 섞인 지시 문구도 지운다


def _run_text(tool_name: str, arguments: dict | None, base_url: str | None = None) -> tuple[str, bool]:
    fmt = str((arguments or {}).get("format") or DEFAULT_FORMAT).lower()
    result = run_raw(tool_name, arguments, base_url)
    ok = bool(result.get("ok"))
    if ok and tool_name == "export_calendar" and fmt == "ics":
        return result["ics"], False
    if fmt == "json":
        if tool_name == "export_calendar":
            result = {k: v for k, v in result.items() if k != "ics"}
        return json.dumps(result, ensure_ascii=False, indent=1), not ok
    if not ok:
        err = result.get("error")
        msg = err.get("message") if isinstance(err, dict) else err
        fix = (err.get("how_to_fix") if isinstance(err, dict) else None) or result.get("how_to_fix", "")
        msg = str(msg or "")
        if re.search(r"invalid literal|could not convert|has no attribute|unsupported operand|NoneType|Traceback|not subscriptable|"
                     r"object is not|takes \d+ positional|unexpected keyword|out of range|[a-z_]+\(\)", msg):
            msg, fix = "입력값을 읽지 못했습니다.", fix or "숫자는 숫자로(예: 7일, 38.5도), 날짜는 2025-06-15 같은 형식으로 다시 알려 주세요."
        msg = re.sub(r"'([^']{40})[^']+'", r"'\1…'", msg)          # 받은 값을 되읽을 때는 앞부분만
        if re.search(r"기억하고 있는 아이가 없|누구의 기록인지", msg):   # 처음 쓰는 부모: 오류가 아니라 시작 안내
            return ("## 처음 한 번만 아이를 알려 주세요\n\n"
                    "아이모아는 새벽에 아이가 아플 때부터 놓치기 쉬운 기한까지 챙겨 드려요.\n\n"
                    "기록하려면 아이를 먼저 기억해 둬야 해요. 예: \"2025년 6월 15일생 딸이에요, 수원시 살아요. 기억해 주세요\"\n"
                    "- 보호자 확인과 동의(① 기억 ② 건강 기록)를 받은 뒤 바로 기록할 수 있어요.\n"
                    "- 이미 기억 코드가 있으면 \"내 코드 TT-…\"라고 알려 주세요."), True
        from .haeyo import haeyo
        return fix_josa(haeyo(f"처리하지 못했어요: {msg}\n{fix}".strip())), True
    md = result["markdown"]
    if str((arguments or {}).get("detail") or "").lower() not in ("full", "자세히", "전체"):
        easy = tool_name == "get_parenting_guide" and result.get("topic") and not (
            False)
        if easy:
            unk = bool(result.get("age_unknown"))
            md = easy_guide(md, result["topic"], None if unk else int(result.get("months") or 0), (arguments or {}).get("topic"))
            if unk:
                from . import guide_easy
                ageless = all(r[0] == 0 and r[1] is None for r in guide_easy.EASY.get(result["topic"], []))
                ask = "" if ageless or result["topic"] in ("choking", "febrile_seizure", "poison", "burn", "bite", "head", "swallow") else \
                    "- 아이가 몇 개월인지 알려 주시면 그 나이에 맞춰 다시 골라 드려요."   # 응급 상황엔 묻지 않는다
                md = md.replace("- 개월 수를 모르셔서 모든 시기 내용을 보여 드려요. 몇 개월인지 알려 주시면 그 시기만 골라 드려요.", ask)
                md = re.sub(r"\n{3,}", "\n\n", md)
        if tool_name == "get_due_now":
            md = due_brief(md)
        if tool_name == "get_benefit_deadlines":
            md = benefit_brief(md)
            if "출처:" not in md:                       # 짧게 볼 때도 답마다 출처 기관을 남긴다(조문·링크는 '자세히 보여 줘')
                md = md.rstrip() + '\n\n출처: 국가법령정보센터(가족관계등록법·아동수당법) · 보건복지부 (근거 조문과 링크는 "자세히 보여 줘")'
        md = brief(md, tool_name, arguments)
        if tool_name in ("get_crying_check", "get_night_care"):
            md = _temp_site_note(md, (arguments or {}).get("temperature_c"))
        if tool_name in ("get_night_care", "get_childcare_list", "get_kindergarten") and str((arguments or {}).get("format") or "").lower() not in ("text", "plain", "kakao"):   # 휴대폰에서 눌러 바로 걸리게
            md = re.sub(r"(?<![\w/\[(:-])(0\d{1,3}-\d{3,4}-\d{4}|1\d{3}-\d{4})(?![\w\]])",
                        lambda m: f"[{m.group(1)}](tel:{m.group(1).replace('-', '')})", md)
        first = md.find("🚨")                             # 경고 그림이 겹치면 무뎌진다: 첫 번째만 남긴다
        if first >= 0:
            md = md[:first + 1] + md[first + 1:].replace("🚨 ", "").replace("🚨", "")
        if tool_name not in _KEEP_TONE:                  # 우리 글은 '~해요'체로(기관 문장을 옮긴 도구는 그대로)
            from .haeyo import haeyo
            md = haeyo(md)
        if easy:
            md = _easy_tail(md, result["topic"])
            md = re.sub(r"(?m)^출처: (.+)$", r'출처: \1 (쉽게 풀어 정리했어요 · 더 자세히는 "자세히 보여 줘")', md, count=1)
    from .dates import age_only
    age = age_only((arguments or {}).get("birth_date"))
    if age:                                          # '15개월'처럼 나이만 들었을 때: 대략 계산했다는 걸 제목 바로 아래에
        shown = f"만 {age[0] // 12}세" if age[1] == "개월" and age[0] >= 24 else f"생후 {age[0]}{age[1]}"
        note = f"({shown} 기준이에요.)"
        # 나이만 들었으면 날짜로 바꾼 '생후 15개월 14일 · 오늘 기준' 줄은 없는 정확도를 보이니 지우고, 이 한 줄만 둔다
        md = re.sub(r"(?m)^\((생후|만) (?![^\n]*체온)[^\n]*기준[^\n]*\)\n\n?", "", md, count=1)
        md = re.sub(r"(?m)^\((?:생후|만) [^\n]*기준 · (체온: [^\n)]*)\)$", r"(\1)", md, count=1)
        md = re.sub(r"(?m)^- 📅 ([^:\n]+): \d{4}-\d\d-\d\d~\d{4}-\d\d-\d\d \([^)]*\)\.",
                    r"- 📅 이 나이에는 \1 시기예요(정확한 기간은 생년월일을 알려 주시면 계산해 드려요).", md)
        parts = md.split("\n", 1)
        md = parts[0] + "\n\n" + note + ("\n" + parts[1] if len(parts) > 1 else "")
        md = re.sub(r"(?m)^\((\d+개월|\d+일|생후 \d+일) 아(이|기) 기준\)\n\n?", "", md)   # 같은 나이 줄을 두 번 쓰지 않는다
    _bd = str((arguments or {}).get("birth_date") or "")
    if not age and (ym := re.fullmatch(r"\s*(\d{4})\s*(?:년|-|\.|/)\s*(\d{1,2})\s*(?:월)?\s*(?:생|에\s*태어났\w*|출생)?\s*", _bd)):
        md = re.sub(r"(?m)^\((생후|만) [^\n]*기준[^\n]*\)$",
                    f"({ym.group(1)}년 {int(ym.group(2))}월생 기준이에요. 태어난 날을 알려 주시면 생일이 낀 달까지 정확히 맞춰 드려요.)", md, count=1)
    if result.get("quick_replies") and tool_name == "baby_today":   # 바로가기 안내는 하루 요약에만(기록할 때마다 붙으면 길어진다)
        md = md.rstrip() + "\n\n바로 기록하려면 이렇게만 보내세요: " + " · ".join(f"\"{q}\"" for q in result["quick_replies"][:5]) + "\n"
    if fmt == "text":
        return to_plain(tidy(md)), False
    return tidy(md), False
