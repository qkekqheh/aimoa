"""(패키지 안의 본체. 명령줄에서는 scripts/fetch_welfare.py로 부른다)

육아 관련 공공 지원을 공식 오픈 API 두 곳에서 내려받아 합친 뒤 ttaemachum/data/welfare.json에 담는다.

  DATA_GO_KR_KEY=<공공데이터포털 일반 인증키(Decoding)> python scripts/fetch_welfare.py
  python scripts/fetch_welfare.py --raw          # 각 API 첫 쪽 응답 원문만 보여 준다(필드 이름 확인용)

받는 것 (같은 인증키 하나로, 공공데이터포털에서 각각 활용신청)
  1. 복지로 지자체 복지서비스      한국사회보장정보원_지자체복지서비스        (생애주기 임신·출산, 영유아, 아동)
  2. 복지로 중앙부처 복지서비스    한국사회보장정보원_중앙부처복지서비스      (같은 생애주기)
  3. 정부24 보조금24             행정안전부_대한민국 공공서비스(혜택) 정보  (전체를 받아 육아 관련만 고른다)

합치는 법
  같은 지역(시·도, 시·군·구)에 이름이 같은 서비스는 하나로 묶고 출처를 함께 적는다.
  보조금24에는 복지로에 없는 교육청·공공기관·지자체 사업이 있어 빈틈을 메운다.

남기는 것
  ttaemachum/data/welfare.json   서버 묶음에 들어가는 자료(인증키는 남기지 않는다)
  docs/welfare_counts.md         출처별·지역별 건수(빠진 게 없는지 확인하는 검증 자료)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import local

ROOT = Path(__file__).resolve().parent.parent
OUT = local.DATA_PATH
REPORT = ROOT / "docs" / "welfare_counts.md"

LOCAL_URL = "https://apis.data.go.kr/B554287/LocalGovernmentWelfareInformations/LcgvWelfarelist"
NATIONAL_URL = "https://apis.data.go.kr/B554287/NationalWelfareInformationsV001/NationalWelfarelistV001"
GOV24_URL = "https://api.odcloud.kr/api/gov24/v3/serviceList"

LIFE_CODES = {"007": local.LIFE_PREGNANCY, "001": local.LIFE_INFANT, "002": local.LIFE_CHILD}
ROWS = 500
GOV24_ROWS = 1000

# 보조금24에서 육아 관련 서비스를 고르고 생애주기를 붙이는 말(서비스명·지원대상에서 찾는다)
LIFE_WORDS = {
    local.LIFE_PREGNANCY: ("임신", "출산", "산모", "임산부", "산후", "신생아", "난임", "태아", "출생"),
    local.LIFE_INFANT: ("영유아", "유아", "보육", "어린이집", "아기", "영아", "육아", "양육", "만0세", "만 0세"),
    local.LIFE_CHILD: ("아동", "어린이", "초등", "방과후", "돌봄"),
}
FIELD_LIFE = {"임신·출산": [local.LIFE_PREGNANCY]}  # "보육·교육" 분야는 성인 교육·장학금까지 섞여 이름·대상 낱말로만 고른다
FAMILY_WORDS = ("자녀", "다자녀", "부모")


class FetchError(RuntimeError):
    pass


def _get(url: str, params: dict, tries: int = 4) -> str:
    query = urllib.parse.urlencode(params)
    last = None
    for n in range(tries):
        try:
            with urllib.request.urlopen(f"{url}?{query}", timeout=90) as resp:
                return resp.read().decode("utf-8")
        except Exception as exc:                      # 일시 오류는 잠깐 쉬었다 다시
            last = exc
            time.sleep(2 * (n + 1))
    raise FetchError(f"요청 실패: {url} ({last})")


# ── 복지로 ──────────────────────────────────────────────────
def _xml_items(xml_text: str) -> tuple[int, list[dict]]:
    root = ET.fromstring(xml_text)
    code = root.findtext(".//resultCode")
    if code not in (None, "0", "00", "SUCCESS"):
        raise FetchError(f"API 오류 {code}: {root.findtext('.//resultMessage')}")
    total = int(root.findtext(".//totalCount") or 0)
    out = [{c.tag: (c.text or "").strip() for c in el} for el in root.iter() if el.find("servId") is not None]
    return total, out


def _split(text: str) -> list[str]:
    return [t.strip() for t in re.split(r"[,|]", text or "") if t.strip()]


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def _canon_life(names: list[str]) -> list[str]:
    """'임신 · 출산'처럼 띄어 쓴 생애주기 이름을 하나로 맞춘다."""
    known = {local._norm(x): x for x in (local.LIFE_PREGNANCY, local.LIFE_INFANT, local.LIFE_CHILD)}
    out = []
    for n in names:
        c = known.get(local._norm(n), n)
        if c not in out:
            out.append(c)
    return out


def fetch_bokjiro(key: str, url: str, extra: dict, level: str) -> list[dict]:
    found: dict[str, dict] = {}
    for code, life in LIFE_CODES.items():
        page = 1
        while True:
            params = {"serviceKey": key, "pageNo": page, "numOfRows": ROWS, "lifeArray": code, **extra}
            total, items = _xml_items(_get(url, params))
            for raw in items:
                svc = {
                    "id": "B" + raw.get("servId", ""),
                    "name": _clean(raw.get("servNm", "")),
                    "summary": _clean(raw.get("servDgst", "")),
                    "life": _canon_life(_split(raw.get("lifeNmArray") or raw.get("lifeArray") or "")),
                    "theme": _split(raw.get("intrsThemaNmArray") or ""),
                    "how": _clean(raw.get("aplyMtdNm", "")),
                    "kind": _clean(raw.get("srvPvsnNm", "")),
                    "link": raw.get("servDtlLink", ""),
                    "sources": ["복지로"],
                }
                if level == "local":
                    svc.update(ctpv=raw.get("ctpvNm", ""), sgg=raw.get("sggNm", ""),
                               dept=_clean(raw.get("bizChrDeptNm", "")))
                else:
                    svc["dept"] = " ".join(x for x in (raw.get("jurMnofNm"), raw.get("jurOrgNm")) if x)
                old = found.setdefault(svc["id"], svc)
                if life not in old["life"]:
                    old["life"].append(life)
            print(f"  복지로 {level} {life}: {page}쪽 {len(items)}건 (전체 {total})", file=sys.stderr)
            if not items or page * ROWS >= total:
                break
            page += 1
    return list(found.values())


# ── 보조금24 ────────────────────────────────────────────────
def gov24_life(raw: dict) -> list[str]:
    text = " ".join([raw.get("서비스명", ""), raw.get("지원대상", ""), raw.get("서비스목적요약", "")])
    lives = [life for life, words in LIFE_WORDS.items() if any(w in text for w in words)]
    if not lives:
        lives = list(FIELD_LIFE.get(raw.get("서비스분야", ""), []))
    order = [local.LIFE_PREGNANCY, local.LIFE_INFANT, local.LIFE_CHILD]
    return [x for x in order if x in lives]


def gov24_place(raw: dict, table: dict[str, set[str]]) -> tuple[str, str] | None:
    """보조금24의 소관기관으로 (시·도, 시·군·구 또는 '')를 정한다. 중앙·공공기관이면 None."""
    kind = raw.get("소관기관유형", "")
    org = _clean(raw.get("소관기관명", ""))
    if kind and ("중앙" in kind or "공공" in kind):   # 소관기관유형: 중앙행정기관 / 시군구 / 시도 / 교육청 …
        return None
    name = re.sub(r"교육청$", "", org)
    try:
        sido, sgg = local.resolve_region(name, {}, table)
        return sido, sgg or ""
    except local.RegionError:
        for full, aliases in local.SIDO.items():
            if any(local._norm(org).startswith(a) for a in (full, *aliases)):
                return full, ""
    return None


def fetch_gov24(key: str, table: dict[str, set[str]]) -> tuple[list[dict], list[dict], int]:
    national, local_list, total_seen = [], [], 0
    page = 1
    while True:
        body = json.loads(_get(GOV24_URL, {"serviceKey": key, "page": page, "perPage": GOV24_ROWS}))
        if "data" not in body:
            raise FetchError(f"보조금24 오류: {body}")
        rows = body["data"]
        total = int(body.get("totalCount") or body.get("matchCount") or 0)
        total_seen += len(rows)
        for raw in rows:
            lives = gov24_life(raw)
            if not lives:
                continue
            svc = {
                "id": "G" + str(raw.get("서비스ID", "")),
                "name": _clean(raw.get("서비스명", "")),
                "summary": _clean(raw.get("서비스목적요약", "") or raw.get("지원내용", ""))[:200],
                "life": lives,
                "theme": [raw.get("서비스분야", "")] if raw.get("서비스분야") else [],
                "how": _clean(raw.get("신청방법", ""))[:80],
                "kind": _clean(raw.get("지원유형", "")),
                "deadline": _clean(raw.get("신청기한", ""))[:60],
                "link": raw.get("상세조회URL", ""),
                "dept": " ".join(x for x in (_clean(raw.get("소관기관명", "")), _clean(raw.get("부서명", ""))) if x),
                "sources": ["보조금24"],
            }
            place = gov24_place(raw, table)
            if place is None:
                national.append(svc)
            else:
                svc["ctpv"], svc["sgg"] = place
                local_list.append(svc)
        print(f"  보조금24: {page}쪽 {len(rows)}건 (전체 {total})", file=sys.stderr)
        if not rows or page * GOV24_ROWS >= total:
            break
        page += 1
    return national, local_list, total_seen


# ── 합치기 ──────────────────────────────────────────────────
def merge(*groups: list[dict]) -> list[dict]:
    """같은 지역에 이름이 같은 서비스는 하나로. 앞쪽 출처(복지로)를 기본으로 두고 빈칸을 채운다."""
    out: dict[tuple, dict] = {}
    for group in groups:
        for s in group:
            key = (s.get("ctpv", ""), s.get("sgg", ""), local._norm(s["name"]))
            if key not in out:
                out[key] = dict(s)
                continue
            base = out[key]
            for src in s["sources"]:
                if src not in base["sources"]:
                    base["sources"].append(src)
            for life in s["life"]:
                if life not in base["life"]:
                    base["life"].append(life)
            for field in ("summary", "how", "kind", "link", "dept", "deadline"):
                if not base.get(field) and s.get(field):
                    base[field] = s[field]
    return sorted(out.values(), key=lambda s: (s.get("ctpv", ""), s.get("sgg", ""), s["name"], s["id"]))


def report(today: str, national: list[dict], local_list: list[dict], gov24_seen: int) -> str:
    def src_counts(items):
        c = Counter()
        for s in items:
            srcs = set(s["sources"])
            c["복지로만" if srcs == {"복지로"} else "보조금24만" if srcs == {"보조금24"} else "둘 다"] += 1
        return c
    lines = [f"# 육아 지원 자료 건수 ({today} 내려받음)", "",
             "`python scripts/fetch_welfare.py`가 만든 파일입니다. 손으로 고치지 않습니다.", "",
             f"- 보조금24에서 훑어본 전체 서비스: {gov24_seen}건(이 가운데 육아 관련만 담음)", "",
             "| 구분 | 합친 건수 | 복지로만 | 보조금24만 | 둘 다 |", "|---|---:|---:|---:|---:|"]
    for title, items in (("국가", national), ("지자체", local_list)):
        c = src_counts(items)
        lines.append(f"| {title} | {len(items)} | {c['복지로만']} | {c['보조금24만']} | {c['둘 다']} |")
    lines += ["", "## 시·도별 (시·도 사업 + 시·군·구 사업)", "",
              "| 시·도 | 합친 건수 | 복지로만 | 보조금24만 | 둘 다 | 시·군·구 수 |", "|---|---:|---:|---:|---:|---:|"]
    by_sido = defaultdict(list)
    for s in local_list:
        by_sido[s.get("ctpv", "")].append(s)
    for sido in sorted(by_sido):
        items = by_sido[sido]
        c = src_counts(items)
        sggs = {s.get("sgg") for s in items if s.get("sgg")}
        lines.append(f"| {sido or '(지역 모름)'} | {len(items)} | {c['복지로만']} | {c['보조금24만']} | {c['둘 다']} | {len(sggs)} |")
    lines += ["", "검증 방법: 복지로(bokjiro.go.kr) '지역 복지서비스'에서 같은 시·도와 생애주기로 검색한 건수와 '복지로만 + 둘 다'를 비교합니다."]
    return "\n".join(lines) + "\n"


def build(key: str, skip_gov24: bool = False) -> tuple[dict, int]:
    """세 API에서 받아 합친 자료와 보조금24에서 훑어본 건수."""
    b_local = fetch_bokjiro(key, LOCAL_URL, {}, "local")
    b_nat = fetch_bokjiro(key, NATIONAL_URL, {"callTp": "L", "srchKeyCode": "001"}, "national")
    table = local.regions({"local": b_local})
    g_nat, g_local, seen = ([], [], 0) if skip_gov24 else fetch_gov24(key, table)
    today = (datetime.now(timezone.utc) + timedelta(hours=9)).date().isoformat()
    return {"data_date": today, "source": local.SOURCE_TEXT,
            "national": merge(b_nat, g_nat), "local": merge(b_local, g_local)}, seen


def save(data: dict, path: Path) -> None:
    """다 쓴 뒤 한 번에 바꿔 끼운다(쓰는 도중에 읽어도 깨진 파일을 보지 않게)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default=os.environ.get("DATA_GO_KR_KEY", ""))
    ap.add_argument("--raw", action="store_true", help="각 API 첫 쪽 응답 원문만 출력")
    ap.add_argument("--skip-gov24", action="store_true", help="보조금24를 건너뛴다")
    ap.add_argument("--out", help="저장할 곳(기본 ttaemachum/data/welfare.json)")
    args = ap.parse_args()
    if not args.key:
        print("인증키가 필요합니다: DATA_GO_KR_KEY=... python scripts/fetch_welfare.py", file=sys.stderr)
        return 2
    if args.raw:
        print(_get(LOCAL_URL, {"serviceKey": args.key, "pageNo": 1, "numOfRows": 2, "lifeArray": "001"})[:3000])
        print(_get(NATIONAL_URL, {"serviceKey": args.key, "callTp": "L", "pageNo": 1, "numOfRows": 2,
                                  "srchKeyCode": "001", "lifeArray": "001"})[:3000])
        print(_get(GOV24_URL, {"serviceKey": args.key, "page": 1, "perPage": 2})[:3000])
        return 0
    data, seen = build(args.key, skip_gov24=args.skip_gov24)
    out = Path(args.out) if args.out else OUT
    save(data, out)
    REPORT.write_text(report(data["data_date"], data["national"], data["local"], seen), encoding="utf-8")
    print(f"저장: {out} (국가 {len(data['national'])}건, 지자체 {len(data['local'])}건, {data['data_date']} 기준)",
          file=sys.stderr)
    print(f"건수 보고서: {REPORT}", file=sys.stderr)
    return 0


