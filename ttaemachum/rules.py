"""기준 데이터.

날짜 계산에 쓰는 규칙만 담는다. 항목마다 공식 근거(SOURCES의 키)를 붙인다.
규칙이 바뀌면 이 파일만 고치면 된다. 임의로 지어낸 수치는 넣지 않는다.

확인한 날: 2026-11-28 (아래 근거 문서의 그날 기준 현행본)
"""
from __future__ import annotations

DATA_VERSION = "2026-11-28"

# ─────────────────────────────────────────────────────────────
# 근거 문서
# ─────────────────────────────────────────────────────────────
SOURCES: dict[str, dict[str, str]] = {
    "MATERNAL_CARE": {
        "short": "산모·신생아 건강관리 지원(보건소, 2026년 사업 안내)",
        "title": "산모·신생아 건강관리 지원 — 신청기간: 출산예정일 40일 전부터 출산일로부터 60일까지 (2026년)",
        "org": "인천광역시(보건복지부 사업 안내를 옮김)",
        "url": "https://www.incheon.go.kr/earlychild/EC020102",
    },
    "NHIS_PREG_CARD": {
        "short": "건강보험 임신·출산 진료비 지원(국민건강보험공단)",
        "title": "임신출산 진료비 지원제도 — 임신·출산 관련 진료비 본인부담금 결제에 쓰는 이용권(국민행복카드)",
        "org": "국민건강보험공단",
        "url": "https://www.nhis.or.kr/static/html/wbdf/e/03/wbdfe0103_pop_15longdesc.html",
    },
    "NIP_STD": {
        "short": "「예방접종의 실시기준 및 방법」 별표1(질병관리청고시 제2026-13호)",
        "title": "「예방접종의 실시기준 및 방법」 별표1 국가예방접종 대상 및 표준접종시기 "
                 "(질병관리청고시 제2026-13호, 2026.10.1. 시행)",
        "org": "질병관리청",
        "url": "https://www.kdca.go.kr/bbs/kdca/55/310147/download.do",
    },
    "NIP_GUIDE": {
        "short": "2026년 국가예방접종 지침(질병관리청)",
        "title": "2026년 국가예방접종 지침(의료기관용) — 접종 시기 기준, 접종 권장시기 표, "
                 "로타바이러스 접종 연령 제한, 지연 접종 안내 (2026.10.2. 수정본)",
        "org": "질병관리청",
        "url": "https://www.kdca.go.kr/bbs/kdca/55/310147/download.do",
    },
    "NIP_INTRO": {
        "short": "예방접종도우미 국가예방접종사업 소개(질병관리청)",
        "title": "예방접종도우미 '국가예방접종사업 소개' — 지원 백신과 지원 연령 (최종검토 2026.7.14.)",
        "org": "질병관리청",
        "url": "https://nip.kdca.go.kr/irhp/infm/goVcntInfo.do?menuLv=1&menuCd=131",
    },
    "FLU_2026": {
        "short": "2026-2027절기 인플루엔자 국가예방접종 보도자료(질병관리청)",
        "title": "2026-2027절기 인플루엔자 국가예방접종 보도자료 (2026.8.25.)",
        "org": "질병관리청",
        "url": "https://www.kdca.go.kr/bbs/kdca/42/312308/artclView.do",
    },
    "CHECKUP_RULE": {
        "short": "「건강검진 실시기준」 제8조(보건복지부고시 제2026-6호)",
        "title": "「건강검진 실시기준」 제8조제2항 영유아건강검진·영유아구강검진 실시 시기 "
                 "(보건복지부고시 제2026-6호, 2026.1.7. 시행)",
        "org": "보건복지부",
        "url": "https://www.law.go.kr/admRulInfoP.do?admRulSeq=2100000272270",
    },
    "CHECKUP_PORTAL": {
        "short": "국가건강정보포털 '영유아 건강검진'",
        "title": "국가건강정보포털 '영유아 건강검진'",
        "org": "질병관리청 국가건강정보포털",
        "url": "https://health.kdca.go.kr/healthinfo/biz/health/ntcnInfo/healthSourc/"
               "thtimtCntnts/thtimtCntntsView.do?thtimt_cntnts_sn=131",
    },
    "CHILD_ACT": {
        "short": "「아동수당법」 제4조·제10조·제10조의2",
        "title": "「아동수당법」 제4조·제10조·제10조의2, 부칙(법률 제21489호) 제2조 "
                 "(2026.9.10. 시행)",
        "org": "보건복지부",
        "url": "https://www.law.go.kr/법령/아동수당법",
    },
    "CHILD_DECREE": {
        "short": "「아동수당법 시행령」 제2조·제9조·제10조의3",
        "title": "「아동수당법 시행령」 제2조·제9조·제10조의3 (2026.9.10. 시행)",
        "org": "보건복지부",
        "url": "https://www.law.go.kr/법령/아동수당법시행령",
    },
    "FAMILY_ACT": {
        "short": "「가족관계의 등록 등에 관한 법률」 제37조·제44조",
        "title": "「가족관계의 등록 등에 관한 법률」 제37조제1항(신고기간의 기산점)·제44조제1항(출생신고)",
        "org": "법원행정처",
        "url": "https://www.law.go.kr/법령/가족관계의등록등에관한법률",
    },
    "CHILD_ACT_2027": {
        "short": "「아동수당법」 일부개정(법률 제22101호, 2027.1.21. 시행)",
        "title": "「아동수당법」 일부개정 제10조·제10조의2, 부칙 제2조 "
                 "(법률 제22101호, 2026.10.20. 공포, 2027.1.21. 시행)",
        "org": "보건복지부",
        "url": "https://www.law.go.kr/법령/아동수당법",
    },
    "BOKJIRO_PARENT": {
        "short": "복지로 2026년 부모급여 지원 안내",
        "title": "복지로 '2026년 부모급여 지원 안내' (2026.1.13.)",
        "org": "보건복지부",
        "url": "https://www.bokjiro.go.kr/ssis-tbu/cms/pc/customer/notice/1309189_1141.html",
    },
}

# 이용자에게 안내하는 공식 창구 (기관 대표 누리집만 적는다)
WHERE = {
    "접종": "보건소 또는 국가예방접종 위탁의료기관에서 무료로 맞습니다. "
          "가까운 위탁의료기관은 예방접종도우미(https://nip.kdca.go.kr)에서 찾을 수 있어요.",
    "검진": "영유아 검진기관으로 지정된 병·의원에서 받습니다. 검진기관과 아이의 정확한 검진 가능 기간은 "
          "국민건강보험공단(https://www.nhis.or.kr, The건강보험 앱)에서 확인할 수 있어요.",
    "지원금": "부모급여는 전국 읍·면·동 행정복지센터(출생신고와 함께 신청 가능)나 복지로(https://www.bokjiro.go.kr)·"
           "정부24(https://www.gov.kr)에서 신청합니다. 아동수당·첫만남이용권 신청 방법은 행정복지센터나 "
           "보건복지상담센터(129)에 확인하세요.",
}

DISCLAIMER = (
    "이 일정은 공식 기준으로 계산한 안내이며 진단이나 처방이 아닙니다. "
    "아이의 건강 상태에 따라 일정이 달라질 수 있으니, 접종이 늦어졌거나 궁금한 점이 있으면 "
    "의료기관·보건소 또는 질병관리청 콜센터(1339)와 상담하세요."
)

NOT_COVERED_NOTE = (
    "표의 접종은 국가예방접종(무료) 기준입니다. BCG 경피용, 일부 일본뇌염 생백신, HPV 9가처럼 "
    "국가예방접종에 포함되지 않은 백신은 본인 부담입니다."
)

NO_RECORD_NOTE = "이 표는 접종 기록을 반영하지 않습니다. 이미 맞은 접종은 넘어가세요."

# 2027-01-21 시행 개정 아동수당법 안내(지금 챙길 일의 '알아둘 점'에 꼭 보여 준다)
NEW_LAW_NOTE = ("2027-01-21 이후에 태어난 아이는 60일 신청 기한 없이 태어난 달 치부터 받습니다"
                "(개정 아동수당법). 절차는 출생신고 때 행정복지센터에서 확인하세요.")
NEW_LAW_FIRST_MEET_NOTE = " 2027-01-21부터 지급 절차가 바뀌며, 금액과 기한은 현행 시행령 기준입니다."

# ─────────────────────────────────────────────────────────────
# 이용자가 말한 '이미 맞은 접종·받은 검진' 읽기
#   RECORD_GROUPS  : 묶음 → (보여 줄 이름, 항목 id 앞부분들). 항목 id는 앞부분 + 차수 숫자(없으면 1차)다.
#   RECORD_ALIASES : 이용자가 쓰는 이름(띄어쓰기를 빼고 소문자로) → 묶음들. 혼합 백신은 여러 묶음이다.
#   RECORD_NOISE   : 이름을 찾기 전에 지우는 말(긴 것부터 지운다)
# ─────────────────────────────────────────────────────────────
RECORD_GROUPS = {
    "hepb": ("B형간염", ["hepb"]),
    "bcg": ("BCG", ["bcg"]),
    "dtap": ("DTaP", ["dtap", "tdap"]),
    "ipv": ("폴리오", ["ipv"]),
    "hib": ("Hib", ["hib"]),
    "pcv": ("폐렴구균", ["pcv"]),
    "rv": ("로타바이러스", ["rv"]),
    "mmr": ("MMR", ["mmr"]),
    "var": ("수두", ["var"]),
    "hepa": ("A형간염", ["hepa"]),
    "je": ("일본뇌염", ["ijev", "ljev"]),
    "flu": ("인플루엔자", ["flu"]),
    "hpv": ("HPV", ["hpv"]),
    "chk": ("영유아 건강검진", ["chk"]),
    "oral": ("영유아 구강검진", ["oral"]),
}
RECORD_ALIASES = {
    "b형간염": ["hepb"], "비형간염": ["hepb"], "hepb": ["hepb"], "b형": ["hepb"], "hepatitisb": ["hepb"],
    "bcg": ["bcg"], "결핵": ["bcg"], "비씨지": ["bcg"],
    "dtap": ["dtap"], "dpt": ["dtap"], "디티에이피": ["dtap"], "디프테리아": ["dtap"], "파상풍": ["dtap"],
    "백일해": ["dtap"], "tdap": ["dtap"],
    "폴리오": ["ipv"], "ipv": ["ipv"], "소아마비": ["ipv"],
    "hib": ["hib"], "히브": ["hib"], "b형헤모필루스인플루엔자": ["hib"], "헤모필루스": ["hib"],
    "폐렴구균": ["pcv"], "폐구균": ["pcv"], "pcv": ["pcv"], "프리베나": ["pcv"], "신플로릭스": ["pcv"],
    "로타바이러스": ["rv"], "로타": ["rv"], "rv": ["rv"], "로타릭스": ["rv"], "로타텍": ["rv"],
    "mmr": ["mmr"], "엠엠알": ["mmr"], "홍역": ["mmr"], "볼거리": ["mmr"], "유행성이하선염": ["mmr"], "풍진": ["mmr"],
    "수두": ["var"], "var": ["var"],
    "a형간염": ["hepa"], "에이형간염": ["hepa"], "hepa": ["hepa"], "a형": ["hepa"], "hepatitisa": ["hepa"],
    "하브릭스": ["hepa"], "박타": ["hepa"],
    "일본뇌염": ["je"], "je": ["je"], "ijev": ["je"], "ljev": ["je"],
    "인플루엔자": ["flu"], "독감": ["flu"], "flu": ["flu"],
    "hpv": ["hpv"], "자궁경부암": ["hpv"], "사람유두종바이러스": ["hpv"], "가다실": ["hpv"], "서바릭스": ["hpv"],
    "건강검진": ["chk"], "영유아건강검진": ["chk"], "영유아검진": ["chk"], "검진": ["chk"],
    "구강검진": ["oral"], "영유아구강검진": ["oral"],
    # 혼합 백신(차수는 3차까지만 읽는다: 그 뒤 차수는 성분마다 번호가 달라진다)
    "dtap-ipv": ["dtap", "ipv"], "테트락심": ["dtap", "ipv"],
    "dtap-ipv/hib": ["dtap", "ipv", "hib"], "펜탁심": ["dtap", "ipv", "hib"], "5가": ["dtap", "ipv", "hib"],
}
RECORD_COMBO_MAX_DOSE = 3
RECORD_NOISE = ["다맞았어요", "맞았어요", "맞았음", "다맞음", "맞음", "받았어요", "받았음", "받음", "했어요", "했음",
                # 반말·다른 끝말: '6개월 접종 다 맞았어', '돌까지 다 맞혔어'
                "맞았어", "맞았다", "맞혔어요", "맞혔어", "맞혔다", "맞혔음", "맞췄어요", "맞췄어", "맞춤", "받았어", "받았다", "했어", "했다",
                "완료", "생후", "까지", "모두", "전부", "다", "접종", "주사", "백신", "예방", "혼합"]
# '지금까지 다 맞았어': 기준일의 월령까지로 본다
RECORD_NOW = ["지금", "현재", "여태", "이제까지", "오늘"]
# 이름 뒤에 붙어도 되는 말(조사 등). 이 밖의 말이 붙으면 다른 뜻일 수 있어 알아듣지 못한 것으로 둔다.
RECORD_TAILS = ["은", "는", "이", "가", "을", "를", "도", "만", "랑", "이랑", "하고", "와", "과", "주사", "예방주사",
                "생", "사", "불활성화", "약독화생"]
# 이런 말이 들어 있으면 '맞지 않았다'는 뜻일 수 있어 그 기록은 읽지 않는다
RECORD_NEGATION = ["안맞", "못맞", "안받", "못받", "안했", "못했", "안함", "아직", "미접종", "빼고", "제외", "말고", "없"]
RECORD_BIRTHDAY = {"돌전": 11, "돌이전": 11, "돌전에": 11, "돌": 12, "첫돌": 12, "돌때": 12}
RECORD_MAX_MONTHS = 156          # 13년. 이보다 큰 개월 수는 알아듣지 못한 것으로 둔다
RECORD_MAX_DOSE = 9
# "N개월 접종까지 다 맞았어요"는 생후 N개월까지 시작하고 생후 N+4개월이 되기 전에 끝나는 접종으로 본다.
# 생후 12~15개월 접종(MMR·수두 등)은 16개월이 되기 전날 끝나므로 '12개월 접종'에 든다.
# 폴리오 3차(6~18개월), A형간염 1차(12~23개월)처럼 기간이 긴 접종은 맞았는지 알 수 없으니 남겨 두고 그렇다고 알린다.
RECORD_MONTHS_GRACE = 4
NO_RECORD_PARTIAL_NOTE = "알려 주신 기록 말고는 접종 기록을 반영하지 않습니다. 그 밖에 이미 맞은 접종은 넘어가세요."

# 답 끝에 붙이는 '이어서 물어볼 수 있어요'. 모델이 제안을 따로 지어내지 않아도 되게 도구가 붙인다.
# (이용자가 할 말, 그러면 무엇을 해 주는지)
FOLLOW_UPS = {
    "hepa": ('"A형간염 1차를 ○월 ○일에 맞았어요"', "2차를 맞을 날을 정확히 계산해요"),
    "due": ('"지금 챙길 일 알려 줘"', "기한이 가까운 일부터 골라 줘요"),
    "schedule": ('"전체 일정표 보여 줘"', "접종·검진·지원금 전체 일정을 한 표로 보여 줘요"),
    "calendar": ('"캘린더에 넣어 줘"', "앞으로 1년 일정을 캘린더에 한꺼번에 넣을 수 있게 만들어요"),
    "done": ('"○개월 접종까지 다 맞았어요"', "맞은 접종을 빼고 다시 보여 줘요"),
    "detail_due": ('"자세히 보여 줘"', "지원금, 지난 일, 알아둘 점까지 모두 보여 줘요"),
    "detail_schedule": ('"자세히 보여 줘"', "지난 항목과 알아둘 점까지 모두 보여 줘요"),
    "local": ('"○○시에 살아요"', "사는 지역의 국가·지자체 육아 지원을 한 번에 보여 줘요"),
    "local_keyword": ('"출산지원금만 보여 줘"', "찾는 말이 들어간 지원만 골라 줘요"),
    "guide_sleep": ('"안전하게 재우는 법 알려 줘"', "돌 전 안전한 잠자리를 알려 줘요"),
    "guide_more": ('"육아대백과에 뭐가 있어?"', "볼 수 있는 다른 주제를 알려 줘요"),
    "crying": ('"아기가 계속 울어요"', "확인할 순서와 바로 연락할 신호를 보여 줘요"),
    "howto_birth": ('"출생신고 어떻게 해?"', "준비물과 순서, 지원금까지 한 번에 신청하는 법을 알려 줘요"),
    "howto_more": ('"검진은 어떻게 받아?"', "예방접종·건강검진·첫만남이용권도 끝내는 법을 알려 줘요"),
    "howto_daycare": ('"어린이집 입소대기 어떻게 해?"', "대기 신청 순서와 우선 대상, 보육료 신청까지 알려 줘요"),
    "howto_leave": ('"육아휴직 신청은 어떻게 해?"', "아빠 출산휴가 기한, 회사 신청, 고용24 급여 신청 순서를 알려 줘요"),
    "leave": ('"월급 300만원이고 배우자도 6개월 쉬면?"', "육아휴직 급여를 개월별로, 6+6 특례와 견줘 계산해요"),
    "night": ('"밤에 아이가 아파요"', "지금 갈 수 있는 곳을 찾는 공식 경로를 알려 줘요"),
    "guide_fever": ('"열 날 때 어떻게 해?"', "질병관리청 발열 대처법을 아이 나이에 맞게 보여 줘요"),
    "crying_temp": ('"체온이 38.2도예요"', "체온을 넣어 위험 신호를 다시 확인해요"),
    "feeding": ('"분유 얼마나 먹여요? 5kg이에요"', "몸무게로 하루·한 번 분유량을 계산해요"),
    "feeding_record": ('"오늘 120mL씩 6번, 소변 5번이에요"', "오늘 기록을 기준과 견주어 봐요"),
    "childcare_kind": ('"국공립만 보여 줘"', "유형이나 동 이름으로 어린이집을 좁혀 줘요"),
    "childcare": ('"우리 동네 어린이집 보여 줘"', "어린이집 찾는 곳과 입소대기 신청 방법을 알려 줘요"),
    "detail_local": ('"자세히 보여 줘"', "지원마다 요약, 신청 방법, 원문 링크까지 보여 줘요"),
}

DELAY_GUIDE = (
    "권장 기간이 지난 접종은 처음부터 다시 맞지 않고, 늦어진 차수부터 가능한 한 빨리 이어서 맞습니다. "
    "세부 일정은 의료기관에서 상담하세요. 다만 로타바이러스 백신은 예외로, 1차는 생후 14주 6일까지만 "
    "시작할 수 있고 생후 8개월 0일이 지나면 맞지 않습니다."
)

# ─────────────────────────────────────────────────────────────
# 연(세) 단위 기간의 끝을 어떻게 볼지
# ─────────────────────────────────────────────────────────────
# 지침의 계산 예시: 2026-04-25 출생아의 홍역 2차(4~6세)는 2030-04-25부터 2032-04-24까지.
# 곧 '만 a~b세'는 a세 생일부터 b세 생일 전날까지다. 이 도구는 그 예시를 그대로 따른다(False).
# '만 6세'처럼 한 해만 적힌 항목은 지침에 계산 예시가 없어 시작일(생일)만 날짜로 보여 준다.
# 같은 지침에 'DTaP는 7세 미만까지 접종 가능'이라는 설명도 있으므로, 권장 기간이 지난 항목은
# '맞을 수 없다'가 아니라 '맞았는지 확인하고 의료기관과 상의'로 안내한다.
YEAR_RANGE_END_INCLUSIVE = False
YEAR_RANGE_NOTE = (
    "'만 4~6세', '만 11~12세' 기간은 질병관리청 지침의 계산 방식대로 앞 나이의 생일부터 "
    "뒤 나이의 생일 전날까지로 계산했습니다. 기간이 지났다면 의료기관과 상의해 가능한 한 빨리 맞히세요."
)

# ─────────────────────────────────────────────────────────────
# 예방접종 (국가예방접종, 출생 ~ 만 12세)
# timing 형식
#   ("w", n)        생후 n주 이내 (출생일 포함)
#   ("m", a, b)     생후 a~b개월  → a개월이 되는 날 ~ (b+1)개월이 되기 전날
#   ("y", a, b)     만 a~b세      → a세 생일 ~ b세 생일 전날 (지침 계산 예시). a=b이면 시작일만 쓴다
#   ("from_m", a)   생후 a개월부터 (끝이 정해지지 않은 항목)
#   ("cohort_year", a)  만 a세가 되는 해의 1월 1일부터 (출생연도로 대상을 정하는 사업)
# stage: "preschool"(취학 전) | "school"(초등 이후)
# only : 특정 선택에서만 보이는 항목 {"je": "inactivated" | "live"} / {"rota": 3}
# ─────────────────────────────────────────────────────────────
VACCINES: list[dict] = [
    # 출생 ~ 1개월
    dict(id="hepb1", disease="B형간염", vaccine="HepB", dose="1차", timing=("m", 0, 0),
         label="출생 직후", stage="preschool",
         notes=["B형간염 1차는 태어났을 때 맞습니다."]),
    dict(id="bcg", disease="결핵", vaccine="BCG(피내용)", dose="1회", timing=("w", 4),
         label="생후 4주 이내", stage="preschool"),
    dict(id="hepb2", disease="B형간염", vaccine="HepB", dose="2차", timing=("m", 1, 1),
         label="생후 1개월", stage="preschool"),
    # 2개월
    dict(id="dtap1", disease="디프테리아·파상풍·백일해", vaccine="DTaP", dose="1차",
         timing=("m", 2, 2), label="생후 2개월", stage="preschool"),
    dict(id="ipv1", disease="폴리오", vaccine="IPV", dose="1차", timing=("m", 2, 2),
         label="생후 2개월", stage="preschool"),
    dict(id="hib1", disease="b형헤모필루스인플루엔자", vaccine="Hib", dose="1차",
         timing=("m", 2, 2), label="생후 2개월", stage="preschool"),
    dict(id="pcv1", disease="폐렴구균", vaccine="PCV", dose="1차", timing=("m", 2, 2),
         label="생후 2개월", stage="preschool"),
    dict(id="rv1", disease="로타바이러스", vaccine="RV", dose="1차", timing=("m", 2, 2),
         label="생후 2개월", stage="preschool"),
    # 4개월
    dict(id="dtap2", disease="디프테리아·파상풍·백일해", vaccine="DTaP", dose="2차",
         timing=("m", 4, 4), label="생후 4개월", stage="preschool"),
    dict(id="ipv2", disease="폴리오", vaccine="IPV", dose="2차", timing=("m", 4, 4),
         label="생후 4개월", stage="preschool"),
    dict(id="hib2", disease="b형헤모필루스인플루엔자", vaccine="Hib", dose="2차",
         timing=("m", 4, 4), label="생후 4개월", stage="preschool"),
    dict(id="pcv2", disease="폐렴구균", vaccine="PCV", dose="2차", timing=("m", 4, 4),
         label="생후 4개월", stage="preschool"),
    dict(id="rv2", disease="로타바이러스", vaccine="RV", dose="2차", timing=("m", 4, 4),
         label="생후 4개월", stage="preschool"),
    # 6개월
    dict(id="hepb3", disease="B형간염", vaccine="HepB", dose="3차", timing=("m", 6, 6),
         label="생후 6개월", stage="preschool"),
    dict(id="dtap3", disease="디프테리아·파상풍·백일해", vaccine="DTaP", dose="3차",
         timing=("m", 6, 6), label="생후 6개월", stage="preschool"),
    dict(id="hib3", disease="b형헤모필루스인플루엔자", vaccine="Hib", dose="3차",
         timing=("m", 6, 6), label="생후 6개월", stage="preschool"),
    dict(id="pcv3", disease="폐렴구균", vaccine="PCV", dose="3차", timing=("m", 6, 6),
         label="생후 6개월", stage="preschool"),
    dict(id="rv3", disease="로타바이러스", vaccine="RV", dose="3차", timing=("m", 6, 6),
         label="생후 6개월", stage="preschool", only={"rota": 3},
         notes=["로타바이러스 3차는 3회 접종 백신(사람-소 재배열 백신)만 해당합니다. 2회 접종 백신은 2차로 끝납니다."]),
    dict(id="ipv3", disease="폴리오", vaccine="IPV", dose="3차", timing=("m", 6, 18),
         label="생후 6~18개월", stage="preschool"),
    # 6개월부터 매년
    dict(id="flu", disease="인플루엔자", vaccine="IIV", dose="매년", timing=("from_m", 6),
         label="생후 6개월부터 매년", stage="preschool",
         notes=["인플루엔자는 매년 가을 절기에 맞습니다. 처음 맞는 해에는 4주 간격으로 2회 맞습니다(9세 미만)."]),
    # 12~15개월
    dict(id="mmr1", disease="홍역·유행성이하선염·풍진", vaccine="MMR", dose="1차",
         timing=("m", 12, 15), label="생후 12~15개월", stage="preschool"),
    dict(id="var1", disease="수두", vaccine="VAR", dose="1회", timing=("m", 12, 15),
         label="생후 12~15개월", stage="preschool"),
    dict(id="hib4", disease="b형헤모필루스인플루엔자", vaccine="Hib", dose="4차(추가)",
         timing=("m", 12, 15), label="생후 12~15개월", stage="preschool"),
    dict(id="pcv4", disease="폐렴구균", vaccine="PCV", dose="4차(추가)",
         timing=("m", 12, 15), label="생후 12~15개월", stage="preschool"),
    # 12~23개월
    dict(id="hepa1", disease="A형간염", vaccine="HepA", dose="1차", timing=("m", 12, 23),
         label="생후 12~23개월", stage="preschool"),
    dict(id="ijev1", disease="일본뇌염", vaccine="불활성화 백신", dose="1차",
         timing=("m", 12, 23), label="생후 12~23개월", stage="preschool",
         only={"je": "inactivated"}),
    dict(id="ljev1", disease="일본뇌염", vaccine="약독화 생백신", dose="1차",
         timing=("m", 12, 23), label="생후 12~23개월", stage="preschool",
         only={"je": "live"}),
    dict(id="ijev2", disease="일본뇌염", vaccine="불활성화 백신", dose="2차",
         timing=("m", 13, 23), label="생후 13~23개월", stage="preschool",
         only={"je": "inactivated"}, notes=["일본뇌염(불활성화) 2차는 1차를 맞고 1개월 뒤에 맞습니다."]),
    # 15~18개월
    dict(id="dtap4", disease="디프테리아·파상풍·백일해", vaccine="DTaP", dose="4차(추가)",
         timing=("m", 15, 18), label="생후 15~18개월", stage="preschool"),
    # A형간염 2차: 1차 접종일에 따라 달라짐
    dict(id="hepa2", disease="A형간염", vaccine="HepA", dose="2차", timing=("m", 18, 41),
         label="1차 접종 6개월 뒤부터", stage="preschool", approx=True,
         notes=["A형간염 2차는 1차를 맞고 6~12개월(백신에 따라 6~18개월) 뒤에 맞습니다. "
                "표의 날짜는 1차를 생후 12개월에 맞았을 때 가장 이른 날입니다."]),
    # 24~35개월
    dict(id="ijev3", disease="일본뇌염", vaccine="불활성화 백신", dose="3차(추가)",
         timing=("m", 24, 35), label="생후 24~35개월", stage="preschool",
         only={"je": "inactivated"}, notes=["일본뇌염(불활성화) 3차는 1차를 맞고 1년 뒤에 맞습니다."]),
    dict(id="ljev2", disease="일본뇌염", vaccine="약독화 생백신", dose="2차",
         timing=("m", 24, 35), label="생후 24~35개월", stage="preschool",
         only={"je": "live"}, notes=["일본뇌염(생백신) 2차는 1차를 맞고 12개월 뒤에 맞습니다."]),
    # 만 4~6세
    dict(id="dtap5", disease="디프테리아·파상풍·백일해", vaccine="DTaP", dose="5차(추가)",
         timing=("y", 4, 6), label="만 4~6세", stage="preschool"),
    dict(id="ipv4", disease="폴리오", vaccine="IPV", dose="4차(추가)", timing=("y", 4, 6),
         label="만 4~6세", stage="preschool"),
    dict(id="mmr2", disease="홍역·유행성이하선염·풍진", vaccine="MMR", dose="2차",
         timing=("y", 4, 6), label="만 4~6세", stage="preschool"),
    # 만 6세
    dict(id="ijev4", disease="일본뇌염", vaccine="불활성화 백신", dose="4차(추가)",
         timing=("y", 6, 6), label="만 6세", stage="preschool",
         only={"je": "inactivated"}),
    # 초등 이후
    dict(id="tdap6", disease="디프테리아·파상풍·백일해", vaccine="Tdap", dose="6차(추가)",
         timing=("y", 11, 12), label="만 11~12세", stage="school"),
    dict(id="ijev5", disease="일본뇌염", vaccine="불활성화 백신", dose="5차(추가)",
         timing=("y", 12, 12), label="만 12세", stage="school",
         only={"je": "inactivated"}),
    dict(id="hpv", disease="사람유두종바이러스", vaccine="HPV", dose="1·2차",
         timing=("cohort_year", 12), label="만 12세가 되는 해부터(출생연도 기준)", stage="school",
         notes=["HPV는 6개월 간격으로 2회 맞습니다. 2026년 기준 지원 대상은 12~17세 여성 청소년과 "
                "12세 남성 청소년(출생연도 기준)이며, 대상은 해마다 공지됩니다."]),
]

DISPLAY_NAME = {
    "HepB": "B형간염", "BCG(피내용)": "BCG(결핵)", "DTaP": "DTaP", "IPV": "폴리오", "Hib": "Hib",
    "PCV": "폐렴구균", "RV": "로타바이러스", "IIV": "인플루엔자", "MMR": "MMR", "VAR": "수두",
    "HepA": "A형간염", "불활성화 백신": "일본뇌염(불활성화)", "약독화 생백신": "일본뇌염(생백신)",
    "Tdap": "Tdap", "HPV": "HPV",
}

VACCINE_SOURCES = ["NIP_STD", "NIP_GUIDE"]
VACCINE_SECTION_SOURCES = ["NIP_STD", "NIP_GUIDE", "NIP_INTRO"]

# 로타바이러스 접종 연령 제한 (지침: 초회 접종은 생후 6주 ~ 14주 6일, 완료는 생후 8개월 0일까지)
ROTA_FIRST_DOSE_MIN_DAYS = 6 * 7          # 생후 6주
ROTA_FIRST_DOSE_MAX_DAYS = 14 * 7 + 6     # 생후 14주 6일
ROTA_COMPLETE_BY_MONTHS = 8               # 생후 8개월 0일

# 인플루엔자 절기 정보 (절기마다 바뀌므로 유효 기간을 함께 둔다)
FLU_SEASONS = [
    dict(name="2026-2027절기", start="2026-09-21", end="2027-04-30",
         born_from="2012-01-01", born_to="2026-08-31",
         text="2026-2027절기 어린이 인플루엔자 무료 접종 기간은 2027-04-30까지입니다"
              "(2회 접종 대상은 2026-09-21부터, 1회 접종 대상은 2026-09-28부터).",
         source="FLU_2026"),
]

# ─────────────────────────────────────────────────────────────
# 1차 접종일로 다음 접종일이 정해지는 백신
#   first_min_months : 1차를 맞을 수 있는 가장 이른 월령(이보다 이르면 계산하지 않고 의료기관 확인을 안내)
#   standard_first   : 1차 표준 시기(월령 범위). 벗어나면 횟수·간격이 달라질 수 있어 계산하지 않는다
#   doses            : (다음 차수 이름, 1차 뒤 몇 개월, 설명, 권장 범위(개월) 또는 None, 표준 월령 범위 또는 None)
# 근거: 「예방접종의 실시기준 및 방법」 별표1, 2026년 국가예방접종 지침의 백신별 '다음 접종 간격'
#       간격 계산: '개월' 단위 간격은 앞 접종일과 같은 날짜부터(지침 '최소 접종 간격' 기준)
# ─────────────────────────────────────────────────────────────
NEXT_DOSE: dict[str, dict] = {
    "hepa": dict(
        name="A형간염", first_min_months=12, standard_first=None, max_first_age_years=None,
        doses=[("A형간염 2차", 6, "1차 뒤 6개월", (6, 12, 18), None)],
        notes=["A형간염 2차 권장 시기는 백신에 따라 다릅니다. 하브릭스·보령 A형간염백신은 1차 뒤 6~12개월, "
               "박타는 1차 뒤 6~18개월입니다."],
    ),
    "je_inactivated": dict(
        name="일본뇌염(불활성화)", first_min_months=12, standard_first=(12, 23), max_first_age_years=None,
        doses=[("일본뇌염(불활성화) 2차", 1, "1차 뒤 1개월", None, (13, 23)),
               ("일본뇌염(불활성화) 3차(추가)", 12, "1차 뒤 1년", None, (24, 35))],
        notes=["일본뇌염(불활성화) 4차는 만 6세, 5차는 만 12세에 맞습니다."],
    ),
    "je_live": dict(
        name="일본뇌염(생백신)", first_min_months=12, standard_first=(12, 23), max_first_age_years=None,
        doses=[("일본뇌염(생백신) 2차", 12, "1차 뒤 12개월", None, (24, 35))],
        notes=[],
    ),
    "flu": dict(
        name="인플루엔자", first_min_months=6, standard_first=None, max_first_age_years=9,
        doses=[("인플루엔자 2차", "4w", "1차 뒤 4주", None, None)],
        notes=["인플루엔자를 2회 맞는 것은 처음 맞는 해(9세 미만)뿐입니다. 다음 해부터는 해마다 1회 맞습니다."],
    ),
}
NEXT_DOSE_ALIASES = {
    "hepa": "hepa", "a형간염": "hepa", "hepatitisa": "hepa",
    "je_inactivated": "je_inactivated", "ijev": "je_inactivated", "일본뇌염": "je_inactivated",
    "일본뇌염불활성화": "je_inactivated", "일본뇌염(불활성화)": "je_inactivated", "일본뇌염사백신": "je_inactivated",
    "je_live": "je_live", "ljev": "je_live", "일본뇌염생백신": "je_live", "일본뇌염(생백신)": "je_live",
    "flu": "flu", "iiv": "flu", "인플루엔자": "flu", "독감": "flu",
}
NEXT_DOSE_NOT_SUPPORTED = (
    "다음 접종일은 A형간염, 일본뇌염, 인플루엔자만 계산합니다. DTaP·폴리오·Hib·폐렴구균은 늦어지면 "
    "접종 횟수와 간격이 달라지므로 의료기관에서 확인해야 합니다."
)
NEXT_DOSE_SOURCES = ["NIP_STD", "NIP_GUIDE"]

# ─────────────────────────────────────────────────────────────
# 영유아 건강검진(8회)·구강검진(4회)
#   ("d", a, b)  생후 a~b일
#   ("m", a, b)  생후 a~b개월
# ─────────────────────────────────────────────────────────────
CHECKUPS: list[dict] = [
    dict(id="chk1", kind="건강검진", round="1차", timing=("d", 14, 35), label="생후 14~35일"),
    dict(id="chk2", kind="건강검진", round="2차", timing=("m", 4, 6), label="생후 4~6개월"),
    dict(id="chk3", kind="건강검진", round="3차", timing=("m", 9, 12), label="생후 9~12개월"),
    dict(id="chk4", kind="건강검진", round="4차", timing=("m", 18, 24), label="생후 18~24개월"),
    dict(id="chk5", kind="건강검진", round="5차", timing=("m", 30, 36), label="생후 30~36개월"),
    dict(id="chk6", kind="건강검진", round="6차", timing=("m", 42, 48), label="생후 42~48개월"),
    dict(id="chk7", kind="건강검진", round="7차", timing=("m", 54, 60), label="생후 54~60개월"),
    dict(id="chk8", kind="건강검진", round="8차", timing=("m", 66, 71), label="생후 66~71개월"),
    dict(id="oral1", kind="구강검진", round="1차", timing=("m", 18, 29), label="생후 18~29개월"),
    dict(id="oral2", kind="구강검진", round="2차", timing=("m", 30, 41), label="생후 30~41개월"),
    dict(id="oral3", kind="구강검진", round="3차", timing=("m", 42, 53), label="생후 42~53개월"),
    dict(id="oral4", kind="구강검진", round="4차", timing=("m", 54, 65), label="생후 54~65개월"),
]
CHECKUP_SOURCES = ["CHECKUP_RULE", "CHECKUP_PORTAL"]
CHECKUP_NOTE = (
    "영유아 건강검진은 기간 안에 받으면 본인 부담이 없고, 기간이 지나면 그 차수 검진은 받을 수 없으니 "
    "끝나는 날 전에 예약하세요. (예방접종은 다릅니다: 늦어져도 지원 나이 안이면 이어서 맞습니다.)"
)

# ─────────────────────────────────────────────────────────────
# 출생 관련 신고·지원금 (전국 공통, 법령으로 확인한 것만)
# ─────────────────────────────────────────────────────────────
BENEFIT = dict(
    retro_apply_days=60,          # 출생일 포함 60일 이내 신청 시 출생한 달부터 소급 (법 제10조제2항)
    birth_report_months=1,        # 출생 후 1개월 이내 출생신고 (가족관계등록법 제44조제1항)
    parent_pay_0=1_000_000,       # 1세 미만 매월 100만원 (영 제2조제1항제1호)
    parent_pay_1=500_000,         # 1세 이상 2세 미만 매월 50만원 (영 제2조제1항제2호)
    child_allowance=100_000,      # 매월 10만원 (법 제4조제1항)
    child_allowance_until_age=13, # 13세 생일이 속한 달의 전달까지 (법 제10조제1항)
    child_allowance_first_birth_year=2017,  # 부칙(제21489호) 제2조: 2026년 9세 미만부터 해마다 1세씩 확대
    first_meet_first=2_000_000,   # 첫째 200만원 (영 제10조의3제1항제1호)
    first_meet_later=3_000_000,   # 둘째 이후 300만원 (영 제10조의3제1항제2호)
    first_meet_use_years=2,       # 출생한 날부터 2년이 되는 날까지 사용 (영 제10조의3제6항)
    pay_day=25,                   # 매월 25일 지급 (영 제9조제1항)
    # 부모급여(법 제4조제5항)는 2022-01-01 출생아부터 적용되고(부칙 제18579호 제4조), 2023년까지는 금액이 달랐다.
    # 현행 금액으로 안내할 수 있는 2024-01-01 이후 출생아에게만 출생 관련 기한·부모급여·첫만남이용권을 보여 준다.
    birth_benefits_from="2024-01-01",
    # 2027-01-21 이후 출생아는 신청 없이 태어난 달부터 지급되어 60일 신청 기한이 없다(법률 제22101호 부칙 제2조).
    new_law_from="2027-01-21",
    deadline_keep_days=365,       # 지난 기한을 표에 남겨 두는 기간
)
