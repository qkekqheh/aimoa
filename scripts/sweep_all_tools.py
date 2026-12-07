"""새 도구까지 전부: 35개 도구를 정상·이상한 인자, 짧게/자세히, 마크다운/글자 모드로 돌려 이상 신호를 찾는다."""
import os, re, sys, random, tempfile, collections, itertools
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["FAMILY_DIR"] = tempfile.mkdtemp()
from ttaemachum import family, spec, medicine as M
family.FAMILY_DIR = os.environ["FAMILY_DIR"]
from ttaemachum.dispatch import run_text
random.seed(3)
bad = collections.defaultdict(list); n = 0
LEN = collections.defaultdict(list)
PAT = [(r"Traceback|Exception|KeyError|TypeError", "오류"), (r"\bNone\b|\bnan\b|undefined|\{[a-z_]+\}", "내부값"),
       (r"\|\|", "구분자"), (r"-\d+(일|개월|번|mL)\b(?! *~)", "음수"), (r"\*\*\*\*", "빈 굵은 글씨"),
       (r"을\(를\)|이\(가\)|은\(는\)|와\(과\)|\(으\)로|\(이\)라|\(이\)에요|\(아\)야", "조사 찌꺼기"),
       (r"원로[ ,.)]|원라는|천원를|만원를|원를\b|원가\b", "조사 오류(원)"),
       (r"(?<![\w/=.?&-])[a-z]+_[a-z_]{2,}(?![\w/.(=-])", "영문 내부 이름"),
       (r"(?<!\.)\.\.(?!\.)| \.(?=\s|$)|,,", "문장부호"),
       (r"(?m)^### [^\n]*\n+(?=#{2,3} |\Z)|^## [^\n]*\n+(?=## |\Z)", "빈 소제목"),
       (r"(?m)^- *$", "빈 줄머리표"),
       (r"(?<![가-힣,])([가-힣]{2,}) \1(?![가-힣])", "같은 말 두 번"),
       (r"\b0(곳|개|명)\b", "0개 표시")]

def run(tool, args, tag):
    global n
    for fmt, det in (("markdown", None), ("text", None), ("markdown", "full")):
        a = dict(args)
        if fmt == "text": a["format"] = "text"
        if det and tool in {t["name"] for t in spec.TOOLS if "detail" in str(t.get("params"))}: a["detail"] = det
        try:
            out, _ = run_text(tool, a, None)
        except Exception as e:
            bad["예외"].append((tag, fmt, repr(e)[:120])); continue
        n += 1
        if not out or len(out.strip()) < 10:
            bad["빈 답"].append((tag, fmt))
        for p, name in PAT:
            m = re.search(p, out)
            if m and not (name == "음수" and re.search(r"\d-\d+개월", out[max(0, m.start()-3):m.end()])):
                bad[name].append((tag, fmt, out[max(0, m.start()-40):m.end()+40].replace("\n", " ")))
        for ln in out.split("\n"):
            if ln.count("**") % 2:
                bad["굵은 글씨 짝 안 맞음"].append((tag, fmt, ln[:90])); break
        rows = [ln for ln in out.split("\n") if ln.startswith("|")]
        if rows and len({ln.count("|") for ln in rows if not re.match(r"^\|[-| :]+\|$", ln)} | {rows[0].count("|")}) > 1:
            heads = {}
            # 표마다 칸 수가 같은지(표가 여러 개면 연속 구간별로)
            blocks, cur = [], []
            for ln in out.split("\n"):
                if ln.startswith("|"): cur.append(ln)
                elif cur: blocks.append(cur); cur = []
            if cur: blocks.append(cur)
            if any(len({ln.count("|") for ln in b}) > 1 for b in blocks):
                bad["표 칸 수 다름"].append((tag, fmt))
        if fmt == "markdown" and not det:
            LEN[tool].append(len(out))
            if len(out) > 2600:
                bad["짧은 답이 너무 김(2600자 넘음)"].append((tag, len(out)))
        if fmt == "text" and re.search(r"^#|\*\*|^\|", out, re.M):
            bad["글자 모드에 마크다운"].append((tag, out[:80]))
        if tool == "get_med_dose" and re.search(r"1회 [\d.]+", out) and "설명서" not in out:
            bad["해열제 숫자인데 경고 없음"].append((tag, fmt))
    return out

A = "2026-12-01"
births = ["2026-11-25", "2026-10-01", "2026-08-01", "2026-03-01", "2025-12-01", "2025-03-10", "2024-06-01", "2022-01-01", "2020-03-01", "2027-02-01"]
meds = ["맥시부펜", "챔프", "타이레놀", "세토펜", "어린이부루펜", "콧물약", "항생제", "시럽", "해열제", "모르는약", "콜대원", ""]
for b, m, w in itertools.product(births, meds, [None, 4, 8.5, 11, 15, 25, 0, -3, "열한키로"]):
    run("get_med_dose", {"medicine": m, "birth_date": b, "weight_kg": w, "as_of": A}, f"dose {m} {b} {w}")
for b in births:
    for tool, extra in [("get_due_now", {}), ("get_child_schedule", {}), ("get_benefit_deadlines", {}), ("get_briefing", {}),
                        ("export_calendar", {}), ("get_kindergarten", {}), ("get_feeding_guide", {"weight_kg": 7}),
                        ("get_crying_check", {"temperature_c": 38.4}), ("get_parent_pay", {"monthly_wage": "300만원", "leave_months": 6}),
                        ("get_idolbom", {"household_size": 3, "monthly_income": "700만원", "hours": 40}),
                        ("get_growth_check", {"sex": "여아", "height_cm": 80, "weight_kg": 10}),
                        ("get_next_dose", {"vaccine": "hepa", "first_dose_date": "2026-08-03"}),
                        ("get_local_benefits", {"region": "하남시"}), ("get_childcare_list", {"region": "하남시"}),
                        ("get_night_care", {"region": "인천 서구", "temperature_c": 39, "at": "03:00"}),
                        ("get_parenting_guide", {"topic": random.choice(["열", "이유식", "발달", "양치", "잠", "설사", "교차복용"])}),
                        ("get_how_to", {"task": random.choice(["출생신고", "입소대기", "첫만남", "육아휴직", "대기 순번"])})]:
        run(tool, {"birth_date": b, "as_of": A, **extra}, f"{tool} {b}")
for q in ["카시트", "유모차 리콜", "", "x"]:
    run("check_recall", {"product": q}, f"recall {q}")
for q in ["서현365의원 문 닫았어", "", "ㅋ"]:
    run("place_report", {"place_name": q}, f"report {q}")
# 육아비서 흐름
r, _ = run_text("family_remember", {"birth_date": "2025-03-10"}, None)
for b in births:
    out, res = run_text("family_remember", {"birth_date": b, "consent": "예", "health_consent": random.choice(["예", "아니오", None])}, None)
    code = re.search(r"TT-[A-Z0-9]{8}", out)
    if not code:
        bad["코드 없음"].append(b); continue
    u = code.group(0)
    words = ["분유 120", "우유 200", "밥 먹었어", "모유 왼쪽 10분", "수유 시작", "반대쪽으로 바꿨어", "다 먹었어", "쉬", "응가", "변기에 쉬했어",
             "3시에 잠들었어", "깼어", "38.5도", "맥시부펜 5ml 먹였어", "타이레놀 먹였어", "콧물", "몸무게 9.5kg", "아까처럼", "", "???", "분유 99999"]
    for i, w in enumerate(words * 2):
        run("baby_log", {"user_key": u, "kind": w, "at": f"{(i % 23):02d}:{(i * 7) % 60:02d}"}, f"log {b} {w}")
    for tool, extra in [("baby_today", {}), ("baby_stats", {}), ("baby_visit_summary", {}), ("baby_growth", {}),
                        ("family_briefing", {}), ("family_alerts", {}), ("family_show", {}), ("baby_undo", {}),
                        ("family_record", {"done": random.choice(["12개월까지 다 맞았어", "다 맞았어", "BCG 맞았어", "지금까지 다 맞았어"])}),
                        ("baby_edit", {"at": "03:00", "new_amount_ml": 100}), ("family_share", {}),
                        ("get_med_dose", {"medicine": "맥시부펜"}), ("get_night_care", {"temperature_c": 39})]:
        run(tool, {"user_key": u, **extra}, f"{tool} {b}")
print("실행", n)
for tl, v in sorted(LEN.items(), key=lambda x: -max(x[1])):
    v = sorted(v); print(f"  길이 {tl}: 중간 {v[len(v)//2]} 최대 {v[-1]}")
for k, v in bad.items():
    print(f"[{k}] {len(v)}건")
    for x in v[:4]: print("   ", x)
