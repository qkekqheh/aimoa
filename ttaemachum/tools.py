"""에이전트가 부르는 도구 4개.

MCP 서버(server.py)와 무관한 순수 함수라서 어떤 환경에도 옮겨 붙일 수 있다.
모든 도구는 dict를 돌려준다.
  성공: {"ok": True, "markdown": 사람이 읽을 글, "items": 구조화된 목록, ...}
  실패: {"ok": False, "error": 이유, "how_to_fix": 고치는 법}
"""
from __future__ import annotations
import re

from datetime import date, timedelta
from urllib.parse import urlencode

from . import __version__, local, rules
from .dates import DateInputError, age_text, iso, parse_date, today_kst
from .engine import InputError, all_items, benefit_items, resolve_inputs
from .ics import build_events, build_ics
from .records import read_done, record_lines
from .records import tokens as done_tokens
from .render import render_benefits, render_due, render_schedule, split_due

_JE_ALIASES = {
    "inactivated": "inactivated", "불활성화": "inactivated", "불활성화백신": "inactivated",
    "사백신": "inactivated", "ijev": "inactivated",
    "live": "live", "생백신": "live", "약독화생백신": "live", "ljev": "live",
}
_SCOPE_ALIASES = {
    "preschool": "preschool", "취학전": "preschool",
    "all": "all", "전체": "all", "12세": "all",
}


def _fail(exc) -> dict:
    return {"ok": False, "error": str(exc),
            "how_to_fix": getattr(exc, "hint", None) or "입력값을 확인해 다시 알려 주세요."}


_CATEGORY_ALIASES = {
    "all": ("접종", "검진", "지원금"), "전체": ("접종", "검진", "지원금"), "": ("접종", "검진", "지원금"),
    "vaccine": ("접종",), "접종": ("접종",), "예방접종": ("접종",),
    "checkup": ("검진",), "검진": ("검진",), "건강검진": ("검진",),
    "benefit": ("지원금",), "지원금": ("지원금",),
}


_DETAIL_ALIASES = {"full": "full", "": "full", "자세히": "full", "전체": "full",
                   "short": "short", "짧게": "short", "간단히": "short", "요약": "short"}


def _detail(detail) -> str:
    # 모르는 값은 멈추지 않고 기본값(전체)으로 — 답의 길이 때문에 아플 때 안내가 막히면 안 된다
    return _DETAIL_ALIASES.get(str(detail or "full").strip().lower()) or "full"


def _records_dict(rec) -> dict:
    return {"applied": list(rec.applied), "unknown": list(rec.unknown), "ids": sorted(rec.ids)}


def _categories(category) -> tuple[str, ...]:
    cats = _CATEGORY_ALIASES.get(str(category or "all").strip().lower())
    return cats if cats is not None else _CATEGORY_ALIASES["all"]     # 모르는 분야면 전체


def _options(je_vaccine, rota_doses, birth_order, scope="preschool") -> tuple[str, int, int, str]:
    """선택 값이 알아들을 수 없는 말이면 멈추지 않고 기본값으로 계산한다(모델이 엉뚱한 값을 넣어도 답은 나가게)."""
    je = _JE_ALIASES.get(str(je_vaccine or "inactivated").replace(" ", "").lower()) or "inactivated"
    try:
        rota = int(float(rota_doses or 0))
    except (TypeError, ValueError, OverflowError):
        rota = 0
    if rota not in (0, 2, 3):
        rota = 0
    try:
        order = int(float(birth_order or 1)) or 1          # 0은 '말하지 않음'으로 본다
    except (TypeError, ValueError, OverflowError):
        order = 1
    if order < 1:
        order = 1
    sc = _SCOPE_ALIASES.get(str(scope or "preschool").replace(" ", "").lower()) or "preschool"
    return je, rota, order, sc


def _base(birth, ref, expected, as_of_given: bool) -> dict:
    return {
        "ok": True,
        "birth_date": iso(birth),
        "as_of": iso(ref),
        "as_of_source": "입력한 기준일" if as_of_given else "오늘(한국 시간)",
        "is_expected_date": expected,
        "age": None if expected else age_text(birth, ref),
        "data_version": rules.DATA_VERSION,
        "tool_version": __version__,
    }


# ─────────────────────────────────────────────────────────────
def get_child_schedule(birth_date: str, as_of: str | None = None, scope: str = "preschool",
                       je_vaccine: str = "inactivated", rota_doses: int = 0,
                       birth_order: int = 1, category: str = "all", done: str | None = None,
                       detail: str = "short") -> dict:
    """출생부터 취학 전(또는 만 12세)까지 접종·검진·지원금 전체 일정표."""
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of)
        je, rota, order, sc = _options(je_vaccine, rota_doses, birth_order, scope)
        cats = _categories(category)
        short = _detail(detail or "short") == "short"
    except InputError as exc:
        return _fail(exc)
    items = all_items(birth, je_vaccine=je, rota_doses=rota, birth_order=order, scope=sc, as_of=ref,
                      categories=cats)
    rec = read_done(done, items, birth, ref)
    for it in items:
        it.done = it.id in rec.ids
    from .engine import hold_series
    hold_series(items)
    result = _base(birth, ref, expected, bool(as_of))
    result["markdown"] = render_schedule(birth, ref, expected, items, je_vaccine=je, scope=sc, categories=cats,
                                         records_head=record_lines(rec, items, schedule=True, short=short),
                                         records_given=bool(rec.applied), short=short)
    result["items"] = [i.to_dict(ref) for i in items]
    result["records"] = _records_dict(rec)
    return result


def get_due_now(birth_date: str, as_of: str | None = None, days_ahead: int = 90,
                je_vaccine: str = "inactivated", rota_doses: int = 0,
                birth_order: int = 1, category: str = "all", done: str | None = None,
                detail: str = "full") -> dict:
    """기준일에 챙겨야 할 일: 기한 있는 일, 지금 맞을 접종, 곧 시작하는 일, 지나간 일."""
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of)
        je, rota, order, _ = _options(je_vaccine, rota_doses, birth_order)
        cats = _categories(category)
        try:
            days = int(days_ahead or 90) or 90      # 0은 '말하지 않음'으로 본다
        except (TypeError, ValueError):
            raise InputError("앞으로 볼 기간은 7~365일 사이 숫자여야 합니다.", "그 값을 빼고 다시 부르면 기본값으로 계산합니다.") from None
        days = max(7, min(365, days))
        short = _detail(detail) == "short"
    except InputError as exc:
        return _fail(exc)
    # 출산 예정일이면 '기준일'을 예정일로 옮겨 출생 직후 할 일을 미리 보여 준다
    view_ref = birth if expected else ref
    all_list = all_items(birth, je_vaccine=je, rota_doses=rota, birth_order=order, scope="all", as_of=view_ref,
                         categories=cats)
    rec = read_done(done, all_list, birth, ref)
    for it in all_list:
        it.done = it.id in rec.ids
    from .engine import hold_series
    hold_series(all_list)
    waiting = [i for i in all_list if i.waiting]
    items = [i for i in all_list if not i.done and not i.waiting]   # 마쳤다고 한 항목과, 앞 차수를 기다리는 뒤 차수는 뺀다
    for w in waiting:                                          # 뒤 차수 안내는 앞 차수 쪽 메모로
        pre = next((i for i in items if i.id == __import__("ttaemachum.engine", fromlist=["x"]).SERIES_AFTER[w.id][0]), None)
        if pre is not None and (msg := f"{w.title}: {w.waiting}에 맞아요.".replace("부터에 맞아요", "부터 맞아요")) not in pre.notes:
            pre.notes.append(msg)
    parts = split_due(items, view_ref, days, birth)
    result = _base(birth, ref, expected, bool(as_of))
    result["days_ahead"] = days
    result["markdown"] = render_due(birth, view_ref, expected, items, days, asked_on=ref,
                                    records_head=record_lines(rec, all_list), records_given=bool(rec.applied),
                                    short=short, all_items=all_list)
    result["records"] = _records_dict(rec)
    result["counts"] = {k: len(v) for k, v in parts.items()}
    result["items"] = [i.to_dict(view_ref) for key in
                       ("near_deadlines", "now_open", "upcoming", "recent_past", "info")
                       for i in parts[key]]
    return result


def get_benefit_deadlines(birth_date: str, as_of: str | None = None, birth_order: int = 1) -> dict:
    """출생신고, 아동수당·부모급여 소급 신청 기한, 부모급여·아동수당 기간, 첫만남이용권 사용 기한."""
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of)
        _, _, order, _ = _options("inactivated", 0, birth_order)
    except InputError as exc:
        return _fail(exc)
    items = benefit_items(birth, order, ref)
    result = _base(birth, ref, expected, bool(as_of))
    result["markdown"] = render_benefits(birth, ref, expected, items, order)
    result["items"] = [i.to_dict(ref) for i in items]
    return result


def export_calendar(birth_date: str, as_of: str | None = None, months_ahead: int = 12,
                    je_vaccine: str = "inactivated", rota_doses: int = 0, birth_order: int = 1,
                    done: str | None = None, base_url: str | None = None) -> dict:
    """기준일부터 months_ahead개월 사이의 일정을 캘린더 파일(.ics)과 일정 목록으로 만든다."""
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of)
        je, rota, order, _ = _options(je_vaccine, rota_doses, birth_order)
        try:
            months = int(months_ahead or 12) or 12  # 0은 '말하지 않음'으로 본다
        except (TypeError, ValueError):
            raise InputError("캘린더에 담을 기간은 1~36개월 사이 숫자여야 합니다.", "그 값을 빼고 다시 부르면 기본값으로 계산합니다.") from None
        months = max(1, min(36, months))
    except InputError as exc:
        return _fail(exc)
    all_list = all_items(birth, je_vaccine=je, rota_doses=rota, birth_order=order, scope="all", as_of=ref)
    rec = read_done(done, all_list, birth, ref)
    items = [i for i in all_list if i.id not in rec.ids]      # 맞았다고 한 항목은 넣지 않는다
    # 출산 예정일이면 예정일부터 months개월 치를 담는다(기준일부터 세면 태어나기 전 기간만 잡힌다)
    events = build_events(birth, ref, items, months, count_from=birth if expected else None)
    ics_text = build_ics(birth, ref, events)
    result = _base(birth, ref, expected, bool(as_of))
    result["months_ahead"] = months
    result["event_count"] = len(events)
    result["events"] = [{"date": iso(e["date"]), "title": e["summary"],
                         "description": e["description"]} for e in events]
    if expected:
        head = [f"- 출산 예정일: {iso(birth)} · 기준일: {iso(ref)} · 예정일부터 {months}개월",
                "- 예정일 기준 예상 일정입니다. 태어난 뒤 실제 출생일로 다시 만드세요."]
    else:
        head = [f"- 생년월일: {iso(birth)} · 기준일: {iso(ref)} · 앞으로 {months}개월"]
    lines = ["## 캘린더에 넣을 일정", *head, *record_lines(rec, all_list),
             f"- 일정 {len(events)}건 (모두 종일 일정, 전날 오전 9시 알림)", "",
             "**휴대폰 캘린더에 한 번 넣어 두면, 접종·검진·지원금 기한 전날 아침에 휴대폰이 먼저 알려 줘요.**", ""]
    lines += [f"- {iso(e['date'])} {e['summary']}" for e in events]
    if not events:
        lines.append("이 기간에 새로 시작하거나 끝나는 일정이 없습니다.")
    if base_url and isinstance(base_url, str):
        query = {"birth_date": iso(birth), "as_of": iso(ref), "months_ahead": months,
                 "je_vaccine": je, "rota_doses": rota, "birth_order": order}
        if rec.given:
            query["done"] = ", ".join(done_tokens(done))      # 내려받는 파일에도 같은 기록을 적용한다
        result["download_url"] = f"{base_url.rstrip('/')}/calendar.ics?{urlencode(query)}"
        lines += ["", f"캘린더 파일 받기: {result['download_url']}",
                  "받은 파일을 열면 휴대폰이나 컴퓨터의 캘린더 앱에 일정이 한꺼번에 들어갑니다."]
    elif events:
        lines += ["", "캘린더 파일(.ics)이 필요하면 말씀해 주세요. 파일 내용을 드립니다."]
    result["markdown"] = "\n".join(lines)
    result["records"] = _records_dict(rec)
    result["ics"] = ics_text
    return result


def get_next_dose(birth_date: str, vaccine: str, first_dose_date: str, as_of: str | None = None) -> dict:
    """1차 접종일로 다음 접종일이 정해지는 백신(A형간염, 일본뇌염, 인플루엔자)의 다음 접종일."""
    from datetime import timedelta

    from .dates import DateInputError, add_months, add_years, parse_date
    from .render import render_next_dose
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of)
        key = rules.NEXT_DOSE_ALIASES.get(str(vaccine or "").replace(" ", "").lower())
        if key is None:
            raise InputError(rules.NEXT_DOSE_NOT_SUPPORTED,
                             "A형간염(hepa), 일본뇌염 불활성화(je_inactivated), 일본뇌염 생백신(je_live), "
                             "인플루엔자(flu) 중에서 알려 주세요.")
        rule = rules.NEXT_DOSE[key]
        try:
            first = parse_date(first_dose_date, "1차 접종일")
        except DateInputError as exc:
            raise InputError(str(exc), "1차를 맞은 날을 2026-08-03 같은 형식으로 알려 주세요.") from exc
        check = "접종 기록(예방접종도우미)을 확인하거나 의료기관에 문의하세요."
        if expected:
            raise InputError(f"생년월일 {birth.isoformat()}이(가) 기준일 {ref.isoformat()}보다 뒤입니다. "
                             "다음 접종일은 1차를 맞은 아이만 계산합니다.",
                             "생년월일을 다시 확인해 알려 주세요.")
        if first < birth:
            raise InputError(f"1차 접종일 {first.isoformat()}이(가) 생년월일 {birth.isoformat()}보다 이릅니다.",
                             "생년월일과 1차 접종일을 다시 확인해 알려 주세요.")
        earliest_first = add_months(birth, rule["first_min_months"])
        if first < earliest_first:
            raise InputError(
                f"{rule['name']} 1차는 생후 {rule['first_min_months']}개월({earliest_first.isoformat()})부터 맞습니다. "
                f"알려 주신 1차 접종일 {first.isoformat()}은(는) 그보다 이릅니다.", check)
        if rule["standard_first"]:
            lo, hi = rule["standard_first"]
            last_standard = add_months(birth, hi + 1) - timedelta(days=1)
            if first > last_standard:
                raise InputError(
                    f"{rule['name']} 1차를 표준 시기(생후 {lo}~{hi}개월, {last_standard.isoformat()}까지)보다 늦게 맞은 경우 "
                    "접종 횟수와 간격이 달라질 수 있어 계산하지 않습니다.", "의료기관에서 남은 접종 일정을 확인하세요.")
        if rule["max_first_age_years"] and first >= add_years(birth, rule["max_first_age_years"]):
            raise InputError(
                f"{rule['name']}를 만 {rule['max_first_age_years']}세 이후에 처음 맞았다면 1회로 끝납니다.",
                "다음 접종은 다음 절기에 맞으면 됩니다.")
    except InputError as exc:
        return _fail(exc)

    rows = []
    for title, months, basis, recommend, standard in rule["doses"]:
        earliest = first + timedelta(weeks=int(months[:-1])) if isinstance(months, str) else add_months(first, months)
        if recommend:
            lo, hi, alt = recommend
            text = (f"1차 뒤 {lo}~{hi}개월: {add_months(first, lo).isoformat()} ~ {add_months(first, hi).isoformat()} "
                    f"(박타 백신은 {add_months(first, alt).isoformat()}까지)")
        elif standard:
            lo, hi = standard
            text = (f"생후 {lo}~{hi}개월: {add_months(birth, lo).isoformat()} ~ "
                    f"{(add_months(birth, hi + 1) - timedelta(days=1)).isoformat()}")
        else:
            text = basis
        rows.append({"title": title, "earliest": earliest, "basis": basis, "recommended": text})
    result = _base(birth, ref, False, bool(as_of))
    result["vaccine"] = key
    result["first_dose_date"] = iso(first)
    result["first_dose_planned"] = first > ref
    result["markdown"] = render_next_dose(birth, ref, first, rule, rows)
    result["items"] = [{"title": r["title"], "earliest": iso(r["earliest"]), "basis": r["basis"],
                        "recommended": r["recommended"],
                        "status": "예정" if ref < r["earliest"] else "지금",
                        "days": (r["earliest"] - ref).days if ref < r["earliest"] else None,
                        "sources": list(rules.NEXT_DOSE_SOURCES)} for r in rows]
    return result


def get_local_benefits(birth_date: str, region: str, as_of: str | None = None, keyword: str | None = None,
                       detail: str = "short") -> dict:
    """사는 지역의 국가·시도·시군구 육아 지원(복지로 자료)을 아이 나이에 맞춰 한 번에 보여 준다."""
    from . import local
    from .render import render_local
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of)
        short = _detail(detail or "short") == "short"
        data = local.load()
        if data is None:
            raise InputError("지역 지원 자료가 아직 준비되지 않았습니다.",
                             "국가 지원금 기한은 get_benefit_deadlines로 볼 수 있습니다.")
        try:                                      # 시·군·구 이름은 지원 자료와 전국 병·의원 자료를 합쳐 찾는다(지원이 없는 구도 찾게)
            from . import nightcare
            table = {k: set(v) for k, v in local.regions(data).items()}
            nc = nightcare.load()
            for k, v in (nightcare.table(nc) if nc else {}).items():
                table.setdefault(k, set()).update(v)
            sido, sgg = local.resolve_region(region, data, table)
        except local.RegionError as exc:
            raise InputError(str(exc), exc.hint) from None
    except InputError as exc:
        return _fail(exc)
    targets = local.life_targets(birth, ref, expected)
    kw = str(keyword).strip() if keyword else None
    from . import live
    if live.enabled(as_of) and sgg:               # '지금' 질문: 그 시·군·구의 복지로 서비스를 방금 받아 바꿔 넣는다
        got = live.welfare_local(sido, sgg)
        if got is not None:
            keep = [x for x in data["local"] if not (x.get("ctpv") == sido and x.get("sgg") == sgg and x.get("sources") == ["복지로"])]
            data = {**data, "local": keep + got, "data_date": f"{data.get('data_date')} (시·군·구 복지로 자료는 실시간)"}
    from .care import months_old
    groups = local.pick(data, sido, sgg, targets, kw, ref, born=not expected, months=None if expected else months_old(birth, ref))
    result = _base(birth, ref, expected, bool(as_of))
    result.update({"region": {"sido": sido, "sgg": sgg}, "life": targets, "keyword": kw,
                   "welfare_data_date": data.get("data_date"),
                   "counts": {k: len(v) for k, v in groups.items()}})
    core = []
    if not kw or any(w in kw for w in ("출산", "출생", "지원금", "수당", "급여")):   # 전국 공통으로 누구나 받는 것(이 서비스의 계산)을 맨 위에
        info = get_benefit_deadlines(birth_date, as_of=as_of)
        if info.get("ok"):
            core = [i for i in info["items"] if (i["status"] in ("지금", "예정") and i["kind"] in ("period", "deadline")
                    and i["id"] != "birth_report") or (i["id"] == "retro_apply" and i["status"] == "지남" and i["days"] <= 60)]
    result["markdown"] = render_local(birth, ref, expected, sido, sgg, targets, kw, groups,
                                      data.get("data_date"), short=short, core=core)
    result["items"] = [{"level": level, **s} for level in ("sgg", "sido", "national") for s in groups[level]]
    return result


def _render_header(birth, ref, expected):
    from .render import _header
    return _header(birth, ref, expected)


def _render_follow(keys):
    from .render import _follow_ups
    return _follow_ups(keys)


def get_childcare_list(birth_date: str | None = None, region: str | None = None, keyword: str | None = None, kind: str | None = None,
                       as_of: str | None = None, detail: str | None = None) -> dict:
    """사는 지역의 어린이집 목록(공개 자료). 국공립을 먼저, 정원·현원·통학차량과 함께 보여 준다."""
    if not str(birth_date or "").strip():              # 목록은 생년월일 없이도 보여 준다(우리 아이 반 대기 수만 빠진다)
        from .engine import today_kst
        if not region:
            return _fail(InputError("사는 시·군·구가 필요해요.", "예: 하남시, 서울 마포구"))
        r = get_childcare_list((today_kst() + __import__("datetime").timedelta(days=30)).isoformat(), region, keyword, kind, None, detail)
        if r.get("ok") and r.get("markdown"):
            md = re.sub(r"(?m)^- 출산 예정일: [^\n]*\n- 예정일 기준 예상 일정입니다[^\n]*\n",
                        "- 아이 생년월일을 알려 주시면 우리 아이 반 대기 수도 함께 보여 드려요.\n", r["markdown"])
            r = {**r, "markdown": md}
            for k in ("birth_date", "expected"):
                r.pop(k, None)
        return r
    from . import childcare, local
    from .render import render_childcare
    if not keyword and region:                      # '하남시 덕풍동'처럼 동까지 말하면 그 동으로 좁힌다
        m = re.search(r"(?:^|\s)([가-힣]{1,6}\d?(?:동|읍|면|리))\s*$", str(region).strip())
        if m and not re.search(r"(시|군|구)$", m.group(1)) and len(str(region).split()) > 1:
            keyword = m.group(1)
            region = str(region).strip()[:m.start(1)].strip()
    dong_stem = None                                # '판교동': 주소에 '판교동'이 있는 곳을 먼저, 없을 때만 '판교'로 넓힌다('판교로'는 다른 동에도 지나감)
    if keyword and re.fullmatch(r"[가-힣]{1,6}\d?동", str(keyword).strip()):
        dong_stem = re.sub(r"\d?동$", "", str(keyword).strip())
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of)
        data = childcare.load()
        if data is None:                       # 묶음 자료가 없으면 그 지역만 오픈 API로 받는다
            hit = childcare.resolve(region)              # 시군구코드 표로 먼저('대구 수성구'·'일산'·'고양시 일산동구'·'전남광주통합특별시 북구')
            if hit:
                sido0, sgg0 = hit
            else:
                try:
                    sido0, sgg0 = local.resolve_region(region, local.load())
                except local.RegionError as exc:
                    raise InputError(str(exc), exc.hint) from None
            data = childcare.live_data(sido0, sgg0)
            if data is not None:
                data["_resolved"] = (sido0, sgg0)
        if data is None:                       # 받지 못했을 때도 끊지 않고 찾는 곳과 신청 방법을 안내한다
            gj = locals().get("sido0") in ("광주광역시", "전라남도")
            md = "\n".join(["## 우리 동네 어린이집", *_render_header(birth, ref, expected), "",
                             "**먼저 볼 것**: " + (f"'{region}' " if region else "") + "어린이집은 아이사랑에서 지역으로 찾고, 같은 곳에서 입소대기를 신청합니다.", "",
                             *(["- 광주·전남(전남광주통합특별시) 지역은 지금 공개 API에서 어린이집 목록이 오지 않아, 아이사랑에서 직접 찾는 방법을 안내해요.", ""] if gj else []),
                             "### 이렇게 찾으세요",
                             "1. 아이사랑(www.childcare.go.kr) → 어린이집 찾기: 지역·유형(국공립·민간·가정 등)으로 찾아요.",
                             "2. 어린이집정보공개포털(info.childcare.go.kr): 정원·현원, 교사 수, 급식·통학차량, 평가 결과를 볼 수 있어요.",
                             "3. 유보통합포털이나 아이사랑에서 등록대기(입소대기) 신청. 순번은 아이사랑 로그인 → 어린이집 → 등록대기 → 등록대기 신청현황에서 확인해요.", "",
                             "- 이 서비스에는 어린이집 목록이 들어 있지 않아 직접 보여 드리지 못합니다. 어린이집을 추천하거나 순위를 매기지도 않습니다.", "",
                             *_render_follow(["howto_daycare", "due"])])
            return {"ok": True, "items": [], "markdown": md, "tool_version": __version__, **_base(birth, ref, expected, bool(as_of))}
        if data.get("_resolved"):
            sido, sgg = data["_resolved"]
        else:
            try:
                sido, sgg = local.resolve_region(region, {}, childcare.table(data))
            except local.RegionError as exc:
                raise InputError(str(exc), exc.hint) from None
    except InputError as exc:
        return _fail(exc)
    kw = str(keyword).strip() if keyword else None
    kd = str(kind).strip() if kind else None
    rows = childcare.find(data, sido, sgg, kw, kd)
    if not rows and dong_stem:
        kw = dong_stem
        rows = childcare.find(data, sido, sgg, kw, kd)
    if str(data.get("data_date", "")).startswith("실시간"):
        if not expected and not kw:                      # 생년월일을 알면 더 많이 받아 우리 아이 반 자리 있는 곳부터
            rows = childcare.enrich(rows, sido, sgg, limit=childcare.AGE_LIMIT, budget=childcare.DETAIL_BUDGET + 2.0)
            rows = childcare.rank_for_age(rows, childcare.class_age(birth, ref)[0])
        else:
            if not expected and birth:                    # 동 이름으로 좁혀도 생년월일을 알면 우리 아이 반 자리 있는 곳부터
                rows = childcare.enrich(rows, sido, sgg, limit=childcare.AGE_LIMIT, budget=childcare.DETAIL_BUDGET + 2.0)
                rows = childcare.rank_for_age(rows, childcare.class_age(birth, ref)[0])
            else:
                rows = childcare.enrich(rows, sido, sgg)  # 운영키: 보여 줄 곳만 정원·현원·교사 수를 채운다
        if kd:
            rows = [r for r in rows if kd in (r.get("kind") or "")]
    result = _base(birth, ref, expected, bool(as_of))
    result.update({"region": {"sido": sido, "sgg": sgg}, "keyword": kw, "kind": kd,
                   "childcare_data_date": data.get("data_date"), "count": len(rows)})
    result["markdown"] = render_childcare(birth, ref, expected, sido, sgg, kw, kd, rows, data.get("data_date"),
                                          cards=str(detail or "").lower() not in ("full", "자세히", "전체"))
    result["items"] = rows[:childcare.LIST_LIMIT]
    return result


def get_kindergarten(birth_date: str, region: str | None = None, keyword: str | None = None,
                     kind: str | None = None, as_of: str | None = None) -> dict:
    """유치원 입학 시기(태어난 해로 정해지는 반·학년도와 신청 시기)와, 지역을 주면 우리 동네 유치원 목록."""
    from . import kindergarten as kg
    from . import local
    from .render import render_kindergarten
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of)
        place, rows, data = None, None, None
        if region:
            data = kg.load()
            if data is not None:
                try:
                    place = local.resolve_region(region, {}, kg.table(data))
                except local.RegionError as exc:
                    raise InputError(str(exc), exc.hint) from None
    except InputError as exc:
        return _fail(exc)
    kw = str(keyword).strip() if keyword else None
    kd = str(kind).strip() if kind else None
    if place:
        rows = kg.find(data, place[0], place[1], kw, kd)
    plan = [{"class": name, "school_year": year, "apply_around": f"{year - 1}년 11월 무렵",
             "status": ("지났음" if ref.year > year or (ref.year == year and ref.month >= 3) else
                        "신청 시기" if (ref.year == year - 1 and ref.month >= 10) or (ref.year == year and ref.month < 3) else "예정")}
            for name, year in kg.classes(birth.year)]
    result = _base(birth, ref, expected, bool(as_of))
    result.update({"plan": plan, "apply_site": kg.APPLY_SITE,
                   "region": {"sido": place[0], "sgg": place[1]} if place else None,
                   "kindergarten_data_date": data.get("data_date") if data else None,
                   "count": len(rows) if rows is not None else None})
    result["markdown"] = render_kindergarten(birth, ref, expected, plan, region, place, kw, kd, rows,
                                             data.get("data_date") if data else None)
    result["items"] = (rows or [])[:kg.LIST_LIMIT]
    return result


def _josa(word: str, with_final: str, without: str) -> str:
    """앞말 끝 글자에 받침이 있으면 with_final(을·은·이·과·으로), 없으면 without. 숫자·영문은 읽는 소리로."""
    w = str(word).strip()
    if not w:
        return without
    for u, final in (("kg", True), ("cm", False), ("mL", False), ("ml", False), ("℃", False), ("km", False), ("mg", True)):
        if w.endswith(u):
            return (("으로" if with_final == "으로" else with_final) if final else ("로" if with_final == "으로" else without))
    ch = w[-1]
    if "가" <= ch <= "힣":
        jong = (ord(ch) - 0xAC00) % 28
        if with_final == "으로":
            return "로" if jong in (0, 8) else "으로"
        return with_final if jong else without
    if ch.isdigit():
        return with_final if ch in "013678" else without        # 영·일·삼·육·칠·팔은 받침
    if ch in "LMNRlmnr":
        return with_final
    return without


_UNIT_WORDS = {
    "kg": r"kg|㎏|키로그램|킬로그램|키로|킬로|kilo",
    "mL": r"ml|mL|ML|㎖|cc|씨씨|미리|밀리리터|밀리",
    "℃": r"℃|°C|°c|도씨|도|C",
    "cm": r"cm|㎝|센치|센티미터|센티",
    "회": r"회|번",
    "개월": r"개월|달",
    "시간": r"시간",
    "분": r"분",
}


def _clean_number(value, name: str, unit: str) -> str:
    """부모가 쓰는 모양('11키로', '약 11kg', '38도5부', '11,5', '120미리')을 숫자 글자로 바꾼다."""
    if isinstance(value, (int, float)):
        return str(value)
    t = str(value).strip()
    t = re.sub(r"^(약|대략|한|거의)\s*", "", t)
    t = re.sub(r"\s*(정도|쯤|가량|안팎|이에요|예요|입니다|이요|요)$", "", t)
    if unit == "℃" and re.search(r"\d\s*[~∼\-]\s*\d", t):       # 체온 범위는 높은 쪽으로(더 조심스러운 쪽)
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", t)]
        if nums:
            return str(max(nums))
    if re.search(r"\d\s*[~∼\-]\s*\d", t):
        raise InputError(f"{name}{_josa(name, '을', '를')} '{value}'처럼 범위로 주셨어요.", f"재어 본 {name} 하나만 숫자로 알려 주세요.")
    if unit == "℃":
        m = re.fullmatch(r"(\d{2})\s*도\s*(\d)\s*부", t)
        if m:
            return f"{m.group(1)}.{m.group(2)}"
        m = re.fullmatch(r"(\d{2,3}(?:\.\d+)?)\s*(?:°?F|℉|화씨)", t)
        if m:                                      # 화씨 → 섭씨
            return f"{(float(m.group(1)) - 32) * 5 / 9:.1f}"
    if unit == "kg":
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:g|그램)", t)
        if m and float(m.group(1)) >= 300:          # 3500g → 3.5kg
            return f"{float(m.group(1)) / 1000:g}"
    if re.fullmatch(r"\d+,\d{1,2}", t) and unit in ("kg", "℃", "cm"):
        t = t.replace(",", ".")                     # 유럽식 소수점 '11,5'
    t = t.replace(",", "")
    words = _UNIT_WORDS.get(unit)
    if words:
        t = re.sub(rf"\s*(?:{words})\s*$", "", t)
    elif unit:
        t = t.replace(unit, "")
    return t.strip()


def _num(value, name: str, lo: float, hi: float, unit: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        v = float(_clean_number(value, name, unit))
    except InputError:
        raise
    except ValueError:
        raise InputError(f"{name} '{value}'{_josa(str(value), '을', '를')} 숫자로 읽을 수 없습니다.", f"{name}{_josa(name, '을', '를')} 숫자로 알려 주세요.") from None
    if v != v or v in (float("inf"), float("-inf")):   # '1e309'처럼 끝이 없는 수
        raise InputError(f"{name} '{value}'{_josa(str(value), '을', '를')} 숫자로 읽을 수 없습니다.", f"{name}{_josa(name, '을', '를')} 숫자로 알려 주세요.")
    if not lo <= v <= hi:
        raise InputError(f"{name} {v:g}{unit}{_josa(unit or f'{v:g}', '은', '는')} 너무 크거나 작습니다({lo:g}~{hi:g}{unit}).",
                         f"{name}{_josa(name, '을', '를')} 다시 확인해 알려 주세요.")
    return v


def _temp(value) -> float | None:
    """체온. 화씨로 말하면(95~110°F, 예: 98.6) 섭씨로 바꾼다. 둘 다 아니면 범위 오류."""
    try:
        return _num(value, "체온", 30, 45, "℃")
    except InputError:
        try:
            f = float(_clean_number(value, "체온", "℉"))
        except Exception:                          # noqa: BLE001
            raise InputError(f"체온 '{value}'{_josa(str(value), '을', '를')} 숫자로 읽을 수 없습니다.", "체온을 숫자로 알려 주세요.") from None
        if 95 <= f <= 110:
            return round((f - 32) * 5 / 9, 1)
        raise


def get_feeding_guide(birth_date: str, weight_kg=None, feeds_today=None, ml_today=None, max_feed_ml=None,
                      wet_diapers_today=None, stools_today=None, hours_since_wet=None, as_of: str | None = None) -> dict:
    """월령·체중에 맞는 분유량 기준과, 오늘 기록(먹은 양·횟수·기저귀)을 기준과 견준 결과."""
    from . import care
    from .render import render_feeding
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of, approx_ok=True)
        if expected:
            raise InputError("아직 태어나기 전이라 분유량을 계산할 수 없습니다.", "태어난 뒤 생년월일로 다시 물어봐 주세요.")
        w = _num(weight_kg, "몸무게", 1, 30, "kg")
        n = _num(feeds_today, "수유 횟수", 1, 20, "회")
        ml = _num(ml_today, "오늘 먹은 양", 0, 3000, "mL")
        mx = _num(max_feed_ml, "한 번에 먹은 양", 0, 500, "mL")
        wet = _num(wet_diapers_today, "소변 횟수", 0, 30, "회")
        st = _num(stools_today, "대변 횟수", 0, 30, "회")
        hw = _num(hours_since_wet, "젖은 기저귀가 없던 시간", 0, 48, "시간")
    except InputError as exc:
        return _fail(exc)
    stage = care.feeding_stage(birth, ref)
    nums = care.feeding_numbers(stage, w, int(n) if n else None)
    see, notes = care.feeding_record_checks(stage, nums, ml, mx, int(wet) if wet is not None else None,
                                            int(st) if st is not None else None, hw, int(n) if n else None)
    result = _base(birth, ref, expected, bool(as_of))
    public_stage = {k: v for k, v in stage.items() if k != "sources"}
    result.update({"stage": public_stage, "weight_kg": w, **nums, "see_doctor": see, "notes": notes,
                   "care_version": care.CARE_VERSION})
    result["markdown"] = render_feeding(birth, ref, stage, w, int(n) if n else None, nums, see, notes)
    return result


def get_crying_check(birth_date: str, temperature_c=None, signs: str | None = None, as_of: str | None = None) -> dict:
    """아기가 울 때: 바로 연락할 신호를 먼저, 그다음 확인할 순서와 달래는 법."""
    from . import care
    from .render import render_crying
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of, approx_ok=True)
        if expected:
            raise InputError("아직 태어나기 전입니다.", "태어난 뒤 생년월일로 다시 물어봐 주세요.")
        t = _temp(temperature_c)
    except InputError as exc:
        return _fail(exc)
    urgent, see = care.crying_flags(birth, ref, t, signs)
    result = _base(birth, ref, expected, bool(as_of))
    result.update({"urgent": urgent, "see_doctor": see, "temperature_c": t, "care_version": care.CARE_VERSION})
    result["markdown"] = render_crying(birth, ref, t, urgent, see, care.colic_note(birth, ref))
    return result


def get_parenting_guide(birth_date: str | None = None, topic: str | None = None, as_of: str | None = None) -> dict:
    """육아대백과: 주제(안전한 잠자리, 이유식, 발달 등)를 아이 나이에 맞는 부분만 골라 보여 준다."""
    from . import guide
    from .render import render_guide
    no_age = not str(birth_date or "").strip()          # 다쳤을 때·아플 때는 생년월일부터 묻지 않는다: 모든 시기 내용을 보여 준다
    try:
        if no_age:
            ref = parse_date(as_of, "기준일") if as_of else today_kst()
            birth, expected = ref, False
        else:
            birth, ref, expected = resolve_inputs(birth_date, as_of, approx_ok=True)
    except (InputError, DateInputError) as exc:
        return _fail(exc if isinstance(exc, InputError) else InputError(str(exc)))
    key = guide.find_topic(topic)
    if key is None and topic:
        from .dispatch import _HARM, _LOW, _SELF          # 마음 위기 말: 백과 목록 대신 짧게(도움받을 곳은 안전망이 맨 위에 붙인다)
        if _SELF.search(str(topic)) or _HARM.search(str(topic)) or _LOW.search(str(topic)):
            return {"ok": True, "status": "care", "topic": None,
                    "markdown": "## 마음이 힘들 때\n\n아이를 돌보는 일은 정말 힘들어요. 위의 상담 전화는 24시간 열려 있고, 말하는 것만으로도 도움이 돼요.\n\n"
                                "- 가까이 있는 가족이나 친구에게 지금 연락해 잠깐이라도 아이를 맡겨 보세요.\n"
                                "- 아이 일로 궁금한 게 생기면 언제든 다시 물어보세요.\n"}
    pending = key is not None and not guide.is_ready(key)
    if pending:
        key = None                                   # 공식기관 원문 확인 전 주제는 보여 주지 않는다
    months = 0 if expected else guide.months_old(birth, ref)
    result = _base(birth, ref, expected, bool(as_of))
    result.update({"topic": key, "months": months, "guide_version": guide.GUIDE_VERSION,
                   "topics": {k: t["title"] for k, t in guide.ready_topics().items()}})
    if no_age:
        result["age_unknown"] = True
    result["markdown"] = render_guide(birth, ref, expected, topic, key, months, pending, age_unknown=no_age)
    return result


def _flag(value, name: str) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    t = str(value).strip().lower()
    if t in ("true", "yes", "y", "1", "예", "네", "응", "다님", "다녀요", "이용", "한부모", "공무원"):
        return True
    if t in ("false", "no", "n", "0", "아니오", "아니요", "안다님", "가정양육", "아님", "근로자", "회사원", "직장인"):
        return False
    k = re.sub(r"\s", "", t)                         # 문장으로 답한 경우: '어린이집 다녀요', '아직 집에서 봐요'
    if re.search(r"안다|안보내|않|아니|아직|집에서|가정에서|가정양육|미이용|안해|없어|ㄴㄴ", k):
        return False
    if re.search(r"다녀|다님|다니|보내|이용|등원|맡겨|맞아|그래|ㅇㅇ|네|예|응|한부모|공무원", k):
        return True
    raise InputError(f"{name} '{value}'을(를) 예/아니오로 읽을 수 없습니다.", f"{name}이면 '예', 아니면 '아니오'로 알려 주세요.")


def _wage(value) -> int | None:
    if value is None or value == "":
        return None
    t = str(value).replace(",", "").replace(" ", "").replace("원", "")
    try:
        v = float(t[:-1]) * 10_000 if t.endswith("만") else float(t)
    except ValueError:
        raise InputError(f"월 통상임금 '{value}'을(를) 금액으로 읽을 수 없습니다.", "월 통상임금을 300만원처럼 알려 주세요.") from None
    import math
    if not math.isfinite(v):
        raise InputError(f"월 통상임금 '{value}'을(를) 금액으로 읽을 수 없습니다.", "월 통상임금을 300만원처럼 알려 주세요.")
    if v < 10_000:
        v *= 10_000                                    # '300'처럼 만원 단위로 말한 경우
    if not 100_000 <= v <= 100_000_000:
        raise InputError(f"월 통상임금 {int(v):,}원은 너무 크거나 작습니다.", "월 통상임금을 300만원처럼 알려 주세요.")
    return int(v)


def get_growth_check(birth_date: str, sex: str, height_cm=None, weight_kg=None, as_of: str | None = None) -> dict:
    """키·몸무게 성장 백분위(질병관리청 2017 성장도표의 3세 미만 기준 = WHO 표준)."""
    from . import growth
    from .render import render_growth
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of, approx_ok=True)
        if expected:
            raise InputError("아직 태어나기 전이라 성장 백분위를 계산할 수 없습니다.", "태어난 뒤 생년월일로 다시 물어봐 주세요.")
        s = str(sex or "").strip().lower()
        sx = "M" if s in ("m", "male", "boy", "남", "남아", "남자", "아들") else "F" if s in ("f", "female", "girl", "여", "여아", "여자", "딸") else None
        if sx is None:
            raise InputError("성별을 알아야 성장 백분위를 계산할 수 있습니다.", "남아인지 여아인지 알려 주세요.")
        h = _num(height_cm, "키", 30, 130, "cm")
        w = _num(weight_kg, "몸무게", 1, 40, "kg")
        if h is None and w is None:
            raise InputError("키나 몸무게가 필요합니다.", "키(cm)나 몸무게(kg)를 알려 주세요. 예: 키 80cm, 몸무게 11kg")
    except InputError as exc:
        return _fail(exc)
    res = growth.check(birth, ref, sx, h, w)
    result = _base(birth, ref, expected, bool(as_of))
    result.update({"sex": sx, **res})
    result["markdown"] = render_growth(birth, ref, sx, res)
    return result


def get_parent_pay(birth_date: str, daycare=None, monthly_wage=None, leave_months=None, partner_leave_months=None,
                   single_parent=None, public_servant=None, as_of: str | None = None) -> dict:
    """부모급여(이번 달·남은 총액)와, 월 통상임금을 주면 육아휴직 급여(일반·6+6 특례)를 계산한다."""
    from . import money
    from .render import render_parent_pay
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of, approx_ok=True)   # 금액은 개월 수로 정해진다
        dc = _flag(daycare, "어린이집 이용")
        sp = bool(_flag(single_parent, "한부모"))
        ps = bool(_flag(public_servant, "공무원"))
        wage = _wage(monthly_wage)
        lm = _num(leave_months, "육아휴직 개월 수", 1, 18, "개월")
        pm = _num(partner_leave_months, "배우자 육아휴직 개월 수", 1, 18, "개월")
    except InputError as exc:
        return _fail(exc)
    allowance = None if expected else money.parent_allowance(birth, ref, dc)
    leave = None
    if wage:
        from .care import months_old
        under18 = expected or months_old(birth, ref) < 18
        if ps:
            leave = money.servant_leave_pay(wage, int(lm or 12), int(pm) if pm else None, sp)
        else:
            leave = money.leave_pay(wage, int(lm or 12), int(pm) if pm else None, sp, under18)
    result = _base(birth, ref, expected, bool(as_of))
    result.update({"allowance": allowance, "leave": leave, "daycare": dc})
    result["markdown"] = render_parent_pay(birth, ref, expected, allowance, dc, leave)
    return result


def _parse_at(at: str | None, ref: date) -> tuple[int, int, str]:
    """'23:10', '2026-12-15 23:10', '오후 11시 10분' → (요일 1~7, 분, 표시). 없으면 지금 한국 시간."""
    import re as _re
    from datetime import datetime, timedelta, timezone
    if at:
        t = str(at).strip()
        d = ref
        m = _re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
        if m:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            t = t[m.end():]
        pm = "오후" in t or "밤" in t or "저녁" in t
        m = _re.search(r"(\d{1,2})\s*(?::|시)\s*(\d{1,2})?", t)
        if not m:
            raise InputError(f"시각 '{at}'을(를) 읽지 못했습니다.", "예: 23:10 또는 오후 11시")
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if pm and h < 12:
            h += 12
        if h > 23 or mi > 59:
            raise InputError(f"시각 '{at}'이(가) 올바르지 않습니다.", "예: 23:10")
        return _day_code(d), h * 60 + mi, f"{d.isoformat()} {h:02d}:{mi:02d}" + _holiday_tag(d)
    now = datetime.now(timezone(timedelta(hours=9)))
    return _day_code(now.date()), now.hour * 60 + now.minute, now.strftime("%Y-%m-%d %H:%M") + _holiday_tag(now.date())


def _weekday_of(when: str | None) -> int | None:
    """'2026-12-25 14:00…' → 자료의 요일 번호(월 1 … 일 7)."""
    try:
        return date.fromisoformat(str(when)[:10]).isoweekday()
    except ValueError:
        return None


def _day_code(d: date) -> int:
    """요일 1(월)~7(일), 공휴일이면 8(병·의원 자료의 공휴일 진료시간 칸)."""
    from . import nightcare
    return 8 if d.isoformat() in nightcare.holidays() else d.isoweekday()


def _holiday_tag(d: date) -> str:
    from . import nightcare
    name = nightcare.holidays().get(d.isoformat())
    return f", 공휴일({name})" if name else ""


def _age_from_text(text) -> float | None:
    """말 속 아기 나이(개월). '신생아'·'갓난'은 0.5개월, '생후 3주'는 0.7개월, '한 달'은 1개월."""
    s = re.sub(r"\s", "", str(text or ""))
    if not s:
        return None
    if re.search(r"신생아|갓난|갓태어|태어난지얼마", s):
        return 0.5
    num = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6}
    m = re.search(r"(\d+|한|두|세|네|다섯|여섯)(?:\s*)(주|달|개월)", s)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else num[m.group(1)]
        return n / 4.3 if m.group(2) == "주" else float(n)
    m = re.search(r"(\d+)일(?:된|째|차)", s)
    if m:
        return int(m.group(1)) / 30.4
    m = re.search(r"(\d+|한|두|세|네|다섯|여섯)(?:살|세)", s)
    if m:
        return (int(m.group(1)) if m.group(1).isdigit() else num[m.group(1)]) * 12.0
    return None


def _recent_temp(kid: dict, at: str | None, as_of: str | None):
    from datetime import datetime
    try:
        nw = _now_kst()
        if as_of:
            nw = datetime.combine(date.fromisoformat(as_of), nw.time())
        if at and re.fullmatch(r"\d{1,2}:\d{2}", str(at).strip()):
            hh, mm = map(int, str(at).strip().split(":"))
            nw = nw.replace(hour=hh, minute=mm)
        temps = sorted((l for l in kid.get("logs", []) if l.get("kind") == "temp"
                        and 0 <= (nw - datetime.fromisoformat(l["t"])).total_seconds() <= 6 * 3600), key=lambda l: l["t"])
    except (ValueError, TypeError, KeyError):
        return None
    return temps[-1]["value"] if temps else None


def _sick_record_line(kid: dict, at: str | None, as_of: str | None) -> str | None:
    """아플 때 갈 곳 답에 붙일 최근 24시간 기록 한 줄: 체온 변화, 마지막 해열제와 다음 가능 시각, 진료 요약 안내."""
    from datetime import datetime
    try:
        nw = _now_kst()
        if as_of:
            nw = datetime.combine(date.fromisoformat(as_of), nw.time())
        if at and re.fullmatch(r"\d{1,2}:\d{2}", str(at).strip()):
            hh, mm = map(int, str(at).strip().split(":"))
            nw = nw.replace(hour=hh, minute=mm)
        logs = [l for l in kid.get("logs", []) if l.get("kind") in ("temp", "med")
                and 0 <= (nw - datetime.fromisoformat(l["t"])).total_seconds() <= 24 * 3600]
    except (ValueError, TypeError, KeyError):
        return None
    if not logs:
        return None
    logs.sort(key=lambda l: l["t"])
    hm = lambda l: datetime.fromisoformat(l["t"]).strftime("%H:%M")  # noqa: E731
    bits = []
    temps = [l for l in logs if l["kind"] == "temp"]
    if temps:
        bits.append("체온 " + " → ".join(f"{hm(l)} {l['value']}℃" for l in temps[-4:]))
    meds = [l for l in logs if l["kind"] == "med"]
    if meds:
        m = meds[-1]
        mname = m.get("value") or m.get("note") or ""
        cls = _antipyretic_class(mname)
        nxt = (datetime.fromisoformat(m["t"]) + timedelta(hours=cls[1])).strftime("%H:%M") if cls else None
        bits.append(f"해열제 {mname} {hm(m)}".replace("  ", " ") + (f"(같은 계열 다음은 {nxt} 이후, 질병관리청 간격)" if nxt else ""))
    return ("**기록해 두신 것(최근 24시간)**: " + " · ".join(bits)
            + ". 병원에 가면 \"진료 요약 보여 줘\"라고 하세요. 의사에게 보여 줄 한 화면으로 정리해 드려요.")


def get_night_care(region: str | None = None, birth_date: str | None = None, signs: str | None = None,
                   temperature_c=None, as_of: str | None = None, at: str | None = None,
                   location: str | None = None, lat=None, lon=None, user_key: str | None = None,
                   child: str | None = None, detail: str | None = None) -> dict:
    """아이가 아플 때 갈 곳(낮·밤). 위험 신호가 있으면 119가 먼저, 아니면 문 연 병의원·응급실·약국.
    user_key를 주면 육아비서가 기억한 아이의 생년월일·지역을 쓰고, 다른 아이의 임박한 기한도 끝에 알려 준다."""
    m_age = None
    pre, pre_deadline = None, 0.0                      # 미리 시작한 실시간 조회(응급실 병상·약국)
    from . import care, live, local, nightcare
    from .render import render_night_care
    fam_note = []
    if user_key:
        from . import family
        try:
            fdata = family.load(user_key)
            if fdata.get("children"):
                k = family.find_child(fdata, child)
                birth_date = birth_date or k["birth_date"]
                region = region or k.get("region")
                al = family_alerts(user_key, as_of=as_of, days=3)
                fam_note = [m.replace("[아이모아] ", "") for m in al.get("messages", [])] if al.get("ok") else []
                rec = _sick_record_line(k, at, as_of)
                if rec:
                    fam_note = [rec] + fam_note
                if temperature_c in (None, ""):            # 체온을 말하지 않았으면 6시간 안에 기록한 마지막 체온으로 판단한다
                    last_t = _recent_temp(k, at, as_of)
                    if last_t is not None:
                        temperature_c = last_t
        except family.FamilyError:
            pass
    region_hint = None
    here = None
    urgent, see, birth, ref = [], [], None, None
    place, rows, data = None, [], nightcare.load()
    try:
        t = _temp(temperature_c)
        if birth_date:
            birth, ref, expected = resolve_inputs(birth_date, as_of, approx_ok=True)
            if not expected:
                urgent, see = care.crying_flags(birth, ref, t, signs)
        else:
            ref = date.fromisoformat(as_of) if as_of else today_kst()
            m_age = _age_from_text(signs)               # '한 달 된', '생후 3주', '신생아', '5개월'
            if m_age is not None:
                urgent, see = care.crying_flags(ref - timedelta(days=int(m_age * 30.4)), ref, t, signs)
            else:
                urgent, see = care.crying_flags(date(2000, 1, 1), date(2001, 1, 1), t, signs) if signs or t else ([], [])
                if t is not None and t >= 38:
                    see = ["⚠️ 아기가 생후 3개월 미만이면 지금 바로 응급실로 가세요(질병관리청: 3개월 미만 38℃ 이상은 즉시 응급실). "
                           "몇 개월인지 알려 주시면 더 정확히 안내해요."] + see
        if lat not in (None, "") and lon not in (None, ""):
            la, lo = _num(lat, "위도", 33, 39, ""), _num(lon, "경도", 124, 132, "")
            here = (la, lo)
        if location is not None and not isinstance(location, str):
            location = str(location)
        if not region and location:                # 지역을 따로 말하지 않았으면 위치 말에서 시·군·구를 찾는다
            region = location
        if region and data:
            try:
                try:                                       # 아플 때는 되묻지 않고 넓은 쪽으로 먼저 보여 준다(인천 서구 → 서해구)
                    local.resolve_region(region, {}, nightcare.table(data))
                except local.RegionError as _re:
                    split = re.search(r"그 밖이면 '([^']+)'", _re.hint or "")
                    if "나뉘었습니다" in str(_re) and split:
                        region_hint = f"{_re} {split.group(1)} 기준으로 찾았어요. {_re.hint}"
                        region = f"{region.split()[0]} {split.group(1)}"
                try:
                    place = local.resolve_region(region, {}, nightcare.table(data))
                except local.RegionError:
                    if not location or region != location:
                        raise
                    try:
                        place = local.resolve_region(" ".join(w for w in location.split() if re.search(r"(시|군|구|도)$", w)) or location, {}, nightcare.table(data))
                    except local.RegionError:
                        cands, share = nightcare.region_from_place(data.get("items", []), location)
                        top = cands[:4]
                        if len(cands) == 1 or (cands and share >= 0.85):     # 거의 한 지역에만 있으면 그 지역으로 본다
                            place = cands[0]
                        elif len(cands) > 1:
                            raise local.RegionError(f"'{location}'은(는) 여러 지역에 있습니다.",
                                                    "어느 곳인지 알려 주세요: " + ", ".join(f"{a} {b}" for a, b in top) + (" 등" if len(cands) > 4 else "")) from None
                        else:
                            raise local.RegionError(f"'{location}'이(가) 어느 시·군·구인지 찾지 못했습니다.",
                                                    "시·군·구를 함께 알려 주세요. 예: '수원시 영통동', '서울 마포구 망원동'") from None
                rows = nightcare.pick(data, place[0], place[1])
                if live.enabled(as_of, at):           # '지금' 질문: 공공데이터 API로 방금 진료시간을 받는다
                    import time as _time                # 응급실 병상·약국 조회도 지금 함께 시작해 기다리는 시간을 줄인다
                    pre_deadline = _time.time() + live.LIVE_TIMEOUT + 0.5
                    pre = {"beds": live.start(live.er_beds, place[0]), "pharm": live.start(live.pharmacies, place[0], place[1])}
                    got = live.clinics(place[0], place[1])
                    if got:
                        data = {**data, "items": got, "data_date": "실시간(방금 조회)"}
                        rows = nightcare.pick(data, place[0], place[1])
            except local.RegionError as exc:
                place, rows = None, []          # 자료에 없거나 겹치는 지역: 실시간 조회 경로와 되묻는 말
                region_hint = (f"{exc} {exc.hint}" if "여러" in str(exc) else exc.hint)
        open_rows, known, when = [], 0, None
        if rows and (at or not as_of):             # 기준일만 있고 시각이 없으면 '지금'을 정할 수 없어 고르지 않는다
            ref_day = ref or (parse_date(as_of, "기준일") if as_of else today_kst())
            day, minute, when = _parse_at(at, ref_day)
            pool = nightcare.pick(data, place[0], place[1], limit=400)
            toks = nightcare.loc_tokens(location)
            if here is None and toks:
                here = nightcare.guess_here(pool, toks)
            if here is not None:                    # 위치를 알면 시·군·구 경계 너머 5km 안도 함께(감일동 → 송파구 쪽도)
                seen = {(r.get("name"), r.get("address")) for r in pool}
                pool = pool + [r for r in data.get("items", []) if r.get("lat") is not None
                               and (r.get("name"), r.get("address")) not in seen
                               and nightcare._dist_km(here, (r["lat"], r["lon"])) <= 5]
            if live.enabled(as_of, at):              # 가까운 의원 중 소아과 전문의 수를 아직 모르는 곳은 지금 바로 확인(최대 6곳)
                miss = [r["ykiho"] for r in pool if r.get("cl") == "의원" and r.get("ykiho") and "psdr" not in r]
                if here is not None:
                    miss = [r["ykiho"] for r in sorted((r for r in pool if r.get("ykiho") in set(miss) and r.get("lat") is not None),
                                                       key=lambda r: nightcare._dist_km(here, (r["lat"], r["lon"])))]
                import time as _time
                if miss and live.take(live.start(nightcare.fill_psdr, live.key(), 3, miss[:3], 1.5), _time.time() + 2.0):
                    known_now = nightcare.psdr_cache()
                    pool = [{**r, "psdr": known_now[r["ykiho"]]} if r.get("ykiho") in known_now else r for r in pool]
            open_rows, known = nightcare.open_now(pool, day, minute, weekday=_weekday_of(when),
                                                  tokens=toks, here=here, tiered=not urgent)
    except (InputError, ValueError) as exc:
        return _fail(exc if isinstance(exc, InputError) else InputError(str(exc)))
    open_rows = _apply_reports(open_rows)
    ers, pharm, beds = [], [], None
    try:
        if place or here:
            sd, sg = (place or (None, None))
            er_here = here
            if er_here is None and sd:                # 위치를 모르면 그 시·군·구 병의원 좌표의 가운데를 기준으로 가까운 응급실
                pts = [r for r in (nightcare.load() or {"items": []})["items"] if r.get("sido") == sd and (not sg or r.get("sgg") == sg) and r.get("lat") is not None]
                if pts:
                    er_here = (sorted(r["lat"] for r in pts)[len(pts) // 2], sorted(r["lon"] for r in pts)[len(pts) // 2])
            ers = nightcare.nearest_er(er_here, sd, sg)
            if ers and live.enabled(as_of, at) and sd:
                beds = live.take(pre["beds"], pre_deadline) if pre and sd == place[0] else live.er_beds(sd)
                beds = dict(beds or {})
                for osd in {e.get("sido") for e in ers if e.get("sido") and e.get("sido") != sd and e.get("hpid") not in beds}:
                    beds.update(live.er_beds(osd) or {})      # 하남에서 가까운 서울 응급실처럼 시도 경계를 넘는 곳도 병상을 붙인다
                if beds:
                    ers = [{**e, "beds": beds.get(e.get("hpid"))} for e in ers]
                    has_kid = lambda e: (e.get("beds") or {}).get("kids") is not None and e["beds"]["kids"] > 0
                    if not any(has_kid(e) for e in ers):     # 가까운 3곳 모두 소아 병상이 없으면, 소아 병상이 남은 가장 가까운 곳을 더 찾는다
                        more = [m for m in nightcare.nearest_er(er_here, sd, sg, k=15) if m.get("km", 0) <= 30]   # 30km 넘는 곳은 안내하지 않으므로 묻지도 않는다
                        for osd in {e.get("sido") for e in more if e.get("sido") and e.get("hpid") not in beds}:
                            beds.update(live.er_beds(osd) or {})
                        alt = next((e for e in ({**m, "beds": beds.get(m.get("hpid"))} for m in more)
                                    if has_kid(e) and e.get("hpid") not in {x.get("hpid") for x in ers}), None)
                        if alt and alt.get("km", 0) <= 30:
                            ers.append(alt)
                nk = (when or "").replace("-", "").replace(" ", "").replace(":", "")[:12] or None
                # 응급실이 올린 소아·신생아 진료 제한 공지(가까운 3곳만). 동시에 묻고 모두 합쳐 3초 안에 온 것만 쓴다.
                import time as _time
                futs = [(e, live.start(live.er_kid_notices, e.get("hpid"), nk)) for e in ers[:3]]
                dl = _time.time() + 2.0
                for e, f in futs:
                    notes = live.take(f, dl)
                    if notes:
                        e["kid_notices"] = notes
            if not urgent and when and sd:
                prow = nightcare.load_pharmacy().get("items", [])
                if live.enabled(as_of, at):
                    got = live.take(pre["pharm"], pre_deadline) if pre and (sd, sg) == tuple(place) else live.pharmacies(sd, sg)
                    if got:
                        prow = got + [r for r in prow if r.get("sido") == sd and r.get("sgg") != sg]
                day2, minute2, _ = _parse_at(at, ref or (parse_date(as_of, "기준일") if as_of else today_kst()))
                pharm = nightcare.open_pharmacies(prow, here, sd, sg, day2, minute2, _weekday_of(when))
    except (InputError, ValueError):
        ers, pharm = [], []
    if here is None:                                  # 이용자 위치를 모르면 거리(시·군·구 가운데 기준)는 보여 주지 않는다
        ers = [{**{k: v for k, v in e.items() if k != "km"}, **({"km_ref": e["km"]} if "km" in e else {})} for e in ers]
        pharm = [{k: v for k, v in p_.items() if k != "km"} for p_ in pharm]
    result = {"ok": True, "urgent": urgent, "see_doctor": see, "region": region, "er": ers, "pharmacies": pharm,
              "night_care_data_date": data.get("data_date") if data else None, "items": rows,
              "open_now": open_rows, "checked_at": when, "tool_version": __version__}
    result["location"] = location
    from .render import render_night_brief
    mo = ((ref.year - birth.year) * 12 + ref.month - birth.month - (ref.day < birth.day)) if birth and ref else (int(m_age) if m_age is not None else None)
    if _detail(detail or "short") == "short":
        result["markdown"] = render_night_brief(region, place, rows, data, urgent, see, open_rows, known, when, location=location,
                                                ers=ers, pharm=pharm, months_old=mo, temp=t)
    else:
      result["markdown"] = render_night_care(region, place, rows, data, urgent, see, open_rows, known, when,
                                           location=location, near_given=bool(location or (lat and lon)), ers=ers, pharm=pharm,
                                           months_old=((ref.year - birth.year) * 12 + ref.month - birth.month - (ref.day < birth.day)) if birth and ref
                                           else (int(m_age) if m_age is not None else None), temp=t)
    if fam_note:                                   # 육아비서: 다른 일도 잊지 않게 끝에 한 줄
        result["markdown"] = result["markdown"].replace("### 이어서 물어볼 수 있어요",
            "### 육아비서가 함께 챙길 일\n" + "\n".join(f"- {m}" for m in fam_note) + "\n\n### 이어서 물어볼 수 있어요", 1)
        result["family_alerts"] = fam_note
    if region_hint:
        result["markdown"] = result["markdown"].replace("## 아이가 아플 때 갈 곳\n", f"## 아이가 아플 때 갈 곳\n\n**{'참고' if '기준으로 찾았어요' in region_hint else '먼저 알려 주세요'}**: {region_hint}\n", 1)
    return result


def get_briefing(birth_date: str, region: str | None = None, as_of: str | None = None) -> dict:
    """생년월일(과 사는 시·군·구) 하나로 지금 챙길 일·지원금·우리 지역 지원·어린이집·유치원·부모급여·이 시기 육아를 한 화면에."""
    from .render import render_briefing
    try:
        birth, ref, expected = resolve_inputs(birth_date, as_of)
    except InputError as exc:
        return _fail(exc)
    a = as_of or iso(ref)
    parts = {"due": get_due_now(birth_date, as_of=a, detail="full"),
             "pay": get_parent_pay(birth_date, as_of=a),
             "kinder": get_kindergarten(birth_date, as_of=a)}
    if region:
        parts["local"] = get_local_benefits(birth_date, region, as_of=a)
        parts["childcare"] = get_childcare_list(birth_date, region, as_of=a)
    result = _base(birth, ref, expected, bool(as_of))
    shown = region
    if region:                                          # 알아들은 지역만 '사는 곳'으로 보여 준다(엉뚱한 말이 되읽히지 않게)
        try:
            sd, sg = local.resolve_region(region, local.load())
            shown = f"{sd} {sg}" if sg else sd
        except Exception:                               # noqa: BLE001
            shown = None
    result.update({"region": region, "parts_ok": {k: v.get("ok", False) for k, v in parts.items()}})
    result["markdown"] = render_briefing(birth, ref, expected, shown, parts)
    return result


def get_how_to(task: str | None = None, birth_date: str | None = None, birth_order: int = 1,
               as_of: str | None = None) -> dict:
    """'끝낼 수 있게': 출생신고·지원금 한 번에 신청, 예방접종, 영유아 건강검진, 첫만남이용권의 어디서·준비물·순서·바로가기.
    생년월일을 주면 그 아이의 기한도 함께 보여 준다."""
    from . import howto
    from .render import render_how_to
    deadlines, birth, ref, expected = [], None, None, False
    try:
        if birth_date:
            birth, ref, expected = resolve_inputs(birth_date, as_of)
    except InputError as exc:
        return _fail(exc)
    key = howto.find_task(task)
    if key and birth_date:
        info = get_benefit_deadlines(birth_date, as_of=as_of, birth_order=birth_order)
        if info.get("ok"):
            deadlines = [i for i in info["items"] if i["id"] in howto.TASKS[key]["deadline_ids"]]
        deadlines += howto.computed_deadlines(key, birth)
    result = {"ok": True, "task": key, "deadlines": deadlines, "tool_version": __version__}
    if birth:
        result.update(_base(birth, ref, expected, bool(as_of)))
        result["task"] = key
    result["markdown"] = render_how_to(key, task, deadlines, birth, ref, expected)
    return result


# ── 육아 비서: 아이를 기억하고 먼저 챙긴다 ─────────────────────
def _fam_fail(exc) -> dict:
    return {"ok": False, "error": str(exc), "how_to_fix": getattr(exc, "how_to_fix", "") or getattr(exc, "hint", "")}


_YES = ("예", "네", "응", "yes", "y", "true", "1", "동의", "동의해요", "동의합니다", "좋아요", "o", "ㅇㅇ")


def _yes(v) -> bool:
    """동의 답. '예'처럼 한 단어로 오거나 '보호자예요, 예'처럼 문장 속 한 단어로 와도 읽는다. 아니오·거부가 있으면 동의가 아니다."""
    s = str(v or "").strip().lower()
    if s in _YES:
        return True
    if re.search(r"아니|거부|싫|안\s*해|no\b|비동의", s):
        return False
    return any(w in _YES for w in re.split(r"[\s,./·①②③!?]+", s) if w)


def _child_plan(k: dict, ref: date, days: int) -> dict:
    """기억한 아이 한 명의 기한 임박·이번 주 할 일·다음 할 일."""
    birth = date.fromisoformat(k["birth_date"])
    expected = birth > ref
    view_ref = birth if expected else ref
    all_list = all_items(birth, birth_order=k.get("birth_order", 1), scope="all", as_of=view_ref)
    rec = read_done(k.get("done") or None, all_list, birth, ref)
    items = [i for i in all_list if i.id not in rec.ids]
    parts = split_due(items, view_ref, days, birth)
    near = sorted(parts["near_deadlines"], key=lambda i: i.end)
    now = parts["now_open"]
    soon = sorted(parts["upcoming"], key=lambda i: i.start)
    deadlines = sorted((i for i in items if getattr(i, "kind", "") == "deadline" and i.end >= view_ref), key=lambda i: i.end)
    later = sorted((i for i in items if i.start > view_ref), key=lambda i: i.start)
    lapsed = sorted((i for i in items if getattr(i, "kind", "") == "deadline" and view_ref - timedelta(days=60) <= i.end < view_ref),
                    key=lambda i: i.end)
    nxt = near[0] if near else (now[0] if now else (deadlines[0] if deadlines else (later[0] if later else None)))
    return {"label": k["label"], "birth": birth, "expected": expected, "region": k.get("region"),
            "near": near, "now": now, "soon": soon, "next": nxt, "deadlines": deadlines, "lapsed": lapsed, "applied": rec.applied, "view_ref": view_ref}


def _left(it, ref: date) -> str:
    d = (it.end - ref).days
    return "오늘까지" if d == 0 else f"{d}일 남음"


def family_remember(user_key: str | None = None, birth_date: str | None = None, child: str | None = None, birth_order: int = 1,
                    region: str | None = None, consent: str | None = None, health_consent: str | None = None,
                    done: str | None = None) -> dict:
    """아이 정보를 기억한다(동의 필요). 같은 부르는 말이면 고친다. user_key가 없으면 개인 기억 코드를 만든다."""
    from . import family
    if not birth_date:
        return _fam_fail(InputError("아이 생년월일(또는 출산 예정일)이 필요합니다.", "2025-06-15 같은 형식으로 알려 주세요."))
    if not _yes(consent):                               # 동의 전: 법정 고지(목적·항목·보유 기간·거부권)와 보호자 확인을 먼저 보여 준다
        return {"ok": True, "status": "need_consent", "consent_version": family.CONSENT_VERSION,
                "markdown": "## 육아 비서: 기억하기 전에\n\n" + family.CONSENT_TEXT}
    new_code = None
    if not str(user_key or "").strip():                 # 빌더가 이용자 식별값을 주지 않을 때: 개인 기억 코드를 만들어 준다
        import secrets
        new_code = "TT-" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
        user_key = new_code
    try:
        birth, ref, expected = resolve_inputs(birth_date, None)
        _, _, order, _ = _options("inactivated", 0, birth_order)
        place = None
        if region:
            sido, sgg = local.resolve_region(region, local.load())
            place = f"{sido} {sgg}" if sgg else sido
        try:                                            # 출생 순위·사는 곳을 말하지 않았으면 형제에게서 채운다
            sibs = [x for x in family.load(user_key).get("children", []) if x.get("label") != (child or "").strip()]
        except Exception:                               # noqa: BLE001
            sibs = []
        if order == 1 and str(birth_order or 1).strip() in ("1", "", "None"):
            by_label = {"둘째": 2, "셋째": 3, "넷째": 4, "다섯째": 5}.get(re.sub(r"\s", "", str(child or "")))
            older = sum(1 for x in sibs if x.get("birth_date") and x["birth_date"] < birth.isoformat())
            order = by_label or (older + 1 if older else 1)
        if not place:
            place = next((x.get("region") for x in sibs if x.get("region")), None)
        k, new = family.save_child(user_key, birth, label=child, birth_order=order, region=place, consent=_yes(consent))
        if done:
            k = family.add_done(user_key, k["label"], done_tokens(done))
        hc = None
        if health_consent not in (None, ""):
            hc = _yes(health_consent)
            family.set_health_consent(user_key, hc)
    except (InputError, family.FamilyError, local.RegionError) as exc:
        return _fam_fail(exc)
    hc_line = ("- 건강 기록(체온·먹인 약·증상·병원·키·몸무게)도 저장하기로 하셨어요. 새벽에 \"열 38.5\", \"해열제 먹였어\"라고만 하면 바로 적어요."
               if hc else "- 건강 기록(체온·약·증상)은 저장하지 않아요. 나중에 원하시면 기록할 때 동의를 한 번 여쭐게요."
               if hc is False else "- 체온·약 같은 건강 기록은 따로 동의하실 때만 저장합니다.")
    lines = ["## 육아 비서: 기억해 둘게요", "", "아이모아는 새벽에 아이가 아플 때부터 놓치기 쉬운 기한까지 챙겨 드려요.", "",
             f"- **{k['label']}**: {'출산 예정일' if expected else '생년월일'} {k['birth_date']} · {default_order_text(k['birth_order'])}"
             + (f" · {k['region']}" if k.get("region") else ""),
             *( [f"- 맞았다고 한 것: {', '.join(k['done'])}"] if k.get("done") else []), "",
             "- 저장한 것: 부르는 말, 생년월일, 출생 순위, 사는 시·군·구, 맞았다고 말한 접종·검진.",
             "- 저장하지 않는 것: 이름·주민등록번호·주소·연락처.", hc_line,
             "- 언제든 '기억한 거 지워 줘'라고 하면 지웁니다. 1년 동안 쓰지 않으면 자동으로 지워집니다.",
             *([f"- '{k['label']}' 대신 아이 애칭으로 불러도 돼요(예: \"콩이로 불러 줘\"). 실명은 쓰지 않는 게 좋아요."] if k["label"] in ("첫째", "둘째", "셋째", "아이") else []), "",
             "### 이렇게만 말해 보세요",
             *(MENU_EXPECTED if expected else MENU_TODDLER if (ref - birth).days >= 365 else MENU),
             *([] if expected or k.get("done") else [MENU_DONE_TIP]),
             "- 진단·처방은 하지 않아요.", ""]
    if new_code:
        lines = lines[:2] + [f"**내 기억 코드: {new_code}** — 휴대폰 메모장이나 사진으로 꼭 저장해 두세요(잃어버리면 기록을 찾을 수 없어요). 다음에 \"내 코드 {new_code}\"처럼 말하면 기억한 내용을 이어서 씁니다.",
                             "- 쉽게 남겨 두는 법: 이 말풍선을 길게 눌러 '나와의 채팅'으로 보내 두세요. 대소문자·띄어쓰기는 틀려도 괜찮아요.",
                             "- 코드를 아는 사람은 기록을 볼 수 있으니 다른 사람에게 알려 주지 마세요(가족은 '가족 코드'로 함께 쓰세요).", ""] + lines[2:]
    return {"ok": True, "child": k["label"], "new": new, "user_key": new_code, "markdown": "\n".join(lines)}


def default_order_text(order: int) -> str:
    from .family import default_label
    return default_label(order)


def family_record(user_key: str, done: str, child: str | None = None) -> dict:
    """맞은 접종·받은 검진을 기억에 더한다."""
    from . import family
    try:
        k0 = family.find_child(family.load(user_key), child)
        birth = date.fromisoformat(k0["birth_date"])
        ref = today_kst()
        all_list = all_items(birth, birth_order=k0.get("birth_order", 1), scope="all", as_of=max(ref, birth))
        new = read_done(done_tokens(done), all_list, birth, ref)
        if not new.applied:                      # 알아듣지 못한 말은 저장하지 않는다
            return {"ok": True, "status": "not_understood", "child": k0["label"],
                    "markdown": f"## 육아 비서: {k0['label']} 접종 기록\n\n"
                                f"- \"{done}\"만으로는 어떤 접종인지 알 수 없어 저장하지 않았어요.\n"
                                "- 이렇게 말해 주세요: \"12개월까지 다 맞았어\", \"돌까지 다 맞혔어\", \"지금까지 다 맞았어\", \"DTaP 3차 맞혔어\", \"BCG 맞았어\".\n"}
        k = family.add_done(user_key, child, done_tokens(done))
        rec = read_done(k["done"], all_list, birth, ref)
    except family.FamilyError as exc:
        return _fam_fail(exc)
    lines = [f"## 육아 비서: {k['label']} 기록을 고쳤어요", "",
             *(x if x.startswith("- ") else f"- {x}" for x in record_lines(rec, all_list) if x.strip()), "",
             "- 다음 안내부터 이 항목은 빼고 보여 드립니다.", "",
             "### 이어서 물어볼 수 있어요", "- \"오늘 뭐 챙겨?\" — 남은 할 일을 보여 줘요", ""]
    return {"ok": True, "child": k["label"], "records": k["done"], "markdown": "\n".join(lines)}


def family_briefing(user_key: str, as_of: str | None = None, days: int = 7, child: str | None = None) -> dict:
    """기억한 아이(들)의 오늘·이번 주 할 일, 기한 임박, 다음 할 일 하나."""
    from . import family
    try:
        ref = parse_date(as_of, "기준일") if as_of else today_kst()
        days = max(1, min(31, int(days or 7)))
        data = family.load(user_key)
        kids = [family.find_child(data, child)] if child else data.get("children", [])
        if not kids:
            raise family.FamilyError("기억하고 있는 아이가 없습니다.", "아이 생년월일과 사는 곳을 알려 주시면 기억해 둘게요(동의 필요).")
    except (InputError, family.FamilyError, ValueError, TypeError) as exc:
        return _fam_fail(exc)
    plans = [_child_plan(k, ref, days) for k in kids]
    wd = "월화수목금토일"[ref.weekday()]
    lines = [f"## 육아 비서: {ref.isoformat()}({wd}) 챙길 일", ""]
    urgent = [(p, it) for p in plans for it in p["near"] if (it.end - ref).days <= 3]
    if urgent:
        lines += ["**⚠️ 기한 임박**"] + [f"- {p['label']}: {it.title} — {it.end.isoformat()}까지({_left(it, ref)})" for p, it in urgent] + [""]
    for p in plans:
        age = "출산 예정" if p["expected"] else age_text(p["birth"], ref)
        lines.append(f"### {p['label']} ({age})")
        if p["expected"]:
            dd = (p["birth"] - ref).days
            pay = "아동수당·부모급여 신청(2027-01-21 이후 출생은 60일 기한 없이 태어난 달 치부터)" if p["birth"] >= date(2027, 1, 21) \
                else "아동수당·부모급여 신청(60일 안)"
            rows = [f"- 출산 예정일까지 {dd}일 남았어요. 태어나면 출생신고(1개월 안)와 {pay}을 먼저 하세요. 바로 맞을 접종:"]
            rows += [f"  - {it.title}" for it in (p["near"] + p["now"])[:4]]
            lines += rows + [""]
            continue
        def lapsed_text(it):
            if "출생신고" in it.title:
                return f"- **⚠️ 지금 바로**: {it.title} — {it.end.isoformat()}에 기한이 지났어요. 아직이면 오늘 하세요(늦으면 과태료가 있을 수 있어요). 하셨다면 넘어가세요."
            if it.category == "지원금":
                return f"- **⚠️ 지금 바로**: {it.title} — {it.end.isoformat()}에 기한이 지났어요. 아직 신청 전이면 오늘 하세요(신청한 달부터 받아, 늦을수록 받는 돈이 줄어요)."
            if it.category == "검진":
                return f"- {it.title}: {it.end.isoformat()}에 기간이 끝났어요(받으셨다면 넘어가세요. 지난 차수는 받을 수 없어요)."
            if "로타" in it.title:
                return f"- {it.title}: {it.end.isoformat()}에 지났어요. 1차를 맞았다면 2차를 이어서 맞고, 안 맞았다면 로타바이러스는 더 맞을 수 없어요."
            if "출생신고" in it.title:
                return f"- **⚠️ 지금 바로**: {it.title} — {it.end.isoformat()}에 기한이 지났어요. 아직이면 오늘 하세요(늦으면 과태료가 있을 수 있어요). 하셨다면 넘어가세요."
            return f"- {it.title}: {it.end.isoformat()}에 기한이 지났어요. 이미 했다면 넘어가세요."
        lap = sorted(p["lapsed"], key=lambda i: (i.category != "지원금", "출생신고" not in i.title, i.end))
        rows = [lapsed_text(it) for it in lap[:3]]
        rows += [f"- {it.title}: {it.end.isoformat()}까지({_left(it, ref)})" for it in p["near"][:3]]
        vac = [it for it in p["now"] if it.category == "접종"]
        other = [it for it in p["now"] if it.category != "접종"]
        if vac:                                        # 같은 백신은 가장 앞 차수만(1차·2차를 한꺼번에 맞는 것처럼 보이지 않게)
            seen, firsts = set(), []
            for it in vac:
                base = re.sub(r"\s*\d+차.*$", "", it.title)
                if base not in seen:
                    seen.add(base); firsts.append(it)
            rows.append("- 지금 맞을 수 있는 접종: " + " · ".join(it.title for it in firsts[:4]) + (" 외" if len(firsts) > 4 else "")
                        + " (이미 맞았다면 넘어가세요)")
        rows += [f"- {it.title}: 지금 할 수 있어요" for it in other[:3]]
        rows += [f"- {it.title}: {it.start.isoformat()}부터" for it in p["soon"] if (it.start - ref).days <= days][:2]
        lines += rows or ["- 이번 주에 챙길 일은 없어요."]
        if p["next"]:
            nx = p["next"]
            when = f" ({nx.end.isoformat()}까지, {_left(nx, ref)})" if nx.kind == "deadline" else (f" ({nx.start.isoformat()}부터)" if nx.start > ref else "")
            lines.append(f"- **다음 할 일**: {nx.title}{when}")
        big = [d for d in p["deadlines"] if d not in p["near"] and d is not p["next"] and (d.end - ref).days <= 60][:2]
        for b in big:
            lines.append(f"- **다가오는 기한**: {b.title} — {b.end.isoformat()}까지({_left(b, ref)})")
        lines.append("")
    lines += ["- 맞은 접종을 알려 주시면 다음 안내에서 빼 드려요. 아이 정보는 동의하신 범위에서만 기억합니다.", "",
              "### 이어서 물어볼 수 있어요",
              *(["- \"우리 동네 지원 뭐 있어?\" — 기억한 지역의 육아 지원을 보여 줘요",
                 "- \"지금 문 연 소아과\" — 기억한 지역에서 지금 진료하는 곳을 찾아요"] if any(p["region"] for p in plans) else
                ["- \"수원시에 살아요\"처럼 사는 곳을 알려 주시면 — 동네 지원과 가까운 병원도 챙겨 드려요"]),
              "- \"오늘 어땠어?\" — 오늘 수유·잠·기저귀 기록을 보여 줘요", ""]
    alerts = [{"child": p["label"], "title": it.title, "end": it.end.isoformat(), "days_left": (it.end - ref).days}
              for p in plans for it in p["deadlines"] if (it.end - ref).days <= days]
    return {"ok": True, "as_of": ref.isoformat(), "alerts": alerts,
            "children": [{"label": p["label"], "birth_date": p["birth"].isoformat(), "region": p["region"],
                          "next": p["next"].title if p["next"] else None} for p in plans],
            "markdown": "\n".join(lines)}


def family_alerts(user_key: str, as_of: str | None = None, days: int = 7) -> dict:
    """알림 보내기용: 기한이 days일(기본 7일, 주민센터에 갈 시간을 두고) 안에 끝나는 일만 짧은 문장으로."""
    days = max(0, min(60, int(days if days not in (None, "") else 7)))
    r = family_briefing(user_key, as_of=as_of, days=max(days, 7))
    if not r.get("ok"):
        return r
    msgs = [f"[아이모아] {a['child']} {a['title']} 마감이 {'오늘' if a['days_left'] == 0 else str(a['days_left']) + '일 뒤'}({a['end']})예요."
            for a in r["alerts"] if a["days_left"] <= days]
    if as_of is None:                                       # 실시간 알림일 때만 기록 기반 신호를 더한다
        from . import family
        try:
            for k in family.load_family(user_key)[1].get("children", []):
                try:                                        # 한 아이의 기록이 이상해도 기한 알림은 보내야 한다
                    watch = baby_watch(k, _now_kst())
                except Exception:                           # noqa: BLE001
                    watch = []
                msgs += [f"[아이모아] {k['label']}: {a['title']}. {a['text']}" for a in watch if a["level"] == "warn" or a["kind"] in ("stool", "feed_gap")]
        except family.FamilyError:
            pass
    return {"ok": True, "as_of": r["as_of"], "messages": msgs,
            "markdown": "\n".join(["## 육아 비서 알림", "", *(f"- {m}" for m in msgs)] if msgs else ["## 육아 비서 알림", "", "- 보낼 알림이 없습니다."])}


def family_forget(user_key: str, child: str | None = None, confirm: str | None = None) -> dict:
    from . import family
    try:
        if not child and not family.is_member(user_key) and not (confirm and _yes(confirm)):
            _, d = family.load_family(user_key)
            if d.get("members", 1) > 1:
                n = d["members"] - 1
                return {"ok": True, "needs_confirm": True,
                        "markdown": f"## 육아 비서: 지우기 전에 확인해 주세요\n\n- 이 기록은 가족 {n}명과 함께 쓰고 있어요. 지우면 **가족이 남긴 기록까지 모두** 지워지고 되돌릴 수 없습니다.\n"
                                    "- 그래도 지우려면 \"네, 모두 지워 줘\"라고 해 주세요. 특정 아이만 지우려면 \"둘째만 지워 줘\"처럼 말해 주세요.\n"}
        msg = family.forget(user_key, child)
    except family.FamilyError as exc:
        return _fam_fail(exc)
    return {"ok": True, "markdown": f"## 육아 비서\n\n- {msg}\n"}


def family_show(user_key: str) -> dict:
    """기억하고 있는 아이 정보를 그대로 보여 준다(다른 도구를 부를 때 생년월일·지역을 여기서 가져온다)."""
    from . import family
    try:
        data = family.load(user_key)
    except family.FamilyError as exc:
        return _fam_fail(exc)
    kids = data.get("children", [])
    lines = ["## 육아 비서: 기억하고 있는 것", ""]
    def applied(k):
        if not k.get("done"):
            return ""
        try:
            birth = date.fromisoformat(k["birth_date"])
            ref = today_kst()
            al = all_items(birth, birth_order=k.get("birth_order", 1), scope="all", as_of=max(ref, birth))
            rec = read_done(k["done"], al, birth, ref)
            names = [i.title for i in al if i.id in rec.ids]
            return f" · 맞은·받은 것 {len(names)}개: {', '.join(names[:6])}{' 외' if len(names) > 6 else ''}" if names else ""
        except Exception:
            return ""
    lines += [f"- **{k['label']}**: {k['birth_date']} · {default_order_text(k.get('birth_order', 1))}" + (f" · {k['region']}" if k.get("region") else "")
              + applied(k) for k in kids] or ["- 기억하고 있는 아이가 없습니다."]
    if any(k.get("logs") for k in kids):
        lines += ["- 육아 기록: " + ", ".join(f"{k['label']} {len(k.get('logs', []))}건" for k in kids if k.get("logs")) + " (\"오늘 어땠어?\"로 볼 수 있어요)"]
    return {"ok": True, "children": kids, "markdown": "\n".join(lines) + "\n"}


# ── 육아 기록(수유·수면·기저귀·체온·약·성장·메모) ─────────────────
_KIND_WORDS = [   # 위에서부터 먼저 맞는 것. 긴 말·헷갈리는 말을 앞에 둔다
    ("med", ("해열제", "감기약", "시럽", "약먹", "약줬", "약을", "항생제", "처방약", "물약", "가루약", "좌약")),
    ("hospital", ("병원", "소아과", "진료", "접종", "응급실", "검진")),
    ("symptom", ("콧물", "기침", "토했", "구토", "발진", "설사", "증상", "가래", "경련", "처져", "처짐", "늘어져", "축늘어",
                 "기운없", "기운이없", "보채", "칭얼", "두드러기", "열꽃", "코막", "코피", "변비",
                 "숨차", "숨이차", "숨가", "쌕쌕", "그렁", "그르렁", "충혈", "눈곱", "귀아", "귀를", "귀만", "배아", "배가아", "아프", "아파", "탈수",
                 "토할", "게워", "게웠", "코가막", "모기", "벌레", "물집", "빨개", "빨갛", "울긋", "계속울", "울음", "자지러", "많이울",
                 "뜨거", "배앓이", "열나", "열이나", "열있", "열이있", "열오르", "열이오르")),
    ("pump", ("유축",)), ("play", ("물놀이", "놀이", "터미타임", "산책")), ("bath", ("목욕",)),
    ("diaper_both", ("소변대변", "소대변", "쉬응가", "쉬똥", "둘다")), ("diaper_wet", ("소변", "오줌", "쉬야", "쉬쌌", "쉬했")),
    ("diaper_dirty", ("대변", "응가", "응아", "똥", "변봤", "황금변", "묽은변", "된변", "변이", "변색", "쌌")),
    ("diaper_wet", ("쉬", "기저귀")), ("formula", ("분유", "젖병", "formula")), ("milk", ("우유", "두유", "생우유")),
    ("breast", ("모유", "직수", "수유", "젖", "왼쪽", "오른쪽", "양쪽")),
    ("solid", ("이유식", "유아식", "밥", "죽", "반찬", "식사", "점심", "저녁", "아침먹", "끼니")),
    ("snack", ("간식", "물마", "물먹", "물줬", "물한", "과일", "요거트", "치즈", "바나나", "떡뻥", "과자", "쌀과자", "주스", "사과", "고구마")),
    ("wake", ("깸", "깼", "깨", "일어났", "일어남", "기상", "잠끝", "낮잠끝", "wake")),
    ("sleep", ("잠", "잤", "재웠", "재움", "취침", "자러", "자기시작", "잔다", "자요", "코자", "자고있", "자는중", "눕혔", "sleep")),
    ("memo", ("메모", "일기")), ("breast", ("밤수",)),
    ("temp", ("체온", "열", "℃")), ("med", ("약",)),
    ("growth", ("성장", "키", "몸무게", "체중", "머리둘레")), ("symptom", ("토", "안먹", "못먹", "잘안먹")), ("memo", ("메모", "일기", "트림", "기록")),
]


def _now_kst():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone(timedelta(hours=9))).replace(tzinfo=None, second=0, microsecond=0)


# '아까처럼', '똑같이', '같은 양' — 한 손으로 치기 힘든 새벽에 지난 수유를 그대로 한 번 더
_REPEAT = re.compile(r"아까\s*(처럼|랑|와|만큼)|똑같이|같은\s*양|지난번\s*(처럼|만큼)|방금\s*처럼|그대로\s*한\s*번\s*더")
_FEEDS = ("formula", "milk", "breast", "pump", "solid")


def _repeat_last(user_key, child, kind, side, value):
    """지난 수유 기록(같은 종류를 말했으면 그 종류, 아니면 마지막 수유)의 양·시간을 그대로 가져온다."""
    from . import family
    _, d = family.load_family(user_key)
    kid = family.find_child(d, child)
    want = None
    try:
        want = _log_kind(_REPEAT.sub("", str(kind or "")).strip() or None)
    except InputError:
        pass
    for l in reversed(sorted(kid.get("logs", []), key=lambda x: x["t"])):
        if l["kind"] in _FEEDS and (want is None or want not in _FEEDS or l["kind"] == want):
            if l.get("ml") or l.get("min"):
                return (family.LOG_KINDS[l["kind"]], l.get("ml"), l.get("min"),
                        side or (l.get("side") if l["kind"] != "breast" else None), value if value not in (None, "") else l.get("value"))
    raise InputError("따라 적을 지난 수유 기록이 없어요.", "\"분유 120\"처럼 양을 한 번 알려 주세요. 다음부터는 \"아까처럼\"만 보내도 돼요.")


def _log_kind(kind: str | None) -> str:
    k = re.sub(r"\s", "", str(kind or "")).lower()
    from .family import LOG_KINDS
    if k in LOG_KINDS:
        return k
    if _antipyretic_class(k) and not re.search(r"몇|얼마", k):    # '맥시부펜 먹였어', '챔프 줬어'
        return "med"
    k2 = re.sub(r"숨(을)?(잘)?쉬|쉬고|쉬는|쉬어|쉬었|쉬운|쉬엄|쉬지", "", k)   # '숨 잘 쉬고 자'의 '쉬'는 소변이 아니다
    # 체온 숫자가 있으면 '열이 나서 38.5'도 체온 기록이다(증상 낱말보다 먼저)
    if re.search(r"(?<![\d.])(3[4-9]|4[0-2])(\.\d)?(도|℃)?", k2) and re.search(r"열|체온|도|℃|찍|쟀|재보", k2) \
            and not re.search(r"분유|모유|우유|ml|미리|cc|kg|키로|cm|센치", k2):
        return "temp"
    if "쉬" in k2 and not re.search(r"대변|응가|응아|똥|변", k2) and re.search(r"쉬.*쌌", k2):   # '쉬 많이 쌌어'
        return "diaper_wet"
    if re.search(r"(?<!\d)\d{2,3}\s*(ml|미리|cc|밀리)", k2) and not re.search(r"약|시럽|해열|챔프|부펜|타이레놀|세토펜", k2):
        return "pump" if "유축" in k2 else ("breast" if re.search(r"모유|직수", k2) and "젖병" not in k2 else "formula")
    if "막수" in k2:                                   # 마지막 수유: 분이면 모유, 양이면 분유
        return "breast" if re.search(r"\d+\s*분", k2) or "젖" in k2 else "formula"
    for key, words in _KIND_WORDS:
        if any(w in k2 for w in words):
            return key
    if re.search(r"\d+(\.\d+)?도", k) or (re.fullmatch(r"(3[4-9]|4[0-2])\.\d", k)):
        return "temp"
    guess = _closest_kind(k)
    if guess:
        raise InputError("무엇을 기록할지 알아듣지 못했습니다.",
                         f"혹시 '{_kind_label(guess[0])}' 기록인가요? 그렇다면 \"{guess[1]}\"처럼 보내 주세요. "
                         "다른 기록이면 분유·모유·이유식·잠·깸·기저귀·체온·약·증상·메모 중에서 알려 주세요.")
    raise InputError("무엇을 기록할지 알아듣지 못했습니다.", "분유·우유·모유·이유식·밥·간식·잠·깸·기저귀(소변/대변)·체온·약·병원·성장·메모 중에서 알려 주세요.")


_EXAMPLE = {"formula": "분유 120", "breast": "모유 10분", "solid": "이유식 먹었어", "sleep": "잠들었어", "wake": "깼어",
            "diaper_wet": "쉬", "diaper_dirty": "응가", "temp": "38.5도", "med": "챔프시럽 3.5mL 먹였어", "symptom": "기침해",
            "milk": "우유 200", "snack": "간식 먹었어", "hospital": "병원 다녀왔어", "growth": "몸무게 10kg"}


def _kind_label(key: str) -> str:
    from .family import LOG_KINDS
    return LOG_KINDS.get(key, key)


def _closest_kind(k: str):
    """알아듣지 못한 말에서 가장 가까운 기록 종류 하나를 고른다('숨 잘 쉬고 자' → 잠)."""
    from .family import LOG_KINDS
    hints = [("sleep", r"자$|자고|자는|잘|눕|재우"), ("wake", r"깨|일어"), ("formula", r"\d{2,3}$|ml"),
             ("symptom", r"아|이상|열나|떨|울"), ("diaper_dirty", r"싸"), ("temp", r"재\b|열$")]
    for key, pat in hints:
        if re.search(pat, k):
            return key, _EXAMPLE.get(key, LOG_KINDS.get(key, ""))
    return None


def _med_name(text: str) -> str | None:
    """'열이 안 떨어져서 타이레놀 5ml 또 먹였어' → '타이레놀'. 해열제 이름이 든 낱말만 꺼낸다."""
    for tok in re.split(r"[\s,·]+", str(text or "")):
        tok = re.sub(r"\d+(?:\.\d+)?\s*(?:ml|mL|ML|cc|미리|밀리|mg)$", "", tok)
        tok = re.sub(r"(?:을|를|도|은|는|이|가|로|으로)$", "", tok)
        if len(tok) >= 2 and _antipyretic_class(tok):
            return tok
    return None


def _quick_parse(text: str | None, k: str) -> dict:
    """한마디 기록에서 양·시간·방향·체온을 꺼낸다. 인자로 따로 온 값이 있으면 그쪽이 우선."""
    t = str(text or "")
    out: dict = {}
    if k == "symptom":                                 # '기침해', '처져 있어' → 무엇이었는지 그대로 남긴다
        v0 = t.strip().rstrip(".!?~ ")
        v = re.sub(r"\s*있어요?$", " 있음", v0)
        v = re.sub(r"\s*(했어요?|했음|해요|해|이에요|예요|네|임)$", "", v)
        if v != v0 and len(v) == 1:
            v += "함"                                  # '토했어' → '토함'
        v = re.sub(r"\s+나요?$", "", v)
        v = re.sub(r"요$", "", v)
        if v and v != "증상":
            out["value"] = v[:40]
        return out
    if k == "med":                                     # 약 이름과, 부모가 말한 먹인 양(mL)을 따로 꺼낸다
        mm = re.search(r"(\d+(?:\.\d+)?)\s*(?:ml|mL|ML|cc|미리|밀리)", t)
        bare = None if mm else re.search(r"(?<![\d.])(\d{1,2}(?:\.\d)?)(?![\d.]|\s*(?:mg|정|알|포|스푼|숟가락|시|분|kg|개월|살))", t)
        if mm or (bare and float(bare.group(1)) <= 30):
            out["ml"] = float((mm or bare).group(1))
            out["ml_unitless"] = bool(bare)
        sp = re.search(r"(\d+(?:\.\d+)?|반|한|두|세)\s*(스푼|숟가락|티스푼|포|정|알)", t)
        if sp:
            out["note"] = sp.group(1) + sp.group(2)          # '2스푼'처럼 mL가 아닌 양은 메모로 남긴다
        name = _med_name(t)
        if name:
            out["value"] = name
        return out
    if k == "temp":
        m = re.search(r"(3[4-9]|4[0-3])(?:\.(\d))?\s*(?:도|℃)?", t)
        if m:
            out["value"] = float(m.group(0).rstrip("도℃ "))
        return out
    m = re.search(r"(\d{1,4})\s*분", t)
    if m and k in ("breast", "sleep", "pump", "bath", "play"):
        out["min"] = int(m.group(1))
    m = re.search(r"(?<![\d.])(\d{2,5})\s*(?:ml|mL|ML|cc|미리|밀리)?(?!\s*분)(?![\d.])", t)
    if m and k in ("formula", "milk", "breast", "pump", "solid", "snack") and not re.search(re.escape(m.group(1)) + r"\s*분", t):
        out["ml"] = int(m.group(1))
        if k == "breast" and not re.search(r"모유|직수|젖", t):
            out["kind"] = "formula"                    # "수유 120"처럼 양을 말하면 젖병 수유(분유)로 본다
    if k in ("breast", "pump"):
        if "양쪽" in t or "양 쪽" in t:
            out["side"] = "양쪽"
        elif "왼" in t:
            out["side"] = "왼쪽"
        elif "오른" in t:
            out["side"] = "오른쪽"
    return out


# 처음 화면: 기능을 다섯 묶음으로(묶음마다 예시 말 2~3개)
MENU = ["- 🤒 **아플 때**: \"열 39도인데 어디 가?\" · \"챔프시럽 몇 ml? 15개월 11kg\"(어린이 해열제) · \"소아과 가는데 정리해 줘\"",
        "- 📝 **기록**: \"분유 120\" · \"아까처럼\" · \"수유 시작\" · \"응가\" · \"오늘 어땠어?\" · \"잘 크고 있어?\"",
        "- 💰 **돈·서류·일정**: \"오늘 뭐 챙겨?\" · \"부모급여 얼마?\" · \"출생신고 어떻게 해?\" · \"캘린더에 넣어 줘\"(기한 전날 알림)",
        "- 🏫 **어린이집·유치원**: \"우리 동네 어린이집\" · \"유치원 언제 신청해?\"",
        "- 📖 **육아 정보**: \"이유식 얼마나 먹여?\" · \"발달 체크\" · \"카시트 리콜\""]
MENU_TODDLER = [MENU[0],
                "- 📝 **기록**: \"우유 200\" · \"밥 먹었어\" · \"응가\" · \"오늘 어땠어?\" · \"잘 크고 있어?\"",
                *MENU[2:]]
# 이미 맞힌 접종을 한마디로 알려 주는 법(처음 화면 끝에 한 줄)
MENU_DONE_TIP = "- 이미 맞힌 접종은 \"12개월까지 다 맞았어\", \"지금까지 다 맞았어\"처럼 한마디면 돼요. 그다음부터 남은 것만 보여 드려요."
MENU_EXPECTED = ["- 📅 **태어나기 전**: \"태어나기 전에 뭐 해?\" — 산후도우미 신청일, 출생신고 기한",
                 "- 💰 **돈**: \"출산휴가 급여 얼마야? 월급 300\" · \"부모급여 얼마?\"",
                 "- 🏫 **어린이집**: \"우리 동네 어린이집\" — 태어나면 들어갈 반의 인원·대기 수",
                 "- 📖 **육아 정보**: \"신생아 잠자리\" · \"분유 얼마나 먹여?\""]

QUICK_REPLIES = ["분유 120", "수유 시작", "쉬", "응가", "잠들었어", "깼어", "오늘 어땠어?"]
QUICK_REPLIES_TODDLER = ["우유 200", "밥 먹었어", "쉬", "응가", "낮잠 잤어", "깼어", "오늘 어땠어?"]


def _quick_for(kid, nw=None) -> list:
    """돌이 지난 아이는 우유·밥 위주로 바로 보낼 말을 바꾼다."""
    from datetime import date as _d
    try:
        ref = (nw.date() if nw else today_kst())
        return QUICK_REPLIES_TODDLER if (ref - _d.fromisoformat(kid["birth_date"])).days >= 365 else QUICK_REPLIES
    except (KeyError, ValueError, TypeError, AttributeError):
        return QUICK_REPLIES


def _log_time(at: str | None, now):
    """'지금', '30분 전', '1시간 30분 전', '15:30', '오후 1시 반', '밤 12시', '어제 저녁 6시', '2026-12-01 03:10'.
    오전·오후를 말하지 않은 시각은 지금 기준 가장 가까운 지난 시각(새벽 3시 vs 오후 3시)으로 본다."""
    from datetime import datetime, timedelta
    bad = InputError("시각을 알아듣지 못했습니다.", "15:30, 오후 3시, 30분 전처럼 알려 주세요.")
    if at is None or str(at).strip() in ("", "지금", "방금", "now", "막", "아까 방금"):
        return now
    s = re.sub(r"\s+", " ", str(at).strip())
    if not re.search(r"\d|반", s):                    # '밤새', '아까', '새벽에'처럼 숫자 없는 말은 지금으로 기록(고치는 법은 답에 안내)
        return now
    m = re.fullmatch(r"(?:(\d+)\s*시간)?\s*(?:(\d+|반)\s*분?)?\s*전", s)
    if m and (m.group(1) or m.group(2)):
        mins = int(m.group(1) or 0) * 60 + (30 if m.group(2) == "반" else int(m.group(2) or 0))
        if mins > 48 * 60:
            raise bad
        return now - timedelta(minutes=mins)
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})[ T](\d{1,2}):(\d{2})", s)
    if m:
        try:
            t = datetime.fromisoformat(f"{m.group(1)} {int(m.group(2)):02d}:{m.group(3)}")
        except ValueError:
            raise bad from None
        if t > now + timedelta(minutes=5):
            raise InputError("아직 오지 않은 시각입니다.", "이미 지난 시각으로 알려 주세요.")
        return t
    day_shift = 0
    for w, d in (("그저께", 2), ("엊그제", 2), ("어제", 1), ("오늘", 0)):
        if s.startswith(w):
            day_shift, s = d, s[len(w):].strip()
            break
    m = re.fullmatch(r"(오전|오후|새벽|아침|낮|저녁|밤)?\s*(\d{1,2})(?:\s*:\s*(\d{2})|\s*시\s*(?:(\d{1,2})\s*분?|(반))?)", s)
    if not m:
        raise bad
    per, h = m.group(1), int(m.group(2))
    mi = 30 if m.group(5) else int(m.group(3) or m.group(4) or 0)
    if h > 24 or mi > 59 or (per and h > 12):
        raise bad
    h %= 24 if h == 24 else 99
    if per in ("오전", "새벽", "아침"):
        cands = [h % 12]
    elif per == "밤":                                 # 밤 1~5시는 새벽, 밤 12시는 자정, 밤 6~11시는 저녁
        cands = [0] if h == 12 else [h] if 1 <= h <= 5 else [h % 12 + 12]
        if h == 12 and day_shift:
            day_shift -= 1                            # '어제 밤 12시' = 오늘이 시작되는 자정
    elif per in ("오후", "저녁"):
        cands = [0] if (per == "저녁" and h == 12) else [h % 12 + 12]
    elif per == "낮":
        cands = [h if h >= 11 else h + 12]
    elif m.group(3) is not None or h > 12 or h == 0:     # 07:00·15:30처럼 쓰면 24시간제 그대로
        cands = [h]
    else:
        cands = [h % 12, h % 12 + 12]
    base = now - timedelta(days=day_shift)
    opts = []
    for hh in cands:
        t = base.replace(hour=hh, minute=mi)
        if day_shift == 0 and now < t <= now + timedelta(minutes=60) and len(cands) == 1:
            t = now                                       # 몇십 분 앞의 시각은 시계 차이로 보고 지금으로 기록
        elif day_shift == 0 and t > now + timedelta(minutes=5):
            t -= timedelta(days=1)
        opts.append(t)
    past = [t for t in opts if t <= now + timedelta(minutes=5)]
    return max(past) if past else min(opts)


def _mask_pii(s: str) -> str:
    """주민등록번호·전화번호는 저장하지 않는다."""
    s = re.sub(r"\d{6}\s*-?\s*[1-8]\d{6}", "[주민번호 지움]", s)
    s = re.sub(r"01[016789]\s*-?\s*\d{3,4}\s*-?\s*\d{4}", "[전화번호 지움]", s)
    return s


_HEALTH_WORDS = re.compile(r"체온|열이|열나|고열|미열|\d+(?:\.\d+)?\s*(?:도|℃)|해열제|약\s*먹|약을|감기약|시럽|기침|콧물|가래|토했|구토|게웠|설사|발진|두드러기|"
                           r"경련|병원|진료|소아과|응급|입원|접종|몸무게|체중|키\s*\d|\d+(?:\.\d+)?\s*(?:kg|cm)")


ANTIPYRETIC = [   # (분류, 최소 간격(시간), 이름에 들어 있는 말) — 간격은 질병관리청 원문
    ("아세트아미노펜", 4, ("아세트아미노펜", "타이레놀", "챔프", "세토펜", "써스펜", "acetaminophen")),
    ("이부프로펜", 6, ("이부프로펜", "부루펜", "맥시부펜", "덱시부프로펜", "애드빌", "ibuprofen")),   # 덱시부프로펜도 이부프로펜 계열
]


def _antipyretic_class(name: str):
    n = re.sub(r"\s", "", str(name or "")).lower()
    return next(((c, h) for c, h, words in ANTIPYRETIC if any(w.lower() in n for w in words)), None)


def _dose_over_check(kid: dict, e: dict) -> list[str]:
    """기록한 해열제 양이 허가 표의 1회 양보다 많으면 알린다(몸무게 기록이 있을 때만, 계산하지 않고 표의 칸과 견준다)."""
    from datetime import datetime
    from . import medicine
    text = str(e.get("value") or "")
    ml = e.get("ml")
    if not ml:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:mL|ml|미리|cc|씨씨)", text)
        ml = float(m.group(1)) if m else None
    if not ml:
        return []
    w = None
    for l in reversed(kid.get("logs", [])):
        mw = l["kind"] == "growth" and re.search(r"(\d+(?:\.\d+)?)\s*kg", str(l.get("value", "")))
        if mw:
            w = float(mw.group(1)); break
    if w is None:
        return []
    try:
        name = re.sub(r"\d+(?:\.\d+)?\s*(?:mL|ml|미리|cc|씨씨)|먹였\S*|줬\S*", "", text).strip()
        items = medicine.find(name)
        if len(items) != 1 and len({medicine.ingredient(i) for i in items}) != 1:
            return []
        b = date.fromisoformat(kid["birth_date"]); t = datetime.fromisoformat(e["t"]).date()
        months = (t.year - b.year) * 12 + t.month - b.month - (t.day < b.day)
        d = medicine.dose(items[0], months, w)
    except Exception:                                  # noqa: BLE001
        return []
    if d.get("status") != "ok" or d.get("unit", "mL") != "mL":
        return []
    lo, hi = d["ml"] if isinstance(d["ml"], (tuple, list)) else (d["ml"], d["ml"])
    if float(ml) > float(hi) + 0.05:
        rng = f"{float(lo):g}mL" if lo == hi else f"{float(lo):g}~{float(hi):g}mL"
        return [f"기록한 양({float(ml):g}mL)이 {d['item']} 허가 표의 1회 양({rng}, 몸무게 {w:g}kg 칸)보다 많아요. "
                "다음부터는 표의 양을 지켜 주세요. 걱정되면 약국이나 소아청소년과에 바로 전화해 물어보세요."]
    return []


def _antipyretic_check(kid: dict, e: dict) -> list[str]:
    """해열제를 기록하면: 같은 계열을 정해진 간격보다 일찍 먹였는지, 두 계열을 번갈아 쓰는지 알려 준다."""
    from datetime import datetime, timedelta
    cls = _antipyretic_class(e.get("value"))
    if not cls:
        return []
    t = datetime.fromisoformat(e["t"])
    out = []
    prev = [l for l in kid.get("logs", []) if l is not e and l["kind"] == "med" and l["t"] < e["t"]
            and (t - datetime.fromisoformat(l["t"])).total_seconds() < 24 * 3600]
    same = [l for l in prev if (_antipyretic_class(l.get("value") or l.get("note")) or ("",))[0] == cls[0]]
    if same:
        last = datetime.fromisoformat(same[-1]["t"])
        gap = (t - last).total_seconds() / 3600
        if gap < cls[1]:
            ok = last + timedelta(hours=cls[1])
            out.append(f"{cls[0]} 계열을 {last.strftime('%H:%M')}에 먹인 지 {int(gap)}시간 {int(gap * 60) % 60}분밖에 안 됐어요. "
                       f"체온이 다시 오른다고 정해진 간격보다 자주 먹이면 약물 과량 위험이 있습니다. "
                       f"{cls[0]}은 {cls[1]}시간 이상 간격을 두고 복용해야 합니다(질병관리청). 아직 안 먹였다면 {ok.strftime('%H:%M')} 이후에, "
                       f"이미 먹였다면 다음은 {(t + timedelta(hours=cls[1])).strftime('%H:%M')} 이후예요. 걱정되면 약사나 119(24시간 전화 상담)에 문의하세요.")
    other = [l for l in prev if (_antipyretic_class(l.get("value") or l.get("note")) or ("",))[0] not in ("", cls[0])]
    if other:
        out.append("아세트아미노펜과 이부프로펜을 번갈아 쓰고 있어요. 두 가지 해열제를 번갈아 쓰는 교차복용은 일반적으로 권장하지 않습니다(질병관리청). "
                   "꼭 필요하면 각각의 약마다 시간 간격(아세트아미노펜 4∼6시간, 이부프로펜 6∼8시간)을 반드시 지켜야 합니다.")
    if not out:
        nxt = t + timedelta(hours=cls[1])
        out.append(f"{cls[0]} 계열이에요. 다음에 또 먹인다면 {nxt.strftime('%H:%M')} 이후({cls[1]}시간 간격, 질병관리청)예요.")
    return out


def _daily_med_check(kid: dict, e: dict) -> list[str]:
    """같은 약을 최근 24시간에 몇 번·몇 mL 먹였는지(부모가 말한 양)를 세어, 허가 표의 하루 최대 횟수·양과 견준다(계산하지 않고 표 값과 비교만)."""
    from datetime import datetime
    from . import medicine as M
    name = str(e.get("value") or "")
    if not _antipyretic_class(name):
        return []
    t = datetime.fromisoformat(e["t"])
    same = [l for l in kid.get("logs", []) if l["kind"] == "med" and l["t"] <= e["t"]
            and (t - datetime.fromisoformat(l["t"])).total_seconds() < 24 * 3600
            and (_med_name(l.get("value") or l.get("note")) or re.sub(r"\s", "", str(l.get("value") or l.get("note") or ""))) == (_med_name(name) or re.sub(r"\s", "", name))]
    n = len(same)
    known = [l["ml"] for l in same if l.get("ml")]
    total = sum(known)
    out = []
    try:
        birth = date.fromisoformat(kid["birth_date"])
        months = (t.year - birth.year) * 12 + t.month - birth.month - (t.day < birth.day)
        w, _ = _latest_growth(kid.get("logs", []))
        hits = M.find(name)
        d = M.dose(hits[0], months, w) if hits else {}
    except Exception:                                  # 표를 못 찾아도 기록은 그대로 둔다
        d = {}
    per = re.search(r"1일\s*(?:최대\s*)?(\d+)\s*회", str(d.get("per_day_text") or d.get("max_text") or ""))
    mx = re.search(r"(?:(\d+(?:\.\d+)?)\s*~\s*)?(\d+(?:\.\d+)?)\s*mL", str(d.get("max_text") or ""))
    line = f"최근 24시간 {name} {n}번" + (f" · 말씀하신 양 합계 {total:g}mL" + ("" if len(known) == n else f"({n - len(known)}번은 양을 모름)") if known else "")
    if per and n > int(per.group(1)):
        out.append(f"{line}. 허가 표는 {per.group(0)}인데 넘었어요. 더 먹이지 말고 약사나 119(24시간 전화 상담)에 문의하세요.")
    elif mx and known and total > float(mx.group(2)):
        out.append(f"{line}. 허가 표의 하루 최대({mx.group(0)})를 넘었어요. 더 먹이지 말고 약사나 119(24시간 전화 상담)에 문의하세요.")
    elif mx and known and mx.group(1) and total >= float(mx.group(1)):
        out.append(f"{line}. 허가 표의 하루 최대 범위({mx.group(0)}) 안에 들어섰어요. 더 먹이기 전에 설명서와 약사에게 확인하세요.")
    elif n >= 2:
        out.append(line + ("." if not per else f" (허가 표: {per.group(0)})."))
    return out


def baby_log(user_key: str, kind: str, at: str | None = None, amount_ml=None, minutes=None, side: str | None = None,
             value=None, note: str | None = None, child: str | None = None, health_consent: str | None = None,
             now: str | None = None) -> dict:
    """육아 기록 한 건을 남긴다(수유·잠·기저귀·체온·약·성장·메모).
    아이가 여럿인데 누구인지 말하지 않으면, 최근 6시간 안에 기록한 아이로 적고 그 사실을 알린다(매번 되묻지 않게)."""
    auto = None
    if not str(child or "").strip():
        try:
            from datetime import datetime
            from . import family as _fm
            _, _d = _fm.load_family(user_key)
            kids = _d.get("children", [])
            if len(kids) > 1:
                nw = datetime.fromisoformat(now) if now else datetime.fromisoformat(__import__("ttaemachum.dates", fromlist=["x"]).kst_str("%Y-%m-%dT%H:%M"))
                last = max(((l["t"], k["label"]) for k in kids for l in k.get("logs", [])), default=None)
                if last and (nw - datetime.fromisoformat(last[0])).total_seconds() <= 6 * 3600:
                    auto = child = last[1]
        except Exception:                               # noqa: BLE001
            auto = None
    r = _baby_log(user_key, kind, at, amount_ml, minutes, side, value, note, child, health_consent, now)
    if auto and r.get("ok") and r.get("markdown"):
        others = "둘째" if auto != "둘째" else "첫째"
        head, _, rest = r["markdown"].partition("\n")
        r["markdown"] = f"{head}\n\n- 방금 기록한 {auto}로 적었어요. 다른 아이면 \"{others}야\"라고 해 주세요.\n{rest}"
    return r


def _baby_log(user_key: str, kind: str, at: str | None = None, amount_ml=None, minutes=None, side: str | None = None,
              value=None, note: str | None = None, child: str | None = None, health_consent: str | None = None,
              now: str | None = None) -> dict:
    from datetime import datetime
    from . import family
    unitless = False
    try:
        nw = datetime.fromisoformat(now) if now else _now_kst()
        if re.fullmatch(r"\s*(수유\s*)?(끝|끝났어|다\s*먹었어|다\s*먹음|그만\s*먹었어|종료)\s*[.!]?\s*", str(kind or "")) and minutes in (None, ""):
            done = _breast_timer_stop(user_key, child, kind, side, nw)
            if done is not None:
                return done
            raise InputError("지금 진행 중인 수유 기록이 없어요.", "\"모유 15분\"처럼 먹은 시간을 알려 주시거나, 다음엔 시작할 때 \"수유 시작\"이라고 보내 주세요.")
        if re.search(r"반대쪽|바꿨|바꿔\s*물", str(kind or "")) and minutes in (None, ""):
            from . import family as _fam
            _p, _d = _fam.load_family(user_key)
            cur = (_fam.find_child(_d, child).get("timers") or {}).get("breast")
            if cur:
                prev = _breast_timer_stop(user_key, child, "", None, nw)
                nxt = {"왼쪽": "오른쪽", "오른쪽": "왼쪽"}.get(cur.get("side") or "", None) or _side_of(kind)
                prev_min = ((prev or {}).get("entry") or {}).get("min")
                started = _breast_timer_start(user_key, child, f"수유 시작 {nxt or ''}", nxt, None, nw,
                                              prev={"min": prev_min, "side": cur.get("side")} if prev_min else None)
                head = (prev or {}).get("markdown", "").split("\n")[0].replace("## ", "")
                started["markdown"] = started["markdown"].replace("## 수유 시작했어요", f"## {head} → 이어서 {nxt or '반대쪽'} 시작", 1)
                return started
            raise InputError("지금 진행 중인 수유 기록이 없어요.", "\"수유 시작 왼쪽\"처럼 먼저 시작을 알려 주세요.")
        if _REPEAT.search(f"{kind or ''} {note or ''}") and amount_ml in (None, "") and minutes in (None, ""):
            kind, amount_ml, minutes, side, value = _repeat_last(user_key, child, kind, side, value)
            note = None
        from . import redflags
        red = redflags.level(f"{kind or ''} {value or ''} {note or ''}")
        try:
            k = _log_kind(kind)
        except InputError:
            if not red:
                raise
            k = "symptom"                              # '눈이 풀렸어', '반응이 없어' — 못 알아들어도 119 신호는 놓치지 않는다
        if red and k in ("memo", "symptom", "temp", "hospital"):
            k = "temp" if k == "temp" else "symptom"
        if k.startswith("diaper") and re.search(r"변기|팬티|배변\s*훈련|화장실", f"{kind} {note or ''}") and "변기" not in str(note or ""):
            note = (f"{note} · 변기" if note else "변기")       # 배변훈련 중인 아이
        if k == "breast" and re.search(r"시작|물렸|먹이기\s*시작", str(kind)) and minutes in (None, ""):
            return _breast_timer_start(user_key, child, kind, side, at, nw)
        if k == "breast" and re.search(r"끝|다\s*먹|그만|종료|멈|떼었|뗐", str(kind)) and minutes in (None, ""):
            done = _breast_timer_stop(user_key, child, kind, side, nw)
            if done is not None:
                return done
        q = _quick_parse(kind, k)                     # "분유 120", "모유 왼쪽 10분", "38.5도"처럼 한마디로 말해도
        k = q.get("kind", k)
        if k == "symptom" and not q.get("value") and red:
            q["value"] = re.sub(r"[.!?~\s]+$", "", str(kind))[:40]
        unitless = amount_ml in (None, "") and q.get("ml_unitless")
        amount_ml = amount_ml if amount_ml not in (None, "") else q.get("ml")
        minutes = minutes if minutes not in (None, "") else q.get("min")
        side = side or q.get("side")
        value = value if value not in (None, "") else q.get("value")
        note = note or q.get("note")
        t = _log_time(at, nw)
        if health_consent not in (None, ""):
            family.set_health_consent(user_key, _yes(health_consent))
            if not _yes(health_consent) and k in family.HEALTH_KINDS:
                return {"ok": True, "markdown": "## 건강 기록 동의를 거두었어요\n\n- 저장해 두었던 체온·약·증상·병원·성장 기록을 모두 지웠고, 앞으로도 저장하지 않습니다.\n"}
        _, _fd0 = family.load_family(user_key)
        _kid0 = family.find_child(_fd0, child)
        _birth = date.fromisoformat(_kid0["birth_date"])
        if t.date() < _birth:
            raise InputError(f"{_kid0['label']}는 {_birth.isoformat()}에 태어날(태어난) 아이라 그 전 시각은 기록할 수 없습니다.",
                             "태어난 뒤에 기록해 주세요. 생년월일이 바뀌었으면 '생년월일 바꿔 줘'라고 알려 주세요.")
        if k == "sleep" and minutes not in (None, "") and not at:
            t = t - __import__("datetime").timedelta(minutes=int(_num(minutes, "시간", 1, 1440, "분")))   # '90분 잤어' = 지금 깼다
        e = {"kind": k, "t": t.strftime("%Y-%m-%dT%H:%M"), "saved": time_ns()}
        if amount_ml not in (None, ""):
            e["ml"] = (round(float(_num(amount_ml, "먹인 양", 0.1, 60, "mL")), 1) if k == "med"
                       else int(_num(amount_ml, "양", 1, 2000, "mL")))
        if minutes not in (None, "") and k not in ("growth", "temp", "med", "memo", "symptom", "hospital") and not k.startswith("diaper"):
            e["min"] = int(_num(minutes, "시간", 1, 1440, "분"))   # 키·체온·약·기저귀에는 '몇 분'이 없다
        if side:
            e["side"] = "왼쪽" if "왼" in side else "오른쪽" if "오" in side else "양쪽"
        if value not in (None, ""):
            if k == "temp":
                e["value"] = _num(value, "체온", 34, 43, "℃")
            elif k == "growth":
                e["value"] = str(value)[:40]
            else:
                e["value"] = str(value)[:40]
        if k == "med" and "value" in e:              # 이름 칸에는 이름만(먹인 양은 ml 칸에 따로)
            mm = re.search(r"(\d+(?:\.\d+)?)\s*(?:ml|mL|ML|cc|미리|밀리)", e["value"])
            if mm and "ml" not in e:
                e["ml"] = float(mm.group(1))
            e["value"] = re.sub(r"\s*\d+(?:\.\d+)?\s*(?:ml|mL|ML|cc|mg|g|정|알|포|방울|스푼)|\s*반\s*(?:포|알|정)", "", e["value"]).strip() or "약"
            e["value"] = _med_name(e["value"]) or e["value"]
        if note:
            e["note"] = _mask_pii(str(note)[:120])
        if "value" in e and isinstance(e["value"], str):
            e["value"] = _mask_pii(e["value"])
        sex = None
        if k == "growth":
            txt = f"{value or ''} {note or ''}"
            sex = "M" if re.search(r"남아|남자|아들|male|\b남\b", txt) else "F" if re.search(r"여아|여자|딸|female|\b여\b", txt) else None
        _, _fd = family.load_family(user_key)
        if not _fd.get("health_consent") and k not in family.HEALTH_KINDS and _HEALTH_WORDS.search(f"{e.get('note', '')} {e.get('value', '')}"):
            raise InputError("메모에 건강 정보(열·약·증상·병원·키·몸무게 등)가 있어 따로 동의를 받아야 저장할 수 있습니다.",
                             "건강 기록 저장에 동의하시면 그대로 저장하고, 아니면 그 내용을 빼고 다시 알려 주세요.")
        if k == "temp" and "value" not in e:
            raise InputError("체온 숫자가 없습니다.", "몇 도였는지 알려 주세요(예: 38.2).")
        kid, e = family.add_log(user_key, child, e, sex=sex)
    except (InputError, family.FamilyError) as exc:
        return _fam_fail(exc)
    from .family import LOG_KINDS
    if e["kind"] == "med":
        what = f"약 {e.get('value') or ''}".rstrip() + (f" {e['ml']:g}mL" if e.get("ml") else "")
    else:
        what = LOG_KINDS[e["kind"]] + (f" {e['ml']:g}mL" if "ml" in e else "") + (f" {e['min']}분" if "min" in e else "") \
            + (f" ({e['side']})" if "side" in e else "") + (f" {e['value']}{'℃' if e['kind'] == 'temp' else ''}" if "value" in e else "")
    when = e["t"][11:] if e["t"][:10] == nw.strftime("%Y-%m-%d") else \
        (f"어제 {e['t'][11:]}" if e["t"][:10] == (nw - timedelta(days=1)).strftime("%Y-%m-%d") else f"{e['t'][5:10].replace('-', '/')} {e['t'][11:]}")
    lines = [f"## 기록했어요: {kid['label']}", "", f"- {when} {what}" + (f" · {e['note']}" if "note" in e else ""), ""]
    warn = []
    if e["kind"] == "med" and e.get("ml") and unitless:
        warn.append(f"단위 없이 말씀하셔서 {e['ml']:g}mL로 적었어요. 스푼·포였다면 \"방금 거 고쳐 줘, 2스푼\"처럼 알려 주세요.")
    if e["kind"] == "symptom" and e.get("value") and not re.search(r"부터|째|전에|동안|분|시간", str(e["value"])):
        warn.append(f"언제부터였는지도 남겨 두면 진료 때 같이 보여 드려요. 예: \"어제 저녁부터 {str(e['value'])[:10]}\"")
    _red = redflags.lines(f"{kind or ''} {e.get('value', '')} {e.get('note', '')}") if red or e["kind"] == "symptom" else []
    if _red:                                           # 119 신호는 답 맨 위에
        warn = [w for w in warn if not w.startswith("언제부터")]
        lines[0:0] = _red + [""]
    if e["kind"] == "temp" and e.get("value", 0) >= 38:
        birth = date.fromisoformat(kid["birth_date"])
        months = (nw.year - birth.year) * 12 + nw.month - birth.month - (nw.day < birth.day)
        warn.append("생후 3개월 미만 아기가 38℃ 이상이면 바로 응급실로 가세요(질병관리청)." if months < 3 else
                    "열이 있어요(38.0℃ 이상). 처지거나 숨이 가쁘면 바로 응급실, 열이 5일 이상 이어지면 진료를 받으세요(질병관리청).")
    months_now = (nw.year - date.fromisoformat(kid["birth_date"]).year) * 12 + nw.month - date.fromisoformat(kid["birth_date"]).month
    if e["kind"] == "solid" and months_now < 4:
        warn.append("아직 생후 4개월 전이에요. 질병관리청: \"모유 수유 아기는 생후 6개월 이후에, 분유를 먹는 아기는 4~6개월에 시작하며\". 시작 시기는 영유아검진 때 소아청소년과와 상의하세요.")
    if e["kind"] in ("formula", "pump") and e.get("ml", 0) > 360:
        warn.append(f"한 번에 {e['ml']}mL로 적혔어요. 잘못 적었다면 \"방금 거 고쳐 줘, {e['ml'] // 10}mL\"처럼 알려 주세요.")
    if "[주민번호 지움]" in str(e) or "[전화번호 지움]" in str(e):
        warn.append("주민등록번호·전화번호는 저장하지 않아 지웠어요.")
    em = {**e, "value": e.get("value") or e.get("note")} if e["kind"] == "med" else e   # 약 이름을 메모에만 말해도 알아본다
    if e["kind"] == "med":
        warn += _dose_over_check(kid, em)
        warn += _antipyretic_check(kid, em)
        warn += _daily_med_check(kid, em)
    if e["kind"] == "med" and _antipyretic_class(em.get("value")) and not any(
            l["kind"] == "growth" and "kg" in str(l.get("value", "")) for l in kid.get("logs", [])):
        weight_tip = "몸무게를 알려 주시면(예: \"몸무게 11kg\") 먹인 양이 허가 표의 양에 맞는지도 확인해 드려요."
    else:
        weight_tip = None
    if e["kind"] == "med" and re.search(r"챔프(?!\s*(시럽|이부펜))", str(em.get("value") or "")) and "이부펜" not in str(em.get("value") or ""):
        warn = [w for w in warn if "계열이에요" not in w]       # '챔프'만으로는 성분을 알 수 없다(챔프시럽·챔프이부펜시럽)
        warn.append("'챔프시럽'(아세트아미노펜)인지 '챔프이부펜시럽'(이부프로펜)인지 알려 주시면 다음에 먹일 수 있는 시각을 챙겨 드려요.")
    if e["kind"] == "med" and weight_tip:
        warn.append(weight_tip)
    elif e["kind"] == "med" and not _antipyretic_class(em.get("value")) and not re.search(r"[가-힣A-Za-z]{2,}", re.sub(r"해열제|감기약|약|시럽|물약|먹였|줬|먹임|어|요|\d+(\.\d+)?\s*(mL|ml|미리|cc)?", "", str(em.get("value") or ""))):
        warn.append("어떤 약이었는지 알려 주시면(예: \"챔프시럽이었어\") 다음에 먹일 수 있는 시각과 하루 횟수를 챙겨 드려요.")
    _vague = at not in (None, "") and str(at).strip() not in ("지금", "방금", "now", "막", "아까 방금") and not re.search(r"\d|반", str(at))
    if _vague:                                         # '밤새·아까'는 정확한 시각이 아니다: 그 시각으로 다음 투약 시각을 계산하지 않는다
        warn = [w for w in warn if "다음에 또 먹인다면" not in w]
        warn.insert(0, f"'{str(at).strip()}'라고 하셔서 지금 시각({when})으로 적었어요. 몇 시였는지 알려 주시면(예: \"새벽 3시였어\") 고쳐 드려요."
                    + (" 먹인 시각을 알아야 다음에 먹일 수 있는 시각을 알려 드릴 수 있어요." if e["kind"] == "med" else ""))
    if e["kind"] == "med":
        warn.append("해열제 1회 양이 헷갈리면 \"[약 이름] 몇 ml?\"라고 물어보세요. 식약처 허가 용법에서 찾아 드려요. 처방약은 처방대로 먹이세요.")
    lines += [(f"- **{w}**" if re.search(r"응급실|119|밖에 안 됐|과량|넘|많아요|번갈아", w) else f"- {w}") for w in warn] + ([""] if warn else [])
    try:
        from . import family as _f
        _, _d = _f.load_family(user_key)
        related = {"formula": {"feed", "feed_gap"}, "breast": {"feed", "feed_gap"}, "pump": {"feed", "feed_gap"},
                   "diaper_wet": {"wet", "stool"}, "diaper_dirty": {"wet", "stool"}, "diaper_both": {"wet", "stool"},
                   "wake": {"feed_gap"}, "solid": {"feed"}}.get(e["kind"], set())
        alerts = [a for a in baby_watch(_f.find_child(_d, kid["label"]), nw) if a["kind"] in related]   # 기록과 관련된 알림만(나머지는 '오늘 어땠어?')
    except Exception:
        alerts = []
    _iv = None
    if e["kind"] in ("formula", "pump", "breast") and "ml" in e and t.date() == nw.date():
        try:
            _iv = intake_verdict(_f.find_child(_d, kid["label"]), datetime.combine(t.date(), datetime.min.time()), nw)
        except Exception:
            _iv = None
    if _iv and _iv["status"] != "early":
        alerts = [a for a in alerts if not (a["kind"] == "feed" and a["title"].startswith("오늘"))]
    lines += _watch_lines(alerts)
    if _iv and _iv["status"] != "early":
        lines += [f"- {'⚠️ ' if _iv['status'] == 'low' else ''}오늘 수유량: {_iv['text']}", ""]
    if e["kind"] == "solid" and e.get("value"):
        try:
            fw = food_watch(_f.find_child(_d, kid["label"]), nw)
            new = [f for f in _foods(e["value"]) if fw["all"].get(f) and fw["all"][f].strftime("%Y-%m-%dT%H:%M") == e["t"]]
            if new:
                lines += [f"- 처음 먹은 재료: **{', '.join(new)}** — 오늘부터 3~7일 동안 피부(두드러기·발진), 변, 토하는지 살펴보세요.",
                          f"  - {NEW_FOOD_RULE} (질병관리청)"]
                if len(fw["overlap"]) > 1:
                    lines += [f"  - ⚠️ 관찰 기간이 겹친 새 재료가 있어요({', '.join(fw['overlap'])}). 반응이 생기면 무엇 때문인지 알기 어려우니 다음 새 재료는 며칠 뒤에 시작하세요."]
                lines += [""]
        except Exception:
            pass
    if e["kind"] == "growth" and kid.get("sex"):
        gp = growth_position(kid)
        if gp:
            lines += [f"- 성장: {gp}", ""]
    elif e["kind"] == "growth":
        lines += ["- 남아·여아를 알려 주시면 또래와 견준 위치(백분위)도 알려 드려요.", ""]
    n_today = sum(1 for l in kid.get("logs", []) if l["t"][:10] == nw.date().isoformat())
    first_today = n_today <= 1 and not _red          # 새벽 한 손 기록: 안내는 하루 첫 기록에만, 위급할 땐 빼기
    if len(kid.get("logs", [])) <= 1:              # 지우는 법은 맨 처음 기록 한 번만 알려 준다(매번 나오면 거슬림)
        lines += ["- 잘못 적었으면 \"방금 거 지워 줘\"라고 하세요.", ""]
    if first_today:
        lines += ["### 이어서 물어볼 수 있어요", "- \"오늘 어땠어?\" — 오늘 수유·잠·기저귀를 한눈에 보여 줘요", ""]
    if e["kind"] in ("formula", "breast", "pump", "wake"):
        try:
            _, fresh = family.load_family(user_key)
            pl = [x for x in _predict_lines(family.find_child(fresh, kid["label"]), nw)
                  if x.startswith("- 다음 수유" if e["kind"] != "wake" else "- 다음 낮잠")]
            if pl:
                i_q = next((i for i, x in enumerate(lines) if x.startswith("### ")), len(lines))
                lines[i_q:i_q] = pl + [""]
        except Exception:  # noqa: BLE001 — 예상은 덤이다. 기록 자체를 막지 않는다
            pass
    return {"ok": True, "child": kid["label"], "entry": e, "quick_replies": _quick_for(kid, nw) if first_today else [],
            "markdown": "\n".join(lines)}


def time_ns() -> int:
    import time as _t
    return _t.time_ns()


def _pair_sleep(logs, day_start, day_end, nw):
    """잠·깸 기록을 짝지어 그날 잔 시간(분)과 지금 자는 중인지. 겹치는 기록은 한 번만 센다."""
    from datetime import datetime, timedelta
    spans, start = [], None
    for l in sorted(logs, key=lambda x: x["t"]):
        t = datetime.fromisoformat(l["t"])
        if l["kind"] == "sleep":
            if l.get("min"):
                spans.append((t, t + timedelta(minutes=l["min"])))
            else:
                start = t                                  # '깸' 없이 다시 '잠'이면 앞의 시작은 빠진 기록으로 보고 새로 시작
        elif l["kind"] == "wake" and start:
            spans.append((start, t))
            start = None
    sleeping_since = None
    if start:
        if (nw - start).total_seconds() <= 16 * 3600:        # 16시간 넘게 '깸' 기록이 없으면 빠진 기록으로 본다
            spans.append((start, nw))
            sleeping_since = start
    hi = min(nw, day_end)
    clipped = sorted((max(a, day_start), min(b, hi)) for a, b in spans if min(b, hi) > max(a, day_start))
    total, cur = 0, None
    for a, b in clipped:
        if cur and a <= cur[1]:
            cur = (cur[0], max(cur[1], b))
        else:
            if cur:
                total += (cur[1] - cur[0]).total_seconds() // 60
            cur = (a, b)
    if cur:
        total += (cur[1] - cur[0]).total_seconds() // 60
    return int(total), sleeping_since


def _ago(nw, t) -> str:
    m = int((nw - t).total_seconds() // 60)
    return f"{m // 60}시간 {m % 60}분 전" if m >= 60 else f"{m}분 전"


def baby_today(user_key: str, child: str | None = None, day: str | None = None, now: str | None = None) -> dict:
    """오늘(또는 day) 기록 요약: 수유 횟수·양·마지막 수유, 잠, 기저귀, 체온·약, 확인할 신호."""
    from datetime import datetime, timedelta
    from . import family
    try:
        nw = datetime.fromisoformat(now) if now else _now_kst()
        _, data = family.load_family(user_key)
        kid = family.find_child(data, child)
        dd = str(day or "").strip()
        shift = {"": 0, "오늘": 0, "어제": 1, "그저께": 2, "엊그제": 2}.get(dd)
        if shift is not None:
            dd = (nw - timedelta(days=shift)).date().isoformat()
        try:
            d0 = datetime.fromisoformat(dd[:10] + "T00:00")
        except ValueError:
            raise InputError(f"날짜 '{day}'를 알아듣지 못했습니다.", "오늘, 어제 또는 2026-11-29처럼 알려 주세요.") from None
    except (family.FamilyError, InputError) as exc:
        return _fam_fail(exc)
    d1 = d0 + timedelta(days=1)
    end = min(nw, d1)
    logs = kid.get("logs", [])
    today = [l for l in logs if d0 <= datetime.fromisoformat(l["t"]) < d1]
    feeds = [l for l in today if l["kind"] in ("formula", "breast", "pump")]
    ml = sum(l.get("ml", 0) for l in feeds)
    bmin = sum(l.get("min", 0) for l in feeds if l["kind"] == "breast")
    last_feed = max((datetime.fromisoformat(l["t"]) for l in logs if l["kind"] in ("formula", "breast", "pump") and datetime.fromisoformat(l["t"]) <= nw), default=None)
    sleep_min, sleeping = _pair_sleep([l for l in logs if l["kind"] in ("sleep", "wake")], d0, end, nw)
    wet = [l for l in today if l["kind"] in ("diaper_wet", "diaper_both")]
    dirty = [l for l in today if l["kind"] in ("diaper_dirty", "diaper_both")]
    last_wet = max((datetime.fromisoformat(l["t"]) for l in logs if l["kind"] in ("diaper_wet", "diaper_both") and datetime.fromisoformat(l["t"]) <= nw), default=None)
    last_diaper = max((datetime.fromisoformat(l["t"]) for l in logs if l["kind"].startswith("diaper") and datetime.fromisoformat(l["t"]) <= nw), default=None)
    temps = [l for l in today if l["kind"] == "temp"]
    meds = [l for l in today if l["kind"] == "med"]
    solids = [l for l in today if l["kind"] == "solid"]
    milks = [l for l in today if l["kind"] == "milk"]
    snacks = [l for l in today if l["kind"] == "snack"]
    birth = date.fromisoformat(kid["birth_date"])
    toddler = (d0.date() - birth).days >= 365
    lines = [f"## {kid['label']}의 {d0.date().isoformat()} 기록", f"- {age_text(birth, d0.date())}", ""]
    dlabel = "오늘" if d0.date() == nw.date() else "어제" if (nw.date() - d0.date()).days == 1 else d0.strftime("%m/%d")
    past_day = d0.date() != nw.date()
    if past_day:                                     # 지난날을 볼 때 '마지막'은 그날의 마지막 시각(지금 기준 '몇 분 전'이 아님)
        _in = lambda kinds: max((datetime.fromisoformat(l["t"]) for l in today if l["kind"] in kinds), default=None)
        last_feed = _in(("formula", "breast", "pump"))
        last_diaper = _in(("diaper_wet", "diaper_both", "diaper_dirty"))
    _when = lambda t: (t.strftime('%H:%M') + ('' if past_day else ' (' + _ago(nw, t) + ')')) if t else '-'

    NONE = "기록 없음"                                  # 안 적은 것을 '0번'으로 쓰면 '안 먹었다'로 읽힌다
    lines += [f"| 항목 | {dlabel} | 마지막 |", "|---|---|---|",
              *([(f"| 수유 | {len(feeds)}번" + (f" · 분유·유축 {ml}mL" if ml else "") + (f" · 모유 {bmin}분" if bmin else "") + f" | {_when(last_feed)} |")
                 if feeds else f"| 수유 | {NONE} | - |"]
                if feeds or not toddler else []),
              *([f"| 우유 | {len(milks)}번" + (f" · {sum(l.get('ml', 0) for l in milks)}mL" if any(l.get('ml') for l in milks) else "") + f" | {milks[-1]['t'][11:]} |"] if milks else []),
              f"| {'밥(유아식)' if toddler else '이유식'} | {f'{len(solids)}번' if solids else NONE} | {solids[-1]['t'][11:] if solids else '-'} |",
              *([f"| 간식·물 | {len(snacks)}번 | {snacks[-1]['t'][11:]} |"] if snacks else []),
              f"| 잠 | " + (f"{sleep_min // 60}시간 {sleep_min % 60}분" + (" · 지금 자는 중" if sleeping else "") if (sleep_min or sleeping) else NONE)
              + f" | {(sleeping.strftime('%H:%M') + '부터') if sleeping else '-'} |",
              f"| {'소변·대변' if toddler else '기저귀'} | " + (f"소변 {len(wet)} · 대변 {len(dirty)}" if (wet or dirty) else NONE) + f" | {_when(last_diaper)} |"]
    if temps:
        lines.append(f"| 체온 | {', '.join(str(l.get('value', '-')) + '℃' for l in temps)} | {temps[-1]['t'][11:]} |")
    if meds:
        lines.append(f"| 약 | {', '.join((l.get('value') or '약') + (' ' + format(l['ml'], 'g') + 'mL' if l.get('ml') else '') + ' ' + l['t'][11:] for l in meds)} | |")
    lines.append("")
    iv = intake_verdict(kid, d0, nw)
    alerts = baby_watch(kid, nw) if d0.date() == nw.date() else []
    if iv and iv.get("status") in ("low", "near_low", "ok", "wide_ok", "near_high", "high") and not iv["full_day"]:
        alerts = [a for a in alerts if not (a["kind"] == "feed" and a["title"].startswith("오늘"))]
    if iv and iv.get("status") == "need_weight":
        alerts = [a for a in alerts if a["kind"] != "need_weight"]
    lines += _watch_lines(alerts)
    fw = food_watch(kid, nw if d0.date() == nw.date() else d1 - timedelta(minutes=1))
    if fw["watching"]:
        lines += ["### 관찰 중인 새 재료(3~7일)"] + [f"- {f}: {(d0.date() - t.date()).days + 1}일째 ({t.strftime('%m/%d')} 시작)" for f, t in sorted(fw["watching"].items(), key=lambda x: x[1])] \
                 + ([f"- ⚠️ {', '.join(fw['overlap'])}은(는) 3일 안에 겹쳐 시작했어요. 반응이 생기면 원인을 알기 어려우니 새 재료는 한 번에 한 가지씩 시작하세요."] if len(fw["overlap"]) > 1 else []) + [""]
    if d0.date() == nw.date():
        pl = _predict_lines(kid, nw)
        if pl:
            lines += ["### 다음은 언제쯤"] + pl + [""]
    gp = growth_position(kid)
    if iv or gp:
        lines += ["### 기준과 견주어 보면"] + ([f"- {'⚠️ ' if iv['status'] == 'low' else ''}수유량: {iv['text']}"] if iv else []) + ([f"- 성장: {gp}"] if gp else []) + [""]
    lines += ["### 이어서 물어볼 수 있어요",
              "- \"이번 주 패턴 보여 줘\" — 7일 동안 " + ("잠·소변·대변" if toddler and not feeds else "수유·잠·기저귀") + " 평균을 보여 줘요",
              ("- \"우유 200\", \"밥 먹었어\" — 바로 기록해요" if toddler else "- \"분유 120 먹었어\" — 바로 기록해요"), ""]
    return {"ok": True, "child": kid["label"], "day": d0.date().isoformat(), "quick_replies": _quick_for(kid, nw),
            "alerts": alerts, "intake": iv, "summary": {"feeds": _feed_sessions(feeds), "ml": ml, "breast_min": bmin, "sleep_min": sleep_min, "wet": len(wet), "dirty": len(dirty),
                        "last_feed": last_feed.isoformat() if last_feed else None, "last_wet": last_wet.isoformat() if last_wet else None},
            "markdown": "\n".join(lines)}


def baby_stats(user_key: str, child: str | None = None, days: int = 7, now: str | None = None, detail: str | None = None) -> dict:
    """최근 며칠의 하루별 수유·잠·기저귀와 평균."""
    from datetime import datetime, timedelta
    from . import family
    try:
        nw = datetime.fromisoformat(now) if now else _now_kst()
        try:
            days = max(2, min(28, int(float(re.sub(r"[^0-9.]", "", str(days)) or 7))))
        except ValueError:
            days = 7                                     # '일주일'·'abc'처럼 숫자가 아니면 7일
        _, data = family.load_family(user_key)
        kid = family.find_child(data, child)
    except (family.FamilyError, ValueError, TypeError) as exc:
        return _fam_fail(exc)
    rows, sums = [], {"feeds": 0, "ml": 0, "sleep_min": 0, "wet": 0, "dirty": 0}
    for i in range(days - 1, -1, -1):
        d = (nw - timedelta(days=i)).date().isoformat()
        r = baby_today(user_key, child=kid["label"], day=d, now=nw.isoformat(timespec="minutes"))["summary"]
        rows.append((d, r))
    first = min((l["t"][:10] for l in kid.get("logs", [])), default=None)
    full = [r for d, r in rows if first and first <= d < nw.date().isoformat()]   # 기록을 시작한 날부터, 오늘은 빼고
    for r in full:
        for k in sums:
            sums[k] += r[k]
    n = max(1, len(full))
    wd = "월화수목금토일"
    first_day = min((l["t"][:10] for l in kid.get("logs", [])), default=None)
    shown = [(d, r) for d, r in rows if not (first_day and d < first_day)]   # 기록을 시작하기 전 날은 뺀다
    today = nw.date().isoformat()
    lines = [f"## {kid['label']}의 최근 {days}일 패턴", ""]
    lines += _bars(shown, today, wd, nw)
    lines += ["@@AVG@@", "### 날짜별 표", "| 날짜 | 수유 | 분유·유축 | 잠 | 소변·대변 |", "|---|---|---|---|---|"]
    for d, r in shown:
        lines.append(f"| {d[5:]}({wd[date.fromisoformat(d).weekday()]}){'·오늘' if d == today else ''} | {r['feeds']}번 | {r['ml']}mL | {r['sleep_min'] // 60}시간 {r['sleep_min'] % 60}분 | {r['wet']}·{r['dirty']} |")
    avg_line = [f"- 하루 평균: 수유 {sums['feeds'] / n:.1f}번 · 분유·유축 {sums['ml'] / n:.0f}mL · 잠 {sums['sleep_min'] / n / 60:.1f}시간 · 소변 {sums['wet'] / n:.1f}번 · 대변 {sums['dirty'] / n:.1f}번",
              f"- 평균은 기록을 시작한 날부터 어제까지 {len(full)}일로 냅니다. 기록한 것만 세므로 빠진 기록이 있으면 실제보다 적게 나옵니다.", ""]
    if len(full) < 2:
        avg_line = ["- 평균은 하루 이상 꼬박 기록한 날이 2일 넘게 쌓이면 보여 드려요.", ""]
    k = lines.index("@@AVG@@")
    lines[k:k + 1] = avg_line                          # 평균은 그래프 바로 아래(짧게 볼 때도 남도록 표 위에)
    lines += ["", "### 이어서 물어볼 수 있어요", "- \"오늘 어땠어?\" — 오늘 기록을 자세히 보여 줘요",
              "- \"자세히 보여 줘\" — 날짜별 표로 보여 줘요", ""]
    return {"ok": True, "child": kid["label"], "days": [{"day": d, **r} for d, r in rows], "markdown": "\n".join(lines)}


def baby_undo(user_key: str, child: str | None = None) -> dict:
    from . import family
    try:
        last = family.undo_last(user_key, child)
    except family.FamilyError as exc:
        return _fam_fail(exc)
    if not last:
        return {"ok": True, "markdown": "## 기록 지우기\n\n- 내가 남긴 기록이 없어 지울 것이 없습니다. 가족이 남긴 기록은 그 가족만 지울 수 있어요"
                                         "(잘못된 값은 \"아까 3시 분유 100으로 고쳐 줘\"처럼 고칠 수 있어요).\n"}
    return {"ok": True, "removed": last, "markdown": f"## 기록 지우기\n\n- 방금 기록({last['t'][11:]} {family.LOG_KINDS[last['kind']]})을 지웠습니다.\n"}


def family_share(user_key: str) -> dict:
    from . import family
    try:
        code = family.share_code(user_key)
    except family.FamilyError as exc:
        return _fam_fail(exc)
    msg = f"아이모아에서 우리 아이 기록 같이 쓰자! 아이모아에 \"가족 코드 {code}\"라고 보내면 돼(7일 안에)."
    return {"ok": True, "code": code, "forward_text": msg,
            "markdown": f"## 가족과 함께 기록하기\n\n**아래 문장을 그대로 복사해서 가족에게 보내 주세요.** (7일 안에 한 번 쓸 수 있어요)\n\n> {msg}\n\n"
                        "- 가족이 이 문장을 보내면 바로 연결돼요. 따로 가입하거나 코드를 외울 필요가 없어요.\n"}


def family_join(user_key: str | None = None, code: str | None = None) -> dict:
    from . import family
    new_code = None
    if not str(user_key or "").strip():                 # 처음 들어오는 가족: 기억 코드를 만들어 바로 연결
        import secrets
        new_code = user_key = "TT-" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
    try:
        if not code:
            raise family.FamilyError("가족 코드가 없습니다.", "가족에게 받은 6자리 코드를 알려 주세요.")
        d = family.join(user_key, code)
    except family.FamilyError as exc:
        return _fam_fail(exc)
    names = ", ".join(k["label"] for k in d.get("children", []))
    head = (f"**내 기억 코드: {new_code}** — 휴대폰 메모장이나 사진으로 꼭 저장해 두세요(잃어버리면 기록을 찾을 수 없어요). 다음에 \"내 코드 {new_code}\"처럼 말하면 이어서 함께 기록해요.\n\n" if new_code else "")
    return {"ok": True, "user_key": new_code, "markdown": f"## 가족과 함께 기록하기\n\n{head}- 연결했어요. 이제 {names} 기록을 함께 보고 적을 수 있습니다.\n"
            "- 연결만 끊으려면 \"기억한 거 지워 줘\"라고 하세요(내 연결만 끊기고 가족의 기록은 남습니다).\n"
            "- 대표 가족(처음 기억한 분)이 모든 기록을 지우면 함께 쓰던 기록도 지워집니다.\n"}


# ── 선제 알림: 기록을 보고 부족한 것을 먼저 알려 준다 ─────────────────
def _day_logs(logs, d0):
    from datetime import datetime, timedelta
    d1 = d0 + timedelta(days=1)
    return [l for l in logs if d0 <= datetime.fromisoformat(l["t"]) < d1]


def baby_watch(kid: dict, nw) -> list[dict]:
    """기록만으로 판단할 수 있는 '부족 신호'. 기록이 없는 날은 판단하지 않는다(빠진 기록을 부족으로 오해하지 않도록).
    기준: 수유량·간격은 아이사랑(get_feeding_guide), 소변 6시간은 질병관리청 탈수 신호."""
    from datetime import datetime, timedelta
    logs = [l for l in kid.get("logs", []) if datetime.fromisoformat(l["t"]) <= nw]
    if not logs:
        return []
    birth = date.fromisoformat(kid["birth_date"])
    out = []
    today0 = datetime.combine(nw.date(), datetime.min.time())
    yest0 = today0 - timedelta(days=1)
    feeds_k = ("formula", "breast", "pump")
    w = None
    for l in reversed(logs):
        m = l["kind"] == "growth" and re.search(r"(\d+(?:\.\d+)?)\s*kg", str(l.get("value", "")))
        if m:
            w = float(m.group(1)); break

    def feed_check(day0, label, full_day):
        dl = _day_logs(logs, day0)
        f = [l for l in dl if l["kind"] in feeds_k]
        if not dl or (nw.date() - birth).days >= 365 or not f:
            return
        st0 = get_feeding_guide(birth.isoformat(), as_of=day0.date().isoformat()).get("stage") or {}
        frac0 = 1.0 if full_day else min(1.0, (nw - day0).total_seconds() / 86400)
        if len(f) < max(2, int(_min_feeds(st0) * frac0)):
            return                                   # 기록이 적은 날은 빠진 기록일 수 있어 판단하지 않는다
        if any(l["kind"] == "breast" and "ml" not in l for l in f):
            return                                   # 직수는 양을 알 수 없어 판단하지 않는다
        ml = sum(l.get("ml", 0) for l in f)
        g = get_feeding_guide(birth.isoformat(), weight_kg=w, as_of=day0.date().isoformat())
        st = g.get("stage") or {}
        lo = (g.get("daily_range_ml") or [None])[0]
        basis = "체중 기준" if lo else ""
        if not lo and st.get("daily") and re.findall(r"[\d,]+", st["daily"]):
            lo = int(re.findall(r"[\d,]+", st["daily"])[0].replace(",", ""))
            basis = "월령 기준"
        if not lo:
            return
        if not full_day:                                # 오늘은 지난 시간만큼만 견준다
            lo = int(lo * (nw - day0).total_seconds() / 86400)
        if ml < lo * 0.8:
            out.append({"level": "warn", "kind": "feed", "title": f"{label} 수유량이 적어요",
                        "text": f"{label} 먹은 양 {ml}mL — {basis} {'하루' if full_day else '지금까지'} {lo}mL보다 {lo - ml}mL 적어요(아이사랑 기준). "
                                "기록이 빠진 게 아니라면 배고픈 신호를 보며 더 자주 먹여 보시고, 젖은 기저귀가 줄거나 처지면 진료를 받으세요."})

    if nw.hour < 12:
        feed_check(yest0, "어제", True)
    elif nw.hour >= 18:
        feed_check(today0, "오늘", False)
    # 수유 간격: 시기별 '○~○시간마다'의 큰 값보다 오래 지나면(밤잠 중 제외)
    lf = max((datetime.fromisoformat(l["t"]) for l in logs if l["kind"] in feeds_k), default=None)
    if lf and (nw.date() - birth).days < 365:
        st = get_feeding_guide(birth.isoformat(), as_of=nw.date().isoformat()).get("stage") or {}
        iv = re.findall(r"\d+", st.get("interval") or "")
        sleeping = _pair_sleep([l for l in logs if l["kind"] in ("sleep", "wake")], today0 - timedelta(days=1), nw, nw)[1]
        if iv and not sleeping and 7 <= nw.hour < 22:
            gap = (nw - lf).total_seconds() / 3600
            if int(iv[-1]) + 1 <= gap <= int(iv[-1]) * 2:     # 그보다 길면 기록이 빠졌을 가능성이 커 알리지 않는다
                out.append({"level": "info", "kind": "feed_gap", "title": "수유할 때가 지났어요",
                            "text": f"마지막 수유가 {_ago(nw, lf)}({lf.strftime("%H:%M")})이에요. 이 시기 수유 간격은 {st['interval']}입니다(아이사랑)."})
    # 소변: 6시간 이상 젖지 않음(질병관리청 탈수 신호) — 오늘 기저귀 기록이 있을 때만
    lw = max((datetime.fromisoformat(l["t"]) for l in logs if l["kind"] in ("diaper_wet", "diaper_both")), default=None)
    sleeping_now = _pair_sleep([l for l in logs if l["kind"] in ("sleep", "wake")], today0 - timedelta(days=1), nw, nw)[1]
    recent_diapers = [l for l in logs if l["kind"].startswith("diaper") and (nw - datetime.fromisoformat(l["t"])).total_seconds() <= 12 * 3600]
    if lw and not sleeping_now and 7 <= nw.hour < 23 and len(recent_diapers) >= 2 \
            and 6 * 3600 <= (nw - lw).total_seconds() < 12 * 3600:
        out.append({"level": "warn", "kind": "wet", "title": "기저귀가 6시간 넘게 젖지 않았어요",
                    "text": f"마지막 소변 기록이 {_ago(nw, lw)}이에요. 기록이 빠진 게 아니라면 탈수 신호일 수 있어요. 잘 마시지 않거나 입안이 마르고 처지면 오늘 진료를 받으세요(질병관리청)."})
    # 대변: 오늘(저녁 이후) 또는 이틀 넘게 기록 없음 — 기저귀 기록을 하는 날에만
    diaper_days = {l["t"][:10] for l in logs if l["kind"].startswith("diaper")}
    ld = max((datetime.fromisoformat(l["t"]) for l in logs if l["kind"] in ("diaper_dirty", "diaper_both")), default=None)
    if nw.date().isoformat() in diaper_days and nw.hour >= 18:
        if ld is None or ld < today0:
            since = f"마지막 대변은 {ld.strftime('%m/%d %H:%M')}({(nw.date() - ld.date()).days}일 전)" if ld else "오늘 대변 기록이 없어요"
            out.append({"level": "info" if not ld or (nw.date() - ld.date()).days < 3 else "warn", "kind": "stool",
                        "title": "오늘 대변이 없어요",
                        "text": f"소변 기록은 있지만 {since}. 배변 횟수는 아기마다 달라 하루 없는 것만으로 이상은 아니에요. "
                                "배가 단단하게 부르거나 토하고 처지면 진료를 받으세요. \"육아대백과 변\"에서 질병관리청 안내를 볼 수 있어요."})
    # 체온: 최근 24시간 38℃ 이상
    hot = [l for l in logs if l["kind"] == "temp" and l.get("value", 0) >= 38 and (nw - datetime.fromisoformat(l["t"])).total_seconds() < 86400]
    if hot:
        months = (nw.year - birth.year) * 12 + nw.month - birth.month - (nw.day < birth.day)
        out.append({"level": "warn", "kind": "fever", "title": "최근 24시간 안에 열이 있었어요",
                    "text": ("생후 3개월 미만 아기가 38℃ 이상이면 바로 응급실로 가세요(질병관리청)." if months < 3 else
                             f"{hot[-1]['t'][11:]}에 {hot[-1]['value']}℃였어요. 처지거나 숨이 가쁘면 바로 응급실, 열이 5일 이상 이어지면 진료를 받으세요(질병관리청).")})
    if w is None and (nw.date() - birth).days < 365 and any(l["kind"] in ("formula", "pump") for l in logs) \
            and not any(a["kind"] == "feed" for a in out):
        out.append({"level": "info", "kind": "need_weight", "title": "몸무게를 알려 주시면 수유량을 더 정확히 봐 드려요",
                    "text": "지금은 월령 최소 기준으로만 보고 있어요. \"몸무게 6.2kg\"처럼 알려 주시면 아이사랑 체중 기준(1kg당 하루 양)으로 부족한지 알려 드려요."})
    out.sort(key=lambda a: a["level"] != "warn")
    return out


def _watch_lines(alerts) -> list[str]:
    if not alerts:
        return []
    return ["### 육아비서가 먼저 알려 드려요"] + [f"- {'⚠️ ' if a['level'] == 'warn' else ''}**{a['title']}** — {a['text']}" for a in alerts] + [""]



# ── 오늘 수유량을 기준(아이사랑: 체중 1kg당 하루 양 / 월령별 한 번 양×횟수)과 견주기 ──
def _latest_growth(logs):
    w = h = None
    for l in reversed(logs):
        if l["kind"] != "growth":
            continue
        v = str(l.get("value", ""))
        if w is None and (m := re.search(r"(\d+(?:\.\d+)?)\s*kg", v)):
            w = float(m.group(1))
        if h is None and (m := re.search(r"(\d+(?:\.\d+)?)\s*cm", v)):
            h = float(m.group(1))
        if w and h:
            break
    return w, h


def _dlabel(d0, nw) -> str:
    n = (nw.date() - d0.date()).days
    return "오늘" if n == 0 else "어제" if n == 1 else d0.strftime("%m/%d")


def _min_feeds(st: dict) -> int:
    tm = [int(x) for x in re.findall(r"\d+", st.get("times") or "")]
    return tm[0] if tm else 3


def intake_verdict(kid: dict, d0, nw) -> dict | None:
    """그날 분유·유축 양이 기준에 견주어 어떤지. 판단할 수 없으면 None."""
    from datetime import timedelta
    birth = date.fromisoformat(kid["birth_date"])
    if (d0.date() - birth).days >= 365 or d0.date() < birth:
        return None
    logs = kid.get("logs", [])
    day = _day_logs([l for l in logs if l["t"] <= nw.strftime("%Y-%m-%dT%H:%M")], d0)
    f = [l for l in day if l["kind"] in ("formula", "pump", "breast")]
    if not f:
        return None
    ml = sum(l.get("ml", 0) for l in f)
    direct = sum(1 for l in f if l["kind"] == "breast" and "ml" not in l)
    w, _ = _latest_growth(logs)
    g = get_feeding_guide(birth.isoformat(), weight_kg=w, as_of=d0.date().isoformat())
    st = g.get("stage") or {}
    rng = g.get("daily_range_ml")
    if rng:
        lo, hi = rng
        basis = f"몸무게 {w:g}kg 기준 하루 {lo}~{hi}mL"
    elif st.get("daily") and len(re.findall(r"[\d,]+", st["daily"])) >= 2:
        lo, hi = [int(x.replace(",", "")) for x in re.findall(r"[\d,]+", st["daily"])[:2]]
        basis = f"{st['label']} 월령 기준 하루 {st['daily']}"
    elif st.get("per_feed"):
        f_ml = sum(l.get("ml", 0) for l in f)
        return {"ml": f_ml, "status": "need_weight", "full_day": d0.date() < nw.date(), "weight": None, "basis": "",
                "text": f"{_dlabel(d0, nw)} {f_ml}mL. 이 시기는 하루 양을 몸무게로 정해요(아이사랑). \"몸무게 5.2kg\"처럼 알려 주시면 "
                        f"충분한지 견줘 드릴게요. 한 번에 먹는 양은 {st['per_feed']}가 기준이에요."}
    else:
        return None
    full = d0.date() < nw.date()
    frac = 1.0 if full else min(1.0, (nw - d0).total_seconds() / 86400)
    elo, ehi = int(lo * frac), int(hi * frac)
    out = {"ml": ml, "lo": lo, "hi": hi, "basis": basis, "full_day": full, "weight": w}
    notes = []
    if direct:
        notes.append(f"모유 직수 {direct}번은 양을 알 수 없어 빠졌어요")
    if st.get("food"):
        notes.append("이유식으로 먹은 양은 빠져요")
    need = max(2, int(_min_feeds(st) * frac))           # 기록이 너무 적으면 빠진 기록일 수 있어 판단하지 않는다
    if len(f) < need and not (not full and frac < 0.3):
        out.update(status="sparse", text=f"{_dlabel(d0, nw)} 수유 기록이 {len(f)}번뿐이라 양이 충분한지 판단하지 않았어요. 기록이 빠졌다면 채워 주세요({basis}).")
    elif not full and frac < 0.3:
        out.update(status="early", text=f"{_dlabel(d0, nw)} 지금까지 {ml}mL. 아직 이른 시간이라 저녁에 다시 견줘 드릴게요({basis}).")
    elif direct and ml < elo:
        out.update(status="unknown", text=f"오늘 분유·유축 {ml}mL. 모유 직수가 있어 하루 양이 충분한지는 판단하지 않아요({basis}).")
    else:
        when = "하루" if full else f"지금 시각까지 기대 양 {elo}~{ehi}mL"
        ref_lo, ref_hi = elo, ehi
        if ml < ref_lo * 0.8:
            stt, word = "low", f"적어요 ({ref_lo - ml}mL 부족)"
        elif ml < ref_lo:
            stt, word = "near_low", "조금 적지만 가까워요"
        elif ml <= ref_hi and not rng:
            stt, word = "wide_ok", "월령 기준 안이에요 (몸무게를 알려 주시면 더 정확히 봐 드려요)"
        elif ml <= ref_hi:
            stt, word = "ok", "기준 안이에요"
        elif ml <= ref_hi * 1.2:
            stt, word = "near_high", "조금 많지만 가까워요"
        else:
            stt, word = "high", f"많아요 ({ml - ref_hi}mL 더)"
        cap = re.findall(r"[\d,]+", st.get("daily") or "")
        capv = int(cap[-1].replace(",", "")) if cap else None
        txt = f"{_dlabel(d0, nw)} {ml}mL → **{word}** · {basis}" + ("" if full else f", {when}")
        if capv and ml > capv:
            txt += f". 이 시기 하루 {st['daily']}를 넘었어요"
        if stt == "high":
            txt += ". 너무 많이 먹으면 토하거나 배가 불편할 수 있어요. 배부른 신호(고개 돌리기, 젖꼭지 밀어내기)를 보며 멈추세요"
        out.update(status=stt, text=txt)
    if notes:
        out["text"] += " (" + ", ".join(notes) + ")"
    out["text"] += " — 숫자는 평균이에요. 젖은 기저귀 수와 체중이 느는지를 함께 보세요(아이사랑)."
    return out


def growth_position(kid: dict) -> str | None:
    w, h = _latest_growth(kid.get("logs", []))
    sex = kid.get("sex")
    if not sex or not (w or h):
        return None
    r = get_growth_check(kid["birth_date"], sex, height_cm=h, weight_kg=w)
    if not r.get("ok"):
        return None
    from .growth import plain
    parts = []
    if r.get("weight"):
        parts.append(f"몸무게 {w:g}kg: 또래 100명 중 {plain(r['weight']['percentile'], 'weight')}")
    if r.get("height"):
        parts.append(f"키 {h:g}cm: 또래 100명 중 {plain(r['height']['percentile'], 'height')}")
    return " / ".join(parts) + " (2017 소아청소년 성장도표)"



# ── 이유식 새 재료: 한 번에 한 가지, 3~7일 관찰(질병관리청) ─────────────
NEW_FOOD_RULE = "이유기보충식은 한번에 한가지 음식을 추가하고, 새로운 음식을 시작한 뒤에는 약 3~7일간 주의 깊게 관찰하여 알레르기 반응 등이 나타나는지 살펴봐야 합니다."


def _batchim(ch: str) -> bool:
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0


_FOOD_STOP = {"이유식", "죽", "미음", "진밥", "밥", "조금", "약간", "반", "잘", "많이", "다", "먹었어", "먹었어요", "먹음", "먹임", "먹였어",
              "먹었다", "줬어", "줌", "했어", "완밥", "남김", "거부", "처음", "오늘", "아침", "점심", "저녁", "간식", "새로", "또", "그리고", "넣고", "섞어"}
_FORM_SUFFIX = ("퓨레", "미음", "큐브", "죽", "즙", "찜")


def _foods(v) -> list[str]:
    """'소고기+애호박', '당근과 양파', '오이랑 감자', '소고기죽' → 재료 목록. 양(30g)·동사·'죽/미음' 같은 형태 말은 뺀다."""
    out = []
    for t in re.split(r"[,+·/&\s]+", str(v or "")):
        if t.endswith("하고") and len(t) > 2:
            t = t[:-2]
        elif t.endswith("이랑") and len(t) > 2 and _batchim(t[-3]):
            t = t[:-2]
        elif t.endswith("랑") and len(t) > 1 and not _batchim(t[-2]):
            t = t[:-1]
        elif len(t) > 1 and ((t.endswith("과") and _batchim(t[-2])) or (t.endswith("와") and not _batchim(t[-2]))):
            t = t[:-1]
        if t in _FOOD_STOP or not t or re.search(r"\d", t) or len(t) > 10 or re.search(r"(었|았|였|했)(어|다|음)?$|어요$|해요$", t):
            continue
        for suf in _FORM_SUFFIX:
            if t.endswith(suf) and len(t) > len(suf) + 0 and t != suf:
                t = t[: -len(suf)]
                break
        if t and t not in _FOOD_STOP:
            out.append(t)
    return list(dict.fromkeys(out))


def food_watch(kid: dict, nw) -> dict:
    """처음 먹은 날 기준으로 관찰 중(7일 이내)인 재료, 같은 시기에 겹친 새 재료."""
    from datetime import datetime
    first: dict[str, datetime] = {}
    for l in sorted(kid.get("logs", []), key=lambda x: x["t"]):
        if l["kind"] != "solid" or not l.get("value"):
            continue
        t = datetime.fromisoformat(l["t"])
        if t > nw:
            continue
        for f in _foods(l["value"]):
            first.setdefault(f, t)
    watching = {f: t for f, t in first.items() if (nw.date() - t.date()).days < 7}
    items = list(watching.items())
    overlap = {f for f, t in items for g, u in items if f != g and abs((t.date() - u.date()).days) < 3}
    return {"all": first, "watching": watching, "overlap": sorted(overlap, key=lambda f: watching[f])}


def baby_edit(user_key: str, at: str | None = None, kind: str | None = None, new_amount_ml=None, new_at: str | None = None,
              new_value=None, new_minutes=None, new_kind: str | None = None, child: str | None = None, now: str | None = None) -> dict:
    """'아까 3시 분유 120 아니고 100이야'처럼 지난 기록 한 건을 고친다. at(언제 기록)·kind(무엇)로 가장 가까운 기록을 찾는다."""
    from datetime import datetime
    from . import family
    try:
        nw = datetime.fromisoformat(now) if now else _now_kst()
        k = _log_kind(kind) if kind else None
        t = _log_time(at, nw) if at else None
        if not (k or t):
            raise InputError("고칠 기록을 찾을 단서가 없습니다.", "언제(예: 오후 3시)와 무엇(예: 분유)을 알려 주세요.")
        changes = {}
        if new_amount_ml not in (None, ""):
            changes["ml"] = int(_num(new_amount_ml, "양", 1, 2000, "mL"))
        if new_minutes not in (None, ""):
            changes["min"] = int(_num(new_minutes, "시간", 1, 1440, "분"))
        if new_at:
            changes["t"] = _log_time(new_at, nw).strftime("%Y-%m-%dT%H:%M")
        if new_kind:
            changes["kind"] = _log_kind(new_kind)
        if new_value not in (None, ""):
            kk = changes.get("kind") or k
            changes["value"] = _num(new_value, "체온", 34, 43, "℃") if kk == "temp" else str(new_value)[:40]
        if not changes:
            raise InputError("무엇을 고칠지 알려 주세요.", "바뀐 양(mL), 시각, 값 중 하나를 알려 주세요.")
        cands = [t] if t else []
        if t and at and not re.search(r"오전|오후|새벽|아침|낮|저녁|밤|:|\d{4}-", str(at)):   # '3시'는 새벽·오후 둘 다 본다
            cands += [t + timedelta(hours=12), t - timedelta(hours=12)]

        class M:
            def __call__(self, l):
                lt = datetime.fromisoformat(l["t"])
                if k and l["kind"] != k:
                    return False
                if t:
                    return any(abs((lt - c).total_seconds()) <= 90 * 60 for c in cands)
                return (nw - lt).total_seconds() <= 48 * 3600 and lt <= nw
            def score(self, l):
                lt = datetime.fromisoformat(l["t"])
                return min(abs((lt - c).total_seconds()) for c in cands) if t else (nw - lt).total_seconds()
        r = family.edit_log(user_key, child, M(), changes)
    except (InputError, family.FamilyError) as exc:
        return _fam_fail(exc)
    if not r:
        return {"ok": False, "error": {"message": "고칠 기록을 찾지 못했습니다.", "how_to_fix": "기록한 시각(앞뒤 1시간 30분 안)과 종류를 다시 알려 주세요."},
                "markdown": "## 기록 고치기\n\n- 고칠 기록을 찾지 못했습니다. 기록한 시각과 종류(분유·잠 등)를 다시 알려 주세요.\n"}
    kid, b, a = r

    def show(e):
        from .family import LOG_KINDS
        return f"{e['t'][5:10].replace('-', '/')} {e['t'][11:]} {LOG_KINDS[e['kind']]}" + (f" {e['ml']:g}mL" if "ml" in e else "") \
            + (f" {e['min']}분" if "min" in e else "") + (f" {e['value']}{'℃' if e['kind'] == 'temp' else ''}" if "value" in e else "")
    return {"ok": True, "before": b, "after": a, "markdown": f"## 기록 고쳤어요: {kid['label']}\n\n- 전: {show(b)}\n- 후: **{show(a)}**\n\n"
            "- \"오늘 어땠어?\"라고 하면 고친 내용으로 다시 계산해 보여 줘요.\n"}



def _apply_reports(rows: list[dict] | None) -> list[dict]:
    """부모 제보 반영: 최근 '문 닫았어요' 제보가 있는 곳은 뒤로, '진료 받았어요'는 표시."""
    from . import family
    from datetime import datetime as _dt
    out = []
    for r in rows or []:
        rep = family.report_for(r.get("name", ""))
        if rep:
            r = {**r, "report": rep["s"], "report_n": rep.get("n", 1),
                 "report_day": __import__("ttaemachum.dates", fromlist=["x"]).kst_str("%m/%d", rep["t"]).lstrip("0").replace("/0", "/")}
        out.append(r)
    return [r for r in out if r.get("report") != "closed"] + [r for r in out if r.get("report") == "closed"]


_CLOSED = re.compile(r"닫|안\s*(?:받|열|해)|휴진|문\s*없|진료\s*안|마감|없었|틀렸|폐업|안\s*함")
_OPEN = re.compile(r"받았|열려|열었|했어|진료\s*(?:함|해|가능)|괜찮|맞아|있었")


def place_report(place_name: str, status: str | None = None) -> dict:
    """병원·약국에 가 본 부모가 '문 닫았어요/진료 받았어요'를 알려 주면 14일 동안 다음 안내에 반영한다(누가 알렸는지는 저장하지 않음)."""
    from . import family
    name = re.sub(r"\s+", " ", str(place_name or "")).strip()[:40]
    if len(name) < 2:
        return _fail(InputError("어느 곳인지 알아듣지 못했습니다.", "병원·약국 이름을 알려 주세요(예: 서현365의원 문 닫았어)."))
    st = str(status or "")
    if not st:
        st, name = name, re.sub(r"\s*(문\s*)?(닫|안|휴진|진료|받았|열려|열었|마감|없었|폐업).*$", "", name).strip() or name
    s = "closed" if _CLOSED.search(st) else "open" if _OPEN.search(st) else None
    if s is None:
        return _fail(InputError("문을 열었는지 닫았는지 알아듣지 못했습니다.", "\"문 닫았어\" 또는 \"진료 받았어\"처럼 알려 주세요."))
    family.add_report(name, s)
    msg = (f"- **{name}**: 문 닫았다는 제보를 받았어요. 다음 안내에 '부모 제보: 문 닫음'으로 표시하고, "
           f"3일 안에 다른 제보가 한 건 더 모이면 목록 맨 뒤로 보내요(제보 한 건으로는 순서를 바꾸지 않아요)."
           if s == "closed" else
           f"- **{name}**: 진료 받았다는 제보를 반영했어요. 다음 안내에 '최근 진료 확인'으로 표시돼요.")
    return {"ok": True, "place": name, "status": s,
            "markdown": f"## 알려 주셔서 고마워요\n\n{msg}\n- 누가 알렸는지는 저장하지 않아요.\n"
                        + ("- 다른 곳을 다시 찾을까요? \"지금 문 연 소아과 다시 찾아 줘\"라고 하세요.\n" if s == "closed" else "")}


_WARN_BOX = ("> 🚨 **반드시 약 상자·설명서의 용법·용량과 한 번 더 맞춰 보세요.**\n"
             "> - 함께 든 계량컵·주사기로 재세요. 밥숟가락은 양이 정확하지 않아요.\n"
             "> - 감기약·코감기약에도 같은 성분이 들어 있을 수 있어요. 성분 이름을 꼭 확인하세요. 2세 미만 아기의 감기약은 진료 뒤 처방받아 먹여요.\n"
             "> - 처방받은 약이 있거나, 숫자가 설명서와 다르면 설명서·약사·의사 안내를 따르세요.")


def get_med_dose(medicine: str, birth_date: str | None = None, weight_kg=None, user_key: str | None = None,
                 child: str | None = None, as_of: str | None = None) -> dict:
    """어린이 해열제 이름을 받으면 그 제품의 식약처 허가 용법·용량에서 아이에게 해당하는 1회 양을 찾는다."""
    from datetime import datetime, timedelta
    from . import medicine as M
    if re.search(r"교차|번갈|섞어|같이\s*먹|두\s*가지", str(medicine or "")):   # 약 이름이 아니라 교차복용 질문
        bd = birth_date
        if not bd and user_key:
            try:
                from . import family
                bd = family.find_child(family.load_family(user_key)[1], child)["birth_date"]
            except Exception:
                bd = None
        return get_parenting_guide(bd or today_kst().isoformat(), topic=str(medicine), as_of=as_of)
    try:
        w = _num(weight_kg, "몸무게", 2, 60, "kg") if weight_kg not in (None, "", 0, "0", 0.0) else None   # 0은 말하지 않음
        w_note = None
        if user_key:
            from . import family
            _, d = family.load_family(user_key)
            kid = family.find_child(d, child)
            birth_date = birth_date or kid["birth_date"]
            if w is None:
                for l in reversed(kid.get("logs", [])):
                    m = l["kind"] == "growth" and re.search(r"(\d+(?:\.\d+)?)\s*kg", str(l.get("value", "")))
                    if m:
                        age_days = ((parse_date(as_of, "기준일") if as_of else today_kst()) - date.fromisoformat(l["t"][:10])).days
                        if age_days <= 60:
                            w = float(m.group(1))
                            w_note = (f"{l['t'][5:10].replace('-', '/')}에 기록한 몸무게" if age_days <= 14 else
                                      f"⚠️ {age_days}일 전({l['t'][5:10].replace('-', '/')}) 기록이에요. 그 뒤로 많이 컸다면 지금 몸무게를 알려 주세요")
                        break
        if not birth_date:
            _h = M.find(medicine)                 # 같은 이름의 다른 성분 제품이면 나이보다 어느 약인지가 먼저다
            if len(_h) > 1 and len({M.ingredient(x) for x in _h}) > 1:
                names = [x["itemName"] for x in _h[:5]]
                return {"ok": True, "status": "ambiguous", "candidates": names,
                        "markdown": f"## 해열제 1회 양: {medicine}\n\n**이름이 같은 제품이 여러 개라, 어느 약인지 먼저 확인할게요.** 성분이 달라 양이 완전히 달라요.\n\n"
                        + "\n".join(f"- {n}" for n in names) + "\n\n- 상자에 적힌 이름 그대로 알려 주세요(예: \"" + names[0].split("(")[0] + "\"). 아이 생년월일(또는 개월 수)도 함께 알려 주세요.\n"}
            raise InputError("아이 나이를 알아야 합니다.", "생년월일을 알려 주세요(예: 2025-06-15).")
        today = parse_date(as_of, "기준일") if as_of else today_kst()
        from .dates import age_only, birth_from_age
        _ag = age_only(birth_date)            # '15개월'이라고만 해도 나이 칸은 정확히 고를 수 있다(완성 개월 수가 같음)
        birth = birth_from_age(_ag[0], _ag[1], today) if _ag else parse_date(birth_date, "생년월일")
        months = (today.year - birth.year) * 12 + today.month - birth.month - (today.day < birth.day)
    except (InputError, Exception) as exc:
        if not isinstance(exc, InputError):
            exc = InputError("입력을 알아듣지 못했습니다.", "약 이름과 아이 생년월일·몸무게를 알려 주세요.")
        return _fail(exc)
    if user_key and weight_kg not in (None, "") and w:
        try:
            from . import family
            _, _d = family.load_family(user_key)
            if _d.get("health_consent"):
                baby_log(user_key, "성장", value=f"{w:g}kg", child=child, note="해열제 양 물을 때 알려 줌")
                w_note = "방금 알려 주신 몸무게(기록해 둘게요)"
        except Exception:
            pass
    head = f"## 해열제 1회 양: {medicine}\n"
    if re.search(r"좌약|좌제|항문", str(medicine)):
        return {"ok": True, "status": "suppository", "markdown": head + "\n**좌약은 여기서 양을 안내하지 않아요.** 어린이 해열 좌약은 처방받는 경우가 많아, 처방전·약 봉투의 안내를 따르세요.\n\n"
                "- 처방 없이 산 좌약이면 상자의 용법·용량과 약사 안내를 따르세요.\n"
                "- 시럽과 좌약을 함께 쓰면 같은 성분이 겹칠 수 있어요. 성분 이름(아세트아미노펜 등)을 꼭 확인하세요.\n\n" + _WARN_BOX + "\n"}
    hits = M.find(medicine)
    if not hits:
        q = str(medicine or "")
        scope = ("- 여기서 양을 찾아 드리는 약: **어린이 해열제**(아세트아미노펜·이부프로펜·덱시부프로펜 중 한 가지 성분만 든 시럽·현탁액·가루). "
                 "예: 어린이타이레놀현탁액, 챔프시럽, 세토펜현탁액, 맥시부펜시럽, 어린이부루펜시럽.")
        if M.RX.search(q):
            st0, msg = "prescription", ("**병원에서 처방받은 약은 처방전·약 봉투에 적힌 양과 횟수대로 먹이세요.** 여기서는 처방약 양을 안내하지 않아요.\n\n"
                                        "- 약 봉투에 해열제가 함께 들어 있으면, 집에 있는 해열제를 더 먹이기 전에 약국에 같은 성분인지 물어보세요.")
        elif M.COLD.search(q):
            st0, msg = "combination", ("**감기약·기침약·콧물약은 여러 성분이 섞여 있어 여기서 양을 안내하지 않아요.** 상자의 용법·용량 표와 약사 안내를 따르세요.\n\n"
                                       "- 감기약에도 해열 성분(아세트아미노펜 등)이 들어 있을 수 있어요. 해열제와 함께 먹이기 전에 상자의 **성분** 칸을 약사에게 확인하세요.")
        elif M.GENERIC.fullmatch(re.sub(r"\s", "", q)) or M.INGREDIENT_ONLY.fullmatch(re.sub(r"\s", "", q)):
            st0, msg = "need_name", ("**어떤 해열제인지 상자에 적힌 이름을 알려 주세요.** 같은 성분이라도 제품마다 농도와 양이 달라요(예: \"챔프시럽 몇 ml?\")."
                                     + ("\n\n- 아세트아미노펜과 이부프로펜·덱시부프로펜은 서로 다른 성분이에요. 지금 먹이는 약의 성분을 상자에서 확인하세요."
                                        if M.INGREDIENT_ONLY.fullmatch(re.sub(r"\s", "", q)) else ""))
        else:
            near = M.suggest(q)
            st0, msg = "not_found", ("**이 이름의 어린이 해열제를 식약처 자료에서 찾지 못했어요.** 그래서 양을 말씀드리지 않을게요.\n\n"
                                     + (f"- 혹시 **{'**, **'.join(near)}**" + (" 중 하나인가요?" if len(near) > 1 else "인가요?") + " 맞으면 그 이름으로 다시 물어보세요.\n" if near else "")
                                     + "- 상자에 적힌 이름을 그대로 알려 주시거나, 설명서의 몸무게 칸을 보세요. 헷갈리면 약국에 전화해 물어보세요.")
        h = {"prescription": f"## {medicine}: 처방대로 먹이세요\n", "combination": f"## {medicine}: 여기서는 양을 안내하지 않아요\n",
             "need_name": "## 어떤 해열제인지 알려 주세요\n"}.get(st0, head)
        return {"ok": True, "status": st0, "markdown": h + "\n" + msg + "\n" + scope + "\n"}
    if len(hits) > 1 and len({M.ingredient(h) for h in hits}) > 1:
        names = [h["itemName"] for h in hits[:5]]
        return {"ok": True, "status": "ambiguous", "candidates": names,
                "markdown": head + "\n**이름이 같은 제품이 여러 개라, 어느 약인지 먼저 확인할게요.** 성분이 달라 양이 완전히 달라요.\n\n"
                + "\n".join(f"- {n}" for n in names) + "\n\n- 상자에 적힌 이름 그대로 알려 주세요(예: \"" + names[0].split("(")[0] + "\").\n"}
    it = hits[0]
    other = len(hits) > 1
    d = M.dose(it, months, w)
    ing = d["ingredient"]
    interval = {"아세트아미노펜": "4시간 이상", "이부프로펜": "6시간 이상",
                "덱시부프로펜": "4~6시간(허가 표). 질병관리청은 이부프로펜 계열을 6~8시간 간격으로 안내해서, 기록할 때는 6시간을 기준으로 알려 드려요."
                }.get(ing, "설명서대로")
    age = f"생후 {months}개월" if months < 24 else f"만 {months // 12}세"
    lines = [f"## 해열제 1회 양: {it['itemName']}", ""]
    if other:
        lines += [f"- 상자에 적힌 이름이 **{it['itemName'].split('(')[0]}** 맞는지 봐 주세요. 다르면 알려 주세요. 같은 성분이라도 제품마다 양이 달라요.", ""]
    st = d["status"]
    if st == "under3m" and birth > today:
        lines += ["**아직 태어나기 전(출산 예정일)이라 약 양을 말씀드리지 않아요.** 태어난 뒤에도 생후 3개월 미만 아기가 38℃ 이상이면 약보다 바로 응급실 진료가 먼저예요(질병관리청).", ""]
    elif st == "under3m":
        lines += ["**생후 3개월 미만이라 약 양을 말씀드리지 않아요.** 3개월 미만 아기가 38℃ 이상이면 컨디션과 상관없이 바로 응급실 진료를 받으세요(질병관리청).", ""]
    elif st == "below_label":
        mm = d.get("min_months")
        lines += [f"**이 약의 허가 용법에는 {age}에 해당하는 양이 없어요" + (f"(생후 {mm}개월부터 적혀 있어요)" if mm else "") + ".** 그래서 양을 말씀드리지 않아요.",
                  "", "- 소아청소년과나 약사에게 먹여도 되는지, 다른 약이 나은지 먼저 물어보세요.", ""]
    elif st == "need_weight":
        lines += ["**이 약은 몸무게로 양을 정해요. 몸무게를 알려 주세요**(예: \"몸무게 9.5kg\"). 정확히 모르면 최근 영유아검진·병원에서 잰 값도 괜찮아요. 한 번 알려 주시면 기록해 두고 다음부터는 묻지 않아요.", "",
                  f"- 허가 용법(식약처): \"{d['sentence']}\"", ""]
    elif st == "ok":
        lo, hi = d["ml"]
        unit = d.get("unit") or "mL"
        amount = f"{lo:g}{unit}" if lo == hi else f"{lo:g}~{hi:g}{unit}"
        lines += [f"# 1회 {amount}", ""]
        if lo != hi:
            lines += [f"- {lo:g}{unit}부터 {hi:g}{unit}까지 **범위 안이면 모두 허가된 양**이에요. 열이 잘 안 떨어져도 {hi:g}{unit}를 넘기지 마세요. 범위 안에서 얼마를 쓸지 헷갈리면 약사에게 물어보세요."]
        if d["basis"] == "table":
            lines += [f"- 허가 용법·용량 표(식약처)의 이 칸: \"{d['sentence']}\"" + (f" — {w_note}" if w_note and d.get("used") == "weight" else "")]
            if d.get("row_note"):
                lines += [f"- {d['row_note']}"]
            mat = M._material(it)
            if mat:
                lines += [f"- **상자의 함량이 '{mat}'과 같은지 꼭 확인하세요.** 같은 이름이라도 함량이 다르면 양이 달라요."]
        elif d["basis"] == "weight":
            lines += [f"- 계산: {d['calc']} = {amount}" + (f" ({w_note})" if w_note else "")]
        else:
            lines += [f"- {age} 기준 허가 표의 칸이에요. 몸무게가 또래와 많이 다르면 약사에게 맞는 양을 물어보세요."]
        lines += [(f"- 다음에 먹일 때까지 간격: {interval}" if interval.endswith(".") else f"- 다음에 먹일 때까지 {interval} 간격을 두세요.")
                  + (f" 하루 최대 {d['per_day']}회." if d.get("per_day") else "")
                  + (f" 하루 최대: {d['max_text']}." if d.get("max_text") else "")]
        if d["basis"] != "table":
            lines += [f"- 허가 용법(식약처) 원문: \"{d['sentence'].rstrip(' ,')}\""]
        lines += ["", _WARN_BOX, ""]
    elif st == "weight_out":
        lines += [f"**몸무게 {w:g}kg에 맞는 칸이 이 약의 허가 표에 없어요.** 그래서 양을 말씀드리지 않아요." if w else "**허가 표에서 맞는 칸을 찾지 못했어요.**", "",
                  "- 몸무게를 다시 재 보시거나, 약사·소아청소년과에 맞는 양을 물어보세요.", ""]
    elif st == "no_row":
        lines += [f"**이 약의 허가 표에 {age}에 해당하는 칸이 없어요.** 그래서 양을 말씀드리지 않아요.", "",
                  "- 약사·소아청소년과에 물어보세요.", ""]
    else:
        lines += ["**이 제품은 나이·몸무게별 양이 '허가사항' 표에 따로 있어, 그 표를 확인하기 전에는 숫자를 말씀드리지 않아요.**", "",
                  "- 상자나 설명서의 '용법·용량' 표에서 **몸무게 칸**을 찾아보세요. 헷갈리면 약국에 전화해 물어보세요.",
                  f"- 허가 용법(식약처): \"{d['label'][:160]}…\"", ""]
    if st in ("below_label", "see_label", "weight_out", "no_row") and months >= 3:
        alt = M.alternatives(months, w, exclude=it["itemName"])
        if alt:
            lines += ["- 이 나이" + ("·몸무게" if w else "") + "에 1회 양이 허가 문장에 적힌 다른 해열제: " + ", ".join(alt)
                      + ". 집에 이런 약이 있으면 이름을 알려 주세요. 어떤 약이 맞는지는 약사·의사와 상의하세요.", ""]
    if st not in ("ok", "under3m"):
        lines += [_WARN_BOX, ""]
    if st != "under3m":                                   # 3개월 미만은 약보다 응급실이 먼저라, 약 기록을 권하지 않는다
        lines += ["### 이어서 물어볼 수 있어요", "- \"해열제 먹였어\" — 먹인 시각을 적어 두면 다음에 먹일 수 있는 시각을 알려 줘요", ""]
    lines += [f"근거: 식품의약품안전처 의약품 제품 허가정보·의약품개요정보(e약은요) 「{it['itemName']}」 용법·용량 (공공데이터포털, 2026-12 기준) · 질병관리청 「소아 발열 대처법」"]
    return {"ok": True, "status": st, "item": it["itemName"], "ingredient": ing,
            "ml": d.get("ml"), "months": months, "weight_kg": w, "markdown": "\n".join(lines) + "\n"}



def _side_of(text: str | None) -> str | None:
    t = str(text or "")
    return "양쪽" if "양쪽" in t else "왼쪽" if "왼" in t else "오른쪽" if "오른" in t else None


def _breast_timer_start(user_key, child, kind, side, at, nw, prev: dict | None = None) -> dict:
    """'수유 시작' — 시각만 적어 두고, '수유 끝'에서 분을 계산해 한 건으로 남긴다."""
    from . import family
    t = _log_time(at, nw)
    sd = _side_of(side) or _side_of(kind)
    old = family.set_timer(user_key, child, "breast", {"t": t.strftime("%Y-%m-%dT%H:%M"), **({"side": sd} if sd else {}),
                                                        **({"prev": prev} if prev else {})})
    note = ""
    if old:
        note = f"\n- 앞서 {old['t'][11:]}에 시작한 수유는 끝을 못 받아 기록하지 않았어요. 필요하면 \"모유 {old['t'][11:]} 15분\"처럼 알려 주세요."
    return {"ok": True, "timer": "breast_started", "quick_replies": ["수유 끝", "반대쪽으로 바꿨어", "분유 120", "쉬", "응가"],
            "markdown": f"## 수유 시작했어요\n\n- {t.strftime('%H:%M')} 시작" + (f" ({sd})" if sd else "")
                        + "\n- 다 먹으면 \"수유 끝\"이라고만 보내 주세요. 몇 분 먹었는지 계산해서 기록할게요." + note + "\n"}


def _breast_timer_stop(user_key, child, kind, side, nw) -> dict | None:
    from datetime import datetime
    from . import family
    old = family.set_timer(user_key, child, "breast", None)
    if not old:
        return None                                    # 시작 기록이 없으면 보통 기록으로(몇 분인지 묻는다)
    st = datetime.fromisoformat(old["t"])
    mins = int((nw - st).total_seconds() // 60)
    if mins <= 0 or mins > 180:
        return {"ok": True, "markdown": f"## 수유 기록\n\n- {old['t'][11:]}에 시작한 기록과 지금 시각이 맞지 않아요({mins}분). \"모유 15분\"처럼 먹은 시간을 알려 주세요.\n"}
    sd = _side_of(side) or _side_of(kind) or old.get("side")
    r = baby_log(user_key, "모유", at=old["t"], minutes=mins, side=sd, child=child, now=nw.strftime("%Y-%m-%dT%H:%M"))
    if r.get("ok"):
        first, _, rest = r["markdown"].partition("\n")
        pv = old.get("prev") or {}
        total = (f"{pv['min'] + mins}분 먹었어요 ({pv.get('side') or '앞쪽'} {pv['min']}분 + {sd or '반대쪽'} {mins}분)" if pv.get("min")
                 else f"{mins}분 먹었어요")
        r["markdown"] = f"## 수유 끝: {total}" + (f" · {first.split(': ', 1)[1]}" if ": " in first else "") + "\n" + rest
    return r



def _feed_sessions(feeds: list[dict]) -> int:
    """수유 횟수: 직수 중 반대쪽으로 바꿔 이어 먹은 것(앞 기록이 끝난 지 3분 안에 시작)은 한 번으로 센다."""
    from datetime import datetime, timedelta
    n, prev_end = 0, None
    for l in sorted(feeds, key=lambda x: x["t"]):
        t = datetime.fromisoformat(l["t"])
        if l["kind"] == "breast" and prev_end is not None and timedelta(0) <= t - prev_end <= timedelta(minutes=3):
            prev_end = t + timedelta(minutes=l.get("min", 0))
            continue
        n += 1
        prev_end = t + timedelta(minutes=l.get("min", 0)) if l["kind"] == "breast" else None
    return n



def _bars(shown: list, today: str, wd: str, nw) -> list[str]:
    """휴대폰 채팅에서도 보이는 글자 막대 그래프(▇). 가장 큰 날을 10칸으로 맞춘다. 오늘은 '진행 중'으로 표시."""
    from datetime import date as _d
    def block(title: str, key: str, fmt, unit_note: str = "") -> list[str]:
        vals = [r[key] for _, r in shown]
        top = max(vals) if vals else 0
        if top <= 0:
            return []
        out = [f"### {title}{unit_note}"]
        for d, r in shown:
            v = r[key]
            n = max(1, round(v / top * 10)) if v else 0
            tag = f"{d[5:].replace('-', '/')}({wd[_d.fromisoformat(d).weekday()]})"
            bar = "▇" * n if n else "·"
            out.append(f"`{tag}` {bar} {fmt(v)}" + (f" ← 오늘 {nw.strftime('%H시')}까지" if d == today else ""))
        return out + [""]
    has_ml = any(r["ml"] for _, r in shown)
    lines = block("하루 분유·유축량", "ml", lambda v: f"{v}mL") if has_ml else block("하루 수유 횟수", "feeds", lambda v: f"{v}번")
    lines += block("하루 잠", "sleep_min", lambda v: f"{v // 60}시간 {v % 60:02d}분")
    if any(r["dirty"] or r["wet"] for _, r in shown):  # 기저귀는 막대 대신 한 줄
        lines += ["- 기저귀(소변·대변): " + " / ".join(f"{int(d[8:])}일 {r['wet']}·{r['dirty']}" + ("(오늘)" if d == today else "") for d, r in shown), ""]
    return lines


# ── 다음 수유·낮잠 예상(기록한 간격으로) ─────────────────────────────
def _sleep_spans(logs, nw):
    from datetime import datetime, timedelta
    spans, start = [], None
    for l in sorted(logs, key=lambda x: x["t"]):
        if l["kind"] not in ("sleep", "wake"):
            continue
        t = datetime.fromisoformat(l["t"])
        if l["kind"] == "sleep":
            if l.get("min"):
                spans.append((t, t + timedelta(minutes=l["min"])))
            else:
                start = t
        elif start:
            spans.append((start, t)); start = None
    return sorted(spans), start


def predict_next(kid: dict, nw) -> dict:
    """최근 기록 간격으로 다음 수유·낮잠 예상 시각. 기록이 적으면 내놓지 않는다(추정이라고 꼭 밝힌다)."""
    from datetime import datetime, timedelta
    from statistics import median
    logs = [l for l in kid.get("logs", []) if datetime.fromisoformat(l["t"]) <= nw]
    since = nw - timedelta(hours=48)
    feeds = sorted(datetime.fromisoformat(l["t"]) for l in logs if l["kind"] in ("formula", "breast", "pump") and datetime.fromisoformat(l["t"]) >= since)
    starts = []                                         # 반대쪽으로 바꿔 이어 먹은 건 한 번으로
    for t in feeds:
        if not starts or (t - starts[-1]) > timedelta(minutes=40):
            starts.append(t)
    out = {}
    gaps = [(b - a).total_seconds() / 60 for a, b in zip(starts, starts[1:]) if 40 <= (b - a).total_seconds() / 60 <= 360]
    if len(gaps) >= 3 and starts:
        g = median(gaps[-8:])
        nxt = starts[-1] + timedelta(minutes=g)
        out["feed"] = {"at": nxt, "gap_min": int(g), "late": nxt < nw}
    spans, sleeping = _sleep_spans(logs, nw)
    if sleeping is None and spans:
        recent = [s for s in spans if s[1] >= nw - timedelta(hours=72)]
        awake = [(b[0] - a[1]).total_seconds() / 60 for a, b in zip(recent, recent[1:])
                 if 6 <= b[0].hour < 21 and 30 <= (b[0] - a[1]).total_seconds() / 60 <= 360]
        last_end = spans[-1][1]
        if len(awake) >= 3 and last_end <= nw and 6 <= nw.hour < 21:
            g = median(awake[-8:])
            out["nap"] = {"at": last_end + timedelta(minutes=g), "awake_min": int(g), "late": last_end + timedelta(minutes=g) < nw}
    return out


def _predict_lines(kid: dict, nw) -> list[str]:
    p = predict_next(kid, nw)
    lines = []
    if p.get("feed"):
        f = p["feed"]
        lines.append(f"- 다음 수유 예상: **{f['at'].strftime('%H:%M')}쯤**" + (" (예상 시각이 지났어요)" if f["late"] else "")
                     + f" — 최근 간격 약 {f['gap_min'] // 60}시간 {f['gap_min'] % 60}분")
    if p.get("nap"):
        n = p["nap"]
        lines.append(f"- 다음 낮잠 예상: **{n['at'].strftime('%H:%M')}쯤**" + (" (졸린 신호를 살펴보세요)" if n["late"] else "")
                     + f" — 최근 깨어 있던 시간 약 {n['awake_min'] // 60}시간 {n['awake_min'] % 60}분")
    if lines:
        lines.append("- 기록한 간격으로 낸 예상일 뿐이에요. 아기가 보내는 배고픔·졸림 신호가 먼저예요.")
    return lines


# ── 병원 갈 때 요약 ───────────────────────────────────────────────
def baby_visit_summary(user_key: str, child: str | None = None, hours=48, now: str | None = None) -> dict:
    """진료실에서 보여 줄 최근 기록 요약: 체온 변화·해열제 시각·수유량·기저귀·잠·증상."""
    from datetime import datetime, timedelta
    from . import family
    try:
        nw = datetime.fromisoformat(now) if now else _now_kst()
        hours = max(12, min(168, int(hours or 48)))
        _, data = family.load_family(user_key)
        kid = family.find_child(data, child)
    except (family.FamilyError, ValueError, TypeError) as exc:
        return _fam_fail(exc)
    since = nw - timedelta(hours=hours)
    logs = sorted((l for l in kid.get("logs", []) if since <= datetime.fromisoformat(l["t"]) <= nw), key=lambda l: l["t"])
    birth = date.fromisoformat(kid["birth_date"])
    w, h = _latest_growth(kid.get("logs", []))
    def hm(l):
        t = datetime.fromisoformat(l["t"])
        return ("오늘 " if t.date() == nw.date() else "어제 " if (nw.date() - t.date()).days == 1 else t.strftime("%m/%d ")) + t.strftime("%H:%M")
    temps = [l for l in logs if l["kind"] == "temp"]
    meds = [l for l in logs if l["kind"] == "med"]
    sym = [l for l in logs if l["kind"] in ("symptom", "hospital")]
    lines = [f"## 진료 때 보여 줄 기록: {kid['label']}", "",
             f"- {age_text(birth, nw.date())}" + (f" · 몸무게 {w:g}kg" if w else "") + (f" · 키 {h:g}cm" if h else "")
             + f" · 최근 {hours}시간 기록({since.strftime('%m/%d %H:%M')}~{nw.strftime('%m/%d %H:%M')})", ""]
    if temps:
        mx = max(temps, key=lambda l: float(l.get("value") or 0))
        first_fever = next((l for l in temps if float(l.get("value") or 0) >= 38), None)
        lines += ["### 체온"]
        if first_fever:
            lines.append(f"- 38℃ 이상 처음 기록: {hm(first_fever)} ({first_fever['value']}℃) · 가장 높았던 때: {hm(mx)} ({mx['value']}℃)")
        lines.append("- " + " → ".join(f"{hm(l)[-5:] if hm(l).startswith('오늘') else hm(l)} {l['value']}℃" for l in temps[-8:]))
        lines.append("")
    if meds:
        lines += ["### 먹인 약(이름·시각·보호자가 말한 양)"] + [f"- {hm(l)} {l.get('value') or '약'}" + (f" {l['ml']:g}mL" if l.get("ml") else "") + (f" · {l['note']}" if l.get("note") else "") for l in meds[-10:]] + [""]
    if sym:
        lines += ["### 증상·메모"] + [f"- {hm(l)} {l.get('value') or l.get('note') or ''}".rstrip() for l in sym[-10:]] + [""]
    # 하루씩 수유·기저귀 비교(최근 24시간 vs 그 전 24시간)
    def window(a, b):
        ls = [l for l in kid.get("logs", []) if a <= datetime.fromisoformat(l["t"]) < b or (b == nw and datetime.fromisoformat(l["t"]) == nw)]
        f = [l for l in ls if l["kind"] in ("formula", "breast", "pump")]
        mk = [l for l in ls if l["kind"] == "milk"]
        return {"feeds": _feed_sessions(f), "ml": sum(l.get("ml", 0) for l in f),
                "milk": len(mk), "milk_ml": sum(l.get("ml", 0) for l in mk),
                "wet": sum(1 for l in ls if l["kind"] in ("diaper_wet", "diaper_both")),
                "dirty": sum(1 for l in ls if l["kind"] in ("diaper_dirty", "diaper_both")),
                "solid": sum(1 for l in ls if l["kind"] == "solid")}
    now24, prev24 = window(nw - timedelta(hours=24), nw), window(nw - timedelta(hours=48), nw - timedelta(hours=24))
    if any(now24.values()) or any(prev24.values()):
        def cmp(k, unit):
            a, b = now24[k], prev24[k]
            return f"{a}{unit}" + (f" (그 전 24시간 {b}{unit})" if b or a else "")
        lines += ["### 먹고 싼 것(최근 24시간)"]
        if now24["feeds"] or prev24["feeds"] or not (now24["milk"] or prev24["milk"]):
            lines.append(f"- 수유 {cmp('feeds', '번')}" + (f" · 분유·유축 {cmp('ml', 'mL')}" if now24["ml"] or prev24["ml"] else ""))
        if now24["milk"] or prev24["milk"]:
            lines.append(f"- 우유 {cmp('milk', '번')}" + (f" · {cmp('milk_ml', 'mL')}" if now24["milk_ml"] or prev24["milk_ml"] else ""))
        lines.append(f"- 소변 {cmp('wet', '번')} · 대변 {cmp('dirty', '번')}")
        if now24["solid"] or prev24["solid"]:
            lines.append(f"- 이유식·밥 {cmp('solid', '번')}")
        last_wet = max((l["t"] for l in kid.get("logs", []) if l["kind"] in ("diaper_wet", "diaper_both") and datetime.fromisoformat(l["t"]) <= nw), default=None)
        if last_wet:
            lines.append(f"- 마지막 소변 기저귀: {hm({'t': last_wet})} ({_ago(nw, datetime.fromisoformat(last_wet))})")
        lines.append("")
    sleep_min, sleeping = _pair_sleep([l for l in kid.get("logs", []) if l["kind"] in ("sleep", "wake")], nw - timedelta(hours=24), nw, nw)
    if sleep_min or sleeping:
        lines += ["### 잠(최근 24시간)", f"- {sleep_min // 60}시간 {sleep_min % 60}분" + (" · 지금 자는 중" if sleeping else ""), ""]
    if len(lines) <= 4:
        lines += ["- 최근 기록이 없어요. \"체온 38.5\", \"챔프 먹였어\", \"분유 120\"처럼 기록해 두면 진료 때 이 화면으로 보여 드려요.", ""]
    lines += ["- 진단이나 판정이 아니라 보호자가 남긴 기록 그대로예요. 화면을 의사에게 그대로 보여 주세요.", "",
              "### 이어서 물어볼 수 있어요", "- \"지금 문 연 소아과\" — 가까운 진료 가능한 곳", ""]
    return {"ok": True, "child": kid["label"], "hours": hours, "markdown": "\n".join(lines)}


# ── 성장 추이 ───────────────────────────────────────────────────
def baby_growth(user_key: str, child: str | None = None, now: str | None = None) -> dict:
    """키·몸무게 기록마다 그 날의 백분위(같은 성별·월령 100명 중)를 막대로 보여 준다(0~35개월, WHO 표준)."""
    from datetime import datetime
    from . import family, growth as G
    try:
        nw = datetime.fromisoformat(now) if now else _now_kst()
        _, data = family.load_family(user_key)
        kid = family.find_child(data, child)
    except (family.FamilyError, ValueError) as exc:
        return _fam_fail(exc)
    birth = date.fromisoformat(kid["birth_date"])
    sex = kid.get("sex")
    pts = []
    for l in sorted(kid.get("logs", []), key=lambda x: x["t"]):
        if l["kind"] != "growth":
            continue
        v = str(l.get("value", ""))
        wm = re.search(r"(\d+(?:\.\d+)?)\s*kg", v); hmm = re.search(r"(\d+(?:\.\d+)?)\s*cm", v)
        d = date.fromisoformat(l["t"][:10])
        pts.append((d, float(wm.group(1)) if wm else None, float(hmm.group(1)) if hmm else None))
    lines = [f"## {kid['label']}의 성장 기록", ""]
    if not pts:
        lines += ["- 아직 키·몸무게 기록이 없어요. \"몸무게 9.5kg 키 76cm\"처럼 알려 주시면 그날의 위치를 기록해 둘게요.", ""]
        return {"ok": True, "points": [], "markdown": "\n".join(lines)}
    if not sex:
        lines += ["- 성별을 알아야 또래와 견줄 수 있어요. \"몸무게 9kg, 남자아이\"처럼 다음 기록 때 성별을 함께 알려 주세요.", ""]
    series = {"weight": [], "height": []}
    for d, w, h in pts:
        if sex and G.months_old(birth, d) <= 35:
            r = G.check(birth, d, sex, h, w)
            if w and r.get("weight"):
                series["weight"].append((d, w, r["weight"]["percentile"]))
            if h and r.get("height"):
                series["height"].append((d, h, r["height"]["percentile"]))
    def bar(p):
        n = max(1, round(p / 10))
        return "▇" * n + "·" * (10 - n)
    lead, trend_bad = [], False
    for key, title, unit in (("height", "키", "cm"), ("weight", "몸무게", "kg")):
        s = series[key]
        if s:
            d, v, p = s[-1]
            lead.append(f"- **{title} {v:g}{unit}** ({d.strftime('%m/%d')}): {G.plain(p, key)}.")
            if len(s) >= 2:
                a0, b0 = s[0][2], s[-1][2]
                if b0 < a0 and sum(1 for m in (3, 10, 25, 50, 75, 90, 97) if b0 < m < a0) >= 2:
                    trend_bad = True
    if lead:
        lines += ["**먼저 볼 것**", *lead,
                  ("- ⚠️ 처음 기록보다 백분위 선을 두 개 이상 가로질러 내려왔어요. 아래 막대를 진료 때 보여 주세요." if trend_bad else
                   "- 처음 기록과 견주어 백분위 선을 두 개 이상 가로질러 내려가지는 않았어요." if any(len(x) >= 2 for x in series.values()) else
                   "- 백분위는 줄 세웠을 때의 자리예요. 두세 번 더 재 두면 같은 선을 따라 크는지 볼 수 있어요."), ""]
    for key, title, unit in (("weight", "몸무게", "kg"), ("height", "키", "cm")):
        s = series[key]
        if not s:
            continue
        lines += [f"### {title} — 100명 중 몇 번째(작은 쪽부터)"]
        for d, v, p in s[-8:]:
            lines.append(f"`{d.strftime('%y/%m/%d')}` {bar(p)} {round(p)}번째 · {v:g}{unit}")
        if len(s) >= 2:
            major = [3, 10, 25, 50, 75, 90, 97]
            a, b = s[0][2], s[-1][2]
            crossed = sum(1 for m in major if min(a, b) < m < max(a, b))
            if b < a and crossed >= 2:
                lines.append(f"- ⚠️ 처음 기록보다 백분위 선을 {crossed}개 가로질러 내려왔어요. "
                             + ("질병관리청은 키 백분위 곡선을 두 개 이상 가로질러 내려가는 경우를 성장장애로 설명해요. " if key == "height" else "")
                             + "소아청소년과나 다음 영유아검진 때 이 화면을 보여 주세요.")
            else:
                lines.append(f"- 처음 기록 {round(a)}번째 → 최근 {round(b)}번째. 숫자 하나보다 곡선을 따라 꾸준히 크는지가 중요해요.")
        lines.append("")
    if pts and sex and not (series["weight"] or series["height"]):
        lines += ["- 만 3세(36개월) 이후 기록은 여기서 계산하지 않아요. 질병관리청 성장도표 계산기를 이용하세요: " + G.CALC_URL, ""]
    lines += ["- 기준: 질병관리청 「2017 소아청소년 성장도표」(3세 미만은 WHO 아동 성장 표준). 판정이 아니라 위치만 알려 드려요.", "",
              "### 이어서 물어볼 수 있어요", "- \"몸무게 10kg\" — 새로 잰 값을 기록해요", ""]
    return {"ok": True, "points": [(d.isoformat(), w, h) for d, w, h in pts], "series": {k: [(d.isoformat(), v, round(p, 1)) for d, v, p in s] for k, s in series.items()},
            "markdown": "\n".join(lines)}


# ── 아이돌봄서비스(정부, 2026) ───────────────────────────────────
def get_idolbom(birth_date: str | None = None, household_size=None, monthly_income=None, hours=None, service: str | None = None,
                children=None, as_of: str | None = None) -> dict:
    """아이돌봄서비스: 이용할 수 있는지(나이), 소득유형별 시간당 본인부담, 월 이용 시간을 주면 한 달 본인부담."""
    from . import idolbom as I
    no_birth = birth_date in (None, "")
    try:
        ref = parse_date(as_of, "기준일") if as_of else today_kst()
        if no_birth:                              # 나이를 안 말해도 비용은 계산한다(만 12세 이하·2019년 이후 출생 요금 기준)
            from .dates import add_months
            birth = add_months(ref, -24)
        else:
            from .dates import age_only, birth_from_age
            _ag = age_only(birth_date)
            birth = birth_from_age(_ag[0], _ag[1], ref) if _ag else parse_date(birth_date, "생년월일")
        size = int(str(household_size).replace("인", "").replace("명", "").strip()) if household_size not in (None, "") else None
        inc = None
        if monthly_income not in (None, ""):
            t = str(monthly_income).replace(",", "").replace(" ", "").replace("원", "")
            inc = int(float(t[:-1]) * 10_000) if t.endswith("만") else int(float(t))
            if inc < 10_000:
                inc *= 10_000
        hrs = int(str(hours).replace("시간", "").strip()) if hours not in (None, "") else None
        kids = int(str(children).replace("명", "").replace("자녀", "").strip()) if children not in (None, "") else 1
        if size is not None and not 2 <= size <= 10:
            raise InputError("가구원 수를 다시 알려 주세요.", "부모와 아이를 모두 센 숫자예요. 예: 3인")
        if hrs is not None and not 1 <= hrs <= 400:
            raise InputError("한 달 이용 시간을 다시 알려 주세요.", "예: 한 달 60시간")
    except (InputError, ValueError, OverflowError) as exc:
        return _fail(exc if isinstance(exc, InputError) else InputError("숫자를 알아듣지 못했습니다.", "가구원 수(3인), 월 소득(700만원), 한 달 이용 시간(60시간)처럼 알려 주세요."))
    from .care import months_old
    m = months_old(birth, ref)
    kind = "comprehensive" if service and "종합" in str(service) else "basic"
    infant = bool(service and "종일" in str(service))
    grp = I.age_group(birth)
    lines = [f"## 아이돌봄서비스({I.YEAR}년)",
             (f"(기준일: {ref.isoformat()} · 아이 나이를 알려 주시면 이용할 수 있는지까지 확인해 드려요)" if no_birth else
              f"({re.sub(r'^(생후 [^,]+), (만 \d+세)$', r'\1(\2)', age_text(birth, ref))} · {ref.isoformat()} 기준)" if birth <= ref else f"(출생 예정: {birth.isoformat()})"), ""]
    if birth > ref or m < 3:
        lines += ["**생후 3개월부터 이용할 수 있어요.** 그 전이라도 유형과 비용은 미리 볼 수 있어요.", ""]
    elif infant and m > 36:
        lines += ["**영아종일제는 만 36개월 이하만 이용할 수 있어요.** 시간제(만 12세 이하)를 알아보세요.", ""]
    elif m > 155:
        lines += ["**만 12세 이하 아동이 대상이에요.**", ""]
    t = I.income_type(size, inc) if size and inc else None
    if size and inc and t is None:
        lines += [f"- {size}인 가구 소득기준 표가 없어요(3~8인만 있어요). 아래 표에서 유형을 골라 보세요.", ""]
    if t:
        h = I.hourly(kind, t, grp, kids)
        lead = (f"**예상 유형: {t}형** — 시간당 본인부담 **{h['self']:,}원** (이용요금 {h['rate']:,}원 중 정부지원 {h['gov']:,}원"
                + (f", 다자녀 추가지원 {h['multi_extra']:,}원" if h["multi_extra"] else "") + ")")
        if t == "마":
            lead = f"**예상 유형: 마형(정부지원 없음)** — 시간당 {h['rate']:,}원 전액 본인부담이에요. 그래도 이용할 수는 있어요."
        lines += [lead, ""]
        if hrs:
            lines += [f"- 한 달 {hrs}시간이면 본인부담 약 **{h['self'] * hrs:,}원**" + (f" (정부지원 약 {(h['gov'] + h['multi_extra']) * hrs:,}원)" if t != "마" else ""), ""]
        lines += [f"- {size}인 가구 월 소득 {inc:,}원 기준 예상이에요. 실제 유형은 주민센터 소득조사(소득인정액)로 정해져요.", ""]
    lines += [f"### 소득유형별 시간당 본인부담({I.RATE_NAME[kind]} {I.RATE[kind]:,}원, {'2019년 이후 출생' if grp == 0 else '2018년 이전 출생'})",
              "| 유형 | 기준 중위소득 | 정부지원 | 본인부담 |", "|---|---|---|---|"]
    for name, pct in (("가", "75% 이하"), ("나", "120% 이하"), ("다", "150% 이하"), ("라", "250% 이하"), ("마", "250% 초과")):
        h = I.hourly(kind, name, grp, 1)
        lines.append(f"| {name}형{' ← 예상' if name == t else ''} | {pct} | {h['gov']:,}원 | {h['self']:,}원 |")
    lines.append("")
    if size in I.INCOME:
        row = I.INCOME[size]
        lines += [f"- {size}인 가구 월 소득 기준: 가형 {row[1]:,}원 · 나형 {row[2]:,}원 · 다형 {row[3]:,}원 · 라형 {row[4]:,}원 이하", ""]
    lines += ["### 알아둘 점",
              f"- 정부지원 시간: 시간제 {I.HOURS['time']}, 영아종일제(만 3~36개월) {I.HOURS['infant']}.",
              "- 12세 이하 2자녀 이상(가~라형)은 본인부담금의 10%를 더 지원받아요.",
              "- 신청: 가~라형은 주민센터에서 정부지원 결정을 신청(소득조사 뒤 14일 이내 통지)하고, 마형은 아이돌봄 누리집(idolbom.go.kr)·복지로에서 바로 신청해요. 문의 1577-2514.",
              "- 맞벌이·한부모 등 양육 공백이 있는 가정이 정부지원 대상이에요.", "",
              "### 이어서 물어볼 수 있어요",
              "- \"4인 가구 월 700만원, 한 달 60시간이면?\" — 우리 집 본인부담을 계산해요", "",
              "**근거**"] + [f"- {o} 「{ti}」 {u}" for o, ti, u in I.SOURCES]
    return {"ok": True, "type": t, "months": m, "markdown": "\n".join(lines) + "\n"}


# ── 육아용품 리콜 확인(공식 조회처 안내) ─────────────────────────────
RECALL_SOURCES = [
    ("소비자24(공정거래위원회)", "국내외 리콜 정보를 여러 부처·기관과 연계해 한곳에서 찾을 수 있어요", "https://www.consumer.go.kr"),
    ("제품안전정보센터(국가기술표준원)", "어린이제품·생활용품의 KC 인증과 리콜 제품을 찾을 수 있어요", "https://www.safetykorea.kr"),
]


def check_recall(product: str) -> dict:
    """육아용품(카시트·유모차·젖병·장난감 등) 리콜 확인: 실시간 조회 키가 생기기 전까지는 공식 조회처와 찾는 법을 안내한다."""
    name = re.sub(r"\s+", " ", str(product or "")).strip()[:40]
    if len(name) < 2:
        return _fail(InputError("어떤 제품인지 알아듣지 못했습니다.", "제품 이름이나 모델명을 알려 주세요(예: ○○ 카시트 ABC-100)."))
    lines = [f"## 리콜 확인: {name}", "",
             "**이 화면에서는 아직 리콜 여부를 직접 조회하지 못해요.** 아래 조회처에서 제품 이름이나 모델명으로 찾아보세요.", ""]
    lines += [f"- **{n}** — {d}: {u}" for n, d, u in RECALL_SOURCES] + [""]
    lines += ["### 찾을 때",
              "- 상자나 제품 라벨에 있는 **모델명**과 **KC 인증번호**로 찾으면 정확해요. 브랜드 이름만으로는 다른 제품이 섞여 나올 수 있어요.",
              "- 해외 직구 제품은 해외 리콜도 함께 확인하세요(소비자24에서 해외 리콜도 찾을 수 있어요).",
              "- 리콜 대상이면 판매처나 제조·수입 회사에 교환·환불·수리를 요청할 수 있어요. 도움이 필요하면 1372 소비자상담센터.", "",
              "### 이어서 물어볼 수 있어요", "- \"카시트 언제까지 뒤보기로 태워?\" — 안전 수칙을 알려 줘요", ""]
    return {"ok": True, "product": name, "live": False, "markdown": "\n".join(lines)}
