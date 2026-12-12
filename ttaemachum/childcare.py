"""우리 동네 어린이집: 전국어린이집표준데이터(한국사회보장정보원, 어린이집정보공개포털)를 미리 받아 담아 둔 자료로 찾는다.

자료: data/childcare.json  (scripts/fetch_childcare.py가 만든다)
보여 주는 것: 이름, 유형(국공립·민간·가정 등), 정원·현원, 통학차량, 전화, 주소.
보여 주지 않는 것: 입소 대기 순번(부모가 본인 인증으로 아이사랑에서만 볼 수 있는 개인정보라 공개 자료에 없다).
"""
from __future__ import annotations

import json
import os
import time
import re
from pathlib import Path

from . import local

DATA_PATH = Path(os.environ.get("CHILDCARE_DATA") or Path(__file__).parent / "data" / "childcare.json")
LIST_LIMIT = 20
CARD_LIMIT = 8                                        # 채팅 기본 답에 보이는 수

# 유형을 보여 주는 순서(국공립을 먼저 찾는 부모가 많다)
TYPE_ORDER = ("국공립", "사회복지법인", "법인·단체등", "직장", "민간", "가정", "협동")

WAITLIST_GUIDE = ("**우리 아이 순번 보는 곳**: 아이사랑(www.childcare.go.kr) 로그인 → 어린이집 → 등록대기 → 등록대기 신청현황"
                  "(아이사랑 앱: 등록대기 신청현황). 3월 입소는 '신학기 순번'을 보세요. "
                  "대기 신청은 유보통합포털(enter.childinfo.go.kr)이나 아이사랑에서 해요. 순번은 공개 자료가 아니어서 여기서는 보여 드릴 수 없어요.")

_cache: dict[str, dict] = {}


def load(path: Path | None = None) -> dict | None:
    p = Path(path or DATA_PATH)
    key = str(p)
    if key not in _cache:
        if not p.exists():
            return None
        _cache[key] = json.loads(p.read_text(encoding="utf-8"))
    return _cache[key]


def table(data: dict) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {s: set() for s in local.SIDO}
    for c in data.get("centers", []):
        if c.get("ctpv"):
            out.setdefault(c["ctpv"], set())
            if c.get("sgg"):
                out[c["ctpv"]].add(c["sgg"])
    return out


def _type_rank(kind: str) -> int:
    for i, t in enumerate(TYPE_ORDER):
        if t in (kind or ""):
            return i
    return len(TYPE_ORDER)


def find(data: dict, sido: str, sgg: str | None, keyword: str | None, kind: str | None) -> list[dict]:
    rows = [c for c in data.get("centers", [])
            if c.get("ctpv") == sido and (not sgg or c.get("sgg") == sgg) and c.get("status", "정상") == "정상"]
    if keyword:
        words = [local._norm(w) for w in re.split(r"[\s,]+", keyword) if w]
        rows = [c for c in rows if all(w in local._norm(c.get("name", "") + c.get("address", "")) for w in words)]
    if kind:
        rows = [c for c in rows if local._norm(kind) in local._norm(c.get("kind", ""))]
    return sorted(rows, key=lambda c: (_type_rank(c.get("kind", "")), c.get("name", ""), c.get("address", "")))


# ── 어린이집정보공개포털 오픈 API(한국사회보장정보원)로 지역별로 그때그때 받기 ─────────────
# 인증키는 파일에 두지 않고 환경변수로만 받는다:
#   CHILDCARE_BASIC_KEY  : '어린이집별 기본정보 조회'(cpmsapi030) 인증키
#   CHILDCARE_LIST_KEY   : '전국 어린이집 정보 조회'(cpmsapi021) 인증키(위가 실패하면 씀)
API_BASE = os.environ.get("CHILDCARE_API_BASE", "http://api.childcare.go.kr/mediate/rest")
CODES_PATH = Path(__file__).parent / "data" / "sgg_codes.json"
_live: dict[str, tuple[float, list[dict]]] = {}          # 시군구코드 → (받은 시각, 어린이집 목록)
LIVE_TTL = 24 * 3600

# API 필드 이름 → 우리 이름(이름이 조금 달라도 앞의 것부터 찾는다)
API_FIELDS = {
    "ctpv": ("sidoname",), "sgg": ("sigunname",), "name": ("crname",), "kind": ("crtypename",),
    "status": ("crstatusname",), "address": ("craddr",), "phone": ("crtelno", "crtel"), "capacity": ("crcapat",),
    "current": ("crchcnt",), "bus": ("crcargbname",), "homepage": ("crhome",), "code": ("stcode",),
    "lat": ("la",), "lon": ("lo",), "teachers": ("chcrtescnt",),
}


_SIDO_ALIAS = {"서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시", "인천": "인천광역시", "광주": "광주광역시",
               "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "경기": "경기도", "강원": "강원특별자치도",
               "충북": "충청북도", "충남": "충청남도", "전북": "전북특별자치도", "전남": "전라남도", "경북": "경상북도",
               "경남": "경상남도", "제주": "제주특별자치도", "전남광주통합특별시": None, "전남광주특별시": None}
# 부모가 흔히 부르는 동네 이름 → 시군구
_NICK = {"일산": "경기도|고양시 일산동구", "일산동구": "경기도|고양시 일산동구", "일산서구": "경기도|고양시 일산서구",
         "분당": "경기도|성남시 분당구", "판교": "경기도|성남시 분당구", "수지": "경기도|용인시 수지구", "기흥": "경기도|용인시 기흥구",
         "동탄": "경기도|화성시", "광교": "경기도|수원시 영통구", "위례": "경기도|성남시 수정구", "미사": "경기도|하남시",
         "평촌": "경기도|안양시 동안구", "산본": "경기도|군포시", "송도": "인천광역시|연수구", "청라": "인천광역시|서구",
         "해운대": "부산광역시|해운대구", "세종시": "세종특별자치시|세종특별자치시"}


def _codes() -> dict:
    try:
        return json.loads(CODES_PATH.read_text(encoding="utf-8"))
    except OSError:
        return {}


def resolve(region: str) -> tuple[str, str | None] | None:
    """'대구 수성구'·'고양시 일산동구'·'분당'·'제주시'·'전남광주통합특별시 북구' 같은 말을 (시도, 시군구)로. 모르면 None."""
    s = re.sub(r"\s+", " ", str(region or "")).strip()
    if not s:
        return None
    codes = _codes()
    for nick, key in _NICK.items():
        if re.fullmatch(nick + r"(동|신도시|지역)?", s.replace(" ", "")):
            a, b = key.split("|")
            return a, (None if b == a else b)
    toks = s.split(" ")
    sido = None
    if toks[0] in _SIDO_ALIAS or toks[0].endswith(("특별시", "광역시", "특별자치시", "특별자치도", "도")) and len(toks) > 1:
        head = toks.pop(0)
        sido = _SIDO_ALIAS.get(head, head)
        if head in ("전남광주통합특별시", "전남광주특별시"):
            sido = "광주광역시|전라남도"                       # 2026-07 통합: 예전 광주 5개 구·전남 22개 시군에서 찾는다
    rest = " ".join(toks)
    cand = [k for k in codes if (sido is None or k.split("|")[0] in sido.split("|") or k.split("|")[0].startswith(sido[:2]))]
    def norm(x):
        return x.replace(" ", "")
    for want in ([rest] if rest else []) + ([rest + "시", rest + "구", rest + "군"] if rest and not rest.endswith(("시", "구", "군")) else []):
        hits = [k for k in cand if norm(k.split("|")[1]) == norm(want)]
        hits = hits or [k for k in cand if norm(k.split("|")[1]).endswith(norm(want)) and len(norm(want)) >= 2]
        if hits:
            modern = set(v for v in _SIDO_ALIAS.values() if v)
            hits = [h for h in hits if h.split("|")[0] in modern] or hits      # 강원도→강원특별자치도처럼 지금 이름을 쓴다
            if sido is None and len({h.split("|")[0] for h in hits}) > 1:
                return None                                  # '중구'처럼 여러 시도에 있으면 되묻는다(기존 안내로)
            best = sorted(hits, key=len)[0]
            a, b = best.split("|")
            return a, (None if b == a else b)
    if sido and not rest:
        s0 = sido.split("|")[0]
        return s0, None
    return None


def _code_tries(code: str) -> list[str]:
    """공개 API가 받는 시군구코드: 새 코드로 비면 옛 코드(제주 50→49 등)와, 구가 있는 시는 구 코드 모두."""
    out = [code]
    if code.startswith("50"):
        out.append("49" + code[2:])
    subs = sorted(v for v in _codes().values() if v[:4] == code[:4] and v != code) if code.endswith("0") else []
    return out + subs


def sgg_code(sido: str, sgg: str | None) -> str | None:
    try:
        codes = json.loads(CODES_PATH.read_text(encoding="utf-8"))
    except OSError:
        return None
    return codes.get(f"{sido}|{sgg or ''}") or (codes.get(f"{sido}|{sido}") if not sgg else None)


def parse_api_xml(text: str, sido: str, sgg: str | None) -> list[dict]:
    import xml.etree.ElementTree as ET
    root = ET.fromstring(text)
    out = []
    for it in root.iter("item"):
        raw = {ch.tag.lower(): (ch.text or "").strip() for ch in it}
        c = {k: next((raw[f] for f in fs if raw.get(f)), "") for k, fs in API_FIELDS.items()}
        if not c["name"]:
            continue
        if re.search(r"육아종합(지원)?센터", c["name"]):
            continue                                       # 어린이집이 아니라 지원 기관이다
        c["ctpv"], c["sgg"] = sido, (sgg or c["sgg"])
        if not c["kind"] and re.search(r"(국공립|시립|구립|군립|공립|도립)", c["name"]):
            c["kind"] = "국공립"                            # 목록 API에는 유형이 없어 이름으로 알 수 있는 국공립만 표시
        if c.get("capacity") in ("0",):
            c["capacity"] = ""
        c["status"] = "정상" if (not c["status"] or re.search(r"정상|재개", c["status"])) else c["status"]   # 재개 = 휴지 뒤 다시 운영
        c["bus"] = "운영" if c["bus"] in ("운영", "Y", "y", "있음") else ("미운영" if c["bus"] else "")
        ages = {}
        for a in range(6):                                 # 명세서 030 v1.7: 반수·아동수·입소대기아동수(만 0~5세반)
            k = f"{a:02d}"
            vals = [raw.get(f"class_cnt_{k}"), raw.get(f"child_cnt_{k}"), raw.get(f"ew_cnt_{k}")]
            if any(v not in (None, "") for v in vals):
                ages[a] = tuple(int(v) if str(v or "").isdigit() else None for v in vals)
        if ages:
            c["by_age"] = ages
            c["mixed_infant"] = int(raw.get("class_cnt_m2") or 0) if str(raw.get("class_cnt_m2") or "").isdigit() else 0
        out.append(c)
    return out


def _get(api: str, env: str, params: dict, timeout: float) -> str | None:
    import urllib.parse
    import urllib.request
    key = os.environ.get(env, "").strip()
    if not key:
        return None
    url = f"{API_BASE}/{api}/{api}/request?" + urllib.parse.urlencode({"key": key, **params})
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception:
        return None


def _is_template(rows: list[dict]) -> bool:
    """키는 맞지만 묻는 방식이 다르면 01, 02… 견본 값만 온다."""
    return bool(rows) and all(re.fullmatch(r"\d{1,2}", r.get("name", "")) for r in rows)


_KIND_FULL = {"공": "국공립", "사": "사회복지법인", "법": "법인·단체등", "직": "직장", "민": "민간", "가": "가정", "협": "협동"}
_kinds_cache: dict | None = None


def _kinds() -> dict:
    """어린이집코드 → 유형(scripts/build_childcare_kinds.py로 만든 표)."""
    global _kinds_cache
    if _kinds_cache is None:
        try:
            raw = json.loads((CODES_PATH.parent / "childcare_kinds.json").read_text(encoding="utf-8"))["kinds"]
            _kinds_cache = {k: _KIND_FULL.get(v, "") for k, v in raw.items()}
        except (OSError, ValueError, KeyError):
            _kinds_cache = {}
    return _kinds_cache


def fetch_region(sido: str, sgg: str | None, timeout: float = 8.0) -> list[dict] | None:
    """한 시군구의 어린이집을 받는다(하루 동안 기억). 순서:
    1) '전국 어린이집 정보 조회'(cpmsapi021, 시군구코드 arcode)로 목록
    2) 목록에 정원·현원이 없으면 '어린이집별 기본정보 조회'(cpmsapi030, 어린이집코드 stcode)로 앞쪽 몇 곳을 채운다.
    키가 없거나 실패하면 None."""
    import time
    code = sgg_code(sido, sgg)
    if not code:
        return None
    hit = _live.get(code)
    if hit and time.time() - hit[0] < LIVE_TTL:
        return hit[1]
    rows, seen = [], set()
    tries = _code_tries(code)
    for c in tries:                                     # 구가 있는 시(수원·고양·창원 등)는 구마다 받아 합친다
        for api, env in (("cpmsapi021", "CHILDCARE_LIST_KEY"), ("cpmsapi030", "CHILDCARE_BASIC_KEY")):
            text = _get(api, env, {"arcode": c}, timeout)
            if not text:
                continue
            try:
                got = parse_api_xml(text, sido, sgg)
            except Exception:
                continue
            if got and not _is_template(got):
                for r in got:
                    k = r.get("code") or r.get("name")
                    if k not in seen:
                        seen.add(k); rows.append(r)
                break
        if rows and c == tries[0] and not code.endswith("0"):
            break
        if rows and c.startswith("49") and code.startswith("50"):
            break
    parent = code[:4] + "0"
    gu = (sgg or "").split(" ")[-1]
    if rows and not code.endswith("0") and parent in _codes().values() and gu.endswith("구"):
        # 수원·고양 등 구가 있는 시는 국공립을 시 코드로 등록한 곳이 많다(예: 수원시 41110에만 국공립 88곳).
        # 시 코드 목록에서 주소에 이 구 이름이 있는 곳을 더한다.
        for api, env in (("cpmsapi021", "CHILDCARE_LIST_KEY"), ("cpmsapi030", "CHILDCARE_BASIC_KEY")):
            text = _get(api, env, {"arcode": parent}, timeout)
            try:
                got = parse_api_xml(text, sido, sgg) if text else []
            except Exception:
                got = []
            if got and not _is_template(got):
                for r in got:
                    k = r.get("code") or r.get("name")
                    if k not in seen and f" {gu} " in f" {r.get('address', '')} ":
                        seen.add(k); rows.append(r)
                break
    if not rows:
        return None
    kinds = _kinds()                                  # 목록 API(021)에는 유형이 없다: 미리 받아 둔 유형표로 채워 국공립을 먼저 보인다
    for r in rows:
        if not r.get("kind") and kinds.get(r.get("code")):
            r["kind"] = kinds[r["code"]]
    rows = [r for r in rows if r["status"] == "정상"]
    rows.sort(key=lambda c: (_type_rank(c.get("kind", "")), c.get("name", "")))
    _live[code] = (time.time(), rows)
    return rows


_detail_cache: dict[str, tuple[float, dict]] = {}
DETAIL_BUDGET = float(os.environ.get("CHILDCARE_DETAIL_BUDGET", "3.0"))   # 상세 조회 전체에 쓸 최대 초


def _detail_one(code: str, stcode: str, sido: str, sgg: str | None, timeout: float) -> dict | None:
    hit = _detail_cache.get(stcode)
    if hit and time.time() - hit[0] < 86400:
        return hit[1]
    text = _get("cpmsapi030", "CHILDCARE_BASIC_KEY", {"arcode": code, "stcode": stcode}, timeout)
    try:
        more = parse_api_xml(text, sido, sgg) if text else []
    except Exception:
        more = []
    if more and not _is_template(more):
        _detail_cache[stcode] = (time.time(), more[0])
        return more[0]
    return None


def enrich(rows: list[dict], sido: str, sgg: str | None, timeout: float = 2.5, limit: int = LIST_LIMIT, budget: float | None = None) -> list[dict]:
    """보여 줄 어린이집만 '어린이집별 기본정보 조회'(cpmsapi030)로 유형·정원·현원·교사 수·반별 인원을 채운다(운영키 필요).
    여러 곳을 동시에 묻고, 전체 DETAIL_BUDGET초가 지나면 받은 것까지만 쓴다(늦게 온 곳은 목록 정보로 보여 준다).
    한 번 받은 상세는 하루 동안 기억한다."""
    from concurrent.futures import ThreadPoolExecutor, wait
    code = sgg_code(sido, sgg)
    if not code or not os.environ.get("CHILDCARE_BASIC_KEY"):
        return rows
    todo = [r for r in rows[:limit] if not r.get("_detail") and r.get("code")]
    if todo:
        pool = ThreadPoolExecutor(max_workers=min(8, len(todo)))
        futs = {pool.submit(_detail_one, code, r["code"], sido, sgg, timeout): r for r in todo}
        done, _ = wait(futs, timeout=budget or DETAIL_BUDGET)
        pool.shutdown(wait=False, cancel_futures=True)
        for f in done:
            r, info = futs[f], f.result()
            if not info:
                continue
            for k, v in info.items():
                if v and (not r.get(k) or k in ("current", "capacity", "status", "kind", "teachers", "by_age", "mixed_infant")):
                    r[k] = v
            r["_detail"] = True
    return [r for r in rows if r.get("status", "정상") == "정상"]


def live_data(sido: str, sgg: str | None) -> dict | None:
    rows = fetch_region(sido, sgg)
    if rows is None:
        return None
    import time
    return {"centers": rows, "data_date": "실시간(어린이집정보공개포털 " + __import__("ttaemachum.dates", fromlist=["x"]).kst_str() + ")"}


AGE_LIMIT = 40                                       # 생년월일을 알면 이만큼 상세를 받아 '우리 아이 반 자리'로 다시 줄 세운다


def rank_for_age(rows: list[dict], ca: int) -> list[dict]:
    """상세(반별 인원)를 받은 곳 가운데 우리 아이 반이 있는 곳을 앞으로: 어림 빈자리 많은 순, 대기 적은 순, 국공립 먼저."""
    from .render import class_room
    def key(r):
        ag = (r.get("by_age") or {}).get(ca)
        cap, room = class_room(ag, ca, r.get("capacity"), r.get("current"))
        if cap is None:
            return (2, 0, 0, _type_rank(r.get("kind", "")))
        wait = ag[2] if ag[2] is not None else 999
        return (0 if room else 1, -room, wait, _type_rank(r.get("kind", "")))
    work = lambda r: 1 if "직장" in (r.get("kind") or "") else 0   # 직장어린이집은 그 회사 직원 자녀 위주라 뒤로
    known = [r for r in rows if r.get("by_age")]
    rest = [r for r in rows if not r.get("by_age")]
    return sorted(known, key=lambda r: (work(r),) + key(r)) + sorted(rest, key=work)


def class_age(birth, as_of) -> tuple[int, int, str]:
    """반 나이(보육사업안내: 같은 해 1월 1일~12월 31일 출생을 한 반으로, 2026년 0세반 = 2025.1.1 이후 출생).
    9월~2월에는 다음 3월 신학기 반을, 3월~8월에는 올해 반을 돌려준다(입소 신청 시기에 맞춤). (반 나이, 학년도, 설명)"""
    y = as_of.year if as_of.month >= 3 else as_of.year - 1
    nxt = as_of.month >= 9 or as_of.month <= 2
    year = y + 1 if nxt else y
    age = max(0, year - birth.year - 1)
    return min(age, 5), year, (f"{year}년 3월부터 만{min(age, 5)}세반" if nxt else f"{year}년도 만{min(age, 5)}세반")
