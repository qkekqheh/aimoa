"""동·구 이름 → 시·도/시·군·구 색인(ttaemachum/data/dong_index.json)을 공공데이터 주소에서 만든다.

'합정동', '잠실', '영통구'처럼 시·군·구 대신 동이나 일반구만 말해도 지역을 찾기 위해 쓴다.
자료: 약국·야간 진료 기관(국립중앙의료원), 소아 진료 기관(건강보험심사평가원) 주소. 자료를 새로 받은 뒤 다시 돌린다.
"""
import json
import os
import re
from collections import defaultdict

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ttaemachum", "data")


def main():
    dong = defaultdict(lambda: defaultdict(int))
    gu = defaultdict(lambda: defaultdict(int))
    for f in ("pharmacy.json", "night_care.json", "hira_peds.json"):
        d = json.load(open(os.path.join(ROOT, f), encoding="utf-8"))
        for it in d.get("items", []):
            addr = str(it.get("address") or "")
            parts = addr.split()
            if len(parts) < 2:
                continue
            sido = parts[0]
            if sido.startswith("전남광주"):        # 2026-07 통합 이름 → 예전 이름으로 맞춘다(resolve_region과 같은 규칙)
                sido = "광주광역시" if (it.get("sgg") or parts[1]) in ("동구", "서구", "남구", "북구", "광산구") else "전라남도"
            sgg = it.get("sgg") or parts[1]
            m = re.match(r"^\S+\s+(\S+시)\s+(\S+구)\s", addr)          # 경기도 수원시 영통구 …
            if m:
                sgg = it.get("sgg") or m.group(1)
                gu[m.group(2)][f"{sido}|{m.group(1)}"] += 1
            pm = re.search(r"\(([^)]*?)\)\s*$", addr)
            if pm:
                first = pm.group(1).split(",")[0].strip()
                if re.fullmatch(r"[가-힣0-9]+(동|읍|면|가)", first):
                    dong[first][f"{sido}|{sgg}"] += 1
    out = {"dong": {k: sorted(v, key=lambda x: -v[x]) for k, v in dong.items()},
           "gu": {k: sorted(v, key=lambda x: -v[x]) for k, v in gu.items()}}
    json.dump(out, open(os.path.join(ROOT, "dong_index.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"동 {len(out['dong'])}개, 일반구 {len(out['gu'])}개")


if __name__ == "__main__":
    main()
