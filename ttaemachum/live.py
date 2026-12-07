"""실시간 조회: 배포한 서버가 질문을 받을 때 공공데이터 API를 바로 부른다.

- 켜는 법: 서버 환경변수 DATA_GO_KR_KEY(공공데이터포털 일반 인증키). 파일에는 저장하지 않는다.
- 언제 쓰나: 이용자가 기준일(as_of)·시각(at)을 주지 않은 '지금' 질문일 때만. 기준일을 준 질문(심사 시나리오)은
  늘 같은 답이 나오도록 받아 둔 자료(data/*.json)로 답한다.
- API가 느리거나 실패하면(LIVE_TIMEOUT초) 받아 둔 자료로 답하고 '○월 ○일 기준'이라고 밝힌다.
"""
from __future__ import annotations
import re

import os
import urllib.parse
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, TimeoutError as _Timeout

CLINIC_URL = "https://apis.data.go.kr/B552657/HsptlAsembySearchService/getHsptlMdcncListInfoInqire"
LIVE_TIMEOUT = float(os.environ.get("LIVE_TIMEOUT", "4"))
_pool = ThreadPoolExecutor(max_workers=4)
_outer = ThreadPoolExecutor(max_workers=8)      # 미리 시작해 두는 조회(진료시간·응급실 병상·약국을 동시에)


def start(fn, *args):
    """조회를 미리 시작한다. take()로 받는다."""
    return _outer.submit(fn, *args)


def take(fut, deadline: float):
    """미리 시작한 조회를 정해진 시각까지만 기다린다. 늦거나 실패하면 None(받아 둔 자료로 답한다)."""
    import time as _t
    if fut is None:
        return None
    try:
        return fut.result(timeout=max(0.05, deadline - _t.time()))
    except Exception:  # noqa: BLE001
        return None


def key() -> str | None:
    """공공데이터포털 일반 인증키. 'Encoding' 키(%2F 등)를 넣어도 'Decoding' 키로 바꿔 쓴다(주소에 넣을 때 다시 인코딩되므로)."""
    from urllib.parse import unquote
    k = (os.environ.get("DATA_GO_KR_KEY") or "").strip()
    return (unquote(k) if "%" in k else k) or None


def enabled(as_of=None, at=None) -> bool:
    return bool(key()) and not as_of and not at


def _within(fn, *args):
    try:
        return _pool.submit(fn, *args).result(timeout=LIVE_TIMEOUT)
    except (_Timeout, OSError, ValueError, ET.ParseError):
        return None
    except Exception:  # noqa: BLE001 — 실시간 조회는 실패해도 답을 끊지 않는다
        return None


# ── 병·의원 진료시간 ───────────────────────────────────────
MERGED_SIDO = "전남광주통합특별시"      # 2026년 통합: 자료 조회는 이 이름으로 해야 광주·전남이 나온다


def api_sido(sido: str) -> str:
    return MERGED_SIDO if sido in ("광주광역시", "전라남도") else sido


def api_sidos(sido: str) -> list[str]:
    """통합 뒤에도 자료마다 옛 이름·새 이름이 섞여 있어 광주·전남은 둘 다 조회한다."""
    return [MERGED_SIDO, sido] if sido in ("광주광역시", "전라남도") else [sido]


ALL_API_SIDOS = None


def all_api_sidos() -> list[str]:
    from .local import SIDO
    return list(dict.fromkeys(x for s in SIDO for x in api_sidos(s)))


def _dedupe(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        k = (r.get("name"), r.get("address"))
        if k not in seen:
            seen.add(k); out.append(r)
    return out


def place_of(addr: str) -> tuple[str, str]:
    from .local import SIDO, _norm
    parts = addr.split()
    if not parts:
        return "", ""
    if parts[0] == "전남광주통합특별시":           # 2026년 통합 뒤 주소: 구(區)면 광주광역시, 아니면 전라남도
        sgg = parts[1] if len(parts) > 1 else ""
        return ("광주광역시" if sgg.endswith("구") else "전라남도"), sgg
    sido = next((full for full, aliases in SIDO.items() if _norm(parts[0]) in (_norm(full), *aliases)), "")
    sgg = parts[1] if sido and len(parts) > 1 and parts[1][-1:] in ("시", "군", "구") else ""
    return sido, sgg


def _coords(g) -> dict:
    """국립중앙의료원 자료의 위도·경도(wgs84Lat·wgs84Lon). 없으면 빈 dict."""
    try:
        return {"lat": round(float(g("wgs84Lat")), 6), "lon": round(float(g("wgs84Lon")), 6)}
    except ValueError:
        return {}


def parse_clinics(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    code = root.findtext(".//resultCode")
    if code not in (None, "00"):
        raise ValueError(f"응답 오류 {code}: {root.findtext('.//resultMsg')}")
    out = []
    for it in root.iter("item"):
        g = lambda k: (it.findtext(k) or "").strip()  # noqa: E731
        name, addr = g("dutyName"), g("dutyAddr")
        if not (name and addr):
            continue
        week = {str(d): [g(f"dutyTime{d}s"), g(f"dutyTime{d}c")] for d in range(1, 9) if g(f"dutyTime{d}s") and g(f"dutyTime{d}c")}
        sido, sgg = place_of(addr)
        out.append({"name": name, "address": addr, "tel": g("dutyTel1"), "kind": g("dutyDivNam"),
                    "note": g("dutyEtc").replace("\r", " ").replace("\n", " ")[:120],
                    "sido": sido, "sgg": sgg, "week": week, **_coords(g),
                    **({"er": True, "er_level": g("dutyEmclsName")} if g("dutyEryn") == "1" else {})})
    return out


def _clinics(sido: str, sgg: str | None) -> list[dict]:
    from .nightcare import NOT_FOR_KIDS
    rows = []
    for q0 in api_sidos(sido):
        q = {"serviceKey": key(), "Q0": q0, "QD": "D002", "pageNo": 1, "numOfRows": 500}
        if sgg:
            q["Q1"] = sgg
        with urllib.request.urlopen(CLINIC_URL + "?" + urllib.parse.urlencode(q), timeout=LIVE_TIMEOUT) as r:
            rows += parse_clinics(r.read().decode("utf-8"))
    rows = _dedupe(rows)
    return [x for x in rows if x["week"] and x["sido"] == sido and not any(w in x["name"] for w in NOT_FOR_KIDS)]


def fetch_all_clinics(api_key: str, timeout: float = 30) -> list[dict]:
    """전국 소아 진료 병·의원 전부(하루 한 번 자동 갱신용). 시·도마다 끝 페이지까지 받는다."""
    from .local import SIDO
    from .nightcare import NOT_FOR_KIDS
    out = []
    for sido in all_api_sidos():
        page = 1
        while True:
            q = {"serviceKey": api_key, "Q0": sido, "QD": "D002", "pageNo": page, "numOfRows": 500}
            for attempt in range(6):            # 공공데이터 서버가 가끔 연결을 끊는다: 잠깐 쉬고 다시
                try:
                    with urllib.request.urlopen(CLINIC_URL + "?" + urllib.parse.urlencode(q), timeout=timeout) as r:
                        rows = parse_clinics(r.read().decode("utf-8"))
                    break
                except (OSError, ValueError):
                    if attempt == 5:
                        raise
                    import time
                    time.sleep(2 * (attempt + 1))
            out += [x for x in rows if x["week"] and not any(w in x["name"] for w in NOT_FOR_KIDS)]
            if len(rows) < 500 or page > 40:
                break
            page += 1
    return _dedupe(out)


def clinics(sido: str, sgg: str | None) -> list[dict] | None:
    """그 시·군·구의 소아 진료 병·의원(요일별 진료시간). 실패하면 None."""
    if not key():
        return None
    got = _within(_clinics, sido, sgg)
    if got:
        from .nightcare import enrich
        got = enrich(got)
    return got


# ── 복지로 지자체 복지서비스(그 시·군·구) ────────────────────
def _welfare(sido: str, sgg: str) -> list[dict]:
    from . import welfare_fetch as wf
    old = wf._get.__defaults__
    wf._get.__defaults__ = (1,)                 # 실시간에서는 다시 시도하지 않는다(느려지지 않게)
    try:
        return wf.fetch_bokjiro(key(), wf.LOCAL_URL, {"ctpvNm": sido, "sggNm": sgg}, "local")
    finally:
        wf._get.__defaults__ = old


def welfare_local(sido: str, sgg: str | None) -> list[dict] | None:
    if not key() or not sgg:
        return None
    return _within(_welfare, sido, sgg)


# ── 건강보험심사평가원 병원정보서비스(소아청소년과 진료과목이 있는 기관) ──
HIRA_URL = "https://apis.data.go.kr/B551182/hospInfoServicev2/getHospBasisList"


def fetch_hira_peds(api_key: str, timeout: float = 30) -> list[dict]:
    """소아청소년과(진료과목 코드 11)가 있는 전국 기관: 종별(상급종합·종합·병원·의원), 의과 전문의 수, 개설일, 좌표."""
    import time
    out, page = [], 1
    while True:
        q = {"serviceKey": api_key, "dgsbjtCd": "11", "numOfRows": 1000, "pageNo": page}
        for attempt in range(6):
            try:
                with urllib.request.urlopen(HIRA_URL + "?" + urllib.parse.urlencode(q), timeout=timeout) as r:
                    root = ET.fromstring(r.read().decode("utf-8"))
                break
            except (OSError, ET.ParseError):
                if attempt == 5:
                    raise
                time.sleep(2 * (attempt + 1))
        if root.findtext(".//resultCode") not in (None, "00"):
            raise ValueError(root.findtext(".//resultMsg"))
        items = list(root.iter("item"))
        for it in items:
            g = lambda k: (it.findtext(k) or "").strip()  # noqa: E731
            out.append({"name": g("yadmNm"), "address": g("addr"), "tel": g("telno"), "cl": g("clCdNm"),
                        "sdr": int(g("mdeptSdrCnt") or 0), "dr": int(g("drTotCnt") or 0), "opened": g("estbDd"),
                        "ykiho": g("ykiho")})
        if len(items) < 1000 or page > 40:
            break
        page += 1
    return out


HIRA_DETAIL_URL = "https://apis.data.go.kr/B551182/MadmDtlInfoService2.8/getDgsbjtInfo2.8"


def peds_specialists(api_key: str, ykiho: str, timeout: float = 10) -> int | None:
    """심평원 의료기관별상세정보서비스: 그 기관의 소아청소년과(11) 전문의 수. 못 받으면 None."""
    q = {"serviceKey": api_key, "ykiho": ykiho, "numOfRows": 50}
    try:
        with urllib.request.urlopen(HIRA_DETAIL_URL + "?" + urllib.parse.urlencode(q), timeout=timeout) as r:
            root = ET.fromstring(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:                       # 하루 한도: 더 부르지 않는다
            raise RuntimeError("요청 한도 초과(429)") from exc
        return None
    except (OSError, ET.ParseError):
        return None
    if root.findtext(".//resultCode") not in (None, "00"):
        raise RuntimeError(root.findtext(".//resultMsg") or "응답 오류")
    for it in root.iter("item"):
        if (it.findtext("dgsbjtCd") or "").strip() == "11":
            return int((it.findtext("dgsbjtPrSdrCnt") or "0").strip() or 0)
    return 0


# ── 국립중앙의료원: 응급실 목록·실시간 병상, 약국 ─────────────────
ER_LIST_URL = "https://apis.data.go.kr/B552657/ErmctInfoInqireService/getEgytListInfoInqire"
ER_BED_URL = "https://apis.data.go.kr/B552657/ErmctInfoInqireService/getEmrrmRltmUsefulSckbdInfoInqire"
PHARMACY_URL = "https://apis.data.go.kr/B552657/ErmctInsttInfoInqireService/getParmacyListInfoInqire"


def _xml_items(url: str, q: dict, timeout: float, tries: int = 6) -> list:
    import time
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(q), timeout=timeout) as r:
                root = ET.fromstring(r.read().decode("utf-8"))
            if root.findtext(".//resultCode") not in (None, "00"):
                raise ValueError(root.findtext(".//resultMsg"))
            return list(root.iter("item"))
        except (OSError, ET.ParseError):
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    return []


def _paged(url: str, base: dict, timeout: float, tries: int = 6) -> list:
    out, page = [], 1
    while True:
        items = _xml_items(url, {**base, "pageNo": page, "numOfRows": 500}, timeout, tries)
        out += items
        if len(items) < 500 or page > 80:
            return out
        page += 1


def _pt(it, k):
    return (it.findtext(k) or "").strip()


def fetch_all_er(api_key: str, timeout: float = 30) -> list[dict]:
    """전국 응급의료기관(권역·지역응급의료센터, 지역응급의료기관): 이름·주소·전화·종류·좌표."""
    from .local import SIDO
    out = []
    for sido in all_api_sidos():
        for it in _paged(ER_LIST_URL, {"serviceKey": api_key, "Q0": sido}, timeout):
            addr = _pt(it, "dutyAddr"); sd, sg = place_of(addr)
            out.append({"hpid": _pt(it, "hpid"), "name": _pt(it, "dutyName"), "address": addr, "tel": _pt(it, "dutyTel3") or _pt(it, "dutyTel1"),
                        "level": _pt(it, "dutyEmclsName"), "sido": sd, "sgg": sg, **_coords(lambda k: _pt(it, k))})
    return _dedupe(out)


def er_beds(sido: str) -> dict[str, dict] | None:
    """그 시·도 응급실의 실시간 남은 병상(hpid → {'general': 응급실 일반, 'kids': 응급실 소아, 'at': 입력 시각}). 실패하면 None."""
    if not key():
        return None
    def run(sd, _sgg):
        rows = [it for q0 in api_sidos(sd) for it in _xml_items(ER_BED_URL, {"serviceKey": key(), "STAGE1": q0, "numOfRows": 500}, LIVE_TIMEOUT, tries=1)]
        out = {}
        for it in rows:
            def num(k):
                v = _pt(it, k)
                return int(v) if v.lstrip("-").isdigit() else None
            t = _pt(it, "hvidate")
            out[_pt(it, "hpid")] = {"general": num("hvec"), "kids": num("hv28"),
                                    "at": f"{t[8:10]}:{t[10:12]}" if len(t) >= 12 else ""}
        return out
    return _within(run, sido, None)


ER_MSG_URL = "https://apis.data.go.kr/B552657/ErmctInfoInqireService/getEmrrmSrsillDissMsgInqire"
_KID_MSG = re.compile(r"소아|신생아|영아|어린이|미숙아")


def er_kid_notices(hpid: str, now_key: str | None = None) -> list[str] | None:
    """응급실이 올린 '진료 불가·수용 제한' 공지 중 아이와 관련된 것(소아·신생아·소아청소년과). 지금 기간 안의 것만. 실패하면 None."""
    if not key() or not hpid:
        return None
    try:
        items = _xml_items(ER_MSG_URL, {"serviceKey": key(), "HPID": hpid, "numOfRows": 50}, LIVE_TIMEOUT, tries=1)
    except Exception:
        return None
    out = []
    for it in items:
        text = f"{_pt(it, 'trtPrtCodMag')} {_pt(it, 'symBlkMsg')}"
        if not _KID_MSG.search(text):
            continue
        st, en = _pt(it, "symBlkSttDtm"), _pt(it, "symBlkEndDtm")
        if now_key and ((st and st[:12] > now_key) or (en and en[:12] < now_key)):
            continue
        msg = re.sub(r"\s+", " ", _pt(it, "symBlkMsg")).strip()
        if msg and msg not in out:
            out.append(msg)
    return out


def _pharmacy_row(it) -> dict:
    addr = _pt(it, "dutyAddr"); sd, sg = place_of(addr)
    week = {str(d): [_pt(it, f"dutyTime{d}s"), _pt(it, f"dutyTime{d}c")] for d in range(1, 9) if _pt(it, f"dutyTime{d}s") and _pt(it, f"dutyTime{d}c")}
    return {"name": _pt(it, "dutyName"), "address": addr, "tel": _pt(it, "dutyTel1"), "note": _pt(it, "dutyInf")[:80],
            "sido": sd, "sgg": sg, "week": week, **_coords(lambda k: _pt(it, k))}


def fetch_all_pharmacies(api_key: str, timeout: float = 30) -> list[dict]:
    from .local import SIDO
    out = []
    for sido in all_api_sidos():
        out += [_pharmacy_row(it) for it in _paged(PHARMACY_URL, {"serviceKey": api_key, "Q0": sido}, timeout)]
    return _dedupe(out)


def pharmacies(sido: str, sgg: str | None) -> list[dict] | None:
    if not key():
        return None
    def run(sd, sg):
        rows = []
        for q0 in api_sidos(sd):
            q = {"serviceKey": key(), "Q0": q0, "numOfRows": 500, "pageNo": 1}
            if sg:
                q["Q1"] = sg
            rows += [r for r in (_pharmacy_row(it) for it in _xml_items(PHARMACY_URL, q, LIVE_TIMEOUT, tries=1)) if r["sido"] == sd]
        return _dedupe(rows)
    return _within(run, sido, sgg)
