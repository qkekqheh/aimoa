"""계산 결과를 사람이 읽을 글(마크다운)로 바꾼다.

에이전트는 이 글을 그대로 전달한다. 날짜와 문구를 도구가 만들기 때문에
같은 질문을 다시 해도 같은 답이 나온다.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from . import rules
from .dates import age_text
from .engine import ROTA_IDS, Item, flu_season_note, group_visits, rota_complete_by

RECENT_PAST_DAYS = 180     # '최근 끝난 항목'으로 자세히 보여 줄 범위
PROMOTE_PAST_DAYS = 730    # 최근 끝난 항목이 없을 때 꺼내 보일 수 있는 범위(그보다 오래된 것은 건수만 알린다)
FIRST_LINE_DEADLINE_DAYS = 90   # '먼저 챙길 일'에 올릴 수 있는 지원금 기한(이보다 먼 기한은 올리지 않는다)


# ─────────────────────────────────────────────────────────────
# 공통 조각
# ─────────────────────────────────────────────────────────────
def _status_text(g: dict, as_of: date) -> str:
    start, end, show_end = g["start"], g["end"], g.get("show_end", True)
    if g.get("items") and all(getattr(i, "waiting", "") for i in g["items"]):
        return g["items"][0].waiting                      # 앞 차수를 맞은 날로 정해진다

    if start and as_of < start:
        return f"D-{(start - as_of).days}"
    if end is None:
        return "지금 가능"
    if as_of <= end:
        if not show_end:
            return "지금 가능"
        left = (end - as_of).days
        return "오늘까지" if left == 0 else f"지금 · {left}일 남음"
    return "기간 지남" if show_end else "접종 여부 확인"


def _period_text(start: date | None, end: date | None, show_end: bool) -> str:
    if start is None:
        return "-"
    if end is None or not show_end:
        return f"{start.isoformat()}부터"
    if start == end:
        return start.isoformat()
    return f"{start.isoformat()} ~ {end.isoformat()}"


def _titles(items: list[Item]) -> str:
    return " · ".join(it.title for it in items)


def _header(birth: date, as_of: date, expected: bool) -> list[str]:
    if expected:
        return [f"- 출산 예정일: {birth.isoformat()} (기준일 {as_of.isoformat()}에서 {(birth - as_of).days}일 뒤)",
                "- 예정일 기준 예상 일정입니다. 태어난 뒤 실제 출생일로 다시 계산하세요."]
    return [f"- 생년월일: {birth.isoformat()}",
            f"- 기준일: {as_of.isoformat()} ({age_text(birth, as_of)})"]


def _birth_relative(g: dict, birth: date) -> str:
    """출산 예정일 보기에서 쓰는 상태 표현(태어난 날 기준)."""
    start, end, show_end = g["start"], g["end"], g.get("show_end", True)
    if start and birth < start:
        return f"출생 {(start - birth).days}일 뒤부터"
    if end is None or not show_end:
        return "출생 직후부터"
    return f"출생 {(end - birth).days}일 뒤까지"


def _unique(values: list[str]) -> list[str]:
    seen: list[str] = []
    for v in values:
        if v not in seen:
            seen.append(v)
    return seen


def _sources_block(source_ids: list[str]) -> list[str]:
    lines = ["**근거**"]
    for sid in _unique(source_ids):
        src = rules.SOURCES[sid]
        lines.append(f"- {src['title']} — {src['org']} ({src['url']})")
    return lines


def _done_title(title: str) -> str:
    """'DTaP 5차(추가)' → 'DTaP 5차(추가·맞음)', 'B형간염 1차' → 'B형간염 1차(맞음)'."""
    return title[:-1] + "·맞음)" if title.endswith(")") else title + "(맞음)"


def _flu_source(note: str) -> str:
    """절기 안내문에 맞는 근거 문서. 절기가 바뀌어도 rules.FLU_SEASONS만 고치면 된다."""
    return next(s["source"] for s in rules.FLU_SEASONS if s["text"] == note)


def _sources_line(source_ids: list[str]) -> str:
    return "근거: " + " · ".join(_unique([rules.SOURCES[sid]["short"] for sid in source_ids]))


def _follow_ups(keys: list[str]) -> list[str]:
    """답 끝의 '이어서 물어볼 수 있어요'. 모델이 다음 제안을 따로 지어내지 않게 도구가 만든다."""
    out = ["### 이어서 물어볼 수 있어요"]
    for key in keys:
        ask, what = rules.FOLLOW_UPS[key]
        out.append(f"- {ask} — {what}")
    return out + [""]


def _hepa_follow_up(items: list[Item], as_of: date, expected: bool) -> bool:
    """A형간염 1차를 맞았을 수 있고 2차 권장 기간이 아직 끝나지 않았으면, 1차 접종일로 2차를 계산하자고 권한다."""
    by_id = {i.id: i for i in items}
    first, second = by_id.get("hepa1"), by_id.get("hepa2")
    return (not expected and first is not None and second is not None and not second.done
            and first.start <= as_of <= second.end)


def to_plain(md: str) -> str:
    """표와 강조 기호가 없는 글로 바꾼다. 표를 그리지 못하는 대화 화면을 위한 형식(format='text')."""
    lines, out, i = md.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("|"):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i])
                i += 1
            has_head = len(block) >= 2 and re.fullmatch(r"[\s|:\-]+", block[1]) is not None
            head = [c.strip() for c in block[0].strip().strip("|").split("|")] if has_head else []
            for row in (block[2:] if has_head else block):
                cells = [c.strip() for c in row.strip().strip("|").split("|")]
                if head and len(head) == len(cells):
                    out.append("- " + " / ".join(f"{h}: {c}" for h, c in zip(head, cells)))
                else:
                    out.append("- " + " / ".join(cells))
            continue
        if line.startswith("## "):
            out.append(f"📌 {line[3:]}")
        elif line.startswith("### "):
            out.append(f"■ {line[4:]}")
        elif line.startswith("# "):
            out.append(f"👉 {line[2:]}")
        elif line == "**근거**":
            out.append("■ 근거")
        elif re.fullmatch(r"\*\*[^*]+\*\*", line.strip()):
            out.append(f"▶ {line.strip()[2:-2]}")
        else:
            out.append(re.sub(r"^>\s?", "", line))
        i += 1
    text = "\n".join(o.replace("**", "").replace("`", "") for o in out)
    # [글](주소) → 글 주소 (카카오 채팅은 주소를 그대로 눌러 열 수 있다)
    text = re.sub(r"\s*·\s*\[길찾기\]\(https?://[^)\s]+\)", "", text)          # 글자만 보이는 화면에서 긴 지도 주소는 뺀다
    text = re.sub(r"\[([^\]]+)\]\(tel:[^)]+\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", lambda m: m.group(2) if m.group(1) == m.group(2) else f"{m.group(1)} {m.group(2)}", text)
    return re.sub(r"\n{3,}", "\n\n", text)


def _first_line(parts: dict, as_of: date, birth: date, expected: bool, days_ahead: int) -> str | None:
    """맨 위의 '먼저 챙길 일' 한 줄. 모델이 요약을 따로 쓰지 않아도 되게 도구가 만든다.

    기한(검진 마감·신청 기한)과 days_ahead일 안에 권장 기간이 끝나는 접종을, 끝나는 날이 빠른 순서로
    두 날짜까지 보여 준다. 그런 일이 없으면 가장 먼저 시작하는 일을 '다음에 챙길 일'로 보여 준다.
    """
    horizon = as_of + timedelta(days=days_ahead)
    by_end: dict[date, list[tuple[int, int, str]]] = {}
    for it in parts["near_deadlines"]:
        by_end.setdefault(it.end, []).append((0, it.order, it.title))
    for g in group_visits(parts["now_open"]):
        if g["end"] is not None and g["show_end"] and g["end"] <= horizon:
            by_end.setdefault(g["end"], []).append((1, min(i.order for i in g["items"]), _titles(g["items"])))
    if by_end:
        picks, has_vaccine = [], False
        for end in sorted(by_end)[:2]:
            entries = sorted(by_end[end])
            has_vaccine = has_vaccine or any(kind == 1 for kind, _, _ in entries)
            if expected:
                when = f"출생 {(end - birth).days}일 뒤까지"
            else:
                left = (end - as_of).days
                when = "오늘까지" if left == 0 else f"{left}일 남음"
            picks.append(f"{' · '.join(t for _, _, t in entries)} — {end.isoformat()}까지({when})")
        text = f"**{'태어나면 먼저 챙길 일' if expected else '먼저 챙길 일'}**: " + ", 그다음 ".join(picks) + "."
        if has_vaccine and not expected:
            text += " 접종은 이미 맞혔다면 넘어가세요."
        return text
    # 기간 안에 끝나는 일이 없으면, 지금 할 수 있는 일과 지원금 기한 가운데 가장 먼저 끝나는 것
    later = [(g["end"], 1, min(i.order for i in g["items"]), _titles(g["items"]), g["category"])
             for g in group_visits(parts["now_open"]) if g["end"] is not None and g["show_end"]]
    later += [(it.end, 0, it.order, it.title, it.category) for it in parts["info"]
              if it.kind == "deadline" and it.end <= as_of + timedelta(days=FIRST_LINE_DEADLINE_DAYS)]
    if later:
        end, _, _, title, category = min(later)
        when = f"출생 {(end - birth).days}일 뒤까지" if expected else f"{(end - as_of).days}일 남음"
        label = "태어나면 먼저 챙길 일" if expected else "먼저 챙길 일"
        text = f"**{label}**: {title} — {end.isoformat()}까지({when})."
        if category == "접종" and not expected:
            text += " 접종은 이미 맞혔다면 넘어가세요."
        return text
    if parts["upcoming"]:
        g = group_visits(parts["upcoming"])[0]
        when = f"출생 {(g['start'] - birth).days}일 뒤" if expected else f"D-{(g['start'] - as_of).days}"
        return f"**다음에 챙길 일**: {_titles(g['items'])} — {g['start'].isoformat()}부터({when})."
    return None


def _collect_notes(items: list[Item]) -> list[str]:
    notes: list[str] = []
    for it in items:
        notes += it.notes
    return _unique(notes)


def _benefit_period(it: Item) -> str:
    if it.kind == "deadline":
        return f"{it.end.isoformat()}까지"
    if it.id == "child_allowance":
        return f"{it.end.strftime('%Y-%m')}분까지"
    return f"{it.start.strftime('%Y-%m')} ~ {it.end.strftime('%Y-%m')}"


def _benefit_status(it: Item, as_of: date) -> str:
    state, days = it.status(as_of)
    if state == "예정":
        return f"D-{days}"
    if state == "지남":
        return "기한 지남" if it.kind == "deadline" else "끝남"
    if it.kind == "deadline":
        return "오늘까지" if days == 0 else f"{days}일 남음"
    return "지급 기간"


def _benefit_table(items: list[Item], as_of: date) -> list[str]:
    if not items:
        return ["이 생년월일에 해당하는 전국 공통 항목이 없습니다."]
    out = ["| 항목 | 기준 | 기한·기간 | 상태 |", "|---|---|---|---|"]
    for it in items:
        out.append(f"| {it.title} | {it.label} | {_benefit_period(it)} | {_benefit_status(it, as_of)} |")
    return out


_BENEFIT_GROUPS = (
    ("📝 해야 할 일 (기한 안에 신청)", ("birth_report", "retro_apply")),
    ("💰 매달 받는 돈", ("parent_pay_0", "parent_pay_1", "child_allowance")),
    ("🎫 한 번 받는 것", ("first_meet",)),
)


def _benefit_line(it: Item, as_of: date) -> str:
    state, days = it.status(as_of)
    title = "아동수당·부모급여 신청" if it.id == "retro_apply" else it.title.replace(" 사용 기한", "")
    if it.kind == "deadline":
        if state == "지남":
            when = f"{it.end.isoformat()}에 기한 지남"
        else:
            verb = "까지 사용" if it.id == "first_meet" else "까지"
            when = f"{it.end.isoformat()}{verb} ({'오늘까지' if days == 0 else f'{days}일 남음'})"
        why = {"birth_report": "출생 후 1개월 이내",
               "retro_apply": "이날까지 신청해야 태어난 달 치부터 받아요"}.get(it.id, it.label or "")
    else:
        end = f"{it.end.strftime('%Y-%m')}분까지" if it.id == "child_allowance" else f"{it.end.strftime('%Y-%m')}까지"
        when = {"지금": f"지금 받을 수 있는 때 ({end}) · 신청해야 들어와요", "예정": f"{it.start.strftime('%Y-%m')}부터 ({end})",
                "지남": f"끝남 ({end})"}[state]
        why = {"parent_pay_0": "0~11개월", "parent_pay_1": "12~23개월"}.get(it.id, "")
    return f"- **{title}** — {when}" + (f" · {why}" if why else "")


def _benefit_groups(items: list[Item], as_of: date) -> list[str]:
    """표 대신 큰 갈래(해야 할 일 / 매달 받는 돈 / 한 번 받는 것)로 나눈다. 휴대폰에서 표가 깨지지 않게."""
    if not items:
        return ["이 생년월일에 해당하는 전국 공통 항목이 없습니다."]
    out: list[str] = []
    used: set[str] = set()
    for head, ids in _BENEFIT_GROUPS:
        rows = [it for it in items if it.id in ids]
        if rows:
            out += [f"### {head}", *[_benefit_line(it, as_of) for it in rows], ""]
            used |= {it.id for it in rows}
    rest = [it for it in items if it.id not in used]
    if rest:
        out += ["### 그 밖의 기한", *[_benefit_line(it, as_of) for it in rest], ""]
    while out and out[-1] == "":
        out.pop()
    return out


def _benefit_footer(birth: date, items: list[Item]) -> list[str]:
    out = [f"- {n}" for n in _collect_notes(items)]
    if not any(i.id == "parent_pay_0" for i in items):
        out.append("- 출생신고 기한, 부모급여, 첫만남이용권은 2024년 이후에 태어난 아이만 계산합니다"
                   "(그 전에는 금액과 기준이 달랐습니다).")
    out.append(f"- 어디서: {rules.WHERE['지원금']}")
    out.append("- 지자체가 따로 주는 출산지원금 등은 지역마다 달라 이 표에 없습니다. 사는 곳 행정복지센터에 확인하세요.")
    out.append("- 금액과 기준은 2026년 11월 현행 법령 기준입니다. 법령이 바뀌면 달라질 수 있습니다.")
    return out


# ─────────────────────────────────────────────────────────────
# 1) 전체 일정표
# ─────────────────────────────────────────────────────────────
def render_schedule(birth: date, as_of: date, expected: bool, items: list[Item], *,
                    je_vaccine: str, scope: str,
                    categories: tuple[str, ...] = ("접종", "검진", "지원금"),
                    records_head: tuple = (), records_given: bool = False, short: bool = False) -> str:
    """전체 일정표. short=True면 지났거나 맞은 항목과 알아둘 점을 빼고 남은 일만 보여 준다."""
    out: list[str] = ["## 우리 아이 일정표", *_header(birth, as_of, expected), *records_head]
    je_text = "불활성화 백신" if je_vaccine == "inactivated" else "약독화 생백신"
    scope_text = "출생 ~ 만 12세" if scope == "all" else "출생 ~ 취학 전(만 6세)"
    out.append(f"- 범위: {scope_text} · 일본뇌염은 {je_text} 기준")
    out.append("")
    hidden = 0
    no_record = rules.NO_RECORD_PARTIAL_NOTE if records_given else rules.NO_RECORD_NOTE

    vaccines = [i for i in items if i.category == "접종" and i.kind == "action"]
    flu = flu_season_note(birth, as_of)
    any_vaccine_past = False
    later = 0
    if vaccines:
        rows = []
        for g in group_visits(vaccines):
            all_done = all(i.done for i in g["items"])
            state = _status_text(g, as_of)
            is_flu = any(i.id == "flu" for i in g["items"])
            if state == "지금 가능" and is_flu and not flu:
                state = "매년 가을 절기"
            past = state in ("기간 지남", "접종 여부 확인")
            if past and not all_done:
                any_vaccine_past = True
            if short:
                left = [i for i in g["items"] if not i.done]     # 짧은 답: 마친 항목은 조용히 뺀다
                if not left:
                    continue
                if past:
                    hidden += len(left)
                    continue
                if (g["start"] - as_of).days > 365:             # 1년 넘게 남은 일은 '자세히'에서
                    later += len(left)
                    continue
                titles = _titles(left)
            elif all_done:
                state, titles = ("이번 절기 맞음" if is_flu else "맞음"), _titles(g["items"])
            else:
                titles = " · ".join(_done_title(i.title) if i.done else i.title for i in g["items"])
            rows.append(f"| {g['label']} | {_period_text(g['start'], g['end'], g['show_end'])} "
                        f"| {titles} | {state} |")
        out.append("### 예방접종 (국가예방접종)")
        if rows:
            out += ["| 시기 | 기간 | 맞을 접종 | 상태 |", "|---|---|---|---|", *rows]
        else:
            out.append("남은 접종이 없습니다.")
        out.append("")
        if short:
            notes = [no_record] + (["지난 접종을 아직 안 맞았다면 처음부터 다시 맞지 않고 늦어진 차수부터 이어서 맞습니다(\"지금 챙길 일 알려 줘\"로 확인)."]
                                   if any_vaccine_past else [])
        else:
            rota = next((i for i in items if i.id == "rv_start_limit"), None)
            notes = [no_record] + (rota.notes if rota and not rota.done else []) + _collect_notes(vaccines)
            if flu:
                notes.append(flu)
            notes += [rules.NOT_COVERED_NOTE, rules.DELAY_GUIDE, f"어디서: {rules.WHERE['접종']}"]
        out += [f"- {n}" for n in _unique(notes)]
        out.append("")

    checkups = [i for i in items if i.category == "검진"]
    if checkups:
        rows = []
        for it in sorted(checkups, key=lambda i: (i.start, i.order)):
            g = {"start": it.start, "end": it.end, "show_end": True}
            state = "받음" if it.done else _status_text(g, as_of)
            if short and it.done:
                continue
            if short and state == "기간 지남":
                hidden += 1
                continue
            if short and (it.start - as_of).days > 365:
                later += 1
                continue
            rows.append(f"| {it.title} | {it.label} | {_period_text(it.start, it.end, True)} | {state} |")
        out.append("### 영유아 건강검진·구강검진")
        if rows:
            out += ["| 검진 | 시기 | 검진 기간 | 상태 |", "|---|---|---|---|", *rows]
        else:
            out.append("남은 검진이 없습니다.")
        out.append("")
        if not short:
            out += [f"- {rules.CHECKUP_NOTE}", f"- 어디서: {rules.WHERE['검진']}", ""]

    benefits = [i for i in items if i.category == "지원금"]
    if "지원금" in categories:
        if short:
            left = [i for i in benefits if i.status(as_of)[0] != "지남"]
            hidden += len(benefits) - len(left)
            table = _benefit_table(left, as_of) if left or not benefits else ["남은 기한·지급 기간이 없습니다."]
            out += ["### 출생신고와 지원금", *table, ""]
        else:
            out += ["### 출생신고와 지원금", *_benefit_table(benefits, as_of), "",
                    *_benefit_footer(birth, benefits), ""]

    if short and (hidden or later):
        out += ["짧게 보여 드렸어요: " + " · ".join(x for x in (f"기간이 지난 항목 {hidden}건" if hidden else "",
                                                            f"1년 넘게 남은 일정 {later}건" if later else "") if x)
                + "은 \"자세히 보여 줘\"로 볼 수 있어요.", ""]
    if short:
        asks = ["detail_schedule", "due", "calendar"]
    else:
        asks = (["hepa"] if "접종" in categories and _hepa_follow_up(items, as_of, expected) else [])
        asks += ["done"] if (any_vaccine_past and not records_given and not expected) else []
        asks = (asks + ["due", "calendar"])[:3]
    out += _follow_ups(asks)
    out.append(rules.DISCLAIMER)
    src: list[str] = []
    if vaccines:
        src += rules.VACCINE_SECTION_SOURCES + ([_flu_source(flu)] if flu else [])
    for it in checkups + benefits:
        src += it.sources
    if src:
        out += ["", _sources_line(src)] if short else ["", *_sources_block(src)]
    return "\n".join(out)


# ─────────────────────────────────────────────────────────────
# 2) 지금 챙길 일
# ─────────────────────────────────────────────────────────────
def split_due(items: list[Item], as_of: date, days_ahead: int, birth: date) -> dict:
    """항목을 여섯 묶음으로 나눈다.

    near_deadlines : 기한이 days_ahead일 안에 끝나는 일(검진 마감, 신청·사용 기한, 로타 시작 기한)
    now_open       : 지금 권장 기간인 접종과, 아직 기한이 넉넉한 검진
    upcoming       : days_ahead일 안에 시작하는 일
    recent_past / old_past : 기간이 지난 일(최근 180일 / 그 이전)
    info           : 지금 받는 지원금, 기한이 넉넉한 이용권
    """
    horizon = as_of + timedelta(days=days_ahead)
    recent = as_of - timedelta(days=RECENT_PAST_DAYS)
    flu_now = flu_season_note(birth, as_of) is not None
    rota_closed = as_of > rota_complete_by(birth)
    near, now_open, upcoming, recent_past, old_past, info = [], [], [], [], [], []
    for it in items:
        state, _ = it.status(as_of)
        if it.kind == "period":
            if state == "지금":
                info.append(it)
            continue
        if it.id == "flu":
            if state == "지금" and flu_now:
                now_open.append(it)
            continue
        if it.id == "hepa2" and any(x.id == "hepa1" and x.status(as_of)[0] != "지남" for x in items):
            continue                                  # 1차를 아직 안 맞았으면 2차는 보여 주지 않는다(1차 뒤 6개월)
        if state == "지금":
            if it.kind == "deadline" and it.end <= horizon:
                near.append(it)
            elif it.kind == "deadline" and it.category == "지원금":
                info.append(it)
            elif it.id != "rv_start_limit":
                now_open.append(it)
        elif state == "예정":
            if it.start <= horizon and it.id != "rv_start_limit":
                upcoming.append(it)
        elif state == "지남":
            if it.id == "rv_start_limit":
                continue                  # 지나간 로타 시작 기한은 다시 알리지 않는다
            if it.id in ROTA_IDS and rota_closed:
                continue                  # 생후 8개월 0일이 지나면 로타는 따라잡을 수 없다
            if it.category == "지원금":
                recent_past.append(it)    # 지원금 기한은 따로 확인할 곳이 없어 늘 구체적으로 보여 준다
                continue
            (recent_past if it.end >= recent else old_past).append(it)
        # state == "확인": 종료일을 근거 있게 말할 수 없는 항목은 '지났다'고 하지 않는다
    # 최근 180일 안에 끝난 항목이 없는 분야는, 가장 최근에 끝난 묶음 하나를 꺼내 구체적으로 보여 준다
    for category in ("접종", "검진"):
        if any(i.category == category for i in recent_past):
            continue
        # 지난 검진은 다시 받을 수 없으니 오래된 것은 꺼내지 않는다(지난 접종은 늦게라도 맞으므로 꺼낸다)
        older = [i for i in old_past if i.category == category
                 and (category == "접종" or i.end >= as_of - timedelta(days=PROMOTE_PAST_DAYS))]
        if older:
            latest = max(i.end for i in older)
            moved = [i for i in older if i.end == latest]
            recent_past += moved
            old_past = [i for i in old_past if i not in moved]
    near.sort(key=lambda i: (i.end, i.order, i.id))
    upcoming.sort(key=lambda i: (i.start, i.order, i.id))
    recent_past.sort(key=lambda i: (i.end, i.order, i.id))
    return dict(near_deadlines=near, now_open=now_open, upcoming=upcoming,
                recent_past=recent_past, old_past=old_past, info=info)


def _school_entry(birth: date, as_of: date, expected: bool) -> list[str]:
    """입학 전해(만 6세가 되는 해)에만: 「초·중등교육법」 제13조(만 6세가 된 날이 속하는 해의 다음 해 3월 1일 입학),
    같은 법 시행령 제17조(입학 전해 12월 20일까지 읍·면·동장이 취학통지)."""
    if expected:
        return []
    entry = date(birth.year + 7, 3, 1)
    notice = date(birth.year + 6, 12, 20)
    if not (date(birth.year + 6, 3, 1) <= as_of < entry):
        return []
    return [f"{entry.isoformat()}에 초등학교에 입학합니다(만 6세가 된 해의 다음 해 3월 1일, 「초·중등교육법」 제13조).",
            f"취학통지서는 {notice.isoformat()}까지 주민센터(읍·면·동)에서 보냅니다(같은 법 시행령 제17조). 예비소집 날짜는 통지서와 학교 안내를 확인하세요.",
            "입학 전에 DTaP 5차·폴리오 4차·MMR 2차·일본뇌염 추가 접종을 맞았는지 예방접종도우미(https://nip.kdca.go.kr)에서 확인하세요."]


def render_due(birth: date, as_of: date, expected: bool, items: list[Item], days_ahead: int,
               asked_on: date | None = None, *, records_head: tuple = (), records_given: bool = False,
               short: bool = False, all_items: list[Item] | None = None) -> str:
    """as_of는 계산 기준일(출산 예정일이면 예정일), asked_on은 이용자가 물은 날.

    items에서 이용자가 맞았다고 한 항목은 이미 빠져 있다. short=True면 지금 할 일만 보여 준다.
    """
    parts = split_due(items, as_of, days_ahead, birth)
    out: list[str] = ["## 태어나면 챙길 일" if expected else "## 지금 챙길 일",
                      *_header(birth, asked_on or as_of, expected), *records_head, ""]
    first = _first_line(parts, as_of, birth, expected, days_ahead)
    if first:
        out += [first, ""]
    shown: list[Item] = []
    pre_src: list[str] = []
    if expected:                                       # 출산 전 부모: 태어나기 전에 신청할 수 있는 것부터
        asked = asked_on or as_of
        mc = birth - timedelta(days=40)
        out += ["### 태어나기 전에 챙길 일",
                f"- **산모·신생아 건강관리(산후도우미) 신청** — {mc.isoformat()}부터 가능"
                + (f" (D-{(mc - asked).days})" if mc > asked else " (지금 신청 가능)")
                + " · 출산예정일 40일 전부터 출산일로부터 60일까지, 주소지 보건소나 복지로",
                "- **임신·출산 진료비(국민행복카드)** — 임신·출산 관련 진료비 본인부담금 결제에 쓰는 이용권이에요. 아직이면 국민건강보험공단·카드사에서 신청하세요.",
                "- 출산 예정일이 바뀌면 다시 알려 주세요. 위 날짜도 함께 바뀌어요.", ""]
        pre_src = ["MATERNAL_CARE", "NHIS_PREG_CARD"]

    if parts["near_deadlines"]:
        out.append(f"### 태어난 뒤 {days_ahead}일 안에 끝나는 기한" if expected
                   else f"### 기한이 가까운 일 (앞으로 {days_ahead}일 안에 끝나요)")
        for it in parts["near_deadlines"]:
            left = (it.end - as_of).days
            left_text = "오늘까지" if left == 0 else f"{left}일 남음"
            if expected:
                left_text = f"출생 {left}일 뒤까지"
            out.append(f"- **{it.title}** — {it.end.isoformat()}까지 ({left_text}) · {it.label}")
        shown += parts["near_deadlines"]
        out.append("")

    if parts["now_open"]:
        out.append("### 태어나면 바로 챙길 접종" if expected
                   else "### 지금 권장 기간인 접종·검진 (이미 했다면 넘어가세요)")
        for g in group_visits(parts["now_open"]):
            if expected:
                state = _birth_relative(g, birth)
                out.append(f"- **{_titles(g['items'])}** — {g['label']} · "
                           f"{_period_text(g['start'], g['end'], g['show_end'])} · {state}")
            elif g["end"] and g["show_end"]:            # 읽기 쉽게: 마감일과 남은 날만(시작일·월령 범위는 '전체 일정표'에)
                left = (g["end"] - as_of).days
                out.append(f"- **{_titles(g['items'])}** — {g['end'].isoformat()}까지 ("
                           + ("오늘까지" if left == 0 else f"{left}일 남음") + ")")
            else:
                out.append(f"- **{_titles(g['items'])}** — 지금 맞을 수 있어요 ({g['label']})")
        shown += parts["now_open"]
        out.append("")

    if parts["upcoming"]:
        out.append(f"### 태어난 뒤 {days_ahead}일 안에 시작하는 일" if expected
                   else f"### 앞으로 {days_ahead}일 안에 시작하는 일")
        for g in group_visits(parts["upcoming"]):
            when = f"출생 {(g['start'] - birth).days}일 뒤" if expected else f"{(g['start'] - as_of).days}일 뒤"
            out.append(f"- **{_titles(g['items'])}** — {g['start'].isoformat()}부터 ({when})")
        shown += parts["upcoming"]
        out.append("")

    if parts["info"] and not short:
        out.append("### 받게 될 지원금" if expected else "### 지금 받을 수 있는 지원금")
        for it in parts["info"]:
            if it.kind == "deadline":
                out.append(f"- {it.title} — {it.end.isoformat()}까지")
            else:
                out.append(f"- {it.title} — {it.end.strftime('%Y-%m')}분까지 ({it.label})")
        shown += parts["info"]
        out.append("")

    past = parts["recent_past"] + parts["old_past"]
    if past and not short:
        out.append("### 기간이 지난 일 (했는지 확인하세요)")
        for g in sorted(group_visits(parts["recent_past"]),
                        key=lambda g: (g["end"], g["start"], min(i.order for i in g["items"]))):
            out.append(f"- {_titles(g['items'])} — {g['end'].isoformat()}에 기간이 끝났어요 ({g['label']})")
        if parts["old_past"]:
            out.append(f"- 그보다 앞선 항목 {len(parts['old_past'])}건은 예방접종도우미(https://nip.kdca.go.kr)의 "
                       "접종 내역과 국민건강보험공단 검진 내역에서 확인하세요.")
        if any(i.id == "retro_apply" for i in past):
            out.append("- 아동수당·부모급여를 아직 신청하지 않았다면 바로 신청하세요. 신청한 달 치부터 받습니다.")
        if any(i.category == "접종" for i in past):
            guide_text = rules.DELAY_GUIDE
            if as_of > rota_complete_by(birth):          # 로타를 맞을 수 있는 나이가 지났으면 로타 예외 문장은 뺀다
                guide_text = guide_text.split(" 다만 로타바이러스")[0]
            out.append(f"- {guide_text}")
        if any(i.id in ROTA_IDS for i in past):
            out.append(f"- 이 아이가 로타바이러스 백신을 맞을 수 있는 마지막 날은 "
                       f"{rota_complete_by(birth).isoformat()}(생후 8개월 0일)입니다.")
        shown += parts["recent_past"]
        out.append("")

    if not any(parts[k] for k in ("near_deadlines", "now_open", "upcoming")):
        out.append(f"기준일부터 {days_ahead}일 안에 새로 챙길 접종·검진·기한은 없습니다.")
        out.append("")

    flu = flu_season_note(birth, as_of) if any(i.id == "flu" for i in shown) else None
    tips = _collect_notes(parts["near_deadlines"] + parts["now_open"] + parts["upcoming"])
    tips += [n for n in _collect_notes(parts["info"])          # 법 개정 안내는 빠뜨리지 않는다
             if rules.NEW_LAW_NOTE in n or rules.NEW_LAW_FIRST_MEET_NOTE in n]
    if flu:
        tips.append(flu)
    active = parts["near_deadlines"] + parts["now_open"] + parts["upcoming"]
    if any(i.category == "검진" for i in active):
        tips.append(rules.CHECKUP_NOTE)
    # 지난 검진은 이제 받을 수 없으므로 '어디서(검진)'을 붙이지 않는다(지난 접종은 늦게라도 맞으므로 붙인다)
    cats = _unique([i.category for i in shown if i not in parts["info"]
                    and (i in active or i.category != "검진")])
    school = _school_entry(birth, as_of, expected)
    if school:
        out += ["### 초등학교 입학", *[f"- {x}" for x in school], ""]
    if (tips or cats) and not short:
        out.append("### 알아둘 점")
        out += [f"- {t}" for t in _unique(tips)]
        out += [f"- 어디서({c}): {rules.WHERE[c]}" for c in cats]
        out.append("")
    if short:
        asks = ["detail_due", "calendar", "schedule"]
    else:
        asks = ["hepa"] if _hepa_follow_up(all_items if all_items is not None else items, as_of, expected) else []
        if not records_given and not expected and any(i.category == "접종" for i in past):
            asks.append("done")
        asks = (asks + ["calendar", "schedule"])[:3]
    out += _follow_ups(asks)
    out.append(rules.DISCLAIMER)
    src: list[str] = list(pre_src)
    for it in shown:
        src += it.sources
    if flu:
        src.append(_flu_source(flu))
    if src:
        out += ["", _sources_line(src)]
    return "\n".join(out)


# ─────────────────────────────────────────────────────────────
# 3) 출생신고·지원금 기한
# ─────────────────────────────────────────────────────────────
def render_benefits(birth: date, as_of: date, expected: bool, items: list[Item], birth_order: int) -> str:
    order_text = "첫째" if birth_order <= 1 else ("둘째" if birth_order == 2 else {3: "셋째", 4: "넷째", 5: "다섯째"}.get(birth_order, f"{birth_order}번째") + " (둘째 이후 기준)")
    alert: list[str] = []
    for it in items:
        if it.kind != "deadline":
            continue
        state, days = it.status(as_of)
        if it.id.startswith("birth_report") and state == "지남":
            alert.append("출생신고 기한이 지났습니다. 아직이면 바로 신고하세요(늦으면 5만원 이하 과태료가 붙을 수 있고, 출생신고가 돼야 지원금을 신청할 수 있습니다).")
        elif state != "지남" and state != "예정" and days <= 3:
            day = "오늘" if days == 0 else f"{days}일 뒤({it.end.isoformat()})"
            closed = " 주민센터가 쉬는 날이면 복지로·정부24 온라인으로 신청하세요." if it.end.weekday() >= 5 or days == 0 else ""
            alert.append(f"{it.title}: {day}까지입니다.{closed}")
        if it.id == "retro_apply" and state == "지남":      # 60일이 지났으면 '이번 달 말일 전 신청'을 맨 위 한 줄로
            m = re.search(r"이번 달 말일\((\d{4}-\d{2}-\d{2})\) 전에 신청하세요\..*?(\d+만원)이 더 빠집니다", " ".join(it.notes))
            if m:
                alert.append(f"아동수당·부모급여는 {m.group(1)}까지 신청하세요. 넘기면 {m.group(2)}이 더 빠집니다.")
    out: list[str] = ["## 출생신고와 지원금 기한", *_header(birth, as_of, expected),
                      f"- 출생 순위: {order_text}", "",
                      *([f"**⚠️ 지금 바로**: {' '.join(alert)}", ""] if alert else []),
                      *_benefit_groups(items, as_of), "",
                      "### 🏢 어디서 신청해요", f"- **어디서**: {rules.WHERE['지원금']}", "",
                      "### 알아둘 점", *[l.replace("표의 날짜", "위 날짜").replace("이 표에 없습니다", "여기에 없습니다") for l in _benefit_footer(birth, items) if not l.startswith("- 어디서")], "",
                      *_follow_ups(["howto_birth", "local", "calendar"] if (as_of - birth).days < 60 else ["local", "due", "calendar"])]
    src: list[str] = []
    for it in items:
        src += it.sources
    if src:
        out += _sources_block(src)
    while out and out[-1] == "":        # 근거가 없을 때 끝에 빈 줄을 남기지 않는다
        out.pop()
    return "\n".join(out)


# ─────────────────────────────────────────────────────────────
# 4) 다음 접종일 (1차 접종일로 정해지는 백신)
# ─────────────────────────────────────────────────────────────
def render_next_dose(birth: date, as_of: date, first_dose: date, rule: dict, rows: list[dict]) -> str:
    out = ["## 다음 접종일",
           f"- 생년월일: {birth.isoformat()}",
           f"- {rule['name']} 1차 접종일: {first_dose.isoformat()} ({age_text(birth, first_dose)})",
           f"- 기준일: {as_of.isoformat()}"]
    if first_dose > as_of:
        out.append("- 1차 접종일이 기준일보다 뒤라서 맞을 예정인 날로 보고 계산했습니다. "
                   "실제로 맞은 날이 달라지면 다시 계산하세요.")
    out += ["", "| 다음 접종 | 맞을 수 있는 가장 이른 날 | 권장 시기 | 상태 |", "|---|---|---|---|"]
    for r in rows:
        state = f"D-{(r['earliest'] - as_of).days}" if as_of < r["earliest"] else "지금 가능"
        out.append(f"| {r['title']} | {r['earliest'].isoformat()} ({r['basis']}) | {r['recommended']} | {state} |")
    out.append("")
    notes = list(rule["notes"]) + [
        "접종 간격은 앞 접종일과 같은 날짜로 셉니다. 예를 들어 8월 3일에 맞았다면 6개월 뒤는 2월 3일입니다.",
        "늦어져도 처음부터 다시 맞지 않습니다. 권장 시기가 지났다면 가능한 한 빨리 맞히세요.",
        "실제 접종일은 의료기관에서 예진한 뒤 정합니다.",
        rules.NO_RECORD_NOTE.replace("이 표는", "이 계산은 알려 주신 1차 접종일만 쓰고 그 밖의").replace(
            " 이미 맞은 접종은 넘어가세요.", ""),
        f"어디서: {rules.WHERE['접종']}",
    ]
    out += [f"- {n}" for n in notes]
    out += ["", *_follow_ups(["due", "schedule"]), rules.DISCLAIMER, "", _sources_line(rules.NEXT_DOSE_SOURCES)]
    return "\n".join(out)


def _clip_summary(text: str, limit: int = 90) -> str:
    """원문 설명을 한 줄로: 줄머리 기호를 떼고, ※ 덧붙임과 잘린 꼬리를 빼고, 길면 문장 끝에서 자른다."""
    t = re.sub(r"\s+", " ", str(text)).strip().lstrip("-•·○□◎▶ ").strip()
    t = re.split(r"\s*※", t)[0].strip()
    t = re.sub(r"[\s·,]+$", "", t)
    if len(t) <= limit:
        return t
    cut = max(t.rfind(". ", 0, limit), t.rfind("다 ", 0, limit), t.rfind(", ", 0, limit))
    return (t[:cut + 1].rstrip(" ,") if cut > 30 else t[:limit].rstrip()) + "…"


def _service_line(s: dict, short: bool) -> str:
    if short:                                   # 이름을 누르면 그 지원의 공식 안내(복지로·정부24) 페이지로 간다
        return f"- [{s['name']}]({s['link']})" if s.get("link") else f"- {s['name']}"
    parts = [f"- **[{s['name']}]({s['link']})**" if s.get("link") else f"- **{s['name']}**"]
    if s.get("summary"):
        parts.append(f" — {_clip_summary(s['summary'])}")
    extra = []
    if s.get("kind"):
        extra.append(", ".join(x for x in re.split(r"\|+", s["kind"]) if x))
    if s.get("how"):
        extra.append("신청: " + ", ".join(x for x in re.split(r"\|+", s["how"]) if x and x != "직접입력"))
    if s.get("deadline"):
        extra.append(f"신청 기한: {_clip_summary(s['deadline'], 60)}")
    if s.get("dept"):
        extra.append(f"문의: {s['dept']}")
    if extra:
        parts.append(f" ({' · '.join(extra)})")
    return "".join(parts)


_CONDITIONAL = re.compile(r"한부모|장애|이주|다문화|미등록|기초생활|차상위|저소득|입양|위탁|조손|북한이탈|새터민|청소년|미혼|결혼이민|외국인|난민|보훈|국가유공")
SECTION_LIMIT = 5  # 한 구역에 보여 줄 서비스 수(카톡 한두 화면에 맞게)


def render_local(birth: date, as_of: date, expected: bool, sido: str, sgg: str | None, targets: list[str],
                 keyword: str | None, groups: dict, data_date: str | None, short: bool = False,
                 core: list[dict] | None = None) -> str:
    place = f"{sido} {sgg}" if sgg else sido
    lines = ["## 우리 지역 육아 지원", f"- 지역: {place}"]
    lines += _header(birth, as_of, expected)
    if keyword:
        lines.append(f"- 찾는 말: {keyword}")
    names = {"복지로": "복지로(한국사회보장정보원)", "보조금24": "정부24 보조금24(행정안전부)"}
    used = [names[k] for k in names if any(k in x.get("sources", ["복지로"]) for g in groups.values() for x in g)]
    source_text = "·".join(used) or names["복지로"]
    lines.append(f"- 자료: {source_text}, {data_date or '날짜 모름'} 기준")
    lines.append("")
    n_sgg, n_sido, n_nat = len(groups["sgg"]), len(groups["sido"]), len(groups["national"])
    counts = ([f"{sgg} {n_sgg}건"] if sgg else []) + [f"{sido} {n_sido}건", f"국가 {n_nat}건"]
    lines.append(f"**한눈에**: {' · '.join(counts)}. 금액과 조건은 서비스마다 달라요. 자세한 내용은 '자세히 보여 줘'나 주민센터에서 확인하세요.")
    lines.append("")
    if core:
        lines.append("### ✅ 누구나 받는 기본 지원 (전국 공통, 이 아이 기준)")
        for c in [c for c in core if c["id"] == "retro_apply"]:
            if c["status"] == "지남":
                lines.append(f"- ⚠️ **{c['title']}**: {c['end']}에 지났습니다({c['days']}일 전). 아직 신청하지 않았다면 오늘 바로 신청하세요. 신청한 달 치부터 받습니다.")
            else:
                left = "오늘까지" if c["days"] == 0 else f"{c['days']}일 남음"
                lines.append(f"- ⚠️ **{c['title']}**: {c['end']}까지({left}). 이날까지 신청해야 태어난 달 치부터 받습니다.")
        core = [c for c in core if c["id"] != "retro_apply"]
        bits = []                                   # 한 줄로: 지원금 기한 답과 함께 나와도 같은 목록이 두 번 길게 보이지 않게
        for c in core:
            name = c["title"].replace(" 사용 기한", "")
            if c["kind"] == "period" and c["status"] == "지금":
                bits.append(f"{name}(지금 받을 수 있는 때)")
            elif c["kind"] == "period" and c["status"] == "예정":
                bits.append(f"{name}({c['start'][:7]}부터)")
            elif c["kind"] == "period":
                continue
            else:
                bits.append(f"{name[:-1]}, {c['end']}까지 사용)" if name.endswith(")") else f"{name}({c['end']}까지 사용)")
        if bits:
            lines.append("- " + " · ".join(bits))
        lines.append("- 기한·금액 자세히는 \"지원금 기한 알려 줘\"")
        newborn = expected or (as_of - birth).days < 60
        lines += ["- 신청: 주민센터 또는 복지로·정부24" + ("('출생신고 어떻게 해?'로 신청 방법을 볼 수 있어요)" if newborn else ""), ""]
    sections = ([(f"📍 {sgg} 지원", groups["sgg"])] if sgg else []) + \
               [(f"🏙️ {sido} 지원", groups["sido"]), ("🏛️ 국가 지원", groups["national"])]
    for title, items in sections:
        general = [x for x in items if not _CONDITIONAL.search(x.get("name", ""))]     # 대부분의 가정이 받을 수 있는 것을 먼저
        special = [x for x in items if x not in general]
        limit = SECTION_LIMIT if (not short or title.startswith(f"📍 {sgg}" if sgg else "\x00")) else 3
        lines.append(f"### {title} ({len(items)}건)")
        if general:
            lines += [_service_line(s, short) for s in general[:limit]]
            if len(general) > limit:
                lines.append(f"- 그 밖에 {len(general) - limit}건이 더 있어요. '출산지원금만', '돌봄 관련'처럼 찾는 말을 주시면 좁혀 드려요.")
        if special:
            names = " · ".join(sorted({m.group(0) for x in special for m in [_CONDITIONAL.search(x["name"])] if m}))
            cats = sorted({m.group(0) for x in special for m in [_CONDITIONAL.search(x["name"])] if m})
            lines.append(f"- 조건이 있는 지원 {len(special)}건({' · '.join(cats[:4])} 등)은 \"{cats[0]} 지원\"처럼 말해 주시면 보여 드려요."
                         if short else f"- 조건이 있는 지원({names} 등): " + ", ".join(x["name"] for x in special[:8]))
        if not items:
            lines.append("- 이 조건에 맞는 서비스가 자료에 없어요.")
        lines.append("")
    if not sgg and sido not in ("세종특별자치시",):
        lines += ["시·군·구를 알려 주시면 그 지역 지원도 함께 보여 드립니다.", ""]
    keys = ["due", "local_keyword"] + (["detail_local"] if short else [])
    lines += _follow_ups(keys)
    lines += ["**근거**", f"- {source_text} 오픈 API, {data_date or '날짜 모름'} 내려받음",
              "- 빠진 지원이 있을 수 있어요. 시·군·구청 누리집이나 주민센터에서도 확인하세요.",
              "- 자료를 내려받은 뒤 바뀐 내용은 반영되지 않았을 수 있습니다. 신청 전 원문을 확인하세요."]
    return "\n".join(lines)


CLASS_RATIO = {0: 3, 1: 5, 2: 7, 3: 15, 4: 20, 5: 20}   # 보육교사 1명당 영유아 수(영유아보육법 시행규칙 별표 2)


def _num(v) -> int | None:
    try:
        return int(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def class_room(ag, ca: int, total_cap=None, total_cur=None) -> tuple[int | None, int | None]:
    """(어림 반 정원, 어림 빈자리). 반 정보가 없으면 (None, None).
    영아혼합반은 여러 나이에 함께 세어지므로, 어린이집 전체 빈자리(정원-현원)보다 많게 말하지 않는다."""
    if not ag or not ag[0]:
        return None, None
    cap = ag[0] * CLASS_RATIO.get(ca, 20)
    room = max(0, cap - (ag[1] or 0))
    tc, tu = _num(total_cap), _num(total_cur)
    if tc is not None and tu is not None:
        room = min(room, max(0, tc - tu))
    return cap, room


def _age_class_text(ag, ca: int, mixed, total_cap=None, total_cur=None) -> str:
    label = f"만{ca}세반"
    if not ag:
        return f"{label}: 정보 없음"
    if not ag[0]:
        return f"{label}: **없음**" + (f" · 이 반 입소대기 {ag[2]}명" if ag[2] else "")
    cap, room = class_room(ag, ca, total_cap, total_cur)
    full_total = _num(total_cap) is not None and _num(total_cur) is not None and _num(total_cap) <= _num(total_cur)
    wait = f"이 반 입소대기 {ag[2]}명" if ag[2] is not None else "입소대기 수 미공개"
    seat = f"자리 약 {room}명" if room else ("전체 정원이 다 차서 자리 없음" if full_total else "꽉 참")
    return (f"**{label} {ag[0]}개 반 · 정원 약 {cap}명 중 {ag[1] or 0}명 · {seat} · {wait}**"
            + (" (영아혼합반 있음)" if ca <= 2 and mixed else ""))


def render_childcare(birth: date, as_of: date, expected: bool, sido: str, sgg: str | None, keyword: str | None,
                     kind: str | None, rows: list[dict], data_date: str | None, cards: bool = False) -> str:
    from .childcare import CARD_LIMIT, LIST_LIMIT, WAITLIST_GUIDE
    from collections import Counter
    place = f"{sido} {sgg}" if sgg else sido
    lines = ["## 우리 동네 어린이집", f"- 지역: {place}"]
    lines += _header(birth, as_of, expected)
    cond = [x for x in (f"찾는 말: {keyword}" if keyword else "", f"유형: {kind}" if kind else "") if x]
    if cond:
        lines.append("- " + " · ".join(cond))
    lines.append(f"- 자료: 전국어린이집표준데이터(한국사회보장정보원·어린이집정보공개포털), {data_date or '날짜 모름'} 기준")
    lines.append("")
    if not rows:
        lines += ["이 조건에 맞는 운영 중인 어린이집이 자료에 없습니다. 동 이름이나 찾는 말을 바꿔 보세요.", ""]
    else:
        by_kind = Counter(r.get("kind") for r in rows if r.get("kind"))
        kinds = ", ".join(f"{k} {n}곳" for k, n in sorted(by_kind.items(), key=lambda x: (-x[1], x[0])))
        unknown = sum(1 for r in rows if not r.get("kind"))
        # 유형을 모르는 곳이 섞여 있으면 일부만 센 숫자(예: '국공립 10곳')가 전체처럼 읽히므로 나누어 세지 않는다
        lines.append(f"**한눈에**: 운영 중 {len(rows)}곳" + (f" ({kinds})" if kinds and not unknown else "") + ".")
        lines.append("")
        shown = rows[:CARD_LIMIT if cards else LIST_LIMIT]      # 채팅 한 번에 다 읽을 만큼만(전체는 '자세히')
        has_cur = any(r.get("current") for r in shown)
        has_bus = any(r.get("bus") for r in shown)
        has_kind = any(r.get("kind") for r in shown)
        from .childcare import class_age
        ca, _cy, ca_label = class_age(birth, as_of)
        has_age = any(r.get("by_age") for r in shown) and not expected
        head = ["어린이집"] + (["유형"] if has_kind else []) + ["정원 중 다니는 아이" if has_cur else "정원"] + ([f"우리 아이 반({ca_label})"] if has_age else []) + (["통학차량"] if has_bus else []) + ["전화", "주소"]
        if cards:                                         # 휴대폰 한 화면: 어린이집마다 두 줄
            from .nightcare import map_link
            xy = [(float(r["lat"]), float(r["lon"])) for r in rows if r.get("lat") and r.get("lon")]
            mid = (sorted(a for a, _ in xy)[len(xy) // 2], sorted(b for _, b in xy)[len(xy) // 2]) if xy else None
            def _ok_xy(r):                                # 공개 자료 좌표가 지역에서 멀리 떨어져 있으면(예: 서울시청 좌표) 버리고 이름으로 찾는다
                try:
                    la, lo = float(r["lat"]), float(r["lon"])
                except (KeyError, TypeError, ValueError):
                    return False
                return mid is None or ((la - mid[0]) * 111) ** 2 + ((lo - mid[1]) * 88) ** 2 < 15 ** 2   # 가운데에서 15km 안
            for r in shown:
                capv, curv = r.get("capacity", ""), r.get("current", "")
                ag = (r.get("by_age") or {}).get(ca) if has_age else None
                bits = [f"전체 {capv}명 중 {curv}명 다녀요" if capv and curv else (f"전체 정원 {capv}명" if capv else "")]
                if r.get("teachers"):
                    bits.append(f"교사 {r['teachers']}명")
                if has_age:
                    bits.insert(0, _age_class_text(ag, ca, r.get("mixed_infant"), capv, curv))
                if r.get("bus") == "운영":
                    bits.append("통학차량")
                link = map_link({**r, "lat": float(r["lat"]), "lon": float(r["lon"])} if _ok_xy(r) else {**r, "lat": None, "lon": None})
                lines += [f"**{r.get('name', '')}**" + (f" ({r['kind']})" if r.get("kind") else "") + (f" · {r['phone']}" if r.get("phone") else "")
                          + (f" · [길찾기]({link})" if link else ""),
                          "- " + " · ".join(b for b in bits if b), ""]
            if has_age:
                lines += [f"- 우리 아이 반은 {ca_label}이에요(태어난 해 기준, 보육사업안내). 반·아이 수와 '이 반 입소대기'(그 나이 반에 들어가려고 기다리는 아이 수)는 지금 기준이에요(어린이집정보공개포털).",
                          f"- 반 정원은 교사 1명당 아이 수(만0세 3명, 만1세 5명, 만2세 7명, 만3세 15명, 만4·5세 20명, 영유아보육법 시행규칙)로 어림한 값이라 실제와 조금 다를 수 있어요. 빈자리는 전화로 확인하세요.", ""]
        else:
            lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
            for r in shown:
                capv, curv = r.get("capacity", ""), r.get("current", "")
                cap = (f"{capv}명 중 {curv}명" if capv and curv else f"{capv}명" if capv else "-") + (f" · 교사 {r['teachers']}명" if r.get("teachers") else "")
                ag = (r.get("by_age") or {}).get(ca)
                mine = "-" if not ag else _age_class_text(ag, ca, r.get("mixed_infant"), capv, curv).replace("**", "")
                cells = [r.get("name", "")] + ([r.get("kind", "") or "-"] if has_kind else []) + [cap] + ([mine] if has_age else []) + ([r.get("bus", "") or "-"] if has_bus else []) \
                    + [r.get("phone", "") or "-", _addr({"address": r.get("address", "")})]
                lines.append("| " + " | ".join(cells) + " |")
            lines.append("")
        if len(rows) > len(shown):
            lines += [f"{len(rows)}곳 가운데 {len(shown)}곳만 보였어요(" + ("우리 아이 반 자리가 있는 곳 먼저" if has_age else "국공립 먼저") + "). 동 이름(예: \"○○동 어린이집\")을 알려 주시면 좁혀 드리고, "
                      + ("표로 더 보려면 \"자세히 보여 줘\"라고 하세요." if cards else "어린이집 이름으로도 찾을 수 있어요."), ""]
        if has_age and not cards:
            lines += [f"반 나이는 태어난 해로 정해요(보육사업안내: 같은 해 출생을 한 반으로). '대기'는 그 나이 입소대기 아동 수예요(어린이집정보공개포털). 우리 아이 순번은 아이사랑 로그인 → 어린이집 → 등록대기 → 등록대기 신청현황(앱: 등록대기 신청현황)에서 봐요. 3월 입소는 '신학기 순번'을 보세요.", ""]
        lines += [("현원이 정원보다 적어도 반(나이)별로 자리가 다를 수 있습니다. " if any(r.get("current") for r in shown) else "")
                  + "빈자리는 어린이집에 직접 물어보세요.", ""]
    lines += ["- 내 아이가 몇 번째인지(순번)는 아이사랑 로그인 → 어린이집 → 등록대기 → 등록대기 신청현황에서 봐요. 대기 신청은 유보통합포털이나 아이사랑에서 해요.", ""]
    lines += _follow_ups(["childcare_kind", "local", "due"])
    lines += ["**근거**", f"- 전국어린이집표준데이터(한국사회보장정보원, 어린이집정보공개포털), {data_date or '날짜 모름'} 내려받음"]
    return "\n".join(lines)


def render_kindergarten(birth: date, as_of: date, expected: bool, plan: list[dict], region: str | None,
                        place: tuple | None, keyword: str | None, kind: str | None, rows: list[dict] | None,
                        data_date: str | None) -> str:
    from collections import Counter

    from .kindergarten import APPLY_SITE, LIST_LIMIT
    lines = ["## 유치원 입학", *_header(birth, as_of, expected), ""]
    first = next((p for p in plan if p["status"] != "지났음"), None)
    if first and first["status"] == "신청 시기":       # 지금이 신청 철: 미래형('11월 무렵 합니다') 대신 지금 확인하라고
        lines.append(f"**먼저 챙길 일**: {first['class']}은 {first['school_year']}학년도(그해 3월)이고, 지금이 신청 시기예요. "
                     f"보통 {first['apply_around'].replace(' 무렵', '')}에 시작해 이미 진행 중이거나 끝났을 수 있으니, "
                     f"{APPLY_SITE}에서 일정과 추가 모집을 바로 확인하세요.")
    elif first:
        lines.append(f"**먼저 챙길 일**: {first['class']}은 {first['school_year']}학년도(그해 3월)이고, "
                     f"신청은 {first['apply_around']} {APPLY_SITE}에서 합니다.")
    else:
        lines.append("**먼저 챙길 일**: 유치원 입학 나이가 지났습니다. 초등학교 취학 일정을 확인하세요.")
    lines += ["", "| 반 | 학년도 | 신청 시기 | 상태 |", "|---|---|---|---|"]
    lines += [f"| {p['class']} | {p['school_year']}학년도 | {p['apply_around']} | {p['status']} |" for p in plan]
    lines += ["", "- 반은 태어난 해로 나눕니다. 정확한 접수 날짜(우선모집·일반모집)는 해마다 교육청이 정하니 "
              "그해 10월 무렵 유보통합포털 공지를 확인하세요.",
              "- 회원가입과 자녀등록은 모집 기간이 아니어도 미리 할 수 있습니다.", ""]
    if region:
        if rows is None:
            lines += ["우리 동네 유치원은 유치원알리미(e-childschoolinfo.moe.go.kr)에서 지역을 골라 볼 수 있고, 입학 신청은 위 유보통합포털에서 합니다.", ""]
        else:
            name = f"{place[0]} {place[1]}" if place[1] else place[0]
            cond = " · ".join(x for x in (f"찾는 말: {keyword}" if keyword else "", f"유형: {kind}" if kind else "") if x)
            lines.append(f"### {name} 유치원" + (f" ({cond})" if cond else ""))
            if not rows:
                lines += ["- 이 조건에 맞는 유치원이 자료에 없습니다.", ""]
            else:
                kinds = Counter(r.get("kind") or "기타" for r in rows)
                lines.append(f"{len(rows)}곳 (" + ", ".join(f"{k} {n}곳" for k, n in sorted(kinds.items(), key=lambda x: (-x[1], x[0]))) + ")")
                lines += ["", "| 유치원 | 설립 | 정원·현원 | 통학차량 | 전화 | 주소 |", "|---|---|---|---|---|---|"]
                for r in rows[:LIST_LIMIT]:
                    cap = f"{r.get('capacity')}명·{r.get('current')}명" if r.get("capacity") else ""
                    lines.append(f"| {r.get('name', '')} | {r.get('kind', '')} | {cap} | {r.get('bus', '')} | "
                                 f"{r.get('phone', '')} | {r.get('address', '')} |")
                lines.append("")
                if len(rows) > LIST_LIMIT:
                    lines += [f"{len(rows)}곳 가운데 {LIST_LIMIT}곳만 보였습니다(공립 먼저). 동 이름을 알려 주시면 좁혀 드립니다.", ""]
            lines += [f"자료: 유치원알리미 유치원 일반현황, {data_date or '날짜 모름'} 기준", ""]
    else:
        lines += ["우리 동네 유치원은 유치원알리미(e-childschoolinfo.moe.go.kr)에서 지역을 골라 볼 수 있고, 입학 신청은 위 유보통합포털에서 합니다.", ""]
    lines += _follow_ups(["childcare", "local", "due"])
    lines += ["**근거**", "- 교육부·시도교육청 유아모집·선발 계획(반은 태어난 해 기준, 유보통합포털 유치원입학으로 접수)"]
    return "\n".join(lines)


def _care_sources(ids: list[str]) -> list[str]:
    from .care import CARE_VERSION, source_lines
    return ["**근거**", *[f"- {x}" for x in source_lines(ids)],
            f"- {CARE_VERSION} 공식기관 원문으로 정리. 일반 정보이며 진단이 아닙니다. 아기 상태가 걱정되면 의료진과 상담하세요."]


def render_feeding(birth: date, as_of: date, stage: dict, weight: float | None, feeds: int | None,
                   nums: dict, see: list[str], notes: list[str]) -> str:
    from .care import CALL_TEXT, FEEDING_SOURCE_IDS, MIX_TEXT, HUNGER_TEXT
    lines = ["## 분유량", *_header(birth, as_of, False)]
    if weight:
        lines.append(f"- 몸무게: {weight:g}kg")
    lines.append("")
    if see:
        lines += ["### 먼저 진료를 받으세요", *[f"- {d}" for d in see], f"- {CALL_TEXT}", ""]
    rng, pk = nums["daily_range_ml"], nums["per_kg"]
    parts = [stage["label"]]
    if stage["per_feed"]:
        parts.append(f"한 번에 {stage['per_feed']}")
    if stage["times"]:
        parts.append(stage["times"])
    if stage["interval"]:
        parts.append(stage["interval"])
    first = ", ".join(parts[:1]) + (": " + ", ".join(parts[1:]) if len(parts) > 1 else "")
    if rng:
        first += f" · 체중 기준 하루 {rng[0]}~{rng[1]}mL" if rng[0] != rng[1] else f" · 체중 기준 하루 약 {rng[0]}mL"
    late = stage["key"] == "after_16m"
    if late:
        lines += [f"**먼저 볼 것**: {stage['label']}에는 분유량 기준을 따로 두지 않습니다. 가족 식사처럼 하루 3끼와 간식 1~2회로 넘어가는 시기예요.", ""]
    else:
        lines += [f"**먼저 볼 것**: {first}.", ""]
    if pk and rng and stage["daily"]:
        lines += ["- 아래 표의 '월령표' 하루 양은 이 시기 아기 전체의 폭이고, '체중 기준'은 이 아기 몸무게로 계산한 값입니다. 다르면 체중 기준을 먼저 보세요.", ""]
    lines += [] if late else ["| 항목 | 기준 |", "|---|---|", f"| 시기 | {stage['label']} |"]
    if stage["per_feed"]:
        lines.append(f"| 한 번에 | {stage['per_feed']} |")
    if stage["times"]:
        lines.append(f"| 횟수 | {stage['times']} |")
    if stage["interval"]:
        lines.append(f"| 간격 | {stage['interval']} |")
    if stage["daily"]:
        lines.append(f"| 하루 수유량(월령표) | {stage['daily']} |")
    if stage["food"]:
        lines.append(f"| 같은 시기 이유식 | {stage['food']} |")
    if pk:
        per = f"{pk['min']}~{pk['max']}mL" if pk["min"] != pk["max"] else f"약 {pk['min']}mL"
        if rng:
            val = f"{rng[0]}~{rng[1]}mL" if rng[0] != rng[1] else f"약 {rng[0]}mL"
            lines.append(f"| 체중 기준 하루 | {val} (체중 {weight:g}kg × 1kg당 {per}) |")
            if nums["per_feed_by_count_ml"]:
                a, b = nums["per_feed_by_count_ml"]
                lines.append(f"| 하루 {feeds}번 먹으면 | 한 번에 {a}~{b}mL |" if a != b else f"| 하루 {feeds}번 먹으면 | 한 번에 약 {a}mL |")
        else:
            lines.append(f"| 체중 기준 하루 | 몸무게를 알려 주시면 계산합니다(체중 1kg당 {per}) |")
    lines.append("")
    extra = [] if late else [*stage["notes"]]
    if pk and rng and nums.get("per_feed_by_count_ml"):
        extra.insert(0, "'한 번에' 칸은 이 시기 아기 전체의 폭이고, '하루 ○번 먹으면' 칸은 이 아기 몸무게로 계산한 값입니다. 두 값이 다르면 몸무게로 계산한 값을 먼저 참고하세요.")
    if pk and pk["extra"]:
        extra.append(pk["extra"])
    if stage["key"] != "after_16m":
        extra += ["숫자는 평균이고 출발점입니다. 아기마다 먹는 양이 다르니 배고파할 때 먹이고, 젖은 기저귀 수와 체중이 느는지를 함께 보세요.",
                  HUNGER_TEXT, MIX_TEXT]
    lines += [*[f"- {x}" for x in extra], ""]
    if notes:
        lines += ["### 오늘 기록과 견주어 보면", *[f"- {x}" for x in notes], ""]
    elif not see and not late:
        lines += ["오늘 먹은 양, 소변·대변 횟수, 마지막으로 기저귀가 젖은 뒤 지난 시간을 알려 주시면 기준과 견주어 드립니다.", ""]
    lines += ["### 진료를 받을 신호 (질병관리청)",
              "- 잘 마시지 않거나 소변량이 평소의 절반 이하로 줄었을 때(기저귀가 6시간 이상 젖지 않음)",
              "- 입안이 마르고 눈물 없이 울거나 평소보다 처질 때",
              "- 처지거나 숨이 가쁘면 바로 119·응급실", f"- {CALL_TEXT}", ""]
    lines += _follow_ups(["crying", "feeding_record", "due"])
    used = [*stage["sources"], *([pk["source"]] if pk else [])]
    if any(x.startswith(("오늘 소변", "오늘 대변")) for x in notes):
        used.append("ais_newborn_feed")
    used += ["kdca_fever", "kdca_infant_food"]
    lines += _care_sources([i for n, i in enumerate(used) if i in FEEDING_SOURCE_IDS and i not in used[:n]])
    return "\n".join(lines)


def _fever_home(months: int | None, temp: float | None, urgent: list[str], see: list[str]) -> tuple[str, list[str]] | None:
    """3개월 이상, 위험 신호 없이 열(38~40℃ 미만)만 있을 때: 119보다 집에서 돌보기·해열제를 먼저(질병관리청 원문)."""
    if urgent or temp is None or not (38 <= temp < 40) or months is None or months < 3:
        return None
    if any(not x.startswith("체온") for x in see):
        return None                                   # 다른 진료 신호가 있으면 기존 안내를 따른다
    lead = ("열만 있고 아이가 잘 놀고 잘 먹으면 집에서 돌봐도 괜찮아요. "
            "체온 숫자만으로 응급도를 판단하지 마세요. 39℃라도 잘 놀면 집에서 지켜볼 수 있고, 38℃여도 처지면 진료가 필요합니다(질병관리청).")
    lines = ["### 열이 날 때 집에서 (질병관리청)",
             "- 해열제는 열을 정상 체온으로 되돌리는 약이 아니라, 아이가 힘들 때 편안하게 해주는 약입니다. 열이 있어도 잘 놀고 잘 먹고 잘 자면 굳이 사용하지 않아도 됩니다.",
             "- 집에 해열제가 있으면: 아세트아미노펜(acetaminophen)이나 이부프로펜(ibuprofen)을 체중에 맞춰 사용합니다. "
             "약 이름과 몸무게를 알려 주시면(예: \"챔프시럽 몇 ml? 15개월 11kg\") 식약처 허가 용법에서 1회 양을 찾아 드려요. 최종 확인은 설명서로 하세요.",
             "- 아세트아미노펜은 4시간, 이부프로펜은 6시간 이상 간격을 두고 복용해야 합니다. 먹인 시각을 \"해열제 먹였어\"로 기록해 두면 간격을 챙겨 드려요.",
             "- 특히 아스피린은 라이증후군 위험과 관련되므로 바이러스 감염이 있는 소아·청소년에서 해열 목적으로 사용해서는 안 됩니다.",
             "- 얇은 면 소재 옷 한 겹 정도가 적당합니다. 실내 온도는 22∼24℃ 정도가 적당합니다.",
             "- 설명서 보는 법: 상자·설명서의 '용법·용량' 표에서 나이보다 **몸무게 칸**을 먼저 찾고, 함께 든 계량컵·주사기로 재세요. "
             "감기약에도 같은 성분(아세트아미노펜 등)이 들어 있을 수 있으니 성분 이름을 꼭 확인하세요. 헷갈리면 약국에 전화해 물어봐도 돼요.",
             "- 해열제를 먹였는데도 체온이 잘 떨어지지 않거나 아이가 계속 힘들어한다면, 의사의 진료를 받는 것이 좋습니다.", ""]
    return lead, lines


def render_crying(birth: date, as_of: date, temp: float | None, urgent: list[str], see: list[str],
                  colic: str | None) -> str:
    from .care import CALL_TEXT, CHECKS, CRYING_SOURCE_IDS, SHAKE_TEXT, SOOTHE, months_old
    infant_fever = any(u.startswith("생후 3개월 미만") for u in urgent)
    title = ("## 생후 3개월 미만 아기 열" if infant_fever else
             "## 열이 나고 보챌 때" if temp is not None and temp >= 38 else "## 아기가 울 때")
    lines = [title, *_header(birth, as_of, False)]
    if temp is not None:
        lines.append(f"- 체온: {temp:g}℃")
    lines.append("")
    infant_fever = any(u.startswith("생후 3개월 미만") for u in urgent)
    if urgent:                                         # '먼저'에 이미 쓴 3개월 미만 38℃ 문장은 되풀이하지 않는다
        lines += ["### 지금 바로 연락하세요", *[f"- {u}" for u in urgent if not u.startswith("생후 3개월 미만")],
                  "- 가까운 응급실은 \"가까운 응급실 알려 줘\"(지금 있는 곳과 함께)라고 하면 바로 찾아 드려요. 급하면 119.", ""]
        lines += [("**먼저 챙길 일**: 생후 3개월 미만 아기가 38℃ 이상이면 컨디션과 상관없이 지금 바로 응급실로 가세요(질병관리청, 급하면 119)."
                   if any(u.startswith("생후 3개월 미만") for u in urgent) else
                   "**먼저 챙길 일**: 지금 바로 응급실로 가세요(급하면 119). 달래기·확인보다 이게 먼저예요(이유는 아래)."), ""]
    elif (fh := _fever_home(months_old(birth, as_of), temp, urgent, see)):
        lines += [f"**먼저 챙길 일**: {fh[0]}", ""] + fh[1]
        see = []
    elif see:
        lines += ["**먼저 챙길 일**: 아래 '진료를 받아 보세요'가 먼저입니다. 진료를 기다리는 동안 맨 아래 신호가 보이면 그때 119·응급실로 가세요.", ""]
    elif months_old(birth, as_of) >= 12:
        lines += ["**먼저 챙길 일**: 대부분은 졸림·배고픔·불편함 때문이에요. 차례로 살펴보세요.", ""]
    else:
        lines += ["**먼저 챙길 일**: 대부분은 배고픔·졸림·불편함 때문이에요. 배고픔부터 차례로 확인하세요.", ""]
    if see:
        lines += ["### 진료를 받아 보세요", *[f"- {s}" for s in see], ""]
    signs = [("### 바로 연락할 신호 (하나라도 있으면 119·응급실, 질병관리청)" if urgent else
              "### 혹시 이런 모습이 보이면 그때 119·응급실 (드물지만 알아 두세요, 질병관리청)"),
              "- 피부가 창백하거나 얼룩덜룩함, 입술·손톱이 푸르스름함",
              "- 처지거나 늘어짐, 잘 깨지 않거나 깨워도 반응이 약함",
              "- 숨이 가쁘거나 끙끙거림, 호흡이 매우 빠름(영아는 분당 60회 이상)",
              "- 눌러도 사라지지 않는 점 모양 발진 · 5분 이상 이어지는 경련",
              *([] if infant_fever else ["- 생후 3개월 미만인데 38℃ 이상(컨디션과 상관없이)"]), ""]
    if urgent:
        lines += signs
    if urgent:                                         # 응급 신호가 있으면 달래는 법은 접는다(지금은 병원이 먼저)
        lines += ["- 달래는 방법과 확인 순서는 응급 진료 뒤에 \"아기가 계속 울어요\"로 다시 볼 수 있어요.", ""]
    elif months_old(birth, as_of) < 12:                # 확인 순서·달래는 법(아이사랑)은 영아 기준이다
        lines += ["### 차례로 확인할 것", "| 확인할 것 | 어떻게 |", "|---|---|"]
        lines += [f"| {name} | {how} |" for name, how, _ in CHECKS]
        lines += ["", "### 달래는 방법 (아이사랑)", *[f"- {s}" for s in SOOTHE], ""]
    else:
        lines += ["### 걸음마기·유아가 울 때", 
                  "- 다친 곳이나 아파하는 곳이 없는지 먼저 보고, 떼쓰기라면 안전한 곳에서 진정할 때까지 곁에서 기다려 주세요.", ""]
    if colic and not urgent:
        lines += ["### 영아산통", f"- {colic}", ""]
    if not urgent:
        lines += signs
    lines += ["### 꼭 지켜 주세요", f"- {SHAKE_TEXT}",
              "- 아무리 달래도 달래지지 않으면 진료를 받으세요.", f"- {CALL_TEXT}", ""]
    lines += _follow_ups(["night"] if urgent else ["night", "crying_temp", "feeding"])
    lines += _care_sources(CRYING_SOURCE_IDS)
    return "\n".join(lines)


def _fits_age(text: str, months: int) -> bool:
    """원문 줄이 '생후 6개월 미만', '생후 3∼6개월'처럼 나이를 못박았는데 아이가 이미 지났으면 뺀다."""
    m = re.search(r"생후\s*(\d+)\s*개월\s*미만", text)
    if m and months >= int(m.group(1)):
        return False
    m = re.search(r"생후\s*(\d+)\s*[∼~-]\s*(\d+)\s*개월", text)
    if m and months > int(m.group(2)) and "또는" not in text:
        return False
    return True


ILLNESS_TOPICS = ("rsv", "norovirus", "hfmd", "vaccine_reaction", "otitis", "stool", "jaundice", "cold", "croup")


def render_guide(birth: date, as_of: date, expected: bool, asked: str | None, key: str | None, months: int,
                 pending: bool = False, age_unknown: bool = False) -> str:
    from . import guide
    from .care import CALL_TEXT
    hdr = (["- 개월 수를 모르셔서 모든 시기 내용을 보여 드려요. 몇 개월인지 알려 주시면 그 시기만 골라 드려요."] if age_unknown
           else _header(birth, as_of, expected))
    if key is None:
        lines = ["## 육아대백과", *([] if age_unknown else hdr), ""]
        if pending:
            lines += [f"'{asked}'에 대한 내용은 아직 준비 중이라 보여 드리지 않습니다. "
                      "영유아 건강검진이나 소아청소년과에서 상담하세요.", ""]
        elif asked:
            lines += [f"'{asked}'에 대한 내용은 아직 백과에 없습니다. 아래 주제 가운데 골라 주세요.", ""]
        titles = [t["title"] for t in guide.ready_topics().values()] + list(guide.OTHER_TOOLS)
        lines += ["### 볼 수 있는 주제", "- " + " · ".join(titles), ""]          # 짧게 볼 때도 잘리지 않게 한 줄로
        lines += _follow_ups(["guide_sleep", "feeding", "crying"])
        return "\n".join(lines)
    topic = guide.TOPICS[key]
    now, nxt = guide.pick_sections(topic, months)
    if age_unknown:
        now, nxt = list(topic["sections"]), None
    elif key in guide.FIRST_AID:
        nxt = None                                     # 응급처치는 지금 나이에 맞는 것만
    focus_note = None
    if key == "solid_making":                          # 길어서 물은 것에 맞는 부분만(원문은 그대로, 고르기만 한다)
        q = re.sub(r"\s", "", str(asked or ""))
        pick = [(("보관", "해동", "냉동", "냉장", "큐브", "남은"), ("5.",)), (("준비물", "도구", "용품", "사야", "필요한"), ("1.",)),
                (("재료", "손질", "고기", "채소", "과일", "곡류"), ("2.",)), (("질감", "농도", "죽", "입자", "단계", "덩어리"), ("3.",)),
                (("먹이", "거부", "안먹", "숟가락", "스스로"), ("4.",)), (("시판", "아플", "사서"), ("6.",))]
        want = next((ps for ws, ps in pick if any(w in q for w in ws)), ("1.", "2.", "3."))
        rest = [sec["title"].split(". ", 1)[1] for sec in now if not sec["title"].startswith(want)]
        now = [sec for sec in now if sec["title"].startswith(want)]
        show_kit = any(w in q for w in ("준비물", "도구", "용품", "사야", "필요한"))
        if not show_kit:
            topic = {**topic, "kit": None}
        label = {"준비와 위생": "이유식 위생", "재료 고르고 손질하기": "이유식 재료 손질", "시기별 질감": "이유식 질감",
                 "먹이는 방법": "이유식 먹이는 법", "보관과 해동": "이유식 보관", "시판 이유식": "시판 이유식"}
        focus_note = ("더 볼 수 있어요: " + " · ".join(f"\"{label.get(t.split('(')[0].split('·')[0].strip(), t)}\"" for t in rest)
                      + ("" if show_kit else " · \"이유식 준비물\"")) if rest or not show_kit else None
    lines = [f"## 육아대백과: {topic['title']}", *hdr, ""]
    if expected:
        lines += ["태어나기 전이라 생후 0개월 기준으로 미리 보여 드립니다.", ""]
    always = list(topic["always"])
    if key == "fever" and months >= 3 and len(always) > 2:      # 3개월 이상: 겁주는 문장보다 '컨디션이 더 중요'를 먼저(위험 신호는 바로 뒤에)
        calm = next((x for x in always if x.startswith("체온 숫자보다")), always[1])
        always = [calm] + [x for x in always if x != calm and not x.startswith("생후 3개월 미만")] + [x for x in always if x.startswith("생후 3개월 미만")]
    lead = always[0]
    dev_checkup = None
    if key == "development" and not expected and not age_unknown:        # 걱정되면 물어볼 곳: 지금 받을 수 있거나 다음에 오는 영유아 건강검진
        from .engine import all_items as _all
        chk = [i for i in _all(birth) if i.id.startswith("chk") and i.end >= as_of]
        if chk:
            c0 = chk[0]
            dev_checkup = (f"- 📅 {c0.title}: {c0.start.isoformat()}~{c0.end.isoformat()}"
                           + (" (지금 받을 수 있어요)" if c0.start <= as_of else f" (D-{(c0.start - as_of).days})")
                           + ". 위 내용 중 걱정되는 게 있으면 이 검진 때 의사에게 물어보세요.")
    if key == "solid_food" and asked and re.search(r"양|얼마|몇\s*g|몇\s*그램|몇\s*숟|몇\s*번|횟수", str(asked)):
        sec = next((s_ for s_ in topic["sections"] if s_["from_m"] <= months and (s_["to_m"] is None or months < s_["to_m"])
                    and any("하루" in p for p in s_["points"])), None)
        hit = next((p for p in (sec or {}).get("points", []) if p.startswith("하루")), None)
        if hit:
            lead = f"{hit} 그 뒤 양은 아이가 보내는 배고픔·배부름 신호를 보고 맞춰요(아래 '먹이는 법')."
    if key == "fever" and asked and re.search(r"교차|번갈|섞어|같이\s*먹", str(asked)):
        lead = next((x for x in always if "교차복용" in x), lead)        # '해열제 번갈아 먹여도 돼?'에는 그 답을 먼저
    constipation = key == "stool" and bool(asked) and bool(re.search(r"변비|딱딱|변을\s*안|똥\s*안|똥을\s*안|응가\s*안|응가를\s*안|안\s*나와", str(asked)))
    if constipation:                                # '변비예요'에 설사 문장이 먼저 나오지 않게(원문 문장 순서만 바꾼다)
        lead = next((p for s_ in topic["sections"] for p in s_["points"] if p.startswith("변비는")), lead)
        now = [{**s_, "points": sorted([p for p in s_["points"] if p != lead], key=lambda p: "변비" not in p)} for s_ in now]
    if key == "solid_food" and asked and re.search(r"우유|꿀", str(asked)):     # '생우유 언제부터?'·'꿀 먹여도 돼?'에는 그 문장을 먼저
        want = "생우유" if "우유" in str(asked) else "꿀에는"
        lead = next((x for x in always if x.startswith(want)), lead)
    if key == "febrile_seizure" and len(always) > 1:
        lead = f"{always[0]} {always[1]}"
    if asked and key == "safety":                          # 여러 사고를 다루는 주제: '화상'처럼 물은 사고의 문장을 먼저
        q = re.sub(r"\s", "", str(asked))
        hazards = [(("화상", "데었", "뜨거"), ("화상",)), (("추락", "낙상", "떨어"), ("떨어질",)), (("물놀이", "익수", "욕조", "물에"), ("욕조",)),
                   (("카시트", "차에", "자동차"), ("카시트", "차에")), (("질식", "삼켰", "삼킴", "이물"), ("질식",))]
        need = next((pts for ws, pts in hazards if any(w in q for w in ws)), None)
        hit = next((p for s_ in topic["sections"] for p in s_["points"] if need and any(w in p for w in need)), None) or \
            (always[0] if need and any(w in always[0] for w in need) else None)
        if hit and hit not in always[:1]:
            lead = hit
    if key == "vaccine_day":                        # 원문 표의 한 칸(명사구)이라, 무슨 뜻인지 앞뒤를 붙여 읽히게 한다
        lead = (f"감기·미열처럼 가벼운 병이면 보통 접종을 미루지 않아도 돼요. 질병관리청은 「{always[0]}」를 "
                "일반적으로 예방접종 금기사항이 아니라며 예진 후 접종하라고 안내해요. 맞을지는 예진 의사가 정해요.")
    if key == "oral_care":
        first_tooth = next((p for s in topic["sections"] for p in s["points"] if p.startswith("첫 이가 나온 후에는")), None)
        if first_tooth:
            lead = first_tooth
            always = [first_tooth, *always]
    if key == "vaccine_reaction":
        mild = next((p for s in topic["sections"] for p in s["points"] if p.startswith("경미한 이상반응은")), None)
        if mild:
            lead = f"{mild}. {always[0]}" if not mild.endswith(".") else f"{mild} {always[0]}"
    if key in ILLNESS_TOPICS:
        lines += ["### 바로 119 신호 (하나라도 있으면 119·응급실)",
                  "- 피부가 창백하거나 얼룩덜룩함, 입술·손톱이 푸르스름함",
                  "- 처지거나 늘어짐, 잘 깨지 않거나 깨워도 반응이 약함",
                  "- 숨이 가쁘거나 끙끙거림, 호흡이 매우 빠름(영아는 분당 60회 이상)",
                  "- 눌러도 사라지지 않는 점 모양 발진 · 5분 이상 이어지는 경련",
                  *(["- 생후 3개월 미만인데 38℃ 이상(컨디션과 상관없이)"] if months < 3 else []),
                  *(["- 접종 뒤 얼굴·입술이 붓거나 온몸에 두드러기가 나거나 숨쉬기 힘들어하면 바로 119"] if key == "vaccine_reaction" else []), "",
                  *(["**오늘 진료가 필요한 신호**: 잘 마시지 않거나 기저귀가 6시간 이상 젖지 않으면(탈수일 수 있음) 오늘 진료를 받으세요.", ""]
                    if key in ("rsv", "norovirus", "hfmd", "stool") and not constipation else [])]
    lines += [f"**먼저 챙길 일**: {lead}", ""]
    rest_always = [x for x in always[1:] if x not in lead]      # 먼저 줄에 이미 쓴 문장은 다시 쓰지 않는다
    if rest_always:
        lines += ["### 꼭 알아 둘 것", *[f"- {x}" for x in rest_always], ""]
    for s in now:
        head = s["title"] if (s["from_m"] == 0 and s["to_m"] is None) or age_unknown else f"지금 시기: {s['title']}"
        pts = [p for p in s["points"] if _fits_age(p, months)]
        if not pts:
            continue
        lines += [f"### {head}", *[f"- {p}" for p in pts], ""]
    if nxt:
        lines += [f"### 다음 시기: {nxt['title']} (생후 {nxt['from_m']}개월부터)", *[f"- {p}" for p in nxt["points"]], ""]
    if topic.get("kit"):
        from urllib.parse import quote
        lines += ["### 준비물 체크리스트", "위 원문을 바탕으로 아이모아가 정리한 준비물입니다. 특정 브랜드를 추천하지 않으며, 링크는 검색 결과입니다.",
                  *[f"- [ ] **{name}** — 근거: {why} · [찾아보기](https://search.shopping.naver.com/search/all?query={quote(q)})"
                    for name, why, q in topic["kit"]], ""]
    if key == "solid_food":
        lines += ["- 만드는 법·손질·보관·준비물은 \"이유식 만드는 법\"이라고 물어보세요.", ""]
    if focus_note:
        lines += [f"- {focus_note}", ""]
    if topic.get("note"):
        lines += [f"※ {topic['note']}", ""]
    if dev_checkup:
        lines += [dev_checkup, ""]
    lines += [(f"- {CALL_TEXT}" if key in guide.FIRST_AID and key != "vaccine_day" else f"- 걱정되는 점은 영유아 건강검진이나 소아청소년과에서 상담하세요. {CALL_TEXT}"), ""]
    from .official import cite, references, REF_CHECKED
    refs = references(key)
    if refs:
        lines += ["### 더 알아보기 (대학병원 공개 자료 · 참고용, 공식 기관 안내가 우선)",
                  *[f"- {org} 「{title}」 — {about} · [열기]({url})" for org, title, url, about in refs],
                  f"- 링크 확인일 {REF_CHECKED}. 위 안내와 다르면 공식 기관 안내를 따르세요.", ""]
    lines += _follow_ups(["guide_more", "due"])
    lines += ["**근거**", *[f"- {cite(sid)}" for sid in topic["source_ids"]],
              "- 위 '먼저 챙길 일'부터 시기별 항목까지는 공식기관 원문 문장을 고치지 않고 그대로 옮겼습니다(공공누리 제4유형: 출처표시·변경금지). "
              + ("준비물 체크리스트는 그 원문을 바탕으로 아이모아가 정리한 것입니다. " if topic.get("kit") else "") +
              "일반 정보이며 진단이 아닙니다."]
    return "\n".join(lines)


# ── 성장 백분위 ─────────────────────────────────────────────
def _src_lines(ids: list[str]) -> list[str]:
    from .official import cite, is_official
    return [f"- {cite(i)}" for i in ids if is_official(i)]


def render_growth(birth: date, as_of: date, sex: str, res: dict) -> str:
    from .growth import CALC_URL, SOURCE_IDS
    lines = ["## 성장 백분위", *_header(birth, as_of, False), f"- 성별: {'남아' if sex == 'M' else '여아'}", ""]
    if not res["in_range"]:
        lines += [f"생후 {res['months']}개월은 3세 이상이라 한국 성장 자료(1997·2005 신체발육 측정조사) 표가 필요합니다. "
                  "이 표는 아직 넣지 않아 계산하지 않습니다.",
                  f"- 질병관리청 성장상태 측정 계산기에서 바로 확인할 수 있어요: {CALC_URL}", ""]
        lines += _follow_ups(["due", "guide_more"])
        lines += ["**근거**", *_src_lines(SOURCE_IDS[:1])]
        return "\n".join(lines)
    names = {"height": ("키(신장)", "cm"), "weight": ("몸무게", "kg")}
    got = [(k, res[k]) for k in ("height", "weight") if res[k]]
    from .growth import plain
    lines += [f"**먼저 볼 것** (같은 성별·생후 {res['months']}개월 또래 100명과 견주어):", ""]
    lines += [f"- **{names[k][0]} {v['value']:g}{names[k][1]}**: {plain(v['percentile'], k)}." for k, v in got]
    lines += ["- 백분위는 또래를 키·몸무게 순서로 줄 세웠을 때의 자리예요. 점수나 합격선이 아니에요.", ""]
    lines += ["| 항목 | 우리 아이 | 백분위 | 3백분위 | 50백분위(중앙) | 97백분위 |", "|---|---|---|---|---|---|"]
    for k, v in got:
        n, u = names[k]
        lines.append(f"| {n} | {v['value']:g}{u} | {v['percentile']:g} | {v['p3']:g}{u} | {v['p50']:g}{u} | {v['p97']:g}{u} |")
    lines.append("")
    notes = ["질병관리청은 키가 같은 성별·연령 표준치의 3백분위수 미만이면 저신장으로, 키 백분위 곡선을 두 개 이상 가로질러 "
             "내려가면 성장장애로 정의합니다. 한 번 잰 값보다 영유아 건강검진에서 꾸준히 재며 흐름을 보는 것이 중요합니다.",
             "생후 24개월 전은 누워서 잰 키(신장), 24개월부터는 서서 잰 키 기준입니다."]
    lines += [*[f"- {x}" for x in notes], ""]
    lines += _follow_ups(["due", "feeding", "guide_more"])
    lines += ["**근거**", *_src_lines(SOURCE_IDS),
              "- 질병관리청 「2017 소아청소년 성장도표」는 3세 미만에 WHO 아동 성장 표준을 쓰므로 그 LMS 값으로 계산했습니다(월령은 만 개월)."]
    return "\n".join(lines)


# ── 부모급여·육아휴직 급여 ───────────────────────────────────
def _next_pay_day(as_of: date) -> date:
    """부모급여 입금일: 매월 25일, 토·일·공휴일이면 그 전 날(평일)."""
    from .nightcare import holidays
    hol = holidays()
    y, m = as_of.year, as_of.month
    for _ in range(3):
        d = date(y, m, 25)
        while d.weekday() >= 5 or d.isoformat() in hol:
            d -= timedelta(days=1)
        if d >= as_of:
            return d
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return d


def render_parent_pay(birth: date, as_of: date, expected: bool, allowance: dict | None, daycare: bool | None,
                      leave: dict | None) -> str:
    from .money import SOURCE_IDS_ALLOWANCE, SOURCE_IDS_LEAVE, SOURCE_IDS_SERVANT, won
    lines = ["## 부모급여·육아휴직 급여", *_header(birth, as_of, expected), ""]
    if expected:
        lines += ["**먼저 볼 것**: 태어나면 만 0세(0~11개월)는 월 100만원, 만 1세(12~23개월)는 월 50만원을 부모급여로 받습니다. "
                  + ("신청 기한은 2027-01-21 이후 출생이라 60일 제한 없이 태어난 달 치부터 받습니다(개정 아동수당법). " if birth >= date(2027, 1, 21)
                     else "출생일로부터 60일 안에 신청하세요. ") + "(지원금 기한은 '지원금 기한 알려 줘'로 볼 수 있어요)", ""]
    elif allowance and allowance["age"] is not None:
        a = allowance
        how = ("어린이집을 다니면 보육료 바우처를 빼고 차액을 현금으로 받습니다." if daycare is None else "")
        if daycare:
            cash = f"현금 {won(a['cash'])} + 보육료 바우처 {won(a['voucher'])}" if a["cash"] else f"보육료 바우처 {won(a['voucher'])}(현금 차액 없음)"
        else:
            cash = f"현금 {won(a['cash'])}"
        if daycare and not a["cash"]:                 # 어린이집 + 현금 없음: 헷갈리지 않게 바우처만 말한다
            lines += [f"**먼저 볼 것**: 지금 만 {a['age']}세(생후 {a['months']}개월)이고 어린이집을 다녀서, 부모급여는 현금 대신 "
                      f"보육료 바우처 월 {won(a['voucher'])}으로 받아요(현금 없음). 만 2세 생일이 속한 달 전까지 {a['months_left']}개월, "
                      f"모두 {won(a['voucher'] * a['months_left'])}이에요. 어린이집 비용을 국민행복카드로 결제하면 바우처가 쓰여요.", ""]
        else:
            lines += [f"**먼저 볼 것**: 지금 만 {a['age']}세(생후 {a['months']}개월)라 부모급여는 월 {won(a['monthly'])}입니다"
                      f"{' — ' + cash if daycare is not None else ''}. 이번 달부터 받을 수 있는 남은 부모급여는 "
                      f"{a['months_left']}개월 동안 모두 {won(a['total_left'])}입니다(만 2세 생일이 속한 달 전까지 기준)."
                      + (_daycare_split(a) if daycare else ""), ""]
        lines += ["| 구분 | 가정에서 키울 때 | 어린이집을 다닐 때 |", "|---|---|---|",
                  "| 만 0세(0~11개월) | 현금 100만원 | 바우처 58만 4천원 + 현금 41만 6천원 |",
                  "| 만 1세(12~23개월) | 현금 50만원 | 1세반 바우처 51만 5천원(현금 없음) · 0세반이면 바우처 58만 4천원 |", ""]
        pay = _next_pay_day(as_of)
        lines += [f"- **들어오는 날**: 매월 25일(가정양육 현금). 다음 입금일은 **{pay.isoformat()}**"
                  + (f"(25일이 주말·공휴일이라 앞당겨요)" if pay.day != 25 else "") + "이에요. "
                  "어린이집을 다니면 차액은 다음 달 20일에 들어와요(보건복지부, 대한민국 정책브리핑).", ""]
        if how:
            lines += [f"- {how} 어린이집을 다니는지 알려 주시면 이번 달 금액을 맞춰 드립니다.", ""]
    else:
        lines += ["**먼저 볼 것**: 만 2세가 지나 부모급여 대상(0~23개월)이 아닙니다.", ""]
    if leave and leave.get("servant"):
        lv = leave
        cut = f" (지급은 {lv['limit']}개월까지라 {lv['months'] - lv['paid_months']}개월은 수당 없음)" if lv["months"] > lv["paid_months"] else ""
        lines += ["### 공무원 육아휴직수당(세전)",
                  f"- 월봉급액 {won(lv['wage'])}, {lv['months']}개월 쉬면 모두 **{won(lv['total'])}**"
                  f"{'(한부모 기준)' if lv['single_parent'] else ''}{cut}", ""]
        sec = lv["second"]
        lines += ["| 몇 개월째 | 월 지급액 |" + (" 두 번째로 휴직하면 |" if sec else ""), "|---|---|" + ("---|" if sec else "")]
        lines += _month_rows([lv["monthly"]] + ([sec["monthly"]] if sec else []))
        lines.append("")
        if not sec:
            lines += ["- 배우자가 같은 자녀로 먼저 육아휴직을 했고 공무원이 두 번째로 쉬면, 첫 6개월 상한이 250·250·300·350·400·450만원으로 올라갑니다"
                      "(「공무원수당 등에 관한 규정」 제11조의3제2항). 배우자가 쉰 개월 수를 알려 주시면 함께 계산해 드려요."]
        if sec:
            lines += [f"- 같은 자녀에 부모가 모두 육아휴직하고 **두 번째로 휴직하는 사람이 공무원**이면 첫 6개월 상한이 250·250·300·350·400·450만원으로 올라 "
                      f"모두 {won(sec['total'])}입니다(먼저 휴직한 사람은 일반 기준)."]
        lines += ["- 1~6개월 월봉급액 100%(상한 1~3개월 250만원, 4~6개월 200만원), 7개월째부터 80%(상한 160만원), 하한 70만원입니다.",
                  "- 지급 기간은 최초 1년이고, 부모가 모두 각각 3개월 이상 휴직하거나 한부모·장애 자녀의 부모는 18개월입니다. 위 표와 합계는 쉬겠다고 한 개월 수까지만 계산했습니다.",
                  "- 국가공무원과 지방공무원 규정의 내용이 같습니다. 월봉급액과 지급은 소속 기관 인사·급여 담당에게 확인하세요.", ""]
    elif leave:
        lv = leave
        lines += ["### 육아휴직 급여(고용보험, 세전)",
                  f"- 월 통상임금 {won(lv['wage'])}, {lv['months']}개월 쉬면 모두 **{won(lv['total'])}**"
                  f"{'(한부모 기준)' if lv['single_parent'] else ''}", ""]
        lines += ["| 몇 개월째 | 월 지급액 |" + (" 6+6 부모 함께 |" if lv["six_six"] else ""),
                  "|---|---|" + ("---|" if lv["six_six"] else "")]
        cols = [lv["monthly"]] + ([lv["six_six"]["monthly"]] if lv["six_six"] else [])
        lines += _month_rows(cols)
        lines.append("")
        if lv["six_six"]:
            s6 = lv["six_six"]
            lines += [f"- 6+6 부모육아휴직제(아이 생후 18개월 안에 부모가 모두 휴직): 두 사람이 함께 쓴 {s6['shared_months']}개월에 높은 상한이 붙어 "
                      f"모두 {won(s6['total'])}, 일반보다 {won(s6['total'] - lv['total'])} 더 받습니다(배우자 몫은 배우자 통상임금으로 따로 계산)."]
        if lv.get("six_six_skip"):
            lines += [f"- {lv['six_six_skip']}."]
        lines += [("- 한부모: 1~3개월 통상임금 100%(상한 300만원), 4~6개월 100%(상한 200만원), 7개월째부터 80%(상한 160만원), 하한 70만원입니다."
                   if lv.get("single_parent") else
                   "- 1~3개월 통상임금 100%(상한 250만원), 4~6개월 100%(상한 200만원), 7개월째부터 80%(상한 160만원), 하한 70만원입니다.")]
        if lv["months"] > 12:
            lines += ["- 12개월을 넘는 육아휴직(최대 18개월)은 부모가 각각 3개월 이상 휴직했거나, 한부모, 장애 자녀의 부모일 때만 쓸 수 있습니다. "
                      "해당하지 않으면 12개월까지만 받습니다."]
        lines += [
                  "- 고용보험에 가입한 근로자 기준입니다. 공무원이면 '공무원이에요'라고 말해 주세요(육아휴직수당으로 계산).",
                  "- 정확한 금액과 신청은 고용24 또는 고용센터에서 확인하세요(휴직 시작 1개월 뒤부터 끝난 뒤 12개월 안에 신청).", ""]
    else:
        lines += ["월 통상임금(공무원은 월봉급액)을 알려 주시면 육아휴직 급여도 개월별로 계산해 드립니다(배우자도 쉬면 6+6 특례와 견줘 드려요).", ""]
    lines += _follow_ups((["howto_leave", "due"] if leave and (leave.get("six_six") or leave.get("six_six_skip") or leave.get("second"))
                          else ["leave", "howto_leave", "due"]))
    ids = SOURCE_IDS_ALLOWANCE + ((SOURCE_IDS_SERVANT if leave.get("servant") else SOURCE_IDS_LEAVE) if leave else [])
    lines += ["**근거**", *_src_lines(ids), "- 일반 정보이며, 실제 지급액은 신청한 기관에서 확정합니다."]
    return "\n".join(lines)


# ── 밤·휴일에 아플 때 ────────────────────────────────────────
SEOUL_NIGHT = {  # 서울시 「서울형 야간·휴일 소아의료체계」 현황표(HWP 첨부)의 기관명
    "우리아이 안심의원(10곳)": ["미래소아청소년과의원", "하늘별소아청소년과의원", "연세이문소아청소년과의원", "장스소아청소년과의원",
                          "아이들소아청소년과의원", "연세성심의원", "반포키즈소아청소년과의원", "플러스소아청소년과의원",
                          "명소아청소년과의원", "로뎀소아청소년과의원"],
    "우리아이 안심병원(8곳)": ["서울의료원", "한양대병원", "서울성모병원", "삼성서울병원", "은평성모병원", "순천향서울병원", "이대서울병원", "중앙대병원"],
    "우리아이 전문응급센터(3곳)": ["서울아산병원", "세브란스병원", "서울대학교병원"],
}


SEOUL_HOSPITAL_GU = {"서울의료원": "중랑구", "한양대병원": "성동구", "서울성모병원": "서초구", "삼성서울병원": "강남구",
                     "은평성모병원": "은평구", "순천향서울병원": "용산구", "이대서울병원": "강서구", "중앙대병원": "동작구",
                     "서울아산병원": "송파구", "세브란스병원": "서대문구", "서울대학교병원": "종로구"}


_SIDO_SHORT = {"서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천", "광주광역시": "광주", "대전광역시": "대전",
               "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기", "강원특별자치도": "강원", "충청북도": "충북", "충청남도": "충남",
               "전북특별자치도": "전북", "전라남도": "전남", "경상북도": "경북", "경상남도": "경남", "제주특별자치도": "제주"}


def _month_rows(cols: list[list[int]]) -> list[str]:
    """같은 금액이 이어지는 달은 한 줄로 묶는다(예: 4~6개월째)."""
    from .money import won
    out, n, k = [], len(cols[0]), 0
    while k < n:
        j = k
        while j + 1 < n and all(c[j + 1] == c[k] for c in cols):
            j += 1
        label = f"{k + 1}개월째" if j == k else f"{k + 1}~{j + 1}개월째"
        out.append(f"| {label} | " + " | ".join(f"월 {won(c[k])}" for c in cols) + " |")
        k = j + 1
    return out


def _addr(r: dict, short: bool = True) -> str:
    """표에는 도로명과 건물 번호까지만(호수·괄호 설명은 길찾기 링크로 충분하다)."""
    a = r.get("address", "")
    if a.startswith("전남광주통합특별시") and r.get("sido") in ("광주광역시", "전라남도"):
        a = r["sido"] + a[len("전남광주통합특별시"):]
    if short:
        a = re.sub(r"\s*\(.*?\)\s*$", "", a)
        a = re.split(r",", a)[0].strip()
        for full, sh in _SIDO_SHORT.items():
            if a.startswith(full):
                a = sh + a[len(full):]
                break
    return a


def _er_lines(ers: list[dict]) -> list[str]:
    from .nightcare import map_link
    out = ["| 응급실 | 종류 | " + ("거리 | " if any("km" in e for e in ers) else "") + "남은 병상(실시간) | 전화 | 길찾기 |",
           "|---|---|" + ("---|" if any("km" in e for e in ers) else "") + "---|---|---|"]
    for e in ers:
        b = e.get("beds")
        if b:
            _n = lambda v: f"{v}개" if v > 0 else "꽉 참"            # 0 이하(대기 환자로 음수가 되기도 함)는 '꽉 참'
            parts = [f"일반 {_n(b['general'])}" if b.get("general") is not None else "", f"소아 {_n(b['kids'])}" if b.get("kids") is not None else ""]
            bed = " · ".join(x for x in parts if x) + (f" ({b['at']} 기준)" if b.get("at") else "")
        else:
            bed = "전화로 확인"
        link = map_link(e)
        out.append(f"| {e['name']} | {e.get('level','')} | " + (f"{e['km']}km | " if "km" in e else ("- | " if any("km" in x for x in ers) else "")) +
                   f"{bed or '전화로 확인'} | {e.get('tel','')} | {'[길찾기](' + link + ')' if link else ''} |")
    if ers and ers[0].get("km", ers[0].get("km_ref", 0)) > 20:      # 위치를 모를 때도 섬·산간처럼 멀면 119 먼저
        far = ers[0].get("km", ers[0].get("km_ref"))
        out.append(f"- 가장 가까운 응급실도 {'' if 'km' in ers[0] else '이 지역에서 '}{far:.0f}km 넘게 떨어져 있습니다. 급하면 먼저 119에 연락하세요(구급차·이송 안내).")
    out.append("- 남은 병상은 병원이 입력한 값이라 실제와 다를 수 있습니다. 가기 전에 전화하거나 119에 물어보세요(국립중앙의료원 응급의료정보).")
    return out


def _daycare_split(a: dict) -> str:
    """어린이집을 다닐 때 남은 부모급여를 현금과 보육료 바우처로 나눈다(2026년 기준 0세 바우처 58만 4천원, 1세반 51만 5천원)."""
    from .money import won
    m = a["months"]
    n0 = max(0, 12 - m) if m < 12 else 0
    n1 = max(0, 24 - max(m, 12))
    cash = n0 * 416000
    voucher = n0 * 584000 + n1 * 515000
    if not cash:
        return (f" 어린이집을 계속 다니면 현금 없이 보육료 바우처 {won(voucher)}{'으로' if won(voucher)[-1] in '원' else '로'} 받습니다"
                "(만 1세부터는 1세반 바우처 월 51만 5천원입니다).")
    return (f" 어린이집을 계속 다니면 현금 {won(cash)}과 보육료 바우처 {won(voucher)}으로 받습니다"
            "(만 1세부터는 현금 없이 1세반 바우처 월 51만 5천원이라 합계가 위와 조금 다릅니다).")


def _seoul_lines(gu: str | None) -> list[str]:
    """서울형 야간·휴일 소아의료체계: 사는 구 안의 기관만 이름으로, 나머지는 수만."""
    from .nightcare import load
    seen: dict[str, set] = {}
    for r in (load() or {"items": []})["items"]:
        if r.get("sido") == "서울특별시" and r.get("name") in SEOUL_NIGHT["우리아이 안심의원(10곳)"]:
            seen.setdefault(r["name"], set()).add(r.get("sgg"))
    clinic_gu = {n: next(iter(g)) for n, g in seen.items() if len(g) == 1}   # 같은 이름이 서울에 여럿이면 구를 정하지 않는다
    out = []
    for k, names in SEOUL_NIGHT.items():
        mine = [n for n in names if (SEOUL_HOSPITAL_GU.get(n) or clinic_gu.get(n)) == gu] if gu else []
        if mine:
            out.append(f"- {k} 가운데 {gu}: {', '.join(mine)}")
    if not out:
        out.append("- " + " · ".join(SEOUL_NIGHT) + "이 있습니다(기관 목록은 서울시 누리집).")
    return out


def _src_brief(ids: list[str]) -> str:
    """근거를 한 줄로(기관 이름만). 자세한 출처는 '자세히'에서."""
    from .official import SOURCES, is_official
    orgs = list(dict.fromkeys(SOURCES[i]["org"] for i in ids if is_official(i)))
    return "근거: " + " · ".join(orgs) + " (자세한 출처는 \"자세히 보여 줘\")"


def _intake(note: str) -> str | None:
    """병원이 국립중앙의료원 자료에 적어 둔 평일 접수 마감 시각(예: '평일 22:00 접수', '접수마감 21시30분', '평일 오후 8:30분 … 접수 마감').

    '오후·저녁·밤'은 12시간을 더한다. 시각이 여러 개면 평일 것을 쓴다(주말 시각을 평일로 잘못 보이지 않게).
    """
    T = r"(오전|오후|저녁|밤|낮)?\s*(\d{1,2})\s*[:시]\s*(\d{2})?\s*분?"
    hits = []
    for m in re.finditer(T, note):
        ctx = note[m.end(): m.end() + 30]
        before = note[max(0, m.start() - 14): m.start()]
        sentence = re.split(r"[.。\n]", note[m.end():], 1)[0]
        direct = re.match(r"\s*(까지\s*)?접수", ctx)                             # '22:00 접수', '21:30까지 접수'
        listed = re.match(r"\s*,", ctx) and re.search(r"접수\s*마감", sentence)    # '평일 오후 8:30분, 토요일 … 접수 마감'
        labeled = re.search(r"접수\s*마감\s*(평일\s*)?[:：]?\s*$", before)       # '접수마감 21시30분'
        listed = listed or (re.match(r"\s*[,/]", ctx) and re.search(r"접수\s*마감", sentence))
        if re.match(r"\s*[~\-–]", ctx) or re.search(r"[~\-–]\s*$", note[max(0, m.start() - 2): m.start()]) \
                or not (direct or listed or labeled):
            continue                                          # '12:30~13:30'처럼 범위의 앞뒤 시각은 접수 마감이 아니다
        ap, h, mi = m.group(1), int(m.group(2)), m.group(3) or "00"
        if (ap in ("오후", "저녁", "밤") or (ap is None and 1 <= h <= 8)) and h < 12:
            h += 12                                           # '5시 30분 접수마감'은 오후 5시 30분
        if not 0 <= h <= 24:
            continue
        weekend = bool(re.search(r"토|일요일|주말|공휴일", before))
        hits.append((weekend, "평일" in before or "평일" in note[max(0, m.start() - 6): m.start()], h, mi))
    if not hits:
        return None
    wk = [x for x in hits if not x[0]]
    if not wk:
        return None                                   # 주말 시각만 있으면 평일로 보이지 않게 뺀다
    _, is_weekday, h, mi = max(wk, key=lambda x: (x[2], x[3]))   # 오전·오후 마감이 둘이면 저녁 쪽
    if h < 15:
        return None                                   # 밤 진료 안내에는 저녁 접수 마감만 쓸모 있다(점심 마감은 헷갈림)
    return ("평일 " if is_weekday or any(x[1] for x in wk) else "") + f"{h:02d}:{mi}"


def _place_line(r: dict, label: str | None = None) -> str:
    from .nightcare import map_link
    link = map_link(r)
    moon = "달빛어린이" in f"{r.get('name', '')} {r.get('note') or ''}".replace(" ", "")
    bits = [f"**{r.get('name', '')}**" + (f"({label})" if label else "") + (" 🌙달빛어린이병원" if moon else "")]
    if r.get("closes"):
        c = r["closes"]
        bits.append("24시간" if "24" in c and "시간" in c else ("밤 12시까지" if c.startswith("00:00") else
                    ((f"새벽 {c[:5]}까지" if int(c[:2]) < 6 else f"다음 날 {c[:5]}까지") if "다음 날" in c else f"{c}까지")))
    if "km" in r:
        bits.append(f"{r['km']}km")
    b = r.get("beds")
    if b and (b.get("kids") is not None or b.get("general") is not None):   # 응급실 실시간 남은 병상(병원이 입력한 값)
        k, g = b.get("kids"), b.get("general")
        at = f"({b['at']} 기준)" if b.get("at") else ""
        # 소아 병상을 따로 두지 않은 응급실도 일반 병상에서 아이를 본다. 그래서 '소아 병상 없음'으로 읽히지 않게 쓴다.
        gen = "응급실 병상 " + (f"{g}개" if g and g > 0 else "꽉 참") if g is not None else None
        kid = ("소아 병상 " + (f"{k}개" if k > 0 else "꽉 참")) if k is not None else "소아 병상 정보 없음"
        bits.append(" · ".join(x for x in (gen, kid) if x) + " 남음".replace(" 남음", "") + at)
    for n in (r.get("kid_notices") or [])[:1]:
        bits.append(f"⚠️ 병원 공지: {n[:60]}{'…' if len(n) > 60 else ''}")
    rc = _intake(r.get("note") or "")
    if rc:
        bits.append(f"접수 {rc}까지(병원 안내)".replace("접수 평일 ", "평일 접수 "))
    else:
        mm = re.search(r"(?:진료|운영)?\s*종료\s*(?:시간\s*)?(\d{1,2})\s*분\s*전\s*(?:까지\s*)?접수", r.get("note") or "")
        if mm and 5 <= int(mm.group(1)) <= 90:                 # '진료종료 30분 전 접수마감' → 오늘 끝나는 시각에서 뺀다
            cm = re.fullmatch(r"(\d{1,2}):(\d{2})", str(r.get("closes") or ""))
            if cm:
                tot = int(cm.group(1)) * 60 + int(cm.group(2)) - int(mm.group(1))
                bits.append(f"접수 {tot // 60 % 24:02d}:{tot % 60:02d}까지(병원 안내: 끝나기 {int(mm.group(1))}분 전)")
            else:
                bits.append(f"끝나기 {int(mm.group(1))}분 전 접수 마감(병원 안내)")
    if r.get("tel"):
        bits.append(r["tel"])
    if r.get("report") == "closed":
        bits.append(f"⚠️ {r.get('report_day', '')} 부모 제보 {r.get('report_n', 2)}건: 문 닫음")
    elif r.get("report") == "closed_one":
        bits.append(f"{r.get('report_day', '')} 부모 제보 1건: 문 닫음(확인 전, 가기 전에 전화해 보세요)")
    elif r.get("report") == "open":
        bits.append(f"✓ {r.get('report_day', '')} 부모 제보: 진료 확인")
    return "- " + " · ".join(bits) + (f" · [길찾기]({link})" if link else "")


def render_night_brief(region, place, rows, data, urgent, see, open_rows, known, when, *, location=None,
                       ers=None, pharm=None, months_old=None, temp=None) -> str:
    """휴대폰 한 화면: 결론 한 줄 → 지금 할 일 → 가까운 곳 3곳. 나머지는 '자세히'(detail=full)."""
    from .nightcare import SOURCE_IDS, TIERS
    lines = ["## 아이가 아플 때 갈 곳", ""]
    if not region and not location and not ers:      # 어디인지 모르면 갈 곳을 못 찾는다: 맨 위에서 한 번 묻는다
        lines += ["**어느 동네인지 알려 주세요**(예: \"수원시 영통구\", \"잠실역\"). 지금 갈 수 있는 소아과·응급실·약국을 찾아 드려요.", ""]
    fh = _fever_home(months_old, temp, urgent, see) if not urgent else None
    calm119 = ([] if urgent else ["> 🚨 **이런 모습이 보이면 그때 119**: 처지거나 잘 깨지 않음 · 숨이 가쁨 · 입술이 푸름 · 눌러도 안 사라지는 발진 · 5분 넘는 경련"
                  + ("" if months_old is not None and months_old >= 3 else " · 3개월 미만 38℃ 이상"), ""])
    night_er = bool(not open_rows and not urgent and ers)   # 새벽처럼 문 연 의원이 없으면: 갈 수 있는 곳은 응급실(목록을 꼭 보여 준다)
    if (open_rows or night_er) and not urgent:   # 답 먼저: "어디 가요?"에는 문 연 곳부터, 바로 아래 119 신호
        where = " ".join(x for x in (place or ()) if x)
        if open_rows:
            lines += [f"**지금 문 연 곳** ({where}{', ' + location if location else ''}, {when or ''} 기준)", ""]
            # 큰 갈래로: 의원(가벼운 증상 먼저) → 병원 → 응급실 → 약국
            clinics = [r for r in open_rows if r.get("tier", 1) <= 1][:2]
            hosps = [r for r in open_rows if r.get("tier", 1) >= 2][:2]
            if clinics:
                lines += ["### 🩺 의원 (소아과·동네 의원, 가벼운 증상은 여기 먼저)",
                          *[_place_line(r, "소아과 전문의" if r.get("tier") == 0 else "소아 진료") for r in clinics], ""]
            if hosps:
                lines += ["### 🏥 병원 (입원·검사가 되는 곳)",
                          *[_place_line(r, "종합병원" if r.get("tier") == 3 else None) for r in hosps], ""]
        else:
            lines += [f"**지금 갈 수 있는 곳: 응급실** ({where}{', ' + location if location else ''}, {when or ''} 기준 · 지금 진료하는 소아과·의원은 자료에 없어요)", ""]
        if ers:
            lines.append("### 🚑 응급실 (밤·휴일, 급할 때)")
            lines.append(_place_line(ers[0]))
            if night_er and len(ers) > 1:            # 응급실만 갈 수 있을 때는 한 곳 더(전화가 안 되거나 붐빌 때)
                lines.append(_place_line(ers[1]))
            blocked = lambda e: any(re.search(r"\[소아청소년과\]\s*진료\s*불가|소아\s*(응급)?\s*진료\s*불가", n) for n in (e.get("kid_notices") or []))
            kid_ok = lambda e: (e.get("beds") or {}).get("kids") is not None and e["beds"]["kids"] > 0 and not blocked(e)
            if not kid_ok(ers[0]):                        # 가장 가까운 곳에 소아 병상이 없으면, 소아 병상이 남은 가까운 응급실도
                alt = next((e for e in ers[1:] if kid_ok(e)), None)
                if alt:
                    lines.append(_place_line(alt, "소아 병상 있음"))
            lines.append("- **소아 병상**은 응급실 안에 아이만 따로 보는 자리예요(주로 큰 병원·소아전문응급의료센터). "
                         "소아 병상 정보가 없는 응급실도 일반 병상에서 아이를 보는 곳이 많아요.")
            lines.append("- 가기 전에 전화로 '지금 아이 진료가 되는지' 먼저 물어보세요. 병상보다 아이를 볼 의료진이 있는지가 중요해요.")
            lines.append("")
        if pharm:
            lines += ["### 💊 약국 (지금 문 연 곳)", *[_place_line(p) for p in pharm[:2]], ""]
        lines += ["### 📌 함께 알아 둘 것"]
        lines += calm119
        calm119 = []
        lines += ["**의사에게 먼저 묻고 싶다면**: 보건복지부 소아전문상담센터 '아이안심톡'에서 소아·응급 전문 의료진이 24시간 1:1로 답해요(12세 이하). "
                  "icaretok.nemc.or.kr", ""]
    if urgent:
        lines += ["**지금 바로 119에 연락하거나 응급실로 가세요.**", *[f"- {u}" for u in urgent], ""]
        if ers:
            lines += ["가까운 응급실", *[_place_line(e, e.get("level")) for e in ers[:2]], ""]
    elif see and see[0].startswith("⚠️"):
        lines += [f"**{see[0][2:].strip()}**", ""]
        see = see[1:]
    elif fh:
        lines += [(f"**열만 있다면**: {fh[0]}" if (open_rows or night_er) else f"**먼저**: {fh[0]}"), "", "집에서 이렇게 하세요"]
        keep = [l for l in fh[1] if l.startswith("- ") and ("체중에 맞춰" in l or "간격을 두고" in l or "설명서 보는 법" in l)]
        lines += [k.replace(" 먹인 시각을 \"해열제 먹였어\"로 기록해 두면 간격을 챙겨 드려요.", "") for k in keep] + [""]
        see = []
    elif not open_rows and not night_er:      # 문 연 곳(응급실 포함)을 이미 맨 위에 보여 줬으면 같은 말을 되풀이하지 않는다
        lines += ["**먼저**: 걱정되면 가까운 소아청소년과로 가세요.", ""]
    if see:
        lines += [f"- {x}" for x in see] + [""]
    lines += calm119
    calm119 = []
    if (open_rows or night_er) and not urgent:
        pass
    elif rows and known and not urgent:
        lines += [f"- 지금 진료하는 곳이 자료에 없어요. 응급의료포털 E-Gen(www.e-gen.or.kr)에서 찾거나 급하면 응급실로 가세요.", ""]
    elif not urgent and region:
        lines += ["- 응급의료포털 E-Gen(www.e-gen.or.kr)에서 지금 문 연 곳을 찾을 수 있어요.", ""]
    if region and ("서울" in region or (place and place[0] == "서울특별시")) and not urgent:
        gu = place[1] if place and len(place) > 1 else None
        mine = [m for m in _seoul_lines(gu) if ": " in m and not m.endswith("서울시 누리집).")]
        if gu and mine:
            lines += [f"- 서울시 {gu}: " + " · ".join(("우리아이 안심의원 " if "안심의원" in m else "우리아이 안심병원 " if "안심병원" in m else "")
                                                   + m.split(": ", 1)[1] + ("(평일 저녁)" if "안심의원" in m else "(24시간)" if "안심병원" in m else "") for m in mine)]
    _shown = list(open_rows or []) + (list(ers) if night_er else [])
    if not location and _shown and not urgent and not any("km" in r for r in _shown if isinstance(r, dict)):
        lines += ["- 지금 있는 동네나 역 이름을 알려 주시면 가까운 순으로, 거리와 함께 다시 골라 드려요."]
    lines += [("- 응급실 실시간 병상은 응급의료포털 E-Gen(https://www.e-gen.or.kr)에서도 볼 수 있어요. 갈지 판단이 어려우면 119 전화 상담(24시간)." if night_er else
               "- 진료 끝나는 시각보다 **접수가 먼저 마감**되는 곳이 많아요. 가기 전에 전화로 접수 마감 시각을 물어보세요. 실시간 확인은 응급의료포털 E-Gen(https://www.e-gen.or.kr), 갈지 판단이 어려우면 119 전화 상담(24시간)."), ""]
    if (open_rows or night_er) and not urgent:
        if lines and lines[-1] == "":
            lines.pop()
        lines += ["- 가 보셨다면 \"○○ 문 닫았어\" / \"진료 받았어\"라고 알려 주세요. 다른 부모님 안내에 반영돼요.", ""]
    lines += calm119
    lines += ["### 이어서 물어볼 수 있어요", "- \"자세히 보여 줘\" — 단계별 병원, 응급실 병상, 약국을 모두 보여 줘요",
              "- \"열 날 때 어떻게 해?\" — 질병관리청 발열 대처법을 아이 나이에 맞게 보여 줘요", ""]
    seoul = bool(region and ("서울" in region or (place and place[0] == "서울특별시")))
    lines += [_src_brief(SOURCE_IDS + (["seoul_night"] if seoul else []))]
    return "\n".join(lines) + "\n"


def render_night_care(region: str | None, place, rows: list[dict], data: dict | None, urgent: list[str],
                      see: list[str], open_rows: list[dict] | None = None, known: int = 0, when: str | None = None,
                      location: str | None = None, near_given: bool = False,
                      ers: list[dict] | None = None, pharm: list[dict] | None = None, months_old: int | None = None,
                      temp: float | None = None) -> str:
    from .care import CALL_TEXT
    from .nightcare import ROUTES, SOURCE_IDS
    lines = ["## 아이가 아플 때 갈 곳", ""]
    if urgent:
        lines += ["### 지금 바로 119에 연락하거나 응급실에 가세요", *[f"- {u}" for u in urgent], ""]
        lines += ["**먼저 챙길 일**: 지금 바로 119에 연락하거나 응급실로 가세요. 병원을 찾는 것보다 이게 먼저예요(이유는 아래).", ""]
        if ers:
            lines += ["### 가까운 응급실", *_er_lines(ers), ""]
    elif see and see[0].startswith("⚠️"):
        lines += [f"**먼저 챙길 일**: {see[0][2:].strip()}", ""]
        see = see[1:]
    elif (fh := _fever_home(months_old, temp, urgent, see)):
        lines += [f"**먼저 챙길 일**: {fh[0]} 진료가 필요하면 아래 '지금 문 연 곳'에서 찾으세요.", ""] + fh[1]
        see = []
    else:
        night = bool(when) and any(f" {h:02d}:" in f" {when}" for h in list(range(0, 7)) + [22, 23])
        lines += ["**먼저 챙길 일**: " + ("아래 '지금 문 연 곳'의 1단계(소아청소년과 전문의 의원)부터 찾고, 문 연 곳이 없으면 응급실로 가세요." if night else
                  ("가까운 소아청소년과로 가세요." + (" 아래 '지금 문 연 곳'에서 1단계(소아청소년과 전문의 의원)부터 찾으면 됩니다." if open_rows else ""))), ""]
    if see:
        lines += ["### 진료를 받아 보세요", *[f"- {s}" for s in see], ""]
    lines += [("### 바로 119 신호 (질병관리청)" if urgent else "### 혹시 이런 모습이 보이면 그때 119 (드물지만 알아 두세요, 질병관리청)"),
              "- 창백하거나 입술·손톱이 푸르스름함 · 처지거나 잘 깨지 않음 · 숨이 가쁘거나 끙끙거림",
              "- 눌러도 사라지지 않는 발진 · 5분 이상 이어지는 경련" + ("" if months_old is not None and months_old >= 3 else " · 생후 3개월 미만인데 38℃ 이상"), ""]
    lines += ["### 문 연 곳 찾기 (실시간)"]
    for name, url, how in ROUTES:
        lines.append(f"- **{name}**{' ' + url if url else ''}: {how}")
    lines.append("")
    if urgent and rows:                      # 119 신호가 있으면 일반 병원 목록을 보여 주지 않는다
        lines += ["- 위 신호가 있을 때는 동네 병원이 아니라 응급실(권역·지역응급의료센터)로 가야 합니다. 가까운 응급실은 위 표나 119에 물어보세요.", ""]
    elif rows and known:
        where = " ".join(x for x in place if x)
        lines += [f"### 지금 문 연 곳 ({where}, {when} 기준)"]
        if open_rows:
            from .nightcare import is_peds, TIERS
            if not location and any("km" in r for r in open_rows):
                lines.append("- 지금 위치에서 가까운 순입니다(거리는 직선거리).")
            if location:
                lines.append(f"- '{location}' 기준 가까운 순입니다" + ("(거리는 그 동네 가운데에서 잰 직선거리라 대략입니다)." if any("km" in r for r in open_rows) else "(주소에 그 동네 이름이 들어간 곳을 먼저 보여 줍니다)."))
            if near_given and place and any(not r.get("address", "").startswith(f"{place[0]} {place[1] or ''}".strip()) for r in open_rows):
                lines.append("- 지금 있는 곳에서 5km 안이면 이웃 시·군·구의 병의원도 함께 보여 드려요.")
            if any("tier" in r for r in open_rows):
                lines.append("- 가벼운 증상이면 1단계(소아청소년과 전문의가 있는 의원)부터 가 보세요. 의원에서 큰 병원 진료가 필요하다고 하면 위 단계로 옮깁니다.")
                dist = any("km" in r for r in open_rows)
                from .nightcare import map_link
                lines += ["", "| 단계 | 기관 | 오늘 진료 끝 | " + ("거리 | " if dist else "") + "전화 | 주소 | 길찾기 |",
                          "|---|---|---|" + ("---|" if dist else "") + "---|---|---|"]
                lines += [f"| {r['tier'] + 1}. {TIERS[r['tier']]} | {r.get('name','')}{' (상급종합·대학병원)' if r.get('cl') == '상급종합' else ''}{f" · 소아과 전문의 {r['psdr']}명" if r.get('psdr') and r.get('cl') == '의원' and r.get('ykiho') and not ('소아' in r.get('name', '')) else ''} | {r['closes']} | " + (f"{r['km']}km | " if dist and 'km' in r else ("- | " if dist else "")) +
                          f"{r.get('tel','')} | {_addr(r)} | {'[길찾기](' + map_link(r) + ')' if map_link(r) else ''} |" for r in open_rows]
                missing = [TIERS[i] for i in range(len(TIERS)) if not any(r["tier"] == i for r in open_rows)]
                if TIERS[3] in missing:
                    lines.append("- 종합병원·대학병원은 외래가 끝난 뒤에는 응급실로 갑니다. 가까운 응급실은 아래 표를 보세요.")
            else:
                lines += ["", "| 기관 | 구분 | 오늘 진료 끝 | 전화 | 주소 |", "|---|---|---|---|---|"]
                lines += [f"| {r.get('name','')} | {'소아청소년과' if is_peds(r) else '소아 진료 등록 ' + (r.get('kind') or '의원')} | {r['closes']} | {r.get('tel','')} | {r.get('address','')} |"
                          for r in open_rows]
            notes = [f"- {r['name']}: {r['note'][:70]}{'…' if len(r['note']) > 70 else ''}" for r in open_rows if r.get("note")]
            lines += ["", *notes] if notes else []
        else:
            lines.append(f"- 자료에 있는 {known}곳 가운데 이 시각에 진료하는 곳이 없습니다. 위 E-Gen에서 실시간으로 찾거나, 급하면 응급실로 가세요.")
        if open_rows and not near_given:
            lines += ["", "- 지금 있는 곳(동 이름, 건물, 역 이름)을 알려 주시면 가까운 순으로 다시 골라 드려요."]
        if ers and not urgent:
            lines += ["", "### 큰 병원이 필요하면: 가까운 응급실", *_er_lines(ers)]
        if pharm:
            from .nightcare import map_link as _ml
            lines += ["", "### 지금 문 연 약국", "| 약국 | 오늘 영업 끝 | " + ("거리 | " if any("km" in r for r in pharm) else "") + "전화 | 길찾기 |",
                      "|---|---|" + ("---|" if any("km" in r for r in pharm) else "") + "---|---|"]
            lines += [f"| {r['name']} | {r['closes']} | " + (f"{r['km']}km | " if "km" in r else "") + f"{r.get('tel','')} | " +
                      (f"[길찾기]({_ml(r)})" if _ml(r) else "") + " |" for r in pharm]
            lines.append("- 해열제 1회 양은 약 이름과 몸무게를 알려 주시면 식약처 허가 용법에서 찾아 드려요. 다른 약은 약사에게 물어보세요.")
        lines += ["", f"- 진료시간: 국립중앙의료원 자료({data.get('data_date') if str(data.get('data_date','')).startswith('실시간') else '기준일 ' + str(data.get('data_date'))}, 매일 새로 받음) · 병원 종류·전문의 수: 건강보험심사평가원. 임시 휴진이 있을 수 있으니 가기 전에 전화하세요.", ""]
    elif rows and any(r.get("week") for r in rows):
        lines += ["- 몇 시인지 알려 주시면(예: '밤 9시 기준') 그 시각에 진료하는 곳을 골라 드려요.", ""]
    elif rows:
        where = " ".join(x for x in place if x)
        lines += [f"### {where} 소아 진료 병의원 (자료 기준일 {data.get('data_date')})",
                  "| 기관 | 주소 | 전화 | 운영 |", "|---|---|---|---|"]
        lines += [f"| {r.get('name','')} | {r.get('address','')} | {r.get('tel','')} | {r.get('hours','')} |" for r in rows]
        lines += ["", "- 운영 시간은 자주 바뀝니다. 가기 전에 전화로 확인하세요.", ""]
    elif region:
        lines += [f"- '{region}'에서 지금 진료하는 병의원은 위 E-Gen에서 실시간으로 확인하세요.", ""]
    if region and ("서울" in region or (place and place[0] == "서울특별시")):
        gu = place[1] if place and len(place) > 1 else None
        near = [n for n, g in SEOUL_HOSPITAL_GU.items() if g == gu]
        mine = _seoul_lines(gu)
        lines += ["### 서울시 야간·휴일 소아 진료",
                  *([f"- **{gu}**: " + " · ".join(("우리아이 안심의원 " if "안심의원" in m else "우리아이 안심병원 " if "안심병원" in m else "") + m.split(": ", 1)[1]
                                       + ("(평일 저녁)" if "안심의원" in m else "(24시간)" if "안심병원" in m else "") for m in mine)]
                    if gu and not mine[0].startswith("- 우리아이 안심의원 ·") and not mine[0].endswith("서울시 누리집).") else
                    ["- 우리아이 안심의원(평일 저녁 소아과 전문의) · 안심병원(24시간) · 전문응급센터(중증 24시간)이 있습니다(서울시 누리집)."]),
                  *([f"- {gu} 안의 24시간 병원: {', '.join(near)}"] if near and not any("안심병원" in m for m in mine) else []), ""]
    lines += ["- 급하면 119. 판단이 어려울 때도 119에 전화하면 상담받을 수 있어요(24시간).", ""]
    lines += _follow_ups(["crying", "guide_fever"])
    seoul = bool(region and ("서울" in region or (place and place[0] == "서울특별시")))
    lines += ["**근거**", *_src_lines(SOURCE_IDS + (["seoul_night"] if seoul else []))]
    return "\n".join(lines)


# ── 한 번에 브리핑 ───────────────────────────────────────────
def _sections(md: str) -> dict[str, list[str]]:
    out, cur = {}, None
    for line in md.splitlines():
        if line.startswith("### "):
            cur = line[4:]
            out[cur] = []
        elif cur and line.startswith("- "):
            out[cur].append(line)
    return out


def _lead_line(md: str) -> str | None:
    for line in md.splitlines():
        if line.startswith("**") and "먼저" in line.split(":")[0]:
            return line.split(":", 1)[1].strip()
    return None


def render_briefing(birth: date, as_of: date, expected: bool, region: str | None, parts: dict) -> str:
    from .care import months_old
    lines = ["## 한눈에 보기", *_header(birth, as_of, expected)]
    if region:
        lines.append(f"- 사는 곳: {region}")
    lines.append("")
    due = parts["due"]
    if due.get("ok"):
        first = _lead_line(due["markdown"])
        if first:
            lines += [f"**먼저 챙길 일**: {first}", ""]
        dl = due["markdown"].splitlines()
        loss = next((l[2:] for l in dl if l.startswith("- ") and "받지 못합니다" in l), None)
        if loss:
            lines += [f"**놓치면 손해**: {loss}", ""]
        else:                                    # 60일 기한이 이미 지난 경우: 지금 바로 신청하라는 말을 맨 위로
            ended = next((l[2:] for l in dl if l.startswith("- 아동수당·부모급여 신청") and "기간이 끝났어요" in l), None)
            late = next((l[2:] for l in dl if l.startswith("- ") and "아직 신청하지 않았다면" in l), None)
            if ended and late and (as_of - birth).days <= 120:       # 기한이 지난 지 두 달이 안 됐을 때만 맨 위에 경고
                lines += [f"**⚠️ 지금 바로**: {ended.split(' (')[0]}. {late}", ""]
        secs = _sections(due["markdown"])
        for title, items in secs.items():
            if title.startswith(("알아둘 점", "이어서")) or not items:
                continue
            items = [i for i in items if "받지 못합니다" not in i]
            if not items:
                continue
            lines += [f"### {title}", *items[:2]]
            if len(items) > 2:
                lines.append(f"- 그 밖에 {len(items) - 2}건 — '지금 챙길 일 알려 줘'로 모두 볼 수 있어요")
            lines.append("")
    pay = parts["pay"]
    if pay.get("ok") and pay.get("allowance") and pay["allowance"]["age"] is not None:
        a = pay["allowance"]
        from .money import won
        lines += ["### 돈", f"- 부모급여 지금 월 {won(a['monthly'])}, 남은 기간 모두 {won(a['total_left'])}",
                  "- 육아휴직 급여는 '월급 300만원이면 육아휴직 급여 얼마야?'처럼 물어보세요", ""]
    if region:
        loc = parts.get("local", {})
        lines.append("### 우리 지역 지원")
        if loc.get("ok"):
            f = _lead_line(loc["markdown"])
            lines.append(f"- {f}" if f else "- '우리 지역 지원 보여 줘'로 자세히 볼 수 있어요")
        else:
            lines.append("- 지역 지원 목록은 서버에 공공데이터를 내려받으면 함께 보여 드립니다. 지금은 정부24 보조금24와 시·군·구 누리집에서 확인하세요.")
        lines.append("")
        cc = parts.get("childcare", {})
        lines.append("### 어린이집")
        if cc.get("ok"):
            f = _lead_line(cc["markdown"])
            lines.append(f"- {f}" if f else "- 입소 대기 신청은 아이사랑(임신육아종합포털)에서 합니다.")
        else:
            lines.append("- 어린이집 목록은 서버에 공공데이터를 내려받으면 함께 보여 드립니다. 입소 대기 신청은 아이사랑(임신육아종합포털)에서 합니다.")
        lines.append("")
    kg = parts["kinder"]
    if kg.get("ok"):
        nxt = next((p for p in kg["plan"] if p["status"] != "지났음"), None)
        if nxt:
            lines += ["### 유치원", f"- {nxt['class']}은 {nxt['school_year']}학년도, 신청은 {nxt['apply_around']}(유보통합포털)", ""]
    if not expected:
        m = months_old(birth, as_of)
        tips = []
        if m < 12:
            tips.append('"안전하게 재우는 법" — 돌 전 잠자리(질병관리청)')
        if 3 <= m < 13:
            tips.append('"이유식 어떻게 시작해" — 시기별 이유식(질병관리청)')
        if m < 36:
            ex = "키 60cm 몸무게 6kg" if m < 4 else "키 70cm 몸무게 8kg" if m < 10 else "키 80cm 몸무게 11kg"
            tips.append(f'"{ex} 남아" — 성장 백분위')
        tips.append('"발달 어떤지" — 이 시기 발달과 상담이 필요한 신호')
        lines += ["### 이 시기 육아", *[f"- {t}" for t in tips], ""]
    if not region:
        lines += ["사는 시·군·구를 알려 주시면 우리 지역 지원과 어린이집도 함께 보여 드립니다.", ""]
    lines += _follow_ups(["calendar", "detail_due", "night"])
    lines += ["**근거**", "- 각 항목은 이 서비스의 개별 도구(질병관리청·보건복지부·교육부·고용노동부 기준) 결과를 모은 것입니다. 자세한 근거는 항목별로 물어보면 함께 보여 드립니다."]
    return "\n".join(lines)


# ── 끝낼 수 있게 ────────────────────────────────────────────
def render_how_to(key: str | None, asked: str | None, deadlines: list[dict], birth, as_of, expected: bool) -> str:
    from datetime import date as _d
    from .howto import TASKS
    if key is None:
        lines = ["## 이렇게 하면 끝나요", ""]
        if asked:
            lines += [f"'{asked}'의 신청 방법은 아직 없습니다. 아래에서 골라 주세요.", ""]
        lines += ["### 고를 수 있는 일", *[f"- {t['title']}" for t in TASKS.values()], ""]
        lines += _follow_ups(["howto_birth", "due"])
        return "\n".join(lines)
    t = TASKS[key]
    lines = [f"## 이렇게 하면 끝나요: {t['title']}"]
    if birth:
        lines += _header(birth, as_of, expected)
    lines.append("")
    active, passed = [], []
    for d in deadlines or []:
        left = (_d.fromisoformat(d["end"]) - as_of).days
        (active if left >= 0 else passed).append(f"{d['title']} {d['end']}까지" + (f"({left}일 남음)" if left >= 0 else f"({-left}일 지남)"))
    deadlines = active
    if active:
        lines += [f"**먼저 볼 것**: {' · '.join(active)}.", ""]
    from .howto import why_lines
    why = why_lines(key, birth)
    if passed and key == "birth_report" and not active:
        why = ["아직 신청하지 않았다면 지금 바로 하세요. 60일이 지나 신청하면 신청한 달부터 받습니다(그 전 달 치는 받지 못합니다)."] + why
    if passed:
        why = why + [f"이미 지난 기한: {' · '.join(passed)}. 지났어도 신청할 수 있는 것은 아래 순서대로 하면 됩니다."]
    if not deadlines:
        lines += [f"**먼저 볼 것**: {why[0]}", ""]
    rest = why[1:] if not deadlines else why
    if rest:
        lines += [*[f"- {x}" for x in rest], ""]
    lines += ["### 준비물", *[f"- {x}" for x in t["bring"]], ""]
    lines += ["### 이렇게 하세요"]
    lines += [f"{i}. **{name}**: {how}" for i, (name, how) in enumerate(t["steps"], 1)]
    lines.append("")
    lines += ["### 하고 나서", *[f"- {x}" for x in t["after"]]]
    if t.get("who"):
        lines.append(f"- {t['who']}")
    lines += [f"- 비용: {t['fee']}", ""]
    lines += ["### 바로가기", *[f"- {name}: {url}" for name, url in t["links"]], ""]
    lines += _follow_ups(["due", "calendar", "howto_more"])
    lines += ["**근거**", *_src_lines(t["sources"]), "- 기관 안내가 바뀔 수 있으니 신청 전에 바로가기 화면에서 한 번 더 확인하세요."]
    return "\n".join(lines)
