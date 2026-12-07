"""아이가 아플 때 갈 곳.

- 위험 신호가 있으면 119·응급실이 먼저다(가까운 응급실과 실시간 남은 병상을 함께 보여 준다).
- 아니면 지금 진료하는 병의원을 가벼운 증상 순서(소아청소년과 전문의 의원 → 소아 진료 의원 → 병원 → 종합병원)로,
  가까운 순으로 보여 준다(국립중앙의료원 병·의원 자료 + 건강보험심사평가원 병원 정보). 지금 문 연 약국도 함께.
- 앱 안내는 하지 않는다. 실시간 확인 경로는 응급의료포털 E-Gen 하나만 안내한다.
"""
from __future__ import annotations

import json
import re
import os

DATA_PATH = os.environ.get("NIGHT_CARE_DATA") or os.path.join(os.path.dirname(__file__), "data", "night_care.json")
SOURCE_IDS = ["kdca_fever", "mohw_egen", "nemc_icaretok"]
ROUTES = [
    ("응급의료포털 E-Gen", "https://www.e-gen.or.kr", "응급실·문 여는 병의원과 약국을 찾습니다(중앙응급의료센터)."),
]


REFRESH_STATE = {"last_try": None, "last_ok": None, "last_error": None, "removed": 0, "added": 0}


def refresh_now(api_key: str, path: str | None = None) -> bool:
    """전국 자료를 새로 받아 통째로 바꾼다(문 닫은 곳은 빠지고 새로 연 곳은 들어온다).
    받은 수가 지금 자료의 80%보다 적으면 이상한 응답으로 보고 바꾸지 않는다."""
    import time
    from .live import fetch_all_clinics
    target = path or DATA_PATH
    REFRESH_STATE["last_try"] = __import__("ttaemachum.dates", fromlist=["x"]).kst_str("%Y-%m-%d %H:%M:%S")
    try:
        new = fetch_all_clinics(api_key)
        old = load() or {"items": []}
        if len(new) < 0.8 * len(old.get("items", [])):
            raise RuntimeError(f"{len(old['items'])}곳에서 {len(new)}곳으로 크게 줄어 바꾸지 않았습니다")
        keys = lambda rows: {(r.get("name"), r.get("address")) for r in rows}  # noqa: E731
        REFRESH_STATE.update(removed=len(keys(old["items"]) - keys(new)), added=len(keys(new) - keys(old["items"])))
        tmp = target + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"data_date": __import__("ttaemachum.dates", fromlist=["x"]).kst_str(), "items": new}, f, ensure_ascii=False)
        os.replace(tmp, target)
        try:                                          # 심평원 병원정보서비스도 함께(실패해도 진료시간 자료는 바뀜)
            from .live import fetch_hira_peds
            h = fetch_hira_peds(api_key)
            old_h = len(_load_side(HIRA_PATH).get("items", [])) if os.path.exists(HIRA_PATH) else 0
            if h and len(h) >= 0.8 * old_h:              # 크게 줄면 바꾸지 않는다(응답 일부만 온 경우)
                with open(HIRA_PATH + ".tmp", "w", encoding="utf-8") as f:
                    json.dump({"data_date": __import__("ttaemachum.dates", fromlist=["x"]).kst_str(), "items": h}, f, ensure_ascii=False)
                os.replace(HIRA_PATH + ".tmp", HIRA_PATH)
        except Exception as exc:
            REFRESH_STATE["hira_error"] = str(exc)[:200]
        for name, path, fn in (("er", ER_PATH, "fetch_all_er"), ("pharmacy", PHARMACY_PATH, "fetch_all_pharmacies")):
            try:                                      # 응급실 목록·약국도 하루 한 번(크게 줄면 바꾸지 않음)
                from . import live as _live
                rows = getattr(_live, fn)(api_key)
                old_n = len(_load_side(path).get("items", []))
                if rows and len(rows) >= 0.8 * old_n:
                    with open(path + ".tmp", "w", encoding="utf-8") as f:
                        json.dump({"data_date": __import__("ttaemachum.dates", fromlist=["x"]).kst_str(), "items": rows}, f, ensure_ascii=False)
                    os.replace(path + ".tmp", path)
            except Exception as exc:
                REFRESH_STATE[f"{name}_error"] = str(exc)[:200]
        REFRESH_STATE.update(last_ok=__import__("ttaemachum.dates", fromlist=["x"]).kst_str("%Y-%m-%d %H:%M:%S"), last_error=None)
        return True
    except Exception as exc:                      # 실패하면 마지막 자료로 계속 답한다
        REFRESH_STATE["last_error"] = str(exc)[:300]
        return False


def save_psdr(new: dict) -> None:
    cache = dict(psdr_cache()); cache.update(new)
    tmp = PSDR_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"items": cache}, f)
    os.replace(tmp, PSDR_PATH)


def fill_psdr(api_key: str, limit: int, ykihos: list[str] | None = None, timeout: float = 10) -> int:
    """아직 모르는 의원의 소아청소년과 전문의 수를 limit곳까지 받아 저장한다(하루 한도를 넘지 않게 조금씩)."""
    from .live import peds_specialists
    known = psdr_cache()
    if ykihos is None:
        ykihos = [r["ykiho"] for r in (load() or {"items": []})["items"]
                  if r.get("cl") == "의원" and r.get("ykiho") and not is_peds(r)]
    todo = [y for y in dict.fromkeys(ykihos) if y not in known][:limit]
    got = {}
    for y in todo:
        try:
            v = peds_specialists(api_key, y, timeout=timeout)
        except RuntimeError:                  # 한도 초과 등: 오늘은 여기까지
            break
        if v is not None:
            got[y] = v
    if got:
        save_psdr(got)
    return len(got)


def start_auto_refresh():
    """키가 있는 서버에서 CLINIC_REFRESH_HOURS(기본 24)마다 전국 병·의원 자료를 새로 받는다."""
    import threading, time
    from .live import key as _k; api_key = _k() or ""
    if not api_key:
        return None
    hours = float(os.environ.get("CLINIC_REFRESH_HOURS") or 24)

    def loop():
        while True:
            if not os.path.exists(DATA_PATH) or time.time() - os.path.getmtime(DATA_PATH) > hours * 3600:
                refresh_now(api_key)
                try:                              # 소아과 전문의 수: 하루 PSDR_DAILY(기본 3000)곳씩 채운다
                    fill_psdr(api_key, int(os.environ.get("PSDR_DAILY") or 3000))
                except Exception:
                    pass
            time.sleep(min(3600, hours * 900))

    t = threading.Thread(target=loop, name="clinic-refresh", daemon=True)
    t.start()
    return t


HIRA_PATH = os.environ.get("HIRA_DATA") or os.path.join(os.path.dirname(__file__), "data", "hira_peds.json")
_hira_cache: dict = {}


def _tel(t) -> str:
    return re.sub(r"\D", "", str(t or ""))


def _addr_key(r: dict) -> tuple[str, str]:
    p = (r.get("address") or "").split()
    return r.get("name", ""), (p[1] if len(p) > 1 else "")


def hira_index() -> tuple[dict, dict, str | None]:
    """심평원 병원정보서비스(소아청소년과 진료과목 기관)를 전화번호·(이름, 시·군·구)로 찾게 만든다."""
    if not os.path.exists(HIRA_PATH):
        return {}, {}, None
    mt = os.path.getmtime(HIRA_PATH)
    if _hira_cache.get("mt") != mt:
        with open(HIRA_PATH, encoding="utf-8") as f:
            d = json.load(f)
        _hira_cache.update(mt=mt, date=d.get("data_date"),
                           tel={_tel(x["tel"]): x for x in d["items"] if _tel(x["tel"])},
                           name={_addr_key(x): x for x in d["items"]})
    return _hira_cache["tel"], _hira_cache["name"], _hira_cache["date"]


PSDR_PATH = os.environ.get("PEDS_SDR_DATA") or os.path.join(os.path.dirname(__file__), "data", "peds_sdr.json")


def psdr_cache() -> dict:
    """요양기관기호 → 소아청소년과 전문의 수(심평원 의료기관별상세정보서비스로 채운 것)."""
    if not os.path.exists(PSDR_PATH):
        return {}
    mt = os.path.getmtime(PSDR_PATH)
    if _hira_cache.get("psdr_mt") != mt:
        with open(PSDR_PATH, encoding="utf-8") as f:
            _hira_cache.update(psdr_mt=mt, psdr=json.load(f).get("items", {}))
    return _hira_cache["psdr"]


def enrich(items: list[dict]) -> list[dict]:
    """국립중앙의료원 진료시간 자료에 심평원 종별(상급종합·종합·병원·의원)·의과 전문의 수·개설일을 붙인다.
    심평원 목록에 없는 곳은 hira=False(문을 닫았거나 소아 진료과목을 뺐을 수 있음)."""
    by_tel, by_name, _ = hira_index()
    if not by_tel:
        return items
    psdr = psdr_cache()
    out = []
    for r in items:
        h = by_tel.get(_tel(r.get("tel"))) or by_name.get(_addr_key(r))
        extra = {}
        if h:
            extra = {"cl": h["cl"], "sdr": h["sdr"], "opened": h["opened"], "ykiho": h.get("ykiho", "")}
            n = psdr.get(h.get("ykiho", ""))
            if n is not None:
                extra["psdr"] = n
            elif is_peds(r) and h["cl"] == "의원":       # 이름에 소아청소년과를 쓴 의원은 그 과 전문의(의료법 시행규칙)
                extra["psdr"] = max(1, h["sdr"])
        out.append({**r, "hira": bool(h), **extra})
    return out


_load_cache: dict = {}


def drop_bad_coords(items: list[dict]) -> list[dict]:
    """주소의 같은 동(예: '(인창동)')에 있는 다른 기관들 한가운데에서 5km 넘게 떨어진 좌표는 믿지 않는다(거리·길찾기에서만 뺀다).
    동은 작아서 정상 기관은 대개 2km 안에 모인다. 같은 동 기관이 3곳 미만이면 판단하지 않는다."""
    groups: dict[tuple, list[dict]] = {}
    for r in items:
        m = re.search(r"\(([^()]*?[동읍면가리])(?:,[^()]*)?\)\s*$", r.get("address") or "")
        if r.get("lat") is not None and m:
            groups.setdefault((r.get("sido"), r.get("sgg"), m.group(1)), []).append(r)
    for rows in groups.values():
        if len(rows) < 3:
            continue
        la = sorted(r["lat"] for r in rows)[len(rows) // 2]
        lo = sorted(r["lon"] for r in rows)[len(rows) // 2]
        for r in rows:
            if _dist_km((la, lo), (r["lat"], r["lon"])) > 5:
                r["lat"] = r["lon"] = None
                r["coord_dropped"] = True
    return items


def load() -> dict | None:
    """파일이 바뀌면(매일 갱신) 다시 읽는다. 심평원 자료가 바뀌어도 다시 붙인다."""
    if not os.path.exists(DATA_PATH):
        return None
    stamp = (DATA_PATH, os.path.getmtime(DATA_PATH), os.path.getmtime(HIRA_PATH) if os.path.exists(HIRA_PATH) else 0)
    if _load_cache.get("stamp") != stamp:
        with open(DATA_PATH, encoding="utf-8") as f:
            d = json.load(f)
        d["items"] = drop_bad_coords(enrich(d["items"]))
        _load_cache.update(stamp=stamp, data=d)
    d = _load_cache["data"]
    return {**d, "items": list(d["items"])}


def pick(data: dict | None, sido: str | None, sgg: str | None, limit: int = 10) -> list[dict]:
    if not data or not (sido or sgg):
        return []
    rows = [r for r in data.get("items", []) if (not sido or r.get("sido") == sido)]
    near = [r for r in rows if sgg and r.get("sgg") == sgg]
    return sorted(near or rows, key=lambda r: (r.get("sgg") != sgg, r.get("name", "")))[:limit]


def table(data: dict) -> dict[str, set[str]]:
    from . import local
    out: dict[str, set[str]] = {s: set() for s in local.SIDO}
    for r in data.get("items", []):
        if r.get("sido"):
            out.setdefault(r["sido"], set())
            if r.get("sgg"):
                out[r["sido"]].add(r["sgg"])
    return out


# ── 지금 문 연 곳 ──────────────────────────────────────────
# 자료(scripts/fetch_clinics.py, 국립중앙의료원 '전국 병·의원 찾기 서비스')의 요일별 진료시간
# week: {"1": ["0900", "2300"], …, "7": [...], "8": [...]}  1=월 … 7=일, 8=공휴일. 시각은 HHMM, 2400 넘으면 다음 날 새벽.
DAY_NAMES = {1: "월", 2: "화", 3: "수", 4: "목", 5: "금", 6: "토", 7: "일", 8: "공휴일"}


def _mins(hhmm: str) -> int | None:
    s = str(hhmm or "").strip().replace(":", "")
    if not s.isdigit() or len(s) not in (3, 4):
        return None
    h, m = int(s[:-2]), int(s[-2:])
    return h * 60 + m if m < 60 and h <= 48 else None


def open_status(week: dict | None, day: int, minute: int) -> tuple[bool, str] | None:
    """(지금 열었나, 닫는 시각 'HH:MM') — 오늘 칸과, 어제 칸이 자정을 넘긴 경우를 함께 본다. 자료가 없으면 None."""
    if not week:
        return None
    seen = False
    prev = 7 if day == 1 else (day - 1 if day <= 7 else None)
    for d, shift in ((day, 0), (prev, 1440)):
        if d is None:
            continue
        span = week.get(str(d))
        if not span:
            continue
        a, b = _mins(span[0]), _mins(span[1])
        if a is None or b is None or a == b:          # 여는 시각 = 닫는 시각(원자료 입력 오류)은 모르는 것으로 본다
            continue
        seen = True
        if b <= a:
            b += 1440
        now = minute + shift
        if a <= now < b:
            if a == 0 and b == 1440 and shift == 0:
                return True, "24시간"
            close = b - shift
            return True, f"{(close // 60) % 24:02d}:{close % 60:02d}" + (" (다음 날)" if close >= 1440 else "")
    return (False, "") if seen else None


# 가벼운 증상일 때 가는 순서: 소아청소년과 의원 → 소아 진료 의원 → 병원 → 종합병원·대학병원
TIERS = ["소아청소년과 전문의 의원", "소아 진료 의원", "병원", "종합병원·대학병원"]
NOT_CLINIC_KIND = ("한방", "요양", "조산", "구급")


def tier(r: dict) -> int:
    kind = r.get("cl") or r.get("kind") or ""      # 심평원 종별이 있으면 그것을 쓴다
    if "종합" in kind:
        return 3
    if "병원" in kind:
        return 2
    if r.get("psdr"):                     # 소아청소년과 전문의가 있는 의원
        return 0
    return 0 if is_peds(r) and "psdr" not in r else 1


LOC_STOP = ("근처", "주변", "여기", "지금", "우리", "집", "앞", "옆", "쪽", "인근", "사는데", "있어요", "이에요", "예요")


def loc_tokens(text: str | None) -> list[str]:
    """'하남 감일동 펜타스퀘어 근처' → ['감일동', '펜타스퀘어']. 시·도·시·군·구 이름은 뺀다."""
    out = []
    for w in re.split(r"[\s,()]+", str(text or "")):
        w = re.sub(r"(에서|으로|이에요|예요|인데|근처|주변|쪽|역앞|앞)$", "", w)
        if len(w) < 2 or w in LOC_STOP or re.search(r"(특별시|광역시|특별자치시|특별자치도|도|시|군|구)$", w) and not w.endswith(("동", "로", "길")):
            continue
        out.append(w)
    return out


def guess_here(items: list[dict], tokens: list[str]) -> tuple[float, float] | None:
    """'감일동'처럼 말로 준 위치: 주소에 그 말이 들어간 기관들 좌표의 가운데(중앙값)를 위치로 본다."""
    if not tokens:
        return None
    hits = [r for r in items if r.get("lat") is not None and nearness(r, tokens, None) not in (None, 0)]
    if not hits:
        return None
    best = min(nearness(r, tokens, None) for r in hits)        # 말이 가장 많이 들어맞은 곳들만
    hits = [r for r in hits if nearness(r, tokens, None) == best]
    la = sorted(r["lat"] for r in hits)[len(hits) // 2]
    lo = sorted(r["lon"] for r in hits)[len(hits) // 2]
    return la, lo


def _dist_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    from math import radians, sin, cos, asin, sqrt
    la1, lo1, la2, lo2 = map(radians, (*a, *b))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * asin(sqrt(h))


def nearness(r: dict, tokens: list[str], here: tuple[float, float] | None) -> float | None:
    """작을수록 가깝다. 좌표가 있으면 km, 없으면 주소에 위치 말이 몇 개 들어 있는지로(0 또는 -n)."""
    if here and r.get("lat") is not None:
        return _dist_km(here, (r["lat"], r["lon"]))
    if tokens:
        addr = r.get("address", "")
        base = [re.sub(r"(동|로|길|역)$", "", t) for t in tokens]
        return -sum(1 for t, b in zip(tokens, base) if t in addr or (len(b) >= 2 and b in addr))
    return None


def open_now(items: list[dict], day: int, minute: int, limit: int = 5, weekday: int | None = None,
             tokens: list[str] | None = None, here: tuple[float, float] | None = None, tiered: bool = False) -> tuple[list[dict], int]:
    """지금 연 곳(닫는 시각이 늦은 순)과 진료시간 자료가 있는 곳의 수."""
    hits, known = [], 0
    for r in items:
        week = r.get("week")
        if day == 8 and week and "8" not in week and weekday and HOLIDAY_SAME.search(r.get("note", "")):
            week = {**week, "8": week.get(str(weekday))}       # '공휴일 관계없이 진료'라고 적은 곳은 그 요일 시간으로
        st = open_status(week, day, minute)
        if st is None:
            continue
        known += 1
        if st[0]:
            hits.append({**r, "closes": st[1]})
    hits = [r for r in hits if not any(w in r.get("name", "") for w in NOT_FOR_KIDS)]
    hits.sort(key=lambda r: (r["closes"] == "24시간", r["closes"].endswith("(다음 날)"), r["closes"]), reverse=True)
    hits.sort(key=lambda r: not is_peds(r))           # 소아청소년과 이름인 곳을 먼저(같은 안에서는 늦게 닫는 순)
    hits.sort(key=lambda r: _closing_soon(r["closes"], minute))   # 1시간 안에 닫는 곳은 맨 아래로
    hits = [r for r in hits if not any(w in (r.get("kind") or "") + (r.get("cl") or "") for w in NOT_CLINIC_KIND + ("정신",))]
    if tokens or here:
        for r in hits:
            r["near"] = nearness(r, tokens or [], here)
            if here and r.get("lat") is not None:
                r["km"] = round(r["near"], 1)
        hits.sort(key=lambda r: (r["near"] is None, r["near"] if r["near"] is not None else 0, _closing_soon(r["closes"], minute)))
    # 심평원 소아청소년과 진료과목 목록에 없는 '병원'(정형외과·척추 병원 등)은 뺀다. 의원은 뒤로만 보낸다.
    hits = [r for r in hits if not (tier(r) == 2 and not is_peds(r) and (r.get("hira") is False or
            (re.search(r"정형|척추|관절|통증의학|재활", r.get("note", "") + r.get("name", "")) and "소아" not in r.get("note", ""))))]
    hits.sort(key=lambda r: r.get("hira") is False)
    if tiered:                                       # 단계마다 가까운 곳 2곳씩(가벼운 증상은 위에서부터)
        out = []
        for t in range(len(TIERS)):
            got = [{**r, "tier": t} for r in hits if tier(r) == t][:2]
            out += got
        return out, known
    return hits[:limit], known


HOLIDAY_SAME = re.compile(r"공휴일\s*(관계\s*없이|정상|포함|무휴|도\s*진료)|연중\s*무휴|365일")


def _closing_soon(closes: str, minute: int) -> bool:
    if closes.endswith("(다음 날)") or closes == "24시간":
        return False
    h, m = closes[:5].split(":")
    return int(h) * 60 + int(m) - minute <= 60


PEDS_WORDS = ("소아", "아동", "어린이", "키즈")
# 자료가 '소아청소년과 진료과목' 기준이라 아이 감기·열과 거리가 먼 기관이 섞인다 → 목록에서 뺀다
NOT_FOR_KIDS = ("요양", "정형", "피부", "산부인", "신경외과", "신경과", "재활", "항문", "외과", "안과", "치과", "한의", "비뇨", "성형", "정신")


def is_peds(r: dict) -> bool:
    return any(w in r.get("name", "") for w in PEDS_WORDS)


# ── 공휴일 ────────────────────────────────────────────────
# data/holidays.json(scripts/fetch_holidays.py, 한국천문연구원 특일 정보)에 있는 날은 자료의 공휴일 칸(8)으로 계산한다.
HOLIDAY_PATH = os.environ.get("HOLIDAY_DATA") or os.path.join(os.path.dirname(__file__), "data", "holidays.json")


def holidays() -> dict[str, str]:
    if not os.path.exists(HOLIDAY_PATH):
        return {}
    with open(HOLIDAY_PATH, encoding="utf-8") as f:
        return json.load(f).get("days", {})


# ── 응급실·약국(국립중앙의료원) ───────────────────────────────
ER_PATH = os.environ.get("ER_DATA") or os.path.join(os.path.dirname(__file__), "data", "er.json")
PHARMACY_PATH = os.environ.get("PHARMACY_DATA") or os.path.join(os.path.dirname(__file__), "data", "pharmacy.json")
_side_cache: dict = {}


def _load_side(path: str) -> dict:
    if not os.path.exists(path):
        return {"items": []}
    mt = os.path.getmtime(path)
    if _side_cache.get(path, (None,))[0] != mt:
        with open(path, encoding="utf-8") as f:
            _side_cache[path] = (mt, json.load(f))
    return _side_cache[path][1]


def load_er() -> dict:
    return _load_side(ER_PATH)


def load_pharmacy() -> dict:
    return _load_side(PHARMACY_PATH)


def map_link(r: dict) -> str:
    """길찾기 링크. 서버 주소(PUBLIC_BASE_URL)가 있으면 '길안내 고르기' 페이지(/go: 카카오맵·티맵·네이버 지도·전화)로,
    없으면 카카오맵 링크로. 좌표가 없으면 이름(+주소)으로 찾는 링크를 준다."""
    import os
    from urllib.parse import quote, urlencode
    name = r.get("name", "")
    if not name:
        return ""
    has_xy = r.get("lat") not in (None, "") and r.get("lon") not in (None, "")
    base = (os.environ.get("PUBLIC_BASE_URL") or "").strip().rstrip("/")
    if base and os.environ.get("MAP_PICKER", "1") != "0":
        q = {"n": name}
        if has_xy:
            q.update(lat=r["lat"], lng=r["lon"])
        addr = r.get("address") or r.get("addr")
        if addr and not has_xy:                        # 좌표가 있으면 주소는 빼서 링크를 짧게
            q["a"] = addr
        tel = r.get("tel") or r.get("phone")
        if tel:
            q["t"] = tel
        return f"{base}/go?{urlencode(q)}"
    if has_xy:
        return f"https://map.kakao.com/link/to/{quote(name)},{r['lat']},{r['lon']}"
    return f"https://map.kakao.com/link/search/{quote(name)}"


def _nearest(rows: list[dict], here, sido, sgg, k: int) -> list[dict]:
    if here:
        got = [{**r, "km": round(_dist_km(here, (r["lat"], r["lon"])), 1)} for r in rows if r.get("lat") is not None]
        return sorted(got, key=lambda r: r["km"])[:k]
    same = [r for r in rows if r.get("sido") == sido and (not sgg or r.get("sgg") == sgg)]
    return (same or [r for r in rows if r.get("sido") == sido])[:k]


ER_ORDER = {"권역응급의료센터": 0, "지역응급의료센터": 1, "지역응급의료기관": 2, "응급실운영신고기관": 3}


def nearest_er(here, sido: str | None, sgg: str | None, k: int = 3) -> list[dict]:
    rows = load_er().get("items", [])
    got = _nearest(rows, here, sido, sgg, k * 3)
    if not here:
        got.sort(key=lambda r: ER_ORDER.get(r.get("level"), 9))
    return got[:k]


def open_pharmacies(rows: list[dict], here, sido, sgg, day: int, minute: int, weekday: int | None, k: int = 3) -> list[dict]:
    pool = [r for r in rows if r.get("sido") == sido and (here or not sgg or r.get("sgg") == sgg)] if sido else rows
    out = []
    for r in pool:
        week = r.get("week")
        if day == 8 and week and "8" not in week and weekday and HOLIDAY_SAME.search(r.get("note", "")):
            week = {**week, "8": week.get(str(weekday))}
        st = open_status(week, day, minute)
        if st and st[0]:
            out.append({**r, "closes": st[1]})
    if here:
        out = [{**r, "km": round(_dist_km(here, (r["lat"], r["lon"])), 1)} for r in out if r.get("lat") is not None]
        out = [r for r in out if r["km"] <= 5]
        out.sort(key=lambda r: (r["km"], _closing_soon(r["closes"], minute)))
    else:
        out.sort(key=lambda r: (r["closes"] == "24시간", r["closes"].endswith("(다음 날)"), r["closes"]), reverse=True)
        out.sort(key=lambda r: _closing_soon(r["closes"], minute))
    return out[:k]



def region_from_place(items: list[dict], text: str | None) -> tuple[list[tuple[str, str]], int]:
    """'감일동', '미사역', '면목동'처럼 시·군·구 없이 말한 곳: 주소에 그 말이 든 기관들의 (시·도, 시·군·구)를 많은 순으로."""
    toks = []
    for w in loc_tokens(text):
        toks.append(w)
        if w.endswith("역") and len(w) > 2:
            toks.append(w[:-1])                          # '미사역' → '미사'(미사강변…)
    if not toks:
        return [], 0
    from collections import Counter
    c = Counter()
    for r in items:
        addr = r.get("address") or ""
        if any(f"({t}" in addr or f" {t}" in addr or f"{t}로" in addr or f",{t}" in addr for t in toks):
            c[(r.get("sido"), r.get("sgg"))] += 1
    ranked = [(k, v) for k, v in c.most_common() if k[0] and k[1]]
    return [k for k, _ in ranked], (ranked[0][1] / max(1, sum(v for _, v in ranked))) if ranked else 0
