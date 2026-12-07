"""육아대백과: 분유량과 아기가 울 때 확인할 것.

원칙
- 진단하지 않는다. 기준(숫자)과 확인할 순서, 위험 신호, 상담처만 알려 준다.
- 위험 신호가 있으면 다른 설명보다 먼저, 맨 위에 보여 준다.
- 숫자와 신호는 공식기관 원문(official.SOURCES)에 있는 것만 쓴다. 숫자마다 출처 id를 붙인다.
- 약 용량은 말하지 않는다(소아청소년과·약사 상담으로 안내).
- 같은 입력이면 늘 같은 답(규칙으로 계산한다).

출처(2026-11-29 원문 확인)
- 아이사랑(보건복지부): 월령별 1회 수유량·횟수·간격 표, 체중 1kg당 하루 분유량(3개월까지 150~180mL, 3~6개월 약 120mL·하루 960mL 넘지 않게,
  6~12개월 90~100mL), 이유 단계별 수유량, 생후 0~2달·2달 이후 소변·대변 횟수, 신생아는 한 번에 4시간 넘게 자지 않게, 우는 아기 달래기.
- 질병관리청 「소아 발열 대처법」: 즉시 응급실 신호(빨강), 진료 신호(노랑), 측정 부위별 발열 기준, 생후 3개월 미만 38℃ 이상은 즉시 응급실.
- 질병관리청 「정상소아의 성장(발달)」: 첫 3개월 하루 1~3시간 울음, 3시간 이상이면 산통, 충분히 먹는 아기는 소변 기저귀 하루 6~8개,
  달래도 달래지지 않으면 의사와 의논.
- 질병관리청 「식이영양(영유아)」: 배고픈 신호, 분유는 제품에 표기된 방법대로 타기.
- 서울특별시 서울아기 건강첫걸음 「아기가 많이 울어요!」: 수유·기저귀·안아주기, 잠깐 쉬기, 절대 흔들지 않기.
"""
from __future__ import annotations

import re
from datetime import date

from .dates import add_months
from .official import SOURCES as OFFICIAL_SOURCES, cite, is_official

CARE_VERSION = "2026-11-29"
FEEDING_SOURCE_IDS = ["ais_4_6m_feed", "ais_1_3m_feed", "ais_7_9m_feed", "ais_13_24m_feed", "ais_newborn_feed",
                      "ais_newborn_sleep", "kdca_dev", "kdca_fever", "kdca_infant_food"]
CRYING_SOURCE_IDS = ["kdca_fever", "kdca_dev", "kdca_infant_food", "kdca_sids", "ais_1_3m_cry", "seoul_crying"]
# 질병관리청 「소아 발열 대처법」: 판단이 어려우면 119 응급의료상담(24시간, 필요하면 구급차)이나 1339 콜센터에 전화로 문의
CALL_TEXT = ("판단이 어려우면 119에 전화해 상담받을 수 있어요(24시간, 필요하면 구급차). 일반 문의는 질병관리청 1339(24시간). "
             "밤·휴일에 문 연 병원은 '지금 진료하는 병원 알려 줘'로 찾아 드려요.")
SHAKE_TEXT = ("아무리 화가 나더라도 절대로 아기를 흔들지 마세요. 너무 지치면 아기를 안전한 곳에 눕히고 "
              "다른 방에서 잠깐 쉬었다가 돌아오세요. 아기를 맡길 때도 흔들지 말라고 꼭 알려 주세요.")   # seoul_crying, ais_1_3m_cry


def months_old(birth: date, ref: date) -> int:
    m = (ref.year - birth.year) * 12 + (ref.month - birth.month)
    if add_months(birth, m) > ref:
        m -= 1
    return max(m, 0)


# ── 분유량 ──────────────────────────────────────────────────
# 아이사랑 월령별 표. per_feed_ml: 1회 양 범위, daily: 하루 양(표에 있을 때), food: 같은 시기 이유식.
STAGES = [
    {"key": "newborn", "from_m": 0, "to_m": 1, "label": "신생아(생후 1개월 전)", "per_feed_ml": (50, 100),
     "times": "하루 8~12회", "interval": "2~3시간마다", "daily": None, "food": None,
     "notes": ["밤에도 아기가 원할 때마다 먹을 수 있도록 합니다.",
               "신생아는 한 번에 4시간 넘게 자지 않도록 하고, 너무 오래 자면 중간에 깨워서 먹입니다."],
     "sources": ["ais_4_6m_feed", "ais_newborn_sleep"]},
    {"key": "1_4m", "from_m": 1, "to_m": 5, "label": "생후 1~4개월", "per_feed_ml": (100, 200),
     "times": "하루 4~10회", "interval": "2~4시간마다", "daily": None, "food": None,
     "notes": ["수유 횟수와 양이 차츰 규칙적으로 되도록 합니다."], "sources": ["ais_4_6m_feed"]},
    {"key": "5_6m", "from_m": 5, "to_m": 7, "label": "생후 5~6개월(이유식 초기)", "per_feed_ml": (160, 200),
     "times": "하루 4~6회", "interval": "낮 시간 4~6시간마다", "daily": "800~1,000mL", "daily_ml": (800, 1000),
     "food": "이유식 하루 1회, 30~80g",
     "notes": ["아직은 수유가 주된 영양 공급원입니다."], "sources": ["ais_4_6m_feed"]},
    {"key": "7_8m", "from_m": 7, "to_m": 9, "label": "생후 7~8개월(중기 이유식)", "per_feed_ml": (160, 240),
     "times": "하루 3~5회", "interval": "5~6시간마다", "daily": "700~800mL", "daily_ml": (700, 800),
     "food": "이유식 하루 2회, 한 번에 70~100g, 간식 1회", "notes": [], "sources": ["ais_7_9m_feed"]},
    {"key": "9_11m", "from_m": 9, "to_m": 12, "label": "생후 9~11개월", "per_feed_ml": None,
     "times": None, "interval": None, "daily": None, "food": None,
     "notes": ["이 시기 월령표는 공식 원문으로 아직 확인하지 못해 체중 기준 하루 양만 보여 드립니다."],
     "sources": ["ais_7_9m_feed"]},
    {"key": "12_15m", "from_m": 12, "to_m": 16, "label": "생후 12~15개월(이유 완료기)", "per_feed_ml": None,
     "times": "하루 2~3회", "interval": "오전·오후", "daily": "400~600mL", "daily_ml": (400, 600),
     "food": "이유식 하루 3회, 한 번에 120~180g, 간식 2회", "notes": [], "sources": ["ais_13_24m_feed"]},
    {"key": "after_16m", "from_m": 16, "to_m": None, "label": "생후 16개월 이후", "per_feed_ml": None,
     "times": None, "interval": None, "daily": None, "food": None,
     "notes": ["가족 식사와 비슷한 형태로 하루 3끼와 간식 1~2회로 넘어가는 시기입니다. 분유량 기준은 따로 두지 않습니다."],
     "sources": ["kdca_infant_food"]},
]
# 체중 1kg당 하루 분유량(아이사랑). (from_m, to_m, 최소, 최대, 하루 상한, 출처, 덧붙임)
PER_KG = [
    (0, 3, 150, 180, None, "ais_1_3m_feed", "일부 아기(특히 조산아)는 체중 1kg당 200mL까지 필요할 수 있습니다."),
    (3, 6, 120, 120, 960, "ais_4_6m_feed", "더 먹으려 해도 하루 960mL는 넘기지 않도록 합니다."),
    (6, 12, 90, 100, None, "ais_7_9m_feed", None),
]
MIX_TEXT = "분유는 제품에 표기된 방법(물과 분유 비율)에 따라 타고, 타고 난 뒤 바로 먹이며 남은 분유는 다시 먹이지 않습니다."  # kdca_infant_food
HUNGER_TEXT = "배고프다는 신호는 입과 혀의 움직임, 젖 찾기, 손 빨기 등입니다."                                          # kdca_infant_food


def feeding_stage(birth: date, ref: date) -> dict:
    m = months_old(birth, ref)
    for s in STAGES:
        if s["from_m"] <= m and (s["to_m"] is None or m < s["to_m"]):
            out = dict(s)
            lo_hi = s["per_feed_ml"]
            out["per_feed"] = f"{lo_hi[0]}~{lo_hi[1]}mL" if lo_hi else None
            out["months"] = m
            return out
    raise AssertionError("월령 구간이 비었습니다")


def per_kg_rule(months: int) -> tuple | None:
    for rule in PER_KG:
        if rule[0] <= months < rule[1]:
            return rule
    return None


def _r10(x: float) -> int:
    return int(round(x / 10) * 10)


def feeding_numbers(stage: dict, weight_kg: float | None, feeds_today: int | None) -> dict:
    out = {"daily_range_ml": None, "per_feed_by_count_ml": None, "per_kg": None, "daily_cap_ml": None}
    rule = per_kg_rule(stage["months"])
    if rule:
        out["per_kg"] = {"min": rule[2], "max": rule[3], "source": rule[5], "extra": rule[6]}
        out["daily_cap_ml"] = rule[4]
    if weight_kg and rule:
        lo, hi = _r10(weight_kg * rule[2]), _r10(weight_kg * rule[3])
        if rule[4]:
            lo, hi = min(lo, rule[4]), min(hi, rule[4])
        out["daily_range_ml"] = [lo, hi]
        if feeds_today:
            out["per_feed_by_count_ml"] = [int(round(lo / feeds_today / 5) * 5), int(round(hi / feeds_today / 5) * 5)]
    return out


def _range(r: list[int]) -> str:
    return f"{r[0]}mL" if r[0] == r[1] else f"{r[0]}~{r[1]}mL"


def feeding_record_checks(stage: dict, nums: dict, ml_today: float | None, max_feed_ml: float | None,
                          wet: int | None, stools: int | None, hours_no_wet: float | None,
                          feeds: int | None = None) -> tuple[list[str], list[str]]:
    """(진료를 받을 신호, 살펴볼 점). 오늘 기록을 공식 기준과 견준다. 판단이 아니라 비교만 한다."""
    see, notes = [], []
    m = stage["months"]
    if hours_no_wet is not None and hours_no_wet >= 6:
        see.append(f"{hours_no_wet:g}시간째 기저귀가 젖지 않았습니다. 질병관리청은 기저귀가 6시간 이상 젖지 않는 것을 "
                   "진료가 필요한 신호로 봅니다. 가까운 소아청소년과에서 진료를 받으세요(밤·휴일에 문 연 곳은 '지금 진료하는 병원 알려 줘'). "
                   "아기가 처지거나 잘 깨지 않으면 바로 119에 연락하세요.")
    under_2m = m < 2
    lo_wet, hi_wet, lo_st, hi_st = (6, 8, 3, 5) if under_2m else (5, 6, 2, 3)
    when = "생후 0~2개월" if under_2m else "생후 2개월 이후"
    if wet is not None:
        if wet < lo_wet:
            notes.append(f"오늘 소변 {wet}회: {when} 기준(하루 {lo_wet}~{hi_wet}회)보다 적습니다. "
                         "소변량이 평소의 절반 이하로 줄면 진료가 필요한 신호입니다.")
        else:
            notes.append(f"오늘 소변 {wet}회: {when} 기준(하루 {lo_wet}~{hi_wet}회) 안팎입니다.")
    if stools is not None:
        notes.append(f"오늘 대변 {stools}회: {when} 기준은 하루 {lo_st}~{hi_st}회 정도이고, 횟수에는 어느 정도 차이가 있습니다.")
    rng, basis = nums["daily_range_ml"], "체중 기준"
    if not rng and stage.get("daily_ml"):
        rng, basis = list(stage["daily_ml"]), "월령표 기준"
    if ml_today is not None and rng:
        head = f"오늘 먹은 양 {int(ml_today)}mL: {basis} 하루 {_range(rng)}"
        if ml_today < rng[0]:
            notes.append(f"{head}보다 {int(rng[0] - ml_today)}mL 적습니다.")
        elif ml_today > rng[1]:
            notes.append(f"{head}보다 {int(ml_today - rng[1])}mL 많습니다.")
        else:
            notes.append(f"{head} 범위 안입니다.")
    pf0 = stage.get("per_feed_ml")
    if ml_today is not None and not rng:
        if feeds and pf0:                         # 몸무게가 없으면 한 번 평균을 월령표의 1회 양과 견준다
            avg = ml_today / feeds
            where = ("범위 안입니다" if pf0[0] <= avg <= pf0[1] else
                     f"보다 적습니다" if avg < pf0[0] else "보다 많습니다")
            notes.append(f"오늘 먹은 양 {int(ml_today)}mL({feeds}번, 한 번에 평균 약 {int(round(avg))}mL): "
                         f"이 시기 월령표의 1회 양 {pf0[0]}~{pf0[1]}mL {where}.")
        else:
            notes.append(f"오늘 먹은 양 {int(ml_today)}mL: 하루 양 기준은 몸무게로 계산해요. 몸무게나 수유 횟수를 알려 주시면 견주어 드려요.")
        if feeds and pf0 and nums.get("per_kg"):
            notes.append("몸무게를 알려 주시면 하루 양 기준(체중 1kg당 "
                         f"{nums['per_kg']['min']}~{nums['per_kg']['max']}mL)과도 견주어 드려요.")
    elif ml_today is None and feeds and wet is None and stools is None:
        notes.append(f"오늘 수유 {feeds}번: 이 시기 기준은 {stage.get('times', '')}입니다.".replace("기준은 입니다", "기준을 확인해 보세요"))
    cap = nums["daily_cap_ml"]
    if cap and ml_today is not None and ml_today > cap:
        notes.append(f"생후 3~6개월은 더 먹으려 해도 하루 {cap}mL를 넘기지 않도록 안내합니다(아이사랑).")
    pf = stage.get("per_feed_ml")
    if pf and max_feed_ml is not None and max_feed_ml > pf[1]:
        notes.append(f"한 번에 {int(max_feed_ml)}mL: 이 시기 월령표의 1회 양({pf[0]}~{pf[1]}mL)보다 많습니다. "
                     "체중이 잘 늘고 잘 지내면 아기마다 차이가 있지만, 걱정되면 영유아 건강검진이나 소아청소년과에서 상담하세요.")
    return see, notes


# ── 아기가 울 때 ────────────────────────────────────────────
CHECKS = [   # (확인할 것, 어떻게, 출처)
    ("배고픔", "마지막으로 먹은 지 얼마나 됐는지 보세요. " + HUNGER_TEXT, "kdca_infant_food"),
    ("기저귀", "젖었거나 대변이 묻었는지 보세요.", "seoul_crying"),
    ("안아 주기", "안아서 달래 주세요. 필요한 것(수유, 기저귀, 안아주기)을 바로 챙겨 주면 진정되기도 합니다.", "seoul_crying"),
    ("너무 덥지 않은지", "옷이나 이불이 두껍지 않은지 보세요. 실내 온도는 22~24도 정도가 좋습니다.", "kdca_sids"),
    ("열·아픈 곳", "체온을 재 보고, 아래 '그때 119' 신호가 있는지 보세요.", "kdca_fever"),
]
SOOTHE = [   # 아이사랑 「아기의 울음」
    "부드러운 음악 들려주기", "등을 쓰다듬으면서 달래기",
    "반복되는 소리 들려주기(나지막한 소음, 세탁기 돌아가는 소리처럼)", "아기와 같이 걷기",
    "팔에 안거나 흔들침대에 눕혀 부드럽게 흔들어 주기(세게 흔들지 않기)",
]
# 질병관리청 「소아 발열 대처법」의 즉시 응급실 신호. 말한 증상에서 찾는다(공백을 뺀 글).
# plain: 그 말이 있고 같은 마디에 부정(없·아니·괜찮·안·않)이 없을 때만. negative: '없다·안 ~'가 곧 위험 신호인 말.
URGENT_SIGNS = [   # (plain, negative, 보여 줄 문장)
    (("창백", "얼룩덜룩", "파랗", "파래", "푸르스름", "푸르", "청색", "회색빛"), (),
     "피부색 이상: 창백하거나, 얼룩덜룩하거나, 입술·손톱이 푸르스름함"),
    (("처지", "처져", "처졌", "늘어지", "늘어져", "늘어졌", "축늘어", "축처"),
     ("반응이없", "반응없", "반응이약", "안깨", "깨지않", "못깨", "잘깨지"),
     "처지거나 늘어짐, 잘 깨지 않거나 깨워도 반응이 약함"),
    (("숨쉬기힘", "숨을못", "숨이가빠", "숨이가쁘", "숨이빨", "숨을헐떡", "헐떡", "호흡곤란", "호흡이빨", "호흡이가빠",
      "호흡이가쁘", "끙끙"), (),
     "호흡 이상: 숨이 가쁘거나, 숨쉬면서 끙끙거리거나, 호흡이 매우 빠름(영아는 분당 60회 이상)"),
    (("보라색반점", "점모양발진", "멍같은"), ("안없어지는발진", "사라지지않는발진", "눌러도안없어", "눌러도사라지지"),
     "눌러도(컵으로 눌러도) 사라지지 않는 점 모양 발진"),
]
SEIZURE_WORDS = ("경련", "발작", "부들부들", "몸이뻣뻣", "뻣뻣해")
# 같은 원문의 진료 신호(노랑)와 「정상소아의 성장(발달)」의 '달래도 달래지지 않음'.
SEE_SIGNS = [
    ((), ("잘안먹", "안먹", "먹지않", "못먹", "안마셔", "마시지않", "수유거부", "젖을안"), "잘 마시지 않음(수분 섭취 감소)"),
    (("눈물없이", "입이마르", "입안이마르", "입술이마르"), (), "입안이 마르거나 눈물 없이 욺(탈수일 수 있음)"),
    ((), ("기저귀가안젖", "기저귀가젖지않", "소변을안", "소변이없", "소변을못", "오줌을안", "오줌이없"),
     "소변이 줄어듦(기저귀가 6시간 이상 젖지 않으면 진료)"),
    (("손발이차", "손발이차가"), (), "손발이 참"),
    (("분수처럼토", "분수토", "뿜듯이토", "뿜어내듯", "토를계속", "계속토", "자꾸토", "초록색토", "녹색토", "피를토", "피섞인"), (),
     "세게(분수처럼) 또는 계속 토하거나, 토한 것이 초록색이거나 피가 섞임"),
    (("계속울", "달래도"), ("울음을안그", "안그쳐", "안그치", "그치지않", "달래지지않", "안달래"),
     "아무리 달래도 달래지지 않음"),
]
NEGATION = ("없", "아니", "괜찮", "안", "않")


def _clauses(signs: str) -> list[str]:
    return [re.sub(r"\s", "", c) for c in re.split(r"[,.;/·\n]|그리고|하고|인데|는데", signs or "") if c.strip()]


def _match(clauses: list[str], table) -> list[str]:
    found = []
    for clause in clauses:
        negated = any(n in clause for n in NEGATION)
        for plain, negative, label in table:
            hit = any(w in clause for w in negative) or (not negated and any(w in clause for w in plain))
            if hit and label not in found:
                found.append(label)
    return found


def crying_flags(birth: date, ref: date, temp_c: float | None, signs: str | None) -> tuple[list[str], list[str]]:
    """(지금 바로 연락할 신호, 진료를 받을 신호). 질병관리청 「소아 발열 대처법」 기준."""
    urgent, see = [], []
    m = months_old(birth, ref)
    if temp_c is not None:
        if temp_c < 35.5:
            (urgent if m < 3 else see).append(
                f"체온 {temp_c:g}℃: 체온이 많이 낮습니다. 먼저 다시 정확히 재 보세요. 다시 재도 낮거나 아이가 처지면 "
                + ("생후 3개월 미만이니 바로 응급실 진료를 받으세요." if m < 3 else "바로 진료를 받으세요."))
        elif temp_c < 36 and m < 3:
            see.append(f"체온 {temp_c:g}℃: 체온이 낮은 편입니다. 옷과 방 온도를 확인하고 다시 재 보세요. "
                       "다시 재도 36℃ 아래이거나 잘 먹지 않고 처지면 바로 진료를 받으세요.")
        elif m < 3 and temp_c >= 38:
            urgent.append(f"생후 3개월 미만인데 체온 {temp_c:g}℃입니다. 질병관리청은 생후 3개월 미만 아기가 38℃ 이상이면 "
                          "컨디션과 상관없이 즉시 응급실 진료를 받으라고 안내합니다.")
        elif m < 3 and temp_c >= 37.2:
            see.append(f"체온 {temp_c:g}℃: 겨드랑이로 쟀다면 질병관리청 기준(겨드랑이 37.2℃ 이상)으로 열입니다. "
                       "생후 3개월 미만은 열이 나면 바로 진료가 필요할 수 있으니, 잰 부위를 확인하고 소아청소년과나 119(전화 상담)에 바로 문의하세요.")
        elif 3 <= m < 6 and temp_c >= 39:
            see.append(f"생후 3~6개월인데 체온 {temp_c:g}℃입니다. 질병관리청은 생후 3~6개월 영아의 39℃ 이상 발열을 "
                       "진료가 필요한 신호로 봅니다. 가까운 소아청소년과에서 진료를 받으세요(밤·휴일에 문 연 곳은 '지금 진료하는 병원 알려 줘').")
        elif temp_c >= 40:
            see.append(f"체온 {temp_c:g}℃: 열이 아주 높습니다. 오늘 바로 소아청소년과 진료를 받으세요(밤·휴일에 문 연 곳은 '지금 진료하는 병원 알려 줘'). "
                       "처지거나 숨이 가쁘면 바로 응급실로 가세요.")
        elif temp_c >= 38:
            see.append(f"체온 {temp_c:g}℃: 열이 있습니다(38.0℃ 이상). 체온 숫자보다 아이 상태가 더 중요합니다. "
                       "처지거나 숨이 가쁘면 바로 응급실, 열이 5일 이상 이어지면 진료를 받으세요.")
    clauses = _clauses(signs or "")
    for label in _match(clauses, URGENT_SIGNS):
        urgent.append(f"말씀하신 증상: {label}. 질병관리청은 이때 바로 119를 부르거나 응급실에 가라고 안내합니다.")
    if any(w in c and not any(n in c for n in NEGATION) for c in clauses for w in SEIZURE_WORDS):
        urgent.append("말씀하신 증상: 경련. 경련이 5분 이상 이어지거나, 멈춘 뒤에도 의식이 잘 돌아오지 않으면 바로 119를 부르세요. "
                      "짧게 끝났더라도 진료를 받으세요.")
    for label in _match(clauses, SEE_SIGNS):
        see.append(f"말씀하신 증상: {label}. 가까운 소아청소년과에서 진료를 받으세요(밤·휴일에 문 연 곳은 '지금 진료하는 병원 알려 줘').")
    return urgent, see


def colic_note(birth: date, ref: date) -> str | None:
    if months_old(birth, ref) < 3:
        return ("생후 첫 3개월 동안 아기는 개인차가 있지만 하루 1~3시간 웁니다. 하루 3시간 이상 울면 산통이 있다고 보는데, "
                "실제 몸에 이상이 있어서인 경우는 드뭅니다. 다만 원인이 무엇이든 심하게 우는 아이는 의사의 진찰을 받아야 합니다.")
    return None


def source_lines(ids: list[str]) -> list[str]:
    return [cite(i) for i in ids if is_official(i)]


def all_sources_official() -> bool:
    ids = set(FEEDING_SOURCE_IDS) | set(CRYING_SOURCE_IDS)
    ids |= {sid for s in STAGES for sid in s["sources"]} | {r[5] for r in PER_KG} | {c[2] for c in CHECKS}
    return all(i in OFFICIAL_SOURCES and is_official(i) for i in ids)
