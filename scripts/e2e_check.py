"""배포한 서버가 제대로 도는지 바깥에서 확인한다(표준 라이브러리만 사용).

  python scripts/e2e_check.py http://127.0.0.1:8000

하는 일
  1. /health 확인
  2. MCP initialize → tools/list (spec.py의 도구가 모두 보이는지)
  3. 테스트 시나리오를 5번씩 불러 결과가 글자 하나까지 같은지 확인
  4. 잘못된 입력에 친절한 오류가 오는지 확인
  5. 캘린더 파일 내려받기 확인
  6. 시나리오 결과가 docs/test_scenarios.md의 기대 결과(sha256 앞 12자리)와 같은지 알려 줌
     (배포 설정 PUBLIC_BASE_URL·ANSWER_FORMAT이 문서를 만들 때와 다르면 캘린더 등은 다를 수 있어 실패로 세지 않음)
"""
import hashlib
import json
import pathlib
import re
import sys
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
REPEAT = 5

SCENARIOS = [
    ("시나리오 1 신생아", "get_due_now", {"birth_date": "2026-11-20", "as_of": "2026-12-15"}),
    ("시나리오 2 18개월", "get_due_now", {"birth_date": "2025-06-15", "as_of": "2026-12-15"}),
    ("시나리오 3 전체 일정표", "get_child_schedule", {"birth_date": "2025-06-15", "as_of": "2026-12-15"}),
    ("시나리오 4 지원금(둘째)", "get_benefit_deadlines",
     {"birth_date": "2026-11-20", "as_of": "2026-12-15", "birth_order": 2}),
    ("시나리오 5 캘린더", "export_calendar",
     {"birth_date": "2026-11-20", "as_of": "2026-12-15", "months_ahead": 12}),
    ("시나리오 6 출산 예정일", "get_due_now", {"birth_date": "2027-03-02", "as_of": "2026-12-15"}),
    ("시나리오 10 맞은 접종 빼기", "get_due_now",
     {"birth_date": "2025-06-15", "as_of": "2026-12-15", "done": "생후 12개월까지"}),
    ("시나리오 9 다음 접종일", "get_next_dose", {"birth_date": "2025-06-15", "vaccine": "hepa",
                                          "first_dose_date": "2026-08-03", "as_of": "2026-12-15"}),
    ("시나리오 14 분유량", "get_feeding_guide", {"birth_date": "2026-10-01", "weight_kg": 5, "feeds_today": 6,
                                            "ml_today": 720, "max_feed_ml": 120, "wet_diapers_today": 5,
                                            "as_of": "2026-12-15"}),
    ("시나리오 15 울 때", "get_crying_check", {"birth_date": "2026-11-01", "temperature_c": 38.2, "as_of": "2026-12-15"}),
    ("시나리오 16 육아 백과", "get_parenting_guide", {"birth_date": "2026-11-20", "topic": "안전하게 재우기",
                                                 "as_of": "2026-12-15"}),
    ("시나리오 17 이유식", "get_parenting_guide", {"birth_date": "2026-06-10", "topic": "이유식", "as_of": "2026-12-15"}),
    ("시나리오 18 한눈에 보기", "get_briefing", {"birth_date": "2026-11-20", "as_of": "2026-12-15"}),
    ("시나리오 19 성장 백분위", "get_growth_check", {"birth_date": "2025-06-15", "sex": "남아", "height_cm": 81,
                                                 "weight_kg": 11, "as_of": "2026-12-15"}),
    ("시나리오 20 부모급여·육아휴직", "get_parent_pay", {"birth_date": "2026-06-10", "daycare": "아니오", "monthly_wage": "300만원",
                                                   "leave_months": 6, "partner_leave_months": 6, "as_of": "2026-12-15"}),
    ("시나리오 21 밤에 아플 때", "get_night_care", {"region": "하남시", "birth_date": "2026-11-01", "temperature_c": 38.2,
                                                "as_of": "2026-12-15", "at": "23:00"}),
    ("시나리오 23 해열제 양", "get_med_dose", {"medicine": "맥시부펜", "birth_date": "2025-03-10", "weight_kg": 11, "as_of": "2026-12-15"}),
    ("시나리오 24 감기약 범위 밖", "get_med_dose", {"medicine": "콧물약", "birth_date": "2025-03-10", "weight_kg": 11, "as_of": "2026-12-15"}),
    ("시나리오 25 아이돌봄", "get_idolbom", {"birth_date": "2025-03-10", "household_size": 3, "monthly_income": "700만원", "hours": 40,
                                       "as_of": "2026-12-15"}),
    ("시나리오 22 끝내는 법", "get_how_to", {"task": "출생신고", "birth_date": "2026-11-20", "as_of": "2026-12-15"}),
    ("시나리오 13 유치원", "get_kindergarten", {"birth_date": "2025-06-15", "as_of": "2026-12-15"}),
    ("시나리오 11 지역 지원", "get_local_benefits", {"birth_date": "2026-11-20", "region": "하남시", "as_of": "2026-12-15"}),
    ("시나리오 12 어린이집", "get_childcare_list", {"birth_date": "2025-06-15", "region": "하남시", "kind": "국공립",
                                              "as_of": "2026-12-15"}),
]


def expected_digests():
    """docs/test_scenarios.md에서 시나리오 번호 → 기대 결과 sha256 앞 12자리."""
    doc = pathlib.Path(__file__).resolve().parent.parent / "docs" / "test_scenarios.md"
    if not doc.exists():
        return {}
    out = {}
    for part in re.split(r"^## 시나리오 ", doc.read_text(encoding="utf-8"), flags=re.M)[1:]:
        m = re.match(r"(\d+)\.", part)
        h = re.search(r"sha256 앞 12자리 `([0-9a-f]{12})`", part)
        if m and h:
            out[m.group(1)] = h.group(1)
    return out


def rpc(method, params, rid=1):
    body = json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}).encode()
    req = urllib.request.Request(f"{BASE}/mcp", data=body, headers=HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
    if raw.lstrip().startswith("event:") or raw.lstrip().startswith("data:"):
        raw = [l[5:].strip() for l in raw.splitlines() if l.startswith("data:")][-1]
    return json.loads(raw)


def call(tool, args):
    result = rpc("tools/call", {"name": tool, "arguments": args})["result"]
    return result.get("isError", False), "".join(c.get("text", "") for c in result["content"])


def main():
    failures = 0
    with urllib.request.urlopen(f"{BASE}/health", timeout=30) as resp:
        health = json.loads(resp.read())
    print("health:", health)

    init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "e2e-check", "version": "1"}})["result"]
    print("server:", init["serverInfo"], "| protocol:", init["protocolVersion"])
    names = sorted(t["name"] for t in rpc("tools/list", {})["result"]["tools"])
    print("tools:", names)
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    from ttaemachum import spec
    expected = sorted(t["name"] for t in spec.TOOLS)
    if names != expected:
        failures += 1
        print(f"  ✗ 도구 목록이 다릅니다(빠짐 {sorted(set(expected) - set(names))}, 더 있음 {sorted(set(names) - set(expected))})")

    expected_by_no = expected_digests()
    for title, tool, args in SCENARIOS:
        digests, text = set(), ""
        is_error, text = call(tool, args)
        if "준비되지 않았습니다" in text:          # 자료를 아직 담지 않은 서버
            print(f"- {title}: 건너뜀(자료 없음)")
            continue
        for _ in range(REPEAT):
            is_error, text = call(tool, args)
            digests.add(hashlib.sha256(text.encode()).hexdigest())
            if is_error:
                failures += 1
        same = len(digests) == 1
        failures += 0 if same else 1
        got = sorted(digests)[0][:12]
        want = expected_by_no.get(title.split()[1])
        vs_doc = "" if not want else (" · 기대 결과와 같음" if got == want else f" · 기대 결과({want})와 다름")
        print(f"{'✓' if same else '✗'} {title}: {REPEAT}회 실행 결과 {'동일' if same else '불일치'} "
              f"({len(text)}자, sha256 {got}){vs_doc}")

    for bad in ({"birth_date": "어제"}, {"birth_date": "2001-01-01", "as_of": "2026-12-15"}):
        _, text = call("get_due_now", bad)
        ok = text.startswith(("처리하지 못했습니다", "계산하지 못했습니다"))
        failures += 0 if ok else 1
        print(f"{'✓' if ok else '✗'} 잘못된 입력 {bad}: {text.splitlines()[0][:70]}")

    url = f"{BASE}/calendar.ics?birth_date=2026-11-20&as_of=2026-12-15"
    with urllib.request.urlopen(url, timeout=30) as resp:
        ics = resp.read().decode("utf-8")
        ctype = resp.headers.get("Content-Type")
    ok = ics.startswith("BEGIN:VCALENDAR") and "text/calendar" in ctype
    failures += 0 if ok else 1
    print(f"{'✓' if ok else '✗'} 캘린더 파일: {ics.count('BEGIN:VEVENT')}건, {ctype}")

    print("\n결과:", "모두 통과" if failures == 0 else f"실패 {failures}건")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
