"""체험 화면(web/aittaemachum-tryit.html)을 만든다.

  python scripts/build_web.py

하는 일
  1. 규칙 표를 web/rules.json으로 내보낸다(scripts/export_rules.py와 같다).
  2. web/page.src.html에 규칙 표와 계산 코드(web/engine.js)를 넣어 파일 하나로 만든다.
     만들어진 파일은 인터넷 연결 없이도 계산한다(글꼴만 바깥에서 받아 오고, 못 받으면 기기 글꼴로 보인다).

규칙(ttaemachum/rules.py)을 고쳤다면 이 스크립트를 다시 돌리고, scripts/check_web.py로
파이썬 결과와 같은지 확인한다.
"""
import json
import pathlib
import runpy
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
OUT = WEB / "aittaemachum-tryit.html"


# 이렇게 도와줘요: (시나리오 번호, 장면 이름, 부모가 하는 말, 첫 화면에 보일지, 말풍선 첫 줄을 가져올 곳, 목록을 가져올 곳)
#   가져올 곳: "lead"(답의 '먼저 …' 줄) 또는 소제목(### …) 앞부분. 목록 항목은 ':' 앞까지만 쓸 때 끝에 '|name'.
SCENES = [
    ("18", "생년월일 하나로", "11월 20일에 태어났어요. 우리 아이 챙길 거 한 번에 정리해 줘", True, "lead", "놓치면|loss"),
    ("22", "할 일을 끝까지", "출생신고는 어디서, 뭘 들고 가야 해요?", True, "lead", "준비물"),
    ("5", "캘린더에 한 번에 넣기", "앞으로 1년 일정을 캘린더에 넣어 줘", True, "line:일정", "dated"),
    ("21", "밤 11시, 아기가 열이 나요", "하남시예요. 밤 11시인데 생후 한 달 된 아기가 38.2도예요. 어디로 가야 해요?", True, "지금 바로", "지금 문 연 곳|table"),
    ("20", "육아휴직, 얼마 받을까", "월급 300만원이고 부부가 6개월씩 육아휴직하면 얼마 받아요?", False, "육아휴직 급여", "육아휴직 급여|skip1"),
    ("19", "잘 크고 있나요", "18개월 남아, 키 81cm 몸무게 11kg인데 잘 크고 있어요?", False, "lead", None),
    ("14", "분유량", "5kg인데 오늘 120mL씩 6번 먹고 소변 5번 봤어요. 괜찮아요?", False, "lead", "오늘 기록과"),
    ("15", "아기가 계속 울 때", "생후 한 달 아기가 계속 울고 38.2도예요", False, "지금 바로", "차례로 확인할 것|table"),
    ("17", "이유식", "6개월 됐는데 이유식은 어떻게 시작해요?", False, "lead", "지금 시기: 시작기"),
    ("16", "안전하게 재우기", "어떻게 재워야 안전해요?", False, "lead", "지금 시기"),
]


def _parse(md: str) -> tuple[str, dict[str, list[str]]]:
    lead, secs, cur = "", {}, None
    for line in md.splitlines():
        if line.startswith("**놓치면 손해**:"):
            secs["놓치면"] = ["- " + line.split(":", 1)[1].strip()]
            continue
        if not lead and line.startswith("**") and "먼저" in line.split(":")[0]:
            lead = line.split(":", 1)[1].strip()
        elif line.startswith("### "):
            cur = line[4:]
            secs[cur] = []
        elif cur and (line.startswith("- ") or line.startswith("| ")):
            secs[cur].append(line)
    return lead, secs


md_lines: list[str] = []


def _pick(lead: str, secs: dict, where: str | None, n: int) -> list[str]:
    if not where:
        return []
    if where.startswith("line:"):
        hit = next((l[2:] for l in md_lines if l.startswith("- ") and where[5:] in l and "건" in l), None)
        return [hit] if hit else []
    if where == "dated":
        return [l[2:] for l in md_lines if l.startswith("- 20")][:n]
    if where == "lead":
        return [lead.split(". ")[0].rstrip(".") + "."] if lead else []
    key, _, mode = where.partition("|")
    title = next((t for t in secs if t.startswith(key)), None)
    rows = secs.get(title, [])
    out = []
    for r in rows:
        if mode == "table":
            if r.startswith("| ") and not r.startswith(("| 확인할 것", "| 기관")) and not r.startswith("|---"):
                out.append(r.split("|")[1].strip())
            continue
        if not r.startswith("- ") or r.startswith("- 급하면"):
            continue
        t = r[2:].replace("**", "")
        if mode == "name":
            t = t.split(":")[0].split(" https")[0]
        out.append(t)
    if mode == "table":
        out = [" → ".join(out)] if out else []
    if mode == "loss":
        out = ["놓치면 손해: " + x for x in out]
    if mode == "skip1":
        out = out[1:2]
    return out[:n]


def samples_json() -> str:
    """서버 도구가 시나리오 입력으로 돌려주는 글을 미리 만들어 넣는다(기획서 시나리오와 같은 입력)."""
    sc = runpy.run_path(str(ROOT / "scripts" / "make_scenarios.py"))
    from ttaemachum.dispatch import run_text
    by_id = {x[0]: x for x in sc["SCENARIOS"]}
    out = []
    for sid, label, ask, main, lead_from, points_from in SCENES:
        _, _, _, tool, args = by_id[sid][:5]
        md = run_text(tool, args)[0]
        md_lines[:] = md.splitlines()
        lead0, secs = _parse(md)
        first = _pick(lead0, secs, lead_from, 1)
        lead = first[0] if first else lead0
        points = _pick(lead0, secs, points_from, 3)
        out.append({"id": sid, "label": label, "ask": ask, "main": main, "lead": lead, "points": points, "markdown": md})
    return json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def main():
    sys.path.insert(0, str(ROOT))
    runpy.run_path(str(ROOT / "scripts" / "export_rules.py"))["main"]()
    rules = json.loads((WEB / "rules.json").read_text(encoding="utf-8"))
    rules_json = json.dumps(rules, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    engine = (WEB / "engine.js").read_text(encoding="utf-8")
    if "</script" in engine.lower():
        raise SystemExit("engine.js 안에 </script 글자가 있어 한 파일로 묶을 수 없습니다.")
    page = (WEB / "page.src.html").read_text(encoding="utf-8")
    for mark in ("__RULES_JSON__", "/*__ENGINE__*/"):
        if page.count(mark) != 1:
            raise SystemExit(f"page.src.html에 {mark} 표시가 정확히 한 번 있어야 합니다.")
    page = page.replace("__RULES_JSON__", rules_json).replace("/*__ENGINE__*/", engine)
    page = page.replace("__SAMPLES_JSON__", samples_json())
    OUT.write_text(page, encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
