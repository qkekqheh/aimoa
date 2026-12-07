"""캘린더 파일(.ics, RFC 5545) 만들기.

어느 캘린더 앱에서나 열 수 있다(톡캘린더, 구글 캘린더, 애플 캘린더, 네이버 캘린더).
같은 입력이면 글자 하나까지 같은 파일이 나오도록 UID와 DTSTAMP를 입력값으로만 만든다.
"""
from __future__ import annotations

import hashlib
from datetime import date, timedelta

from . import rules
from .engine import Item, group_visits

PRODID = "-//aimoa//child schedule//KO"


def _esc(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _fold(line: str) -> str:
    """한 줄이 75옥텟을 넘으면 접는다(RFC 5545 3.1). 한글이 깨지지 않게 글자 단위로 센다.

    접힌 줄이 공백으로 끝나면 복사·붙여 넣기에서 그 공백이 사라지기 쉽다(작은 모델 시험에서 확인).
    그래서 줄 끝 공백은 다음 줄 앞(접기 표시 공백 뒤)으로 옮긴다. 펼치면 접기 표시 공백 하나만
    지워지므로 내용은 그대로다.
    """
    out, cur, size, head = [], "", 0, ""
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > 73:
            body = cur[len(head):]
            kept = body.rstrip(" \t")
            moved = body[len(kept):]
            if not kept or 1 + len(moved) + n > 73:   # 줄이 공백뿐이거나 옮기면 넘칠 때는 그대로 둔다
                kept, moved = body, ""
            out.append(head + kept)
            head = " "
            cur = head + moved + ch
            size = 1 + len(moved) + n
        else:
            cur, size = cur + ch, size + n
    out.append(cur)
    return "\r\n".join(out)


def _uid(birth: date, key: str) -> str:
    digest = hashlib.sha1(f"{birth.isoformat()}|{key}".encode("utf-8")).hexdigest()[:20]
    return f"{digest}@aimoa"


def _event(birth: date, as_of: date, key: str, day: date, summary: str, description: str) -> list[str]:
    stamp = as_of.strftime("%Y%m%dT000000Z")
    return [
        "BEGIN:VEVENT",
        f"UID:{_uid(birth, key)}",
        f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
        f"DTEND;VALUE=DATE:{(day + timedelta(days=1)).strftime('%Y%m%d')}",
        f"SUMMARY:{_esc(summary)}",
        f"DESCRIPTION:{_esc(description)}",
        "TRANSP:TRANSPARENT",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_esc(summary)}",
        "TRIGGER:-PT15H",          # 전날 오전 9시
        "END:VALARM",
        "END:VEVENT",
    ]


def build_events(birth: date, as_of: date, items: list[Item], months_ahead: int,
                 count_from: date | None = None) -> list[dict]:
    """캘린더에 넣을 일정 목록. 기준일 이후에 시작하거나 끝나는 것만 담는다.

    기간(months_ahead)은 보통 기준일부터 세고, count_from을 주면(출산 예정일) 그날부터 센다.
    """
    from .dates import add_months
    horizon = add_months(count_from or as_of, months_ahead)
    events: list[dict] = []

    actions = [i for i in items if i.kind == "action" and i.id != "flu"
               and i.start and as_of <= i.start <= horizon]
    for g in group_visits(actions):
        titles = " · ".join(i.title for i in g["items"])
        if g["end"] and g["show_end"]:
            period = f"권장 기간: {g['start'].isoformat()} ~ {g['end'].isoformat()} ({g['label']})"
        else:
            period = f"{g['start'].isoformat()}부터 ({g['label']})"
        notes = []
        for i in g["items"]:
            notes += [n for n in i.notes if n not in notes]
        desc = "\n".join([period, *notes, rules.WHERE["접종"], rules.DISCLAIMER])
        events.append(dict(key="v|" + "|".join(i.id for i in g["items"]), date=g["start"],
                           summary=f"[접종 시작] {titles}", description=desc))

    # 기준일에 이미 권장 기간이 시작된 접종은 '권장 기간 마지막 날'로 넣어 잊지 않게 한다
    open_now = [i for i in items if i.kind == "action" and i.id != "flu" and i.show_end
                and i.start and i.end and i.start < as_of <= i.end <= horizon]
    for g in group_visits(open_now):
        titles = " · ".join(i.title for i in g["items"])
        desc = "\n".join([f"권장 기간: {g['start'].isoformat()} ~ {g['end'].isoformat()} ({g['label']})",
                          "이미 맞았다면 이 일정은 지우세요.", rules.WHERE["접종"], rules.DISCLAIMER])
        events.append(dict(key="ve|" + "|".join(i.id for i in g["items"]), date=g["end"],
                           summary=f"[접종 권장 기간 끝] {titles}", description=desc))

    # 인플루엔자: 절기 무료 접종 시작일·마지막 날(생후 6개월이 지나는 아이만)
    if any(i.id == "flu" for i in items):
        for fs in rules.FLU_SEASONS:
            start, end = date.fromisoformat(fs["start"]), date.fromisoformat(fs["end"])
            if not (date.fromisoformat(fs["born_from"]) <= birth <= date.fromisoformat(fs["born_to"])):
                continue
            six = add_months(birth, 6)
            if six > end:
                continue
            first = max(start, six)
            desc = "\n".join([fs["text"], "처음 맞는 해(9세 미만)에는 4주 간격으로 2회 맞습니다. 1차를 맞은 날로부터 4주 뒤 2차를 예약하세요.",
                               rules.WHERE["접종"], rules.DISCLAIMER])
            if as_of <= first <= horizon:
                events.append(dict(key=f"flu|s|{fs['name']}", date=first,
                                   summary=f"[접종 시작] 인플루엔자({fs['name']})", description=desc))
            if as_of <= end <= horizon:
                events.append(dict(key=f"flu|e|{fs['name']}", date=end,
                                   summary=f"[접종 마감] 인플루엔자 무료 접종 마지막 날({fs['name']})", description=desc))

    for it in items:
        if it.kind != "deadline" or it.end is None:
            continue
        where = rules.WHERE[it.category]
        if it.category == "검진":
            if as_of <= it.start <= horizon:
                events.append(dict(
                    key=f"s|{it.id}", date=it.start, summary=f"[검진 시작] {it.title}",
                    description="\n".join([f"검진 기간: {it.start.isoformat()} ~ {it.end.isoformat()} ({it.label})",
                                           rules.CHECKUP_NOTE, where])))
            if as_of <= it.end <= horizon:
                events.append(dict(
                    key=f"e|{it.id}", date=it.end, summary=f"[검진 마감] {it.title} 마지막 날",
                    description="\n".join([f"검진 기간: {it.start.isoformat()} ~ {it.end.isoformat()} ({it.label})",
                                           rules.CHECKUP_NOTE, where])))
        elif as_of <= it.end <= horizon:
            events.append(dict(
                key=f"e|{it.id}", date=it.end, summary=f"[기한] {it.title}",
                description="\n".join([f"{it.label} · {it.end.isoformat()}까지", *it.notes, where])))
    events.sort(key=lambda e: (e["date"], e["key"]))
    return events


def build_ics(birth: date, as_of: date, events: list[dict]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:우리 아이 접종·검진·지원금 일정"]
    for e in events:
        lines += _event(birth, as_of, e["key"], e["date"], e["summary"], e["description"])
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"
