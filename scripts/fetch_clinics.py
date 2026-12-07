"""지역 소아 병·의원의 요일별 진료시간을 받아 ttaemachum/data/night_care.json에 넣는다('지금 문 연 곳' 계산용).

자료: 국립중앙의료원 「전국 병·의원 찾기 서비스」(공공데이터포털 B552657/HsptlAsembySearchService,
getHsptlMdcncListInfoInqire). 응답의 dutyTime1s~8c(월~일, 공휴일 시작·끝 시각)를 쓴다.

  # 인증키는 파일에 저장하지 않고 환경변수로만 넘긴다
  DATA_GO_KR_KEY=발급받은키 python scripts/fetch_clinics.py --sido 경기도 --sgg 하남시 --date 2026-12-01
  # 받아 둔 응답 파일(XML)을 바꾸기만 할 때
  python scripts/fetch_clinics.py --xml 응답.xml --date 2026-12-01

--dept는 진료과목 코드다(기본 D002). 받은 뒤 이름에 '소아'·'아동'이 없는 곳이 많으면 코드를 확인하고 다시 받는다.
기존 night_care.json(달빛어린이병원 목록)이 있으면 합치고, 같은 기관명은 진료시간을 더한다.
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(__file__))
from fetch_kindergarten import _place  # noqa: E402

URL = "https://apis.data.go.kr/B552657/HsptlAsembySearchService/getHsptlMdcncListInfoInqire"
OUT = os.path.join(os.path.dirname(__file__), "..", "ttaemachum", "data", "night_care.json")


def parse(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    code = root.findtext(".//resultCode")
    if code not in (None, "00"):
        raise SystemExit(f"응답 오류 {code}: {root.findtext('.//resultMsg')}")
    out = []
    for it in root.iter("item"):
        g = lambda k: (it.findtext(k) or "").strip()  # noqa: E731
        name, addr = g("dutyName"), g("dutyAddr")
        if not (name and addr):
            continue
        week = {}
        for d in range(1, 9):
            s, c = g(f"dutyTime{d}s"), g(f"dutyTime{d}c")
            if s and c:
                week[str(d)] = [s, c]
        sido, sgg = _place(addr)
        if addr.startswith("전남광주통합특별시"):       # 2026년 통합 뒤 주소 표기: 옛 시·도 이름으로 나눠 담는다
            p = addr.split()
            sgg = p[1] if len(p) > 1 else ""
            sido = "광주광역시" if sgg.endswith("구") else "전라남도"
        out.append({"name": name, "address": addr, "tel": g("dutyTel1"), "kind": g("dutyDivNam"), "note": g("dutyEtc").replace("\r", " ").replace("\n", " ")[:120],
                    "sido": sido, "sgg": sgg, "week": week, **_coords(g),
                    **({"er": True, "er_level": g("dutyEmclsName")} if g("dutyEryn") == "1" else {})})
    return out


def _coords(g) -> dict:
    try:
        return {"lat": round(float(g("wgs84Lat")), 6), "lon": round(float(g("wgs84Lon")), 6)}
    except ValueError:
        return {}


def _get(url: str, tries: int = 6) -> str:
    import time
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=40) as r:
                return r.read().decode("utf-8")
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(2 + i * 2)


def fetch(key: str, sido: str, sgg: str | None, dept: str) -> list[dict]:
    rows, page = [], 1
    while True:
        q = {"serviceKey": key, "Q0": sido, "QD": dept, "pageNo": page, "numOfRows": 500}
        if sgg:
            q["Q1"] = sgg
        got = parse(_get(URL + "?" + urllib.parse.urlencode(q)))
        rows += got
        if len(got) < 500 or page >= 60:
            return rows
        page += 1


def merge(old: list[dict], new: list[dict]) -> list[dict]:
    """같은 기관(이름+시·군·구)은 하나로. 진료시간은 새 자료로."""
    key = lambda r: (r.get("name"), r.get("sido"), r.get("sgg"))  # noqa: E731
    by = {key(r): r for r in old}
    for r in new:
        k = key(r)
        by[k] = {**by[k], "week": r["week"], "note": r.get("note", ""), "kind": by[k].get("kind") or r["kind"],
                 **({"lat": r["lat"], "lon": r["lon"]} if "lat" in r else {}), **({"er": True, "er_level": r["er_level"]} if r.get("er") else {})} if k in by else r
    return list(by.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sido", help="시·도 이름. 'all'이면 17개 시·도 모두")
    ap.add_argument("--sgg")
    ap.add_argument("--dept", default="D002")
    ap.add_argument("--xml", help="받아 둔 응답 XML 파일")
    ap.add_argument("--date", required=True, help="자료 기준일 YYYY-MM-DD")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if a.xml:
        new = parse(open(a.xml, encoding="utf-8").read())
    else:
        key = os.environ.get("DATA_GO_KR_KEY")
        if not (key and a.sido):
            raise SystemExit("DATA_GO_KR_KEY 환경변수와 --sido가 필요합니다.")
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        from ttaemachum.nightcare import NOT_FOR_KIDS
        sidos = list(__import__("ttaemachum.local", fromlist=["SIDO"]).SIDO) if a.sido == "all" else [a.sido]
        new = []
        for sd in sidos:
            got = fetch(key, sd, a.sgg if a.sido != "all" else None, a.dept)
            got = [r for r in got if r["week"] and not any(w in r["name"] for w in NOT_FOR_KIDS)]
            print(f"  {sd}: {len(got)}곳", file=sys.stderr)
            new += got
    old = json.load(open(a.out, encoding="utf-8"))["items"] if os.path.exists(a.out) else []
    items = new if a.sido == "all" else merge(old, new)   # 전국을 새로 받으면 통째로 바꾼다(문 닫은 곳이 남지 않게)
    json.dump({"data_date": a.date, "items": items}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"진료시간 {len(new)}곳 받음 → 모두 {len(items)}곳 {a.out}")


if __name__ == "__main__":
    main()
