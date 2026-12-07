"""공휴일(관공서 공휴일·대체공휴일)을 받아 ttaemachum/data/holidays.json에 담는다('지금 문 연 곳'의 공휴일 진료시간 계산용).

자료: 한국천문연구원 「특일 정보」(공공데이터포털 B090041 SpcdeInfoService/getRestDeInfo). 활용신청이 필요하다.
  DATA_GO_KR_KEY=… python scripts/fetch_holidays.py 2026 2027
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

URL = "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo"
OUT = os.path.join(os.path.dirname(__file__), "..", "ttaemachum", "data", "holidays.json")


def get(year: str, key: str) -> dict:
    q = urllib.parse.urlencode({"serviceKey": key, "solYear": year, "numOfRows": 100, "_type": "json"})
    for i in range(6):
        try:
            with urllib.request.urlopen(f"{URL}?{q}", timeout=40) as r:
                body = json.loads(r.read().decode("utf-8"))
            break
        except OSError:
            time.sleep(2 + 2 * i)
    else:
        raise SystemExit("연결 실패")
    if "response" not in body:
        raise SystemExit(f"응답 오류: {body}")
    items = body["response"]["body"].get("items") or {}
    items = items.get("item", []) if isinstance(items, dict) else []
    items = [items] if isinstance(items, dict) else items
    return {f"{str(i['locdate'])[:4]}-{str(i['locdate'])[4:6]}-{str(i['locdate'])[6:]}": i["dateName"]
            for i in items if i.get("isHoliday") == "Y"}


def main():
    key = os.environ.get("DATA_GO_KR_KEY")
    years = sys.argv[1:] or ["2026", "2027"]
    if not key:
        raise SystemExit("DATA_GO_KR_KEY 환경변수가 필요합니다.")
    days = {}
    for y in years:
        days.update(get(y, key))
    json.dump({"source": "한국천문연구원 특일 정보", "days": dict(sorted(days.items()))},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"공휴일 {len(days)}일 → {OUT}")


if __name__ == "__main__":
    main()
