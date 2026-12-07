"""달빛어린이병원 목록 CSV(공공데이터포털·시도 자료 등)를 ttaemachum/data/night_care.json으로 바꾼다.

  python scripts/fetch_nightcare.py 달빛어린이병원.csv --date 2026-12-01

열 이름은 자료마다 달라 아래 후보 가운데 있는 것을 쓴다(기관명·주소는 꼭 있어야 함).
목록은 참고용이고, 도구는 늘 E-Gen·응급똑똑의 실시간 조회와 '가기 전 전화 확인'을 함께 안내한다.
"""
import argparse
import csv
import io
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from fetch_kindergarten import _place  # noqa: E402  주소에서 시·도, 시·군·구를 읽는 함수

COLS = {"name": ("기관명", "의료기관명", "병원명", "요양기관명"), "address": ("주소", "소재지", "도로명주소", "소재지도로명주소"),
        "tel": ("전화번호", "대표전화", "연락처"), "hours": ("운영시간", "진료시간", "야간진료시간")}


def read(path: str) -> list[dict]:
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    rows = list(csv.DictReader(io.StringIO(text)))
    out = []
    for r in rows:
        pick = {k: next((r[c].strip() for c in cands if c in r and r[c]), "") for k, cands in COLS.items()}
        if not (pick["name"] and pick["address"]):
            continue
        sido, sgg = _place(pick["address"])
        out.append({**pick, "sido": sido, "sgg": sgg})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--date", required=True, help="자료 기준일 YYYY-MM-DD")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "ttaemachum", "data", "night_care.json"))
    a = ap.parse_args()
    items = read(a.csv)
    if not items:
        raise SystemExit("기관명·주소 열을 찾지 못했습니다. 열 이름을 확인하세요.")
    json.dump({"data_date": a.date, "items": items}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{len(items)}곳 → {a.out}")


if __name__ == "__main__":
    main()
