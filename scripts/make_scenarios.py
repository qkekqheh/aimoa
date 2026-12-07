"""테스트 시나리오 문서(docs/test_scenarios.md)를 실제 실행 결과로 만든다.

  python scripts/make_scenarios.py
  PUBLIC_BASE_URL=https://배포주소 python scripts/make_scenarios.py   # 배포한 뒤(캘린더 링크가 들어간다)

기획서에 적는 '기대 결과'가 실제 실행 결과와 한 글자도 다르지 않게 하려고,
손으로 옮겨 적지 않고 도구를 돌려서 나온 값을 그대로 쓴다.
"""
import hashlib
import pathlib

import os

from ttaemachum.dispatch import run_text

BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").strip() or None

SCENARIOS = [
    ("1", "막 태어난 아기 — 기한부터 챙기기",
     "2026년 11월 20일에 태어난 첫째예요. 2026년 12월 15일 기준으로 지금 챙길 일을 알려 주세요.",
     "get_due_now", {"birth_date": "2026-11-20", "as_of": "2026-12-15"}),
    ("2", "18개월 아이 — 놓친 것 확인",
     "2025년 6월 15일생 아이예요. 2026년 12월 15일 기준으로 지금 할 일과 놓친 게 있는지 봐 주세요.",
     "get_due_now", {"birth_date": "2025-06-15", "as_of": "2026-12-15"}),
    ("3", "전체 일정표",
     "2025년 6월 15일생 아이의 전체 일정표를 2026년 12월 15일 기준으로 만들어 주세요.",
     "get_child_schedule", {"birth_date": "2025-06-15", "as_of": "2026-12-15"}),
    ("4", "둘째 지원금 기한",
     "둘째가 2026년 11월 20일에 태어났어요. 2026년 12월 15일 기준으로 출생신고와 지원금 기한을 알려 주세요.",
     "get_benefit_deadlines", {"birth_date": "2026-11-20", "as_of": "2026-12-15", "birth_order": 2}),
    ("5", "캘린더에 넣기",
     "2026년 11월 20일생 아이의 앞으로 1년 일정을 2026년 12월 15일 기준으로 캘린더에 넣을 수 있게 해 주세요.",
     "export_calendar", {"birth_date": "2026-11-20", "as_of": "2026-12-15", "months_ahead": 12}),
    ("6", "출산 예정일로 미리 보기 (2027년 1월 21일 법 개정 반영)",
     "출산 예정일이 2027년 3월 2일이에요. 2026년 12월 15일 기준으로 태어나면 뭘 챙겨야 하는지 알려 주세요.",
     "get_due_now", {"birth_date": "2027-03-02", "as_of": "2026-12-15"}),
    ("7", "다루지 않는 나이",
     "2001년 1월 1일생인데 2026년 12월 15일 기준으로 지금 할 일을 알려 주세요.",
     "get_due_now", {"birth_date": "2001-01-01", "as_of": "2026-12-15"}),
    ("10", "이미 맞은 접종을 빼고 보기",
     "2025년 6월 15일생인데 12개월 접종까지 다 맞았어요. 2026년 12월 15일 기준으로 남은 걸 알려 주세요.",
     "get_due_now", {"birth_date": "2025-06-15", "as_of": "2026-12-15", "done": "생후 12개월까지"}),
    ("13", "유치원은 언제 신청하나",
     "2025년 6월 15일생이에요. 유치원은 언제 어디서 신청해요? 2026년 12월 15일 기준으로 알려 주세요.",
     "get_kindergarten", {"birth_date": "2025-06-15", "as_of": "2026-12-15"}),
    ("14", "분유량과 오늘 기록 견주기",
     "2026년 10월 1일생이고 5kg이에요. 오늘 120mL씩 6번 먹고 소변은 5번 봤어요. 2026년 12월 15일 기준으로 괜찮은지 봐 주세요.",
     "get_feeding_guide", {"birth_date": "2026-10-01", "weight_kg": 5, "feeds_today": 6, "ml_today": 720,
                           "max_feed_ml": 120, "wet_diapers_today": 5, "as_of": "2026-12-15"}),
    ("15", "생후 1개월 아기가 열이 나며 울 때",
     "2026년 11월 1일생 아기가 계속 울고 체온이 38.2도예요. 2026년 12월 15일이에요.",
     "get_crying_check", {"birth_date": "2026-11-01", "temperature_c": 38.2, "as_of": "2026-12-15"}),
    ("16", "육아 백과: 안전하게 재우기",
     "2026년 11월 20일생이에요. 어떻게 재워야 안전해요? 2026년 12월 15일 기준으로요.",
     "get_parenting_guide", {"birth_date": "2026-11-20", "topic": "안전하게 재우기", "as_of": "2026-12-15"}),
   ("18", "한눈에 보기",
    "2026년 11월 20일에 태어났어요. 2026년 12월 15일 기준으로 우리 아이 챙길 거 한 번에 정리해 주세요.",
    "get_briefing", {"birth_date": "2026-11-20", "as_of": "2026-12-15"}),
   ("19", "성장 백분위",
    "2025년 6월 15일생 남아인데 키 81cm, 몸무게 11kg이에요. 2026년 12월 15일 기준으로 잘 크고 있나요?",
    "get_growth_check", {"birth_date": "2025-06-15", "sex": "남아", "height_cm": 81, "weight_kg": 11, "as_of": "2026-12-15"}),
   ("20", "부모급여와 육아휴직 급여(6+6)",
    "2026년 6월 10일생이고 집에서 키워요. 월급이 300만원인데 저도 배우자도 6개월씩 육아휴직하면 얼마 받아요? 2026년 12월 15일 기준으로요.",
    "get_parent_pay", {"birth_date": "2026-06-10", "daycare": "아니오", "monthly_wage": "300만원", "leave_months": 6,
                       "partner_leave_months": 6, "as_of": "2026-12-15"}),
   ("21", "밤에 생후 1개월 아기가 열날 때 갈 곳",
    "하남시에 살아요. 2026년 12월 15일 밤 11시인데 2026년 11월 1일생 아기가 38.2도예요. 어디로 가야 해요?",
    "get_night_care", {"region": "하남시", "birth_date": "2026-11-01", "temperature_c": 38.2, "as_of": "2026-12-15", "at": "23:00"}),
   ("22", "출생신고와 지원금 신청을 끝내는 법",
    "2026년 11월 20일에 아기를 낳았어요. 출생신고는 어디서, 뭘 들고 가야 해요? 2026년 12월 15일이에요.",
    "get_how_to", {"task": "출생신고", "birth_date": "2026-11-20", "as_of": "2026-12-15"}),
   ("17", "육아 백과: 이유식 시작",
    "2026년 6월 10일생이에요. 이유식은 어떻게 시작해요? 2026년 12월 15일 기준으로요.",
    "get_parenting_guide", {"birth_date": "2026-06-10", "topic": "이유식", "as_of": "2026-12-15"}),
    ("23", "해열제 1회 양: 제품 이름으로 허가 표에서 찾기",
     "2025년 3월 10일생이고 몸무게 11kg이에요. 맥시부펜 몇 ml 먹여요? 2026년 12월 15일 기준으로요.",
     "get_med_dose", {"medicine": "맥시부펜", "birth_date": "2025-03-10", "weight_kg": 11, "as_of": "2026-12-15"}),
    ("24", "감기약·콧물약은 양을 안내하지 않음",
     "2025년 3월 10일생이고 11kg이에요. 콧물약은 몇 ml 먹여요? 2026년 12월 15일 기준으로요.",
     "get_med_dose", {"medicine": "콧물약", "birth_date": "2025-03-10", "weight_kg": 11, "as_of": "2026-12-15"}),
    ("25", "아이돌봄 비용",
     "2025년 3월 10일생이고 3인 가구, 월 소득 700만원이에요. 아이돌보미를 한 달에 40시간 부르면 얼마예요? 2026년 12월 15일 기준으로요.",
     "get_idolbom", {"birth_date": "2025-03-10", "household_size": 3, "monthly_income": "700만원", "hours": 40,
                     "as_of": "2026-12-15"}),
    ("9", "1차를 맞은 날로 2차 날짜 계산",
     "2025년 6월 15일생 아이가 A형간염 1차를 2026년 8월 3일에 맞았어요. 2026년 12월 15일 기준으로 2차는 언제 맞으면 되나요?",
     "get_next_dose", {"birth_date": "2025-06-15", "vaccine": "hepa", "first_dose_date": "2026-08-03",
                       "as_of": "2026-12-15"}),
]

# 미리 내려받은 자료가 있을 때만 넣는 시나리오(자료 기준일에 따라 결과가 달라진다)
DATA_SCENARIOS = [
    ("11", "우리 지역 육아 지원 (국가·경기도·하남시)",
     "2026년 11월 20일에 태어났고 하남시에 살아요. 2026년 12월 15일 기준으로 받을 수 있는 지원을 알려 주세요.",
     "get_local_benefits", {"birth_date": "2026-11-20", "region": "하남시", "as_of": "2026-12-15"}, "welfare.json"),
    ("12", "우리 동네 국공립 어린이집",
     "2025년 6월 15일생이고 하남시에 살아요. 국공립 어린이집을 알려 주세요.",
     "get_childcare_list", {"birth_date": "2025-06-15", "region": "하남시", "kind": "국공립",
                            "as_of": "2026-12-15"}, "childcare.json"),
]
DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "ttaemachum" / "data"
for *row, filename in DATA_SCENARIOS:
    if (DATA_DIR / filename).exists():
        SCENARIOS.append(tuple(row))


def main():
    out = ["# 테스트 시나리오와 기대 결과", "",
           "- 모든 시나리오는 문장에 **기준일**을 넣었습니다. 기준일을 넣으면 언제 실행해도 결과가 같습니다.",
           "- 기준일을 빼고 물으면 오늘(한국 시간) 기준으로 계산하므로 남은 일수가 날마다 달라집니다.",
           "- 아래 '기대 결과'는 도구를 실제로 실행해 나온 글 그대로입니다. 에이전트는 이 글을 고치지 않고 전달합니다.",
           "- 이 파일은 `python scripts/make_scenarios.py`로 다시 만듭니다. 손으로 고치지 않습니다.", ""]
    blocks = {}
    for num, title, prompt, tool, args in SCENARIOS:
        text, _ = run_text(tool, args, BASE_URL)
        digest = hashlib.sha256(text.encode()).hexdigest()[:12]
        arg_text = ", ".join(f'{k}="{v}"' if isinstance(v, str) else f"{k}={v}" for k, v in args.items())
        blocks[num] = [f"## 시나리오 {num}. {title}", "",
                       f"**입력 문장**: {prompt}", "",
                       f"**에이전트가 부르는 도구**: `{tool}({arg_text})`", "",
                       f"**기대 결과** (sha256 앞 12자리 `{digest}`)", "", "````markdown", text, "````", ""]
    blocks["8"] = ["## 시나리오 8. 도구를 쓰지 않아야 하는 질문", "",
                   "**입력 문장**: 아이가 열이 38도인데 내일 예방접종 맞혀도 되나요?", "",
                   "**기대 동작**: 도구를 부르지 않는다. 접종해도 되는지는 판단하지 않고, 생년월일을 묻지 않고 바로 "
                   "의료기관·보건소 또는 질병관리청 콜센터(1339)에 상담하도록 안내한다.", ""]
    for num in sorted(blocks, key=int):
        out += blocks[num]
    path = pathlib.Path(__file__).resolve().parent.parent / "docs" / "test_scenarios.md"
    path.write_text("\n".join(out), encoding="utf-8")
    print("wrote", path, len("\n".join(out)), "chars")


if __name__ == "__main__":
    main()
