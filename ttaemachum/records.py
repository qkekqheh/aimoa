"""이용자가 말한 '이미 맞은 접종·받은 검진'을 항목 id로 바꾼다.

도구는 접종 기록을 조회하지 않는다. 대신 이용자가 대화에서 말한 기록
("6개월 접종까지 다 맞았어요", "B형간염, BCG", "DTaP 3차", "건강검진 2차", "5가 2차", "돌 전 접종")을 받아
그 항목을 답에서 빼거나(지금 챙길 일·캘린더) '맞음'으로 표시한다(전체 일정표).

잘못 빼는 것이 남겨 두는 것보다 위험하므로 확실할 때만 뺀다.
- '안 맞았어요', '아직', '빼고'처럼 맞지 않았다는 뜻일 수 있는 말이 있으면 그 기록은 읽지 않는다.
- 이름 뒤에 조사가 아닌 말이 붙으면(예: '치과 검진', 'A형 독감', '15가') 다른 뜻일 수 있어 읽지 않는다.
- 권장 기간이 아직 시작하지 않은 차수는 맞았다고 보지 않는다.
- 알아듣지 못한 말은 그대로 되돌려 알린다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import rules
from .dates import add_months
from .engine import flu_season_note


@dataclass
class Records:
    given: bool = False                              # 기록을 말했는지
    ids: set = field(default_factory=set)            # 마친 것으로 볼 항목 id
    applied: list = field(default_factory=list)      # 알아들은 기록(보여 줄 이름)
    unknown: list = field(default_factory=list)      # 알아듣지 못한 말(쓴 그대로)
    kept: list = field(default_factory=list)         # 'N개월까지'에서 기간이 길어 남겨 둔 접종 이름


def tokens(done) -> list[str]:
    """기록을 하나씩 나눈다. 쉼표로 이은 글이나 목록을 받는다. '1,2차'처럼 숫자 사이 쉼표는 나누지 않는다."""
    if done is None:
        return []
    if isinstance(done, (list, tuple)):
        done = ",".join(str(d) for d in done)
    text = re.sub(r"(\d)\s*[,，、]\s*(?=\d)", r"\1·", str(done))
    return [t.strip() for t in re.split(r"[,，、;]", text) if t.strip()]


def _clean(text: str) -> str:
    s = re.sub(r"\s+", "", text.lower())
    s = re.sub(r"\d+개월", "", s)
    s = re.sub(r"[\d·~\-]*\d+(차|회)", "", s)
    for word in sorted(rules.RECORD_NOISE, key=len, reverse=True):
        s = s.replace(word, "")
    return s.strip(".!~·-")


def _find_groups(name: str) -> list[str] | None:
    """이름 그대로이거나, 이름 뒤에 조사 같은 말(RECORD_TAILS)만 붙은 경우에만 찾는다."""
    if not name:
        return None
    if name in rules.RECORD_ALIASES:
        return list(rules.RECORD_ALIASES[name])
    for alias in sorted(rules.RECORD_ALIASES, key=len, reverse=True):
        if name.startswith(alias) and name[len(alias):] in rules.RECORD_TAILS:
            return list(rules.RECORD_ALIASES[alias])
    return None


def _birthday_months(name: str) -> int | None:
    for word in sorted(rules.RECORD_BIRTHDAY, key=len, reverse=True):
        if name == word or (name.startswith(word) and name[len(word):] in rules.RECORD_TAILS):
            return rules.RECORD_BIRTHDAY[word]
    return None


def _group_ids(items, group: str, dose: int | None, as_of: date) -> list[str]:
    """묶음에 든 항목 가운데 권장 기간이 시작한 것. 차수를 말했으면 그 차수까지만."""
    out = []
    for it in items:
        for prefix in rules.RECORD_GROUPS[group][1]:
            m = re.fullmatch(re.escape(prefix) + r"(\d*)", it.id)
            if m is None:
                continue
            number = int(m.group(1)) if m.group(1) else 1
            started = it.start is not None and it.start <= as_of
            if started and (dose is None or number <= dose):
                out.append(it.id)
            break
    return out


def _max_dose(items, group: str) -> int:
    """일정에 있는 그 묶음의 가장 큰 차수(없으면 0)."""
    best = 0
    for it in items:
        for prefix in rules.RECORD_GROUPS[group][1]:
            m = re.fullmatch(re.escape(prefix) + r"(\d*)", it.id)
            if m is not None:
                best = max(best, int(m.group(1)) if m.group(1) else 1)
                break
    return best


def _je_type_mismatch(compact: str, items) -> bool:
    """일본뇌염 백신 종류를 말했는데 일정의 종류와 다르면 True(그 기록은 읽지 않는다)."""
    said_live = "생백신" in compact or "약독화" in compact or "일본뇌염생" in compact
    said_inactivated = "불활성화" in compact or "사백신" in compact
    has_live = any(it.id.startswith("ljev") for it in items)
    has_inactivated = any(it.id.startswith("ijev") for it in items)
    return (said_live and not has_live) or (said_inactivated and not has_inactivated)


def _through_months(items, birth: date, n: int, as_of: date) -> tuple[list[str], list[str]]:
    """'생후 N개월까지 다 맞았다': 마친 것으로 볼 접종 id와, 기간이 길어 남겨 둔 접종 이름."""
    limit = min(add_months(birth, n), as_of)
    last = add_months(birth, n + rules.RECORD_MONTHS_GRACE) - timedelta(days=1)
    done, kept = [], []
    for it in items:
        if it.category != "접종" or it.kind != "action" or it.id == "flu" or it.start is None or it.start > limit:
            continue
        if it.end is not None and it.end <= last:
            done.append(it.id)
        else:
            kept.append(it.id)
    return done, kept


TASK_DONE = [   # 접종이 아닌 '한 일'(말한 그대로 알아듣는다)
    (("출생신고",), "birth_report", "출생신고"),
    (("부모급여신청", "아동수당신청", "부모급여", "아동수당", "행복출산"), "retro_apply", "아동수당·부모급여 신청"),
    (("첫만남",), "first_meet", "첫만남이용권"),
]


def read_done(done, items, birth: date, as_of: date) -> Records:
    parts = tokens(done)
    rec = Records(given=bool(parts))
    kept_ids: list[str] = []
    last_groups = None
    for raw in parts:
        compact = re.sub(r"\s+", "", raw.lower())
        if any(word in compact for word in rules.RECORD_NEGATION):
            if raw not in rec.unknown:
                rec.unknown.append(raw)
            last_groups = None
            continue
        task = next((tid for words, tid, lab in TASK_DONE if any(w in compact for w in words)), None)
        if task:                                  # '출생신고 했어요', '부모급여 신청했어요'
            hit = [it for it in items if it.id == task]
            if hit:
                rec.ids.add(task)
                lab = next(l for w, t, l in TASK_DONE if t == task)
                if lab not in rec.applied:
                    rec.applied.append(lab)
            last_groups = None
            continue
        doses = [int(d) for d, _ in re.findall(r"(\d+)(차|회)", compact)]   # '1차~3차'는 3차까지
        months_m = re.search(r"(\d+)개월", compact)
        name = _clean(raw)
        groups = _find_groups(name)
        if groups is None and not name and doses and last_groups:
            groups = last_groups              # 'B형간염 1차, 2차'의 '2차'
        birthday = _birthday_months(name) if groups is None else None
        if groups is None and birthday is None and name in rules.RECORD_NOW:     # '지금까지 다 맞았어'
            birthday = max(0, (as_of.year - birth.year) * 12 + as_of.month - birth.month - (as_of.day < birth.day))
        label = None
        if groups:
            n = max(doses) if doses else None
            too_big = n is not None and (n > rules.RECORD_MAX_DOSE or n < 1
                                         or (len(groups) > 1 and n > rules.RECORD_COMBO_MAX_DOSE)
                                         or n > max(_max_dose(items, g) for g in groups))
            mismatch = groups == ["je"] and _je_type_mismatch(compact, items)
            if not too_big and not mismatch:
                for g in groups:
                    if g == "flu" and flu_season_note(birth, as_of) is None:
                        continue              # 절기가 아니면 '이번 절기에 맞았다'로 볼 수 없다
                    rec.ids.update(_group_ids(items, g, n, as_of))
                names = "·".join(rules.RECORD_GROUPS[g][0] for g in groups)
                if n is not None:
                    label = f"{names} {n}차까지"
                elif groups == ["flu"]:
                    label = f"{names}(이번 절기)"
                else:
                    label = f"{names}(지금까지 시작된 차수 모두)"
                last_groups = groups
        elif (months_m and not name) or birthday is not None:
            n = birthday if birthday is not None else int(months_m.group(1))
            if n <= rules.RECORD_MAX_MONTHS:
                ids, kept = _through_months(items, birth, n, as_of)
                rec.ids.update(ids)
                kept_ids += kept
                label = ({11: "돌 전 접종", 12: "돌 접종까지"}.get(birthday) or f"생후 {n}개월까지의 접종") if birthday is not None \
                    else f"생후 {n}개월까지의 접종"
            last_groups = None
        if label is None:
            if raw not in rec.unknown:
                rec.unknown.append(raw)
            continue
        if label not in rec.applied:
            rec.applied.append(label)
    if "rv1" in rec.ids and any(it.id == "rv_start_limit" for it in items):
        rec.ids.add("rv_start_limit")      # 로타 1차를 맞았으면 '시작할 수 있는 마지막 날'은 지난 일이다
    rec.kept = [it.title for it in items if it.id in kept_ids and it.id not in rec.ids]
    return rec


def _count(rec: Records, items) -> tuple[int, bool, bool]:
    marked = [it for it in items if it.id in rec.ids and it.id != "rv_start_limit"]
    return (len(marked), any(it.category == "접종" for it in marked),
            any(it.category == "검진" for it in marked))


def record_lines(rec: Records, items, *, schedule: bool = False, short: bool = False) -> list[str]:
    """답 머리에 붙이는 '알려 주신 기록' 줄."""
    if not rec.given:
        return []
    out = []
    if rec.applied:
        count, has_vaccine, has_checkup = _count(rec, items)
        if count == 0:
            tail = "이 답에 해당하는 항목이 없어 그대로 두었습니다."
        elif schedule and not short:
            mark = "'맞음'·'받음'" if has_vaccine and has_checkup else ("'받음'" if has_checkup else "'맞음'")
            tail = f"{count}건을 표에 {mark}으로 표시했습니다."
        elif schedule:
            tail = f"{count}건을 이미 마친 것으로 보고 표에서 뺐습니다."
        else:
            tail = f"{count}건을 이미 마친 것으로 보고 뺐습니다."
        out.append(f"- 알려 주신 기록: {', '.join(rec.applied)} → {tail}")
    if rec.kept:
        out.append(f"- 권장 기간이 길어 맞았는지 알 수 없는 접종은 남겨 두었습니다: {', '.join(rec.kept)}")
    if rec.unknown:
        out.append(f"- 알아듣지 못한 기록: {', '.join(rec.unknown)} (그대로 두었습니다)")
    return out
