"""우리 지역 육아 지원: 국가(중앙부처)와 지자체(시·도, 시·군·구) 복지서비스를 한 번에 보여 준다.

자료는 복지로(한국사회보장정보원)의 '중앙부처 복지서비스'와 '지자체 복지서비스' 오픈 API에서
제출 직전에 한 번 내려받아 data/welfare.json에 담아 둔 것이다(scripts/fetch_welfare.py).
심사·이용 중에는 외부 API를 부르지 않는다. 그래서 같은 입력이면 늘 같은 답이 나오고,
바깥 서비스가 멈춰도 이 도구는 멈추지 않는다.

금액이나 자격은 계산하지 않는다. 복지로 원문 요약, 신청 방법, 원문 링크, 자료 기준일만 보여 준다.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from datetime import date
from pathlib import Path

from .dates import add_years

DATA_PATH = Path(os.environ.get("WELFARE_DATA") or Path(__file__).parent / "data" / "welfare.json")

# 시·도 정식 이름과 이용자가 흔히 쓰는 줄임말
SIDO: dict[str, tuple[str, ...]] = {
    "서울특별시": ("서울", "서울시"),
    "부산광역시": ("부산", "부산시"),
    "대구광역시": ("대구", "대구시"),
    "인천광역시": ("인천", "인천시"),
    "광주광역시": (),                      # '광주'·'광주시'는 경기도 광주시와 겹쳐서 되묻는다
    "대전광역시": ("대전", "대전시"),
    "울산광역시": ("울산", "울산시"),
    "세종특별자치시": ("세종", "세종시"),
    "경기도": ("경기",),
    "강원특별자치도": ("강원", "강원도"),
    "충청북도": ("충북",),
    "충청남도": ("충남",),
    "전북특별자치도": ("전북", "전라북도"),
    "전라남도": ("전남",),
    "경상북도": ("경북",),
    "경상남도": ("경남",),
    "제주특별자치도": ("제주", "제주도"),
}

# 생애주기 이름(복지로 표기). 비교할 때는 공백과 가운뎃점을 뺀다.
LIFE_PREGNANCY = "임신·출산"
LIFE_INFANT = "영유아"
LIFE_CHILD = "아동"

SOURCE_TEXT = "복지로 중앙부처·지자체 복지서비스(한국사회보장정보원), 정부24 보조금24 공공서비스 정보(행정안전부)"


class RegionError(ValueError):
    def __init__(self, message: str, hint: str):
        super().__init__(message)
        self.hint = hint


def _norm(text: str) -> str:
    return re.sub(r"[\s·ㆍ・.,]", "", str(text or ""))


_cache: dict[str, dict] = {}


def load(path: Path | None = None) -> dict | None:
    """내려받아 둔 자료. 없으면 None."""
    p = Path(path or DATA_PATH)
    key = str(p)
    if key not in _cache:
        if not p.exists():
            return None
        _cache[key] = _normalize(json.loads(p.read_text(encoding="utf-8")))
    return _cache[key]


def _normalize(data: dict) -> dict:
    """2026년 '전남광주통합특별시'로 온 지역 사업을 옛 시·도 이름으로 나눈다.
    구 단위·'광주' 부서는 광주광역시, 시·군 단위·'전라남도' 사업은 전라남도, 통합시 전체 사업은 두 곳 모두에 넣는다.
    시·군·구 이름이 '-'이거나 교육청인 것은 시·도 사업으로 본다."""
    out = []
    for s in data.get("local", []):
        if s.get("sgg") in ("-",) or str(s.get("sgg", "")).endswith("교육청"):
            s["sgg"] = ""
        if s.get("ctpv") != "전남광주통합특별시":
            out.append(s); continue
        text = f"{s.get('name', '')} {s.get('dept', '')}".replace("전남광주통합특별시", "")
        if str(s.get("sgg", "")).endswith("구"):
            out.append({**s, "ctpv": "광주광역시"})
        elif s.get("sgg") or re.search(r"(?<!광주)\S{1,3}[시군](\s|$)", text) or "전라남도" in text or "전남" in text:
            out.append({**s, "ctpv": "전라남도"})
        elif "광주" in text:
            out.append({**s, "ctpv": "광주광역시"})
        else:
            out += [{**s, "ctpv": "광주광역시"}, {**s, "ctpv": "전라남도"}]
    data["local"] = out
    return data


def regions(data: dict) -> dict[str, set[str]]:
    """자료에 나오는 시·도 → 시·군·구 이름들."""
    out: dict[str, set[str]] = {s: set() for s in SIDO}
    for s in data.get("local", []):
        ctpv, sgg = s.get("ctpv") or "", s.get("sgg") or ""
        if ctpv:
            out.setdefault(ctpv, set())
            if sgg:
                out[ctpv].add(sgg)
    for sd, sg in _NEW_SGG:                         # 행정구역 개편으로 새로 생긴 구(자료에 아직 없을 수 있음)
        out.setdefault(sd, set()).add(sg)
    return out


# 2026-07-01 인천 행정체제 개편(「인천광역시 제물포구·영종구 및 검단구 설치 등에 관한 법률」): 중구·동구 → 제물포구·영종구, 서구 → 서해구·검단구
_NEW_SGG = (("인천광역시", "제물포구"), ("인천광역시", "영종구"), ("인천광역시", "서해구"), ("인천광역시", "검단구"))


def _match_sido(text: str) -> tuple[str | None, str]:
    """맨 앞의 시·도 이름을 찾아 (정식 이름, 나머지)를 돌려준다."""
    t = _norm(text)
    names = [(full, full) for full in SIDO] + [(alias, full) for full, aliases in SIDO.items() for alias in aliases]
    for name, full in sorted(names, key=lambda x: -len(x[0])):
        if t.startswith(name):
            return full, t[len(name):]
    return None, t


def _match_sgg(rest: str, names: set[str]) -> list[str]:
    """나머지 글에서 시·군·구 이름을 찾는다. '하남', '하남시', '수원시영통구'를 모두 받는다."""
    if not rest:
        return []
    exact = [n for n in names if _norm(n) == rest]
    if exact:
        return exact
    bare = [n for n in names if re.sub(r"(시|군|구)$", "", _norm(n)) == rest]
    if bare:
        return bare
    prefix = [n for n in names if rest.startswith(_norm(n))]      # '수원시영통구' → '수원시'
    if prefix:
        longest = max(len(_norm(n)) for n in prefix)
        return [n for n in prefix if len(_norm(n)) == longest]
    return []


def _all_sgg_codes() -> list[str]:
    import json
    from pathlib import Path
    try:
        return list(json.loads((Path(__file__).parent / "data" / "sgg_codes.json").read_text(encoding="utf-8")))
    except Exception:                                 # noqa: BLE001
        return []


def resolve_region(text: str, data: dict, table: dict[str, set[str]] | None = None) -> tuple[str, str | None]:
    """'경기도 하남시', '하남', '서울 중랑구', '세종' → (시·도, 시·군·구 또는 None).
    table을 주면 그 시·도 → 시·군·구 표로 찾는다(어린이집 자료처럼 다른 자료에도 쓴다)."""
    raw = str(text or "").strip()
    if not raw:
        raise RegionError("사는 지역이 필요합니다.", "사는 시·군·구를 알려 주세요. 예: 수원시, 서울 마포구")
    st = re.fullmatch(r"(.+?)역(?:\s*(?:근처|부근|쪽|앞|인근))?", raw.replace(" ", ""))
    if st and st.group(1) in _STATION:                # 이름이 겹치거나 시·도 이름과 같은 큰 역(서울역·부산역·홍대입구역…)
        return _STATION[st.group(1)]
    from .childcare import _NICK                      # 부모가 부르는 동네 이름(일산·분당·판교·동탄…)
    nk = re.sub(r"(동|신도시|지역)$", "", raw.replace(" ", ""))
    if nk in _NICK:
        a, b = _NICK[nk].split("|")
        raw = a if a == b else f"{a} {b}"
    m = re.match(r"^\s*전남광주(?:통합)?특별시\s+(\S+)\s*$", raw)   # 2026-07 출범: 예전 광주 5개 구·전남 22개 시군
    if m:
        raw = (f"광주광역시 {m.group(1)}" if m.group(1) in ("동구", "서구", "남구", "북구", "광산구") else f"전라남도 {m.group(1)}")
    m = re.match(r"^\s*광주(?:시)?\s+(\S+구)\s*$", raw)       # '광주 서구'는 구가 있는 광주광역시
    if m:
        raw = f"광주광역시 {m.group(1)}"
    if _norm(raw) in ("광주", "광주시"):
        raise RegionError("'광주'는 광주광역시와 경기도 광주시 두 곳이 있습니다.",
                          "광주광역시인지 경기도 광주시인지 알려 주세요.")
    if table is None:                                 # 복지 자료에 서비스가 없는 시·군·구(예: 대구 수성구)도 찾도록 전국 시·군·구 표를 더한다
        table = {k: set(v) for k, v in regions(data).items()}
        for key in _all_sgg_codes():
            sd, sg = key.split("|", 1)
            if not sg or " " in sg or (sd == "인천광역시" and sg in ("중구", "동구", "서구")):   # 세종(시·군·구 없음)·인천 개편 전 이름은 빼기
                continue
            if sd in table or not table:
                table.setdefault(sd, set()).add(sg)
    sido, rest = _match_sido(raw)
    # '부산진구', '서울' 없이 '중구'처럼 시·도 줄임말과 시군구 이름이 겹치면 시군구로 다시 읽는다
    if sido and rest and not _match_sgg(rest, table.get(sido, set())):
        whole = _match_sgg(_norm(raw), set().union(*table.values()))
        if whole:
            sido, rest = None, _norm(raw)
    if sido == "인천광역시" and rest:                  # 2026-07-01 개편 전 이름
        old = _norm(rest)
        if old in ("동구", "인천동구"):
            return sido, "제물포구"
        if old in ("중구", "인천중구"):
            raise RegionError("인천 중구는 2026년 7월 1일부터 제물포구(내륙)와 영종구(영종도·용유·무의)로 나뉘었습니다.",
                              "영종도면 '영종구', 그 밖이면 '제물포구'라고 알려 주세요.")
        if old in ("서구", "인천서구"):
            raise RegionError("인천 서구는 2026년 7월 1일부터 서해구와 검단구로 나뉘었습니다.",
                              "검단 지역이면 '검단구', 그 밖이면 '서해구'라고 알려 주세요.")
    if sido:
        if not rest:
            return sido, None
        found = _match_sgg(rest, table.get(sido, set()))
        if len(found) == 1:
            return sido, found[0]
        raise RegionError(f"'{raw}'에서 {sido}의 시·군·구를 찾지 못했습니다.",
                          "시·군·구 이름을 다시 알려 주세요. 예: 경기도 수원시")
    hits = sorted({(s, n) for s, names in table.items() for n in _match_sgg(rest, names)})
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        options = ", ".join(f"{s} {n}" for s, n in hits[:8])
        raise RegionError(f"'{raw}'는 여러 곳에 있습니다: {options}.",
                          "시·도를 함께 알려 주세요. 예: 서울 중구")
    # '수원 영통', '성남시 분당구', '청주 흥덕구'처럼 시 이름 + 구 이름: 표에 '시·구'가 있으면 그것, 없으면 시로 읽는다
    words = raw.split()
    if len(words) >= 2 and not words[0].endswith(("도", "특별시", "광역시")):
        city = words[0] if words[0].endswith("시") else words[0] + "시"
        gu = words[1] if words[1].endswith(("구", "군")) else words[1] + "구"
        cands = sorted({(sd, n) for sd, names in table.items() for n in names if n in (f"{city} {gu}", f"{city}{gu}")})
        if len(cands) == 1:
            return cands[0]
        cands = sorted({(sd, n) for sd, names in table.items() for n in names if n == city})
        if len(cands) == 1:
            return cands[0]
    hit = _by_dong(raw, table)                    # '합정동', '잠실', '영통구', '강남역 근처'
    if hit:
        return hit
    raise RegionError(f"'{raw}' 지역을 찾지 못했습니다.",
                      "시·군·구 이름을 다시 알려 주세요. 예: 수원시, 서울 마포구, 세종")


_DONG = None

# 이름만으로는 겹치거나 시·도 이름과 같은 역. 역 건물 주소의 시·군·구(코레일·각 지하철 운영기관 안내 기준).
_STATION = {
    "서울": ("서울특별시", "용산구"), "용산": ("서울특별시", "용산구"), "홍대입구": ("서울특별시", "마포구"),
    "합정": ("서울특별시", "마포구"), "신촌": ("서울특별시", "서대문구"), "부산": ("부산광역시", "동구"),
    "대전": ("대전광역시", "동구"), "동대구": ("대구광역시", "동구"), "광주송정": ("광주광역시", "광산구"),
}


def _dong_index() -> dict:
    global _DONG
    if _DONG is None:
        import json
        import os
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "dong_index.json"), encoding="utf-8") as f:
                _DONG = json.load(f)
        except OSError:
            _DONG = {"dong": {}, "gu": {}}
    return _DONG


def _by_dong(raw: str, table: dict[str, set[str]]) -> tuple[str, str] | None:
    """동·일반구·역 이름으로 시·군·구를 찾는다. 여러 곳이면 고르게 묻는다. 못 찾으면 None."""
    t = re.sub(r"\s+", "", raw)
    t = re.sub(r"(역|근처|부근|쪽|동네|인근|사거리|입구)+$", "", t)
    if not t:
        return None
    if t != re.sub(r"\s+", "", raw):               # '강남역' → '강남'으로 다시: 시·군·구 이름이 먼저(진주 강남동보다 서울 강남구)
        hits = sorted({(sd, n) for sd, names in table.items() for n in _match_sgg(t, names)})
        if len(hits) == 1:
            return hits[0]
    idx = _dong_index()
    cands = idx["gu"].get(t) or idx["gu"].get(t + "구") or idx["dong"].get(t) or idx["dong"].get(t + "동")
    if not cands:
        return None
    gu_name = t if t in idx["gu"] else (t + "구" if t + "구" in idx["gu"] else None)
    out = []
    for c in cands:
        sido, sgg = c.split("|", 1)
        names = table.get(sido, set())
        if gu_name and f"{sgg} {gu_name}" in names:
            sgg = f"{sgg} {gu_name}"
        elif sgg not in names:
            m = [n for n in names if n.startswith(sgg)]
            if not m:
                continue
        if (sido, sgg) not in out:
            out.append((sido, sgg))
    if len(out) == 1:
        return out[0]
    if len(out) > 1:
        options = ", ".join(f"{s.replace('특별시', '').replace('광역시', '').replace('특별자치도', '').replace('특별자치시', '')} {n}" for s, n in out[:6])
        raise RegionError(f"'{raw}'은(는) 여러 곳에 있는 동네예요: {options}.",
                          "시·군·구를 함께 알려 주세요. 예: 서울 마포구")
    return None


def life_targets(birth: date, ref: date, expected: bool) -> list[str]:
    """아이 나이에 맞는 생애주기. 출산 예정이면 임신·출산, 만 1세 전이면 임신·출산과 영유아,
    만 6세 전이면 영유아, 그 뒤는 아동."""
    if expected:
        return [LIFE_PREGNANCY]
    if ref < add_years(birth, 1):
        return [LIFE_PREGNANCY, LIFE_INFANT]
    if ref < add_years(birth, 6):
        return [LIFE_INFANT]
    return [LIFE_CHILD]


def _has_life(service: dict, targets: list[str]) -> bool:
    lives = {_norm(x) for x in service.get("life", [])}
    return any(_norm(t) in lives for t in targets)


SYNONYMS = [   # 같은 뜻으로 부르는 말(지자체마다 이름이 다르다)
    ("출산지원금", "출산장려금", "출산축하금", "출생축하금", "출생장려금", "출생지원금", "출산양육지원금"),
    ("산후조리", "산후조리비", "산후조리원", "산후조리지원"),
    ("기저귀", "기저귀지원", "기저귀바우처"),
    ("다자녀", "셋째", "다둥이"),
    ("돌봄", "아이돌봄", "돌봄서비스"),
]


def _variants(word: str) -> list[str]:
    w = _norm(word)
    for group in SYNONYMS:
        if any(_norm(g) == w or (len(w) >= 4 and _norm(g) in w) for g in group):
            return [_norm(g) for g in group]
    return [w]


def _has_keyword(service: dict, keyword: str | None) -> bool:
    if not keyword:
        return True
    words = [w for w in re.split(r"[\s,]+", keyword) if w]
    hay = _norm(" ".join([service.get("name", ""), service.get("summary", ""), " ".join(service.get("theme", []))]))
    return all(any(v in hay for v in _variants(w)) for w in words)


# 아이 키우는 집과 가까운 말일수록 위로. 육아와 거리가 먼 대상(어르신·체육인 등)은 육아 말이 없으면 뺀다.
CORE_WORDS = ("출산", "출생", "신생아", "산모", "산후", "영아", "영유아", "아기", "부모급여", "아동수당", "첫만남",
              "육아", "양육", "보육", "기저귀", "분유", "아이", "자녀", "임산부", "임신", "다자녀", "돌봄")
OFF_WORDS = ("노인", "어르신", "장수", "경로", "체육인", "예술인", "평생교육", "대학", "농업인", "어업인", "귀농", "귀촌",
             "치매", "요양", "참전", "보훈", "기회소득", "자립준비", "생계비", "간병", "정신", "텃밭", "환경교육", "무연고", "채용", "응시")
NEWBORN_ONLY = ("산모", "산후", "신생아", "출산", "출생")   # 두 돌이 지난 아이에게는 맞지 않는 출산 직후 사업
SCHOOL_WORDS = ("청소년", "학생", "중학", "고등", "초등", "장학")   # 학령기 아이(대상 '아동')가 아니면 뺀다


def _text(s: dict) -> str:
    return f"{s.get('name', '')} {s.get('summary', '')}"


GROUP_WORDS = ("장애인", "한부모", "저소득", "다문화", "미등록", "이주", "수급", "차상위", "결식", "시설아동", "가정위탁", "양육시설", "요보호")


def _is_group(s: dict) -> bool:
    return any(w in s.get("name", "") for w in GROUP_WORDS)


def _score(s: dict) -> int:
    """육아 말이 많을수록 높게, 특정 대상만 받는 사업(장애인·한부모 등)은 일반 사업보다 아래로."""
    t = _text(s)
    return sum(w in t for w in CORE_WORDS) - 3 * any(w in s.get("name", "") for w in GROUP_WORDS)


def _off_topic(s: dict, targets: list[str] | None = None) -> bool:
    name = s.get("name", "")
    words = OFF_WORDS + (() if targets and any(_norm(t) == _norm(LIFE_CHILD) for t in targets) else SCHOOL_WORDS)
    return any(w in name for w in words) and not any(w in name for w in ("출산", "출생", "영유아", "영아", "아기", "임산부"))


PREGNANCY_ONLY = ("임산부", "임신부", "임신", "난임", "산전", "신혼부부", "예비부모", "엽산", "임신진단")
AFTER_BIRTH = ("출산", "출생", "산후", "신생아", "영아", "영유아", "아기", "아동", "자녀", "양육", "육아")


def _before_birth_only(s: dict) -> bool:
    """이미 태어난 아이에게는 맞지 않는 임신 전·임신 중 사업."""
    name = s.get("name", "")
    return any(w in name for w in PREGNANCY_ONLY) and not any(w in name for w in AFTER_BIRTH)


def _other_sgg(s: dict, sgg: str | None) -> bool:
    """시·도 목록에 들어온 다른 시·군·구 사업(담당 부서가 '경기도 연천군 …')."""
    m = re.match(r"^\S+(?:도|시)\s+(\S+(?:시|군|구))\b", s.get("dept", ""))
    return bool(m and m.group(1) != sgg)


def _expired(s: dict, ref: date | None) -> bool:
    """신청 기한이 지난 것('…~ 2026.9.18.', '접수 마감')."""
    d = str(s.get("deadline", ""))
    if "마감" in d:
        return True
    if ref is None:
        return False
    found = re.findall(r"(20\d\d)[.\-년]\s*(\d{1,2})[.\-월]\s*(\d{1,2})", d)
    if not found:                                     # '’25. 11. 21' 처럼 두 자리 해
        found = [("20" + y, m, dd) for y, m, dd in re.findall(r"[’'‘`](\d\d)\s*[.\-]\s*(\d{1,2})\s*[.\-]\s*(\d{1,2})", d)]
    if not found:
        return False
    y, m, dd = (int(x) for x in found[-1])
    try:
        return date(y, m, dd) < ref
    except ValueError:
        return False


def _other_region(s: dict) -> bool:
    """국가 목록에 잘못 들어온 지역 사업(이름이 '(○○구)'로 시작하거나 시·도 이름이 들어간 것)."""
    name, dept = s.get("name", ""), s.get("dept", "")
    if re.match(r"^\(", name) or re.search(r"(시|군|구)\s", name[:12]):
        return True
    for full, aliases in SIDO.items():
        for w in (full, *[a for a in aliases if len(a) >= 2]):
            if w in name or w in dept:
                return True
    return False


def _dedupe_keys(s: dict) -> set[str]:
    """괄호 안을 넣은 이름과 뺀 이름 둘 다로 같은 사업을 찾는다."""
    name = s.get("name", "")
    return {_dedupe_key({**s, "name": name}), _dedupe_key({**s, "name": re.sub(r"\([^)]*\)", "", name)})}


def _dedupe_key(s: dict) -> str:
    """'하남시 출산장려금 지원'과 '출산장려금 지원'처럼 같은 지역의 같은 사업을 하나로."""
    n = re.sub(r"[~\-()（）]", "", _norm(s.get("name", "")))
    for w in (_norm(s.get("sgg", "")), _norm(s.get("ctpv", "")), "경기", "서울", "지원사업", "지원", "건강보험", "바우처", "사업"):
        if w:
            n = n.replace(w, "")
    return f"{s.get('ctpv', '')}|{s.get('sgg', '')}|{n}"


def _sorted(services: list[dict]) -> list[dict]:
    seen, out = set(), []
    for s in sorted(services, key=lambda s: (-_score(s), s.get("name", ""), s.get("id", ""))):
        ks = _dedupe_keys(s)
        if not (ks & seen):
            seen |= ks
            out.append(s)
    return out


PRESCHOOL_3_5 = ("3~5세", "3-5세", "3∼5세", "누리과정", "유치원")          # 만 3세 전과 초등학생에게는 맞지 않음
INFANT_CARE = ("영유아", "보육", "어린이집", "가정양육", "누리과정", "유치원", "영아")   # 초등학생(만 7세~)에게는 맞지 않음
BIRTH_TIME_ONLY = ("산모", "산후", "신생아", "출산축하", "출산용품", "출산육아용품", "출생축하")   # 돌이 지나면 시기가 지난 것


def _age_mismatch(s: dict, months: int | None) -> bool:
    """아이 나이(개월)와 맞지 않는 사업."""
    if months is None:
        return False
    name = s.get("name", "")
    if any(w in name for w in PRESCHOOL_3_5) and (months < 36 or months >= 84):
        return True
    if months >= 84 and any(w in name for w in INFANT_CARE):
        return True
    if months >= 12 and any(w in name for w in BIRTH_TIME_ONLY) and "다자녀" not in name:
        return True
    if "양육수당" in name and "다자녀" not in name and months < 24:      # 24개월 전은 부모급여를 받는다
        return True
    m = re.search(r"(?:생후\s*)?(\d{1,2})\s*[~∼\-]\s*(\d{1,2})\s*개월", f"{name} {s.get('summary', '')[:80]}")
    if m and not (int(m.group(1)) <= months <= int(m.group(2))):
        return True
    return False


def pick(data: dict, sido: str, sgg: str | None, targets: list[str], keyword: str | None,
         ref: date | None = None, born: bool = True, months: int | None = None) -> dict[str, list[dict]]:
    """시·군·구, 시·도, 국가로 나눈 서비스 목록(육아와 가까운 순, 기한 지난 것·육아와 먼 것 제외)."""
    def keep(s):
        return _has_life(s, targets) and _has_keyword(s, keyword) and not _off_topic(s, targets) and not _expired(s, ref) \
            and not (born and _before_birth_only(s)) and not (born and _age_mismatch(s, months)) and (keyword or _score(s) + 3 * _is_group(s) > 0) \
            and not (months is not None and months >= 24 and (any(w in s.get("name", "") for w in NEWBORN_ONLY)
                     or "부모급여" in s.get("name", "")) and "다자녀" not in s.get("name", ""))
    if keyword:                       # 찾는 말이 서비스 이름에 들어간 것이 있으면 그것만(요약에만 스친 것은 뺀다)
        def in_name(s):
            return all(any(v in _norm(s.get("name", "")) for v in _variants(w)) for w in re.split(r"[\s,]+", keyword) if w)
        base_keep = keep
        pool = [s for s in data.get("local", []) + data.get("national", []) if base_keep(s)]
        if any(in_name(s) for s in pool):
            def keep(s):
                return base_keep(s) and in_name(s)
    ok = [s for s in data.get("local", []) if keep(s)]
    out = {
        "sgg": _sorted([s for s in ok if s.get("ctpv") == sido and sgg and s.get("sgg") == sgg]),
        "sido": _sorted([s for s in ok if s.get("ctpv") == sido and not s.get("sgg") and not _other_sgg(s, sgg)
                         and not re.search(r"\((?!.*지원)[^)]*(시|군|구)[^)]*\)", s.get("name", ""))]),
        "national": _sorted([s for s in data.get("national", []) if keep(s) and not _other_region(s)]),
    }
    # 시·도·시·군·구 목록과 국가 목록에 같은 사업이 겹치면 국가 쪽은 빼고 지역 쪽(문의처가 가까운 곳)을 남긴다
    def name_key(x):
        n = _norm(re.sub(r"\([^)]*\)", "", x.get("name", "")))
        for w in (_norm(sido or ""), _norm(sgg or ""), "서울", "경기", "지원사업", "지원", "사업"):
            if w:
                n = n.replace(w, "")
        return n
    seen = {name_key(x) for k in ("sgg", "sido") for x in out[k]}
    out["sido"] = [x for x in out["sido"] if name_key(x) not in {name_key(y) for y in out["sgg"]}]
    out["national"] = [x for x in out["national"] if name_key(x) not in seen]
    return out


# ── 자동 갱신 ────────────────────────────────────────────────
# 서버에 DATA_GO_KR_KEY가 있으면 WELFARE_REFRESH_HOURS(기본 24)마다 새 자료를 받아 바꿔 끼운다.
# 받는 데 실패하면 마지막 자료로 계속 답한다(답에는 늘 자료 기준일이 붙는다).
REFRESH_STATE = {"last_try": None, "last_ok": None, "last_error": None}


def refresh_now(key: str, path: Path | None = None) -> bool:
    from .welfare_fetch import build, save
    target = Path(path or DATA_PATH)
    REFRESH_STATE["last_try"] = __import__("ttaemachum.dates", fromlist=["x"]).kst_str("%Y-%m-%d %H:%M:%S")
    try:
        data, _ = build(key)
        if not data["national"] and not data["local"]:
            raise RuntimeError("받은 자료가 비어 있습니다")
        old = load(target)
        if old and len(data["local"]) < 0.5 * len(old.get("local", [])):     # 절반 넘게 줄면 이상한 응답으로 본다
            raise RuntimeError(f"지자체 자료가 {len(old['local'])}건에서 {len(data['local'])}건으로 크게 줄어 바꾸지 않았습니다")
        save(data, target)
        _cache.pop(str(target), None)
        REFRESH_STATE.update(last_ok=data["data_date"], last_error=None)
        return True
    except Exception as exc:
        REFRESH_STATE["last_error"] = str(exc)[:300]
        print(f"[welfare] 자동 갱신 실패, 마지막 자료로 계속: {exc}", file=sys.stderr)
        return False


def _is_stale(path: Path, hours: float) -> bool:
    return not path.exists() or (time.time() - path.stat().st_mtime) > hours * 3600


def start_auto_refresh() -> threading.Thread | None:
    """오래 켜 두는 서버(server.py, mcp_min)에서 부른다. 키가 없으면 아무것도 하지 않는다."""
    from .live import key as _k; key = _k() or ""
    if not key:
        return None
    hours = float(os.environ.get("WELFARE_REFRESH_HOURS") or 24)
    target = Path(DATA_PATH)

    def loop():
        while True:
            if _is_stale(target, hours):
                refresh_now(key, target)
            time.sleep(min(3600, hours * 3600 / 4))

    t = threading.Thread(target=loop, name="welfare-refresh", daemon=True)
    t.start()
    return t
