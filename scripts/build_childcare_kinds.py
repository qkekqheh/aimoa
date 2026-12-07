"""전국 어린이집 유형표(어린이집코드 → 국공립·민간·가정…)를 만든다.

목록 API(cpmsapi021)에는 유형이 없어 '국공립 먼저'가 어긋난다. 기본정보 API(cpmsapi030)를
시군구마다 한 번씩 불러 유형만 모아 ttaemachum/data/childcare_kinds.json에 둔다(키는 환경변수 CHILDCARE_BASIC_KEY).
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ttaemachum import childcare  # noqa: E402

OUT = os.path.join(os.path.dirname(childcare.CODES_PATH), "childcare_kinds.json")
SHORT = {"국공립": "공", "사회복지법인": "사", "법인·단체등": "법", "직장": "직", "민간": "민", "가정": "가", "협동": "협"}


def one(code):
    for _ in range(3):
        t = childcare._get("cpmsapi030", "CHILDCARE_BASIC_KEY", {"arcode": code}, 60)
        if t:
            return code, re.findall(r"<stcode>(.*?)</stcode>.*?<crtypename>(.*?)</crtypename>", t, re.S)
    return code, None


def main():
    codes = sorted(set(childcare._codes().values()))
    codes += sorted({"49" + c[2:] for c in codes if c.startswith("50")})
    kinds, failed = {}, []
    with ThreadPoolExecutor(8) as ex:
        for code, got in ex.map(one, codes):
            if got is None:
                failed.append(code)
                continue
            for st, k in got:
                if k in SHORT:
                    kinds[st] = SHORT[k]
    json.dump({"made": __import__("ttaemachum.dates", fromlist=["x"]).kst_str(), "kinds": kinds},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"시군구 {len(codes)}곳, 어린이집 {len(kinds)}곳, 실패 {len(failed)} {failed[:10]}")


if __name__ == "__main__":
    main()
