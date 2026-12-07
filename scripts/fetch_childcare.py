"""전국어린이집표준데이터(CSV)를 읽어 ttaemachum/data/childcare.json에 담는다.

  python scripts/fetch_childcare.py 전국어린이집표준데이터.csv

CSV 받는 곳: 공공데이터포털 '전국어린이집표준데이터'(한국사회보장정보원, 어린이집정보공개포털 원본) 파일 내려받기.
머리글 이름이 조금 달라도 읽도록 '시도', '시군구', '어린이집명', '유형', '운영현황', '주소', '전화', '정원', '현원',
'통학차량'이 들어간 열을 찾는다. 결과 파일은 서버 묶음에 들어가고, 실행 중에는 외부를 부르지 않는다.
"""
from __future__ import annotations

import csv
import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ttaemachum import local  # noqa: E402

OUT = ROOT / "ttaemachum" / "data" / "childcare.json"

COLUMNS = {   # 우리 이름: 머리글에 들어 있는 말(앞의 것부터 찾는다)
    "ctpv": ("시도명", "시도"),
    "sgg": ("시군구명", "시군구"),
    "name": ("어린이집명",),
    "kind": ("어린이집유형구분", "어린이집유형", "유형"),
    "status": ("운영현황",),
    "address": ("소재지도로명주소", "도로명주소", "주소"),
    "phone": ("어린이집전화번호", "전화번호"),
    "capacity": ("정원수", "정원"),
    "current": ("현원수", "현원"),
    "bus": ("통학차량운영여부", "통학차량"),
    "homepage": ("홈페이지주소", "홈페이지"),
}


def _read(path: Path) -> list[dict]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise SystemExit("CSV 글자 코드를 읽지 못했습니다.")
    return list(csv.DictReader(io.StringIO(text)))


def _col(headers: list[str], words: tuple[str, ...]) -> str | None:
    for w in words:
        for h in headers:
            if w in h.replace(" ", ""):
                return h
    return None


def _sido(name: str) -> str:
    n = local._norm(name)
    for full, aliases in local.SIDO.items():
        if n in (local._norm(full), *aliases):
            return full
    return name


def convert(rows: list[dict]) -> list[dict]:
    if not rows:
        return []
    headers = list(rows[0].keys())
    cols = {k: _col(headers, w) for k, w in COLUMNS.items()}
    missing = [k for k in ("ctpv", "sgg", "name") if not cols[k]]
    if missing:
        raise SystemExit(f"필요한 열을 찾지 못했습니다: {missing} (머리글: {headers})")
    out = []
    for r in rows:
        c = {k: (r.get(h) or "").strip() if h else "" for k, h in cols.items()}
        c["ctpv"] = _sido(c["ctpv"])
        c["status"] = "정상" if (not c["status"] or "정상" in c["status"]) else c["status"]
        for k in ("capacity", "current"):
            c[k] = int(c[k]) if c[k].isdigit() else None
        out.append(c)
    return sorted(out, key=lambda c: (c["ctpv"], c["sgg"], c["name"], c["address"]))


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    centers = convert(_read(Path(sys.argv[1])))
    today = (datetime.now(timezone.utc) + timedelta(hours=9)).date().isoformat()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"data_date": today, "source": "전국어린이집표준데이터(한국사회보장정보원)",
                               "centers": centers}, ensure_ascii=False, indent=0), encoding="utf-8")
    running = sum(1 for c in centers if c["status"] == "정상")
    print(f"저장: {OUT} (어린이집 {len(centers)}곳, 운영 중 {running}곳)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
