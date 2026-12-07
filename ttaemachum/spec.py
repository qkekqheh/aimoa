"""도구 명세(이름·설명·인자). 에이전트(모델)가 읽는 글이라 한 곳에만 둔다.

SDK 서버(server.py)와 의존성 없는 처리기(mcp_min.py)가 모두 이 명세를 쓴다.
"""
from __future__ import annotations

SERVER_NAME = "aimoa"
SERVER_TITLE = "아이모아"

INSTRUCTIONS = (
    "아이 생년월일(또는 출산 예정일)로 국가예방접종, 영유아 건강검진·구강검진, 출생신고·지원금 기한을 "
    "공식 기준에 따라 계산한다. 날짜는 반드시 이 도구가 돌려준 값을 그대로 쓰고 직접 계산하지 않는다. "
    "도구가 돌려준 글(마크다운)은 고치지 말고 그대로 전달한다. 진단·처방은 하지 않는다. "
    "육아대백과(공식 원문)와 육아비서(family_ 도구: 동의를 받아 아이를 기억하고 오늘 챙길 일·기한 알림을 먼저 보여 줌)를 함께 제공한다. "
    "기억은 이용자가 동의했을 때만 하고, 건강 상태(증상·체온)는 기억하지 않는다."
)

# 인자: (JSON 형식, 설명, 기본값). 기본값이 REQUIRED면 필수.
REQUIRED = object()

PARAMS: dict[str, tuple[str, str, object]] = {
    "birth_date": ("string", "아이 생년월일 또는 출산 예정일. 형식 YYYY-MM-DD (예: 2025-06-15)", REQUIRED),
    "as_of": ("string", "기준일 YYYY-MM-DD. 비우면 오늘(한국 시간). "
                        "이용자가 '○월 ○일 기준'이라고 하면 그 날짜를 넣는다.", None),
    "scope": ("string", "범위: preschool(취학 전, 기본) 또는 all(만 12세까지)", "preschool"),
    "category": ("string", "분야: all(전체, 기본), vaccine(접종만), checkup(검진만), benefit(지원금만). "
                           "이용자가 한 분야만 물었을 때 넣는다.", "all"),
    "vaccine": ("string", "백신: hepa(A형간염), je_inactivated(일본뇌염 불활성화), je_live(일본뇌염 생백신), "
                          "flu(인플루엔자) 중 하나", REQUIRED),
    "first_dose_date": ("string", "그 백신 1차를 맞은 날(맞을 예정인 날도 된다). 형식 YYYY-MM-DD (예: 2026-08-03)",
                        REQUIRED),
    "days_ahead": ("integer", "앞으로 며칠을 볼지 (7~365, 기본 90)", 90),
    "months_ahead": ("integer", "앞으로 몇 개월 치를 담을지 (1~36, 기본 12)", 12),
    "je_vaccine": ("string", "일본뇌염 백신 종류: inactivated(불활성화, 기본) 또는 live(생백신)", "inactivated"),
    "rota_doses": ("integer", "로타바이러스 백신 접종 횟수: 0(모름, 기본), 2, 3", 0),
    "birth_order": ("integer", "출생 순위: 1(첫째, 기본), 2 이상(둘째 이후). 첫만남이용권 금액에 쓴다.", 1),
    "format": ("string", "결과 형식: markdown(기본, 그대로 전달할 글), text(표와 강조 기호가 없는 글), "
                         "json(구조화된 값)", "markdown"),
    "calendar_format": ("string", "결과 형식: markdown(기본), text(표와 강조 기호가 없는 글), "
                                  "ics(캘린더 파일 내용), json", "markdown"),
    "done": ("string", "이미 맞은 접종·받은 검진. 이용자가 말했을 때만 넣는다. 쉼표로 구분 "
                       "(예: '생후 6개월까지', 'B형간염, BCG', 'DTaP 3차', '건강검진 2차', '5가 2차'). "
                       "맞은 항목은 빼고 보여 준다(전체 일정표에는 '맞음'으로 표시).", None),
    "region": ("string", "사는 지역(시·군·구). 이용자가 말한 그대로 넣는다 (예: '수원시', '서울 마포구', '세종'). "
                         "주소 전체는 묻지 않는다.", REQUIRED),
    "keyword": ("string", "이 말이 들어간 지원만 보여 준다. 이용자가 특정 지원을 찾을 때만 넣는다 "
                          "(예: '출산지원금', '어린이집', '산후조리').", None),
    "childcare_keyword": ("string", "동 이름이나 어린이집 이름의 일부. 이용자가 말했을 때만 넣는다 (예: '영통동', '햇살').", None),
    "childcare_kind": ("string", "어린이집 유형. 이용자가 말했을 때만 넣는다 (예: '국공립', '가정', '민간', '직장').", None),
    "region_optional": ("string", "사는 지역(시·군·구). 말했을 때만 넣는다. 넣으면 그 지역 유치원을 찾는 방법을 함께 안내한다.", None),
    "kindergarten_kind": ("string", "유치원 설립 유형. 말했을 때만 넣는다 (예: '공립', '병설', '사립').", None),
    "weight_kg": ("number", "아기 몸무게(kg). 이용자가 말했을 때만 넣는다 (예: 5.2).", None),
    "feeds_today": ("integer", "오늘(또는 하루) 수유 횟수. 말했을 때만.", None),
    "ml_today": ("number", "오늘 먹은 분유 총량(mL). '120씩 6번'이면 720처럼 곱해서 넣는다. 말했을 때만.", None),
    "max_feed_ml": ("number", "한 번에 먹은 가장 많은 양(mL). 말했을 때만.", None),
    "wet_diapers_today": ("integer", "오늘 소변(젖은 기저귀) 횟수. 말했을 때만.", None),
    "stools_today": ("integer", "오늘 대변 횟수. 말했을 때만.", None),
    "hours_since_wet": ("number", "마지막으로 기저귀가 젖은 뒤 지난 시간(시간). 말했을 때만.", None),
    "temperature_c": ("number", "아기 체온(℃). 말했을 때만 넣는다 (예: 38.2).", None),
    "sex": ("string", "아이 성별: 남아 또는 여아", REQUIRED),
    "height_cm": ("number", "아이 키(cm). 말했을 때만 넣는다 (예: 80.5).", None),
    "growth_weight_kg": ("number", "아이 몸무게(kg). 말했을 때만 넣는다 (예: 11.2).", None),
    "birth_date_optional": ("string", "아이 생년월일 YYYY-MM-DD. 알면 넣는다(생후 3개월 미만 발열 판단에 쓴다).", None),
    "region_night": ("string", "사는 지역(시·군·구). 말했을 때만 넣는다.", None),
    "region_brief": ("string", "사는 지역(시·군·구). 말했을 때만 넣는다. 넣으면 우리 지역 지원과 어린이집도 함께 보여 준다.", None),
    "daycare": ("string", "어린이집을 다니면 '예', 집에서 키우면 '아니오'. 말했을 때만 넣는다.", None),
    "monthly_wage": ("string", "육아휴직할 사람의 월 통상임금, 공무원이면 월봉급액 (예: '300만원'). 말했을 때만 넣는다.", None),
    "leave_months": ("number", "육아휴직 개월 수(1~18). 비우면 12개월로 계산한다.", None),
    "partner_leave_months": ("number", "배우자도 육아휴직을 하면 그 개월 수. 말했을 때만 넣는다(6+6 특례 비교).", None),
    "single_parent": ("string", "한부모이면 '예'. 말했을 때만 넣는다.", None),
    "public_servant": ("string", "육아휴직할 사람이 공무원이면 '예'(공무원 육아휴직수당으로 계산, monthly_wage는 월봉급액). 말했을 때만 넣는다.", None),
    "location": ("string", "지금 있는 곳을 말했을 때만 넣는다(동 이름·건물·역 이름, 예: '감일동', '미사역'). 가까운 순으로 고른다.", None),
    "lat": ("number", "위도. 카카오맵 등에서 현재 위치 좌표를 받았을 때만 넣는다.", None),
    "lon": ("number", "경도. lat과 함께 넣는다.", None),
    "at": ("string", "이용자가 '밤 11시 기준'처럼 시각을 말했을 때만 넣는다(예: '23:10'). 비우면 지금 한국 시간으로 계산한다.", None),
    "user_key": ("string", "이 이용자를 구분하는 값. 빌더(카카오)가 고유 식별값을 주면 그 값을 그대로 넣는다. 주지 않으면: 이용자가 말한 기억 코드('내 코드 TT-XXXXXXXX')를 넣고, 코드가 없는 처음 이용자는 family_remember를 user_key 없이 불러 코드를 새로 받는다(답에 나온 코드를 이후 모든 호출에 넣는다). 저장 파일 이름은 이 값을 해시로 바꿔 만든다.", REQUIRED),
    "user_key_opt": ("string", "육아비서를 쓰는 이용자면 빌더가 주는 식별값. 넣으면 기억한 아이의 생년월일·지역을 쓰고, 다른 아이의 임박한 기한도 함께 알려 준다.", None),
    "child": ("string", "기억한 아이 중 누구인지(예: '첫째', '둘째', 태명). 아이가 한 명이면 빼도 된다.", None),
    "child_label": ("string", "아이를 부를 말(예: '첫째', '둘째', 태명). 실명은 넣지 않는다. 빼면 출생 순위로 정한다.", None),
    "consent": ("string", "보호자(법정대리인)라고 확인한 이용자가 도구가 돌려준 동의 안내를 보고 '① 기억하기'에 동의했으면 '예'. 안내를 보여 주기 전이면 넣지 않는다.", None),
    "done_record": ("string", "이용자가 말한 맞은 접종·받은 검진을 말한 그대로(예: '6개월 접종 다 맞았어요', 'DTaP 3차, 건강검진 2차').", REQUIRED),
    "done_opt": ("string", "함께 말한 맞은 접종·받은 검진이 있으면 말한 그대로. 없으면 넣지 않는다.", None),
    "log_kind": ("string", "기록할 것. 이용자가 말한 말 그대로(예: '분유', '모유', '이유식', '잠', '깸', '소변', '대변', '체온', '약', '병원', '키·몸무게', '목욕', '메모').", REQUIRED),
    "log_at": ("string", "언제였는지. 비우면 지금. '15:30', '오후 3시', '30분 전', '2026-12-01 03:10'처럼 말한 그대로.", None),
    "amount_ml": ("number", "먹은 양(mL). 분유·우유·유축·이유식, 또는 보호자가 먹였다고 말한 약의 양일 때 말했으면.", None),
    "log_minutes": ("integer", "걸린 시간(분). 모유 수유·잠을 몇 분이라고 말했으면.", None),
    "side": ("string", "모유 수유 방향: 왼쪽·오른쪽·양쪽. 말했을 때만.", None),
    "log_value": ("string", "값. 체온이면 숫자(℃), 약이면 약 이름(먹인 양은 amount_ml에), 이유식이면 재료(예: '소고기+애호박'), 성장이면 '7.8kg 68cm 남아'처럼(남아·여아를 말했으면 함께 넣는다).", None),
    "note": ("string", "덧붙일 메모(120자 이내). 말했을 때만.", None),
    "health_consent": ("string", "보호자가 동의 안내의 '② 건강 기록(체온·약·증상·병원·성장)'에 따로 동의했으면 '예', 거부했으면 '아니오'. 묻지 않았으면 넣지 않는다.", None),
    "log_day": ("string", "볼 날짜 YYYY-MM-DD. 비우면 오늘.", None),
    "stat_days": ("integer", "최근 며칠을 볼지(기본 7, 2~28).", None),
    "edit_at": ("string", "고칠 기록의 시각(예: '오후 3시', '15:00'). 이용자가 말한 그대로.", None),
    "edit_kind": ("string", "고칠 기록의 종류(예: '분유'). 말했을 때만.", None),
    "new_amount_ml": ("number", "바른 양(mL).", None),
    "new_at": ("string", "바른 시각.", None),
    "new_value": ("string", "바른 값(체온 숫자, 약 이름, 재료 등).", None),
    "new_minutes": ("integer", "바른 시간(분).", None),
    "product": ("string", "제품 이름이나 모델명. 예: ○○ 카시트 ABC-100", REQUIRED),
    "household_size": ("string", "가구원 수(부모와 아이 모두). 예: 3인", None),
    "monthly_income": ("string", "가구 월 소득. 예: 700만원", None),
    "idolbom_hours": ("integer", "한 달 이용 시간. 예: 60", None),
    "idolbom_service": ("string", "시간제(기본), 종합형, 영아종일제 중 하나", None),
    "children_count": ("integer", "12세 이하 자녀 수(2명 이상이면 다자녀 추가지원)", None),
    "summary_hours": ("integer", "몇 시간 기록을 정리할지(12~168). 기본 48.", None),
    "medicine": ("string", "약 이름(상자에 적힌 그대로가 가장 좋음). 예: 맥시부펜시럽, 챔프이부펜, 세토펜현탁액.", REQUIRED),
    "place_name": ("string", "병원·약국 이름. 예: 서현365의원. '서현365의원 문 닫았어'처럼 통째로 넣어도 된다.", REQUIRED),
    "report_status": ("string", "'문 닫았어' 또는 '진료 받았어'. 비우면 place_name에서 읽는다.", None),
    "new_kind": ("string", "바른 종류(예: 분유를 모유로 잘못 적었을 때 '모유').", None),
    "user_key_remember": ("string", "이 이용자를 구분하는 값(빌더 식별값 또는 이용자의 기억 코드). 둘 다 없는 처음 이용자는 비워 부르면 기억 코드를 새로 만들어 답에 알려 준다.", None),
    "confirm": ("string", "가족과 함께 쓰는 기록을 모두 지울 때, 도구가 확인을 묻고 이용자가 '네'라고 답한 뒤에만 '예'.", None),
    "share_code": ("string", "가족에게 받은 6자리 공유 코드.", REQUIRED),
    "brief_days": ("integer", "앞으로 며칠 안의 일까지 볼지(기본 7, 최대 31).", None),
    "alert_days": ("integer", "며칠 안에 끝나는 기한만 알림으로 만들지(기본 3).", None),
    "task": ("string", "끝내고 싶은 일. 이용자가 말한 말을 그대로 넣는다 (예: '출생신고', '예방접종', '건강검진', '첫만남이용권').", None),
    "birth_date_guide": ("string", "아이 생년월일 YYYY-MM-DD 또는 '15개월'. 알면 넣는다(그 나이에 맞는 부분만 고른다). 모르면 비워 둔다: 다쳤을 때·아플 때는 생년월일부터 묻지 말고 바로 부른다.", None),
    "birth_date_howto": ("string", "아이 생년월일 YYYY-MM-DD. 알면 넣는다(그 아이의 신청 기한을 함께 보여 준다).", None),
    "signs": ("string", "이용자가 말한 아기 상태를 그대로 넣는다 (예: '축 처지고 숨이 빨라요'). 말했을 때만.", None),
    "topic": ("string", "육아대백과 주제. 이용자가 말한 말을 그대로 넣는다 (예: '이유식', '안전하게 재우기', '뒤집기', '열'). "
                        "모르면 비워서 주제 목록을 받는다.", None),
    "detail": ("string", "답의 길이: short(휴대폰 한두 화면: 지금·1년 안의 일) 또는 full(지난 항목·먼 일정·알아둘 점까지 모두). "
                         "비우면 도구마다 알맞게 고른다(일정표·지역 지원은 short, 지금 챙길 일은 full). "
                         "이용자가 '자세히', '전체', '다 보여 줘'라고 하면 full, '짧게'라고 하면 short.", None),
}

TOOLS: list[dict] = [
    dict(
        name="get_due_now", title="지금 챙길 일",
        description="기준일에 챙길 일을 골라 준다: 기한이 가까운 일, 지금 권장 기간인 접종·검진, 곧 시작하는 일, "
                    "지금 받는 지원금, 기간이 지난 일. '지금 뭐 해야 해?', '이번 달 할 일', '놓친 거 있어?' 같은 요청에 쓴다.",
        params=["birth_date", "as_of", "days_ahead", "category", "done", "detail", "je_vaccine", "rota_doses",
                "birth_order", "format"],
    ),
    dict(
        name="get_child_schedule", title="전체 일정표",
        description="아이의 전체 일정표를 만든다: 국가예방접종, 영유아 건강검진·구강검진, 출생신고·지원금. "
                    "출생부터 취학 전(만 6세)까지가 기본이고 scope='all'이면 만 12세까지. "
                    "'접종 일정 알려 줘', '일정표 만들어 줘' 같은 요청에 쓴다.",
        params=["birth_date", "as_of", "scope", "category", "done", "detail", "je_vaccine", "rota_doses",
                "birth_order", "format"],
    ),
    dict(
        name="get_benefit_deadlines", title="출생신고·지원금 기한",
        description="출생신고 기한, 아동수당·부모급여를 태어난 달부터 받기 위한 신청 기한(출생일 포함 60일), "
                    "부모급여·아동수당 지급 기간, 첫만남이용권 금액과 사용 기한을 계산한다. "
                    "'지원금 언제까지 신청해?', '부모급여 언제까지 받아?' 같은 요청에 쓴다.",
        params=["birth_date", "as_of", "birth_order", "format"],
    ),
    dict(
        name="get_next_dose", title="다음 접종일",
        description="1차 접종일에 따라 날짜가 정해지는 접종의 다음 접종일을 계산한다: A형간염 2차, 일본뇌염 2·3차, "
                    "인플루엔자 2차. '○월 ○일에 1차 맞았는데 2차는 언제?' 같은 요청에 쓴다. "
                    "그 밖의 백신(DTaP·폴리오·Hib·폐렴구균 등)은 계산하지 않는다.",
        params=["birth_date", "vaccine", "first_dose_date", "as_of", "format"],
    ),
    dict(
        name="export_calendar", title="캘린더에 넣기",
        description="기준일부터 months_ahead개월 동안의 접종 시작일, 검진 시작·마감일, 지원금 기한을 캘린더 일정으로 만든다. "
                    "format='markdown'이면 일정 목록(과 내려받기 링크), 'ics'면 캘린더 파일(.ics) 내용, 'json'이면 일정 배열. "
                    "'캘린더에 넣어 줘', '일정 파일로 줘', '알림 받고 싶어', '접종 날짜 알림', '검진 날짜 알려 줘', '미리 알려 줘', '잊지 않게 해 줘' 같은 요청에 쓴다(일정마다 전날 오전 9시 휴대폰 알림이 들어 있다). "
                    "다른 캘린더 도구가 연결돼 있으면 format='json'의 events를 그 도구에 넘겨 등록한다.",
        params=["birth_date", "as_of", "months_ahead", "done", "je_vaccine", "rota_doses", "birth_order",
                ("format", "calendar_format")],
    ),
    dict(
        name="get_local_benefits", title="우리 지역 육아 지원",
        description="사는 지역의 육아 지원을 국가·시도·시군구로 나눠 한 번에 보여 준다(복지로 자료, 아이 나이에 맞는 것만). "
                    "지원마다 요약, 신청 방법, 원문 링크를 준다. 금액·자격은 계산하지 않는다. "
                    "'수원시 육아 지원 뭐 있어?', '우리 구 출산지원금', '지자체 지원도 알려 줘' 같은 요청에 쓴다.",
        params=["birth_date", "region", "as_of", "keyword", "detail", "format"],
    ),
    dict(
        name="get_childcare_list", title="우리 동네 어린이집",
        description="사는 지역의 운영 중인 어린이집을 국공립부터 보여 준다: 유형, 정원·현원, 통학차량, 전화, 주소(어린이집정보공개포털 오픈 API, 하루 한 번 새로 받음). "
                    "자료를 받지 못하면 아이사랑에서 찾고 입소대기를 신청하는 방법을 안내한다. 우리 아이 대기 순번은 공개 자료가 아니어서 보는 곳(아이사랑 → 등록대기 신청현황)만 안내한다. '내 순번 어디서 봐?'처럼 순번 보는 법만 물으면 get_how_to. "
                    "'근처 어린이집', '국공립 어린이집 어디 있어?', '영통동 어린이집' 같은 요청에 쓴다.",
        params=["birth_date", "region", ("keyword", "childcare_keyword"), ("kind", "childcare_kind"), "as_of", "detail", "format"],
    ),
    dict(
        name="get_kindergarten", title="유치원 입학",
        description="유치원 만 3·4·5세반이 몇 학년도인지(태어난 해 기준)와 언제 어디서 신청하는지 알려 준다. "
                    "region을 주면 우리 동네 유치원 목록(공립 먼저, 정원·현원·통학차량)도 보여 준다. "
                    "'유치원 언제 신청해?', '병설유치원 어디 있어?' 같은 요청에 쓴다.",
        params=["birth_date", ("region", "region_optional"), ("keyword", "childcare_keyword"),
                ("kind", "kindergarten_kind"), "as_of", "format"],
    ),
    dict(
        name="get_feeding_guide", title="분유량",
        description="월령과 몸무게로 분유 한 번 양·횟수·간격과 체중 기준 하루 양(보건복지부 아이사랑 기준)을 알려 주고, "
                    "오늘 먹은 양·수유 횟수·소변·대변 횟수를 말하면 기준과 견주어 준다(진단하지 않음). "
                    "'분유 얼마나 먹여?', '분유 몇 미리씩 몇 번?', '수유 간격', '오늘 120씩 6번 먹었는데 괜찮아?' 같은 요청에 쓴다.",
        params=["birth_date", "weight_kg", "feeds_today", "ml_today", "max_feed_ml", "wet_diapers_today",
                "stools_today", "hours_since_wet", "as_of", "format"],
    ),
    dict(
        name="get_crying_check", title="아기가 울 때",
        description="'아기가 계속 울어요', '계속 보채고 안 자요', '달래도 안 그쳐요'처럼 아기가 울거나 보챌 때 바로 119·응급실에 연락할 신호를 먼저 확인하고(체온·말한 증상으로), "
                    "배고픔·기저귀·안아 주기 등 확인할 순서, 달래는 법, 영아산통, 흔들지 않기를 알려 준다(질병관리청·아이사랑 기준, 진단하지 않음). "
                    "'아기가 계속 울어요', '왜 우는지 모르겠어요', '열이 38도인데 울어요' 같은 요청에 쓴다.",
        params=["birth_date", "temperature_c", "signs", "as_of", "format"],
    ),
    dict(
        name="get_parenting_guide", title="육아대백과",
        description="육아대백과: 안전한 잠자리, 이유식, 발달, 열이 날 때, 열성 경련, 감기(콧물·기침), 크루프, 설사·변비, 황달, 중이염, 아토피, 대소변 가리기 같은 주제를 아이 나이에 맞는 부분만 골라 "
                    "지금 시기와 다음 시기로 보여 준다(질병관리청 원문 문장 그대로, 출처 표시, 진단하지 않음). "
                    "'이유식 언제 시작해?', '이유식 얼마나 먹여?', '발달 괜찮은지 체크해 줘', '뒤집기 언제 해?', '해열제 번갈아 먹여도 돼?(교차복용)', '열 날 때 어떻게 해?', '경련했어요', '콧물이 나요', '개 짖는 기침을 해요', '뜨거운 물에 데었어요', '동전 삼켰어요' 같은 요청에 쓴다. 생년월일을 몰라도 바로 부른다. "
                    "분유량은 get_feeding_guide, 울 때는 get_crying_check를 쓴다.",
        params=[("birth_date", "birth_date_guide"), "topic", "as_of", "format"],
    ),
    dict(
        name="get_how_to", title="이렇게 하면 끝나요",
        description="할 일을 실제로 끝내는 법: 출생신고와 지원금 한 번에 신청(행복출산), 예방접종 맞히러 가기, 영유아 건강검진 예약·문진표, "
                    "첫만남이용권 신청·사용, 아빠·엄마 출산휴가와 육아휴직 신청, 어린이집 입소대기(등록대기) 신청과 대기 순번 보는 곳을 어디서, 무엇을 들고, 어떤 순서로 하는지와 바로가기 주소로 알려 준다. 생년월일을 주면 그 아이의 기한도. "
                    "'출생신고 어떻게 해?', '부모급여 신청 어디서 해?', '검진 예약은 어떻게 해?' 같은 요청에 쓴다.",
        params=["task", ("birth_date", "birth_date_howto"), "birth_order", "as_of", "format"],
    ),
    dict(
        name="get_briefing", title="한눈에 보기",
        description="생년월일(과 사는 시·군·구) 하나로 지금 챙길 접종·검진, 지원금, 우리 지역 지원, 어린이집, 유치원, 부모급여, "
                    "이 시기 육아 주제를 한 화면에 모아 보여 준다. '우리 아이 지금 챙길 거 다 알려 줘', '한 번에 정리해 줘' 같은 "
                    "넓은 요청이나 대화 첫 질문에 쓴다. 한 분야만 물으면 그 분야 도구를 쓴다.",
        params=["birth_date", ("region", "region_brief"), "as_of", "format"],
    ),
    dict(
        name="get_growth_check", title="성장 백분위",
        description="키·몸무게 숫자를 직접 말하며 '큰 편이야?', '잘 크고 있어?'라고 물을 때, 같은 성별·월령 아이 100명 중 몇 번째쯤인지(백분위)를 질병관리청 2017 성장도표의 3세 미만 기준(WHO 표준)으로 계산한다(판정하지 않음). 기억한 아이의 기록 추이는 baby_growth. 3세 이상은 질병관리청 계산기로 안내한다.",
        params=["birth_date", "sex", "height_cm", ("weight_kg", "growth_weight_kg"), "as_of", "format"],
    ),
    dict(
        name="get_parent_pay", title="부모급여·육아휴직 급여",
        description="부모급여(만 0세 월 100만원, 1세 월 50만원, 어린이집 이용 시 바우처·현금 차액)의 이번 달 금액과 남은 총액, "
                    "월 통상임금을 말하면 육아휴직 급여(고용보험법 시행령 기준, 개월별)와 6+6 부모육아휴직 특례를, 공무원이면 육아휴직수당(공무원수당 규정)을 계산한다. "
                    "다음 입금일(매월 25일, 주말·공휴일이면 앞당김)도 알려 준다. "
                    "'부모급여 얼마 받아?', '부모급여 언제 들어와?', '월급 300이면 육아휴직 급여 얼마야?' 같은 요청에 쓴다.",
        params=["birth_date", "daycare", "monthly_wage", "leave_months", "partner_leave_months", "single_parent",
                "public_servant", "as_of", "format"],
    ),
    dict(
        name="get_night_care", title="아플 때 갈 곳",
        description="'지금 문 연 소아과 있어?', '열나요 어디 가야 돼요', '병원 가야 할까?'처럼 아이가 아플 때(밤·휴일 포함): 119가 먼저인 신호를 확인하고(체온·말한 증상), 응급실·문 연 "
                    "병의원을 찾는 공식 경로(E-Gen)를 알려 준다. 사는 시·군·구를 주면 그 지역에서 지금 시각에 "
                    "진료 중인 곳을 가벼운 증상에 맞는 순서(소아청소년과 전문의 의원 → 소아 진료 의원 → 병원 → 종합병원·대학병원)로, 지금 있는 곳(동·건물·역 이름이나 좌표)을 주면 가까운 순으로, 진료 끝나는 시각과 전화번호와 함께 보여 준다(국립중앙의료원 진료시간 자료가 있을 때). "
                    "'밤인데 아이가 열나요, 어디 가요?', '지금 문 연 소아과', '감기인데 지금 진료 볼 수 있는 병원', '감일동인데 가까운 소아과' 같은 요청에 낮·밤 가리지 않고 쓴다.",
        params=[("region", "region_night"), "location", "lat", "lon", ("user_key", "user_key_opt"), "child", ("birth_date", "birth_date_optional"), "signs", "temperature_c", "as_of", "at", "detail", "format"],
    ),
    dict(
        name="family_remember", title="육아 비서: 아이 기억하기",
        description="'우리 아이 기억해 줘', '기억해 주세요', '다음에도 이어서 쓰고 싶어'처럼 아이를 기억해 달라고 하면 쓴다. 기억 동의(consent)와 건강 기록 동의(health_consent)는 한 메시지에서 따로 물어 함께 넣는다. 이용자가 동의하면 아이 부르는 말·생년월일(또는 예정일)·출생 순위·사는 시·군·구·맞은 접종을 기억한다. "
                    "아이가 여럿이면 한 명씩 부른다. 동의를 받기 전에는 부르지 않는다. 이름·주소·건강 상태는 저장하지 않는다.",
        params=[("user_key", "user_key_remember"), "birth_date", ("child", "child_label"), "birth_order", ("region", "region_brief"), "consent", "health_consent", ("done", "done_opt")],
    ),
    dict(
        name="family_record", title="육아 비서: 맞은 접종 기록",
        description="'12개월까지 다 맞았어', '돌까지 다 맞혔어', '지금까지 다 맞았어', 'DTaP 3차 맞혔어', '출생신고 했어'처럼 이용자가 말한 접종·검진·신청 완료를 기억에 더한다(말한 그대로 done에 넣는다). 다음 안내부터 그 항목을 뺀다.",
        params=["user_key", ("done", "done_record"), "child"],
    ),
    dict(
        name="family_briefing", title="육아 비서: 오늘 챙길 일",
        description="기억한 아이가 있으면 get_due_now 대신 이 도구를 쓴다. 기억한 아이(들)의 기한 임박(⚠️), 오늘·이번 주 할 일, 아이마다 '다음 할 일' 하나를 한 화면에 보여 준다. "
                    "'오늘 뭐 챙겨?', '이번 주 할 일', '이번 달 접종 뭐 있어?', '놓친 거 있어?', '첫째 둘째 이번 달 할 일' 같은 요청이나 대화를 다시 시작할 때 먼저 쓴다.",
        params=["user_key", "as_of", ("days", "brief_days"), "child", "format"],
    ),
    dict(
        name="family_alerts", title="육아 비서: 예약 실행용 기한 문장",
        description="알림 보내기용. 기억한 아이의 기한이 며칠 안에 끝나는 일만 짧은 알림 문장으로 돌려준다(예약 실행이 있으면 매일 부른다. 이용자가 '알림 받고 싶어'라고 하면 export_calendar로 기한 전날 알림이 걸린 캘린더 파일을 함께 권한다).",
        params=["user_key", "as_of", ("days", "alert_days"), "format"],
    ),
    dict(
        name="family_show", title="육아 비서: 기억한 것 보기",
        description="기억하고 있는 아이 정보를 보여 준다. 다른 도구를 부를 때 생년월일·지역을 다시 묻지 말고 여기서 가져온다. '뭐 기억하고 있어?'에도 쓴다.",
        params=["user_key", "format"],
    ),
    dict(
        name="family_forget", title="육아 비서: 기억 지우기",
        description="'기억한 거 지워 줘', '둘째 정보 지워'처럼 요청하면 기억을 지운다. child를 빼면 모두 지운다.",
        params=["user_key", "child", "confirm", "format"],
    ),
    dict(
        name="baby_log", title="육아 기록: 남기기",
        description="수유(분유·모유·유축·이유식), 잠·깸, 기저귀(소변·대변), 목욕, 메모와 동의한 경우 체온·약(이름·시각·보호자가 말한 먹인 양)·증상·병원·성장(키·몸무게)을 기록한다. '분유 120 먹었어', '방금 쉬했어', '응가했어', '똥 쌌어', '방금 쌌어', '3시에 잠들었어', '수유 시작'·'수유 끝'·'다 먹었어'·'반대쪽으로 바꿨어'(직수 타이머), '타이레놀 먹였어', '열 38.2', '몸무게 10kg 쟀어' 같은 말을 들으면 바로 부른다. '아까처럼'·'똑같이'·'같은 양'이면 kind에 그 말을 그대로 넣는다(지난 수유를 같은 양으로 적음). 부모가 쓰는 말: 똥·응가·대변, 쉬·소변, 깼어·일어났어, 낮잠·밤잠, 체온 재보니, 센치·cm, 키로·kg, 미리·ml. 여러 건이면 건마다 부른다. 해열제 '몇 ml'처럼 양을 물으면 get_med_dose, 지난 기록을 고치면 baby_edit.",
        params=["user_key", ("kind", "log_kind"), ("at", "log_at"), "amount_ml", ("minutes", "log_minutes"), "side",
                ("value", "log_value"), "note", "child", "health_consent", "format"],
    ),
    dict(
        name="baby_today", title="육아 기록: 오늘 요약",
        description="오늘(또는 지정한 날) 수유 횟수·양, 마지막 수유가 몇 시간 전인지, 잠, 기저귀, 체온·약 기록과 확인할 신호를 보여 준다. '오늘 어땠어?', '마지막 수유 언제야?', '마지막으로 언제 먹었지?', '오늘 기저귀 몇 번 갈았어?'에 쓴다.",
        params=["user_key", "child", ("day", "log_day"), "format"],
    ),
    dict(
        name="baby_stats", title="육아 기록: 주간 패턴",
        description="최근 며칠의 하루별 수유·분유량·잠·기저귀를 글자 막대 그래프와 평균으로 보여 준다. '이번 주 패턴', '요즘 잘 먹어?', '지난주랑 비교', '일주일 그래프'에 쓴다.",
        params=["user_key", "child", ("days", "stat_days"), "detail", "format"],
    ),
    dict(
        name="get_idolbom", title="아이돌봄서비스 본인부담 계산(2026)",
        description="정부 아이돌봄서비스(아이돌보미 가정 방문, 생후 3개월~만 12세): 2026년 시간당 이용요금, 소득유형(가~마형)별 정부지원과 본인부담, "
                    "가구원 수·월 소득·한 달 이용 시간을 주면 예상 유형과 한 달 본인부담, 다자녀 추가지원, 정부지원 시간, 신청 방법. '아이돌봄 얼마야', '돌보미 비용'에 쓴다.",
        params=[("birth_date", "birth_date_optional"), "household_size", "monthly_income", ("hours", "idolbom_hours"), ("service", "idolbom_service"), ("children", "children_count"), "as_of", "format"],
    ),
    dict(
        name="check_recall", title="육아용품 리콜 확인",
        description="'우리 카시트 리콜됐어?', '이 젖병 리콜 있어?'에 쓴다. 지금은 공식 조회처(소비자24·제품안전정보센터)와 모델명·KC 인증번호로 찾는 법을 안내한다. 리콜 여부를 지어내지 않는다.",
        params=["product", "format"],
    ),
    dict(
        name="baby_visit_summary", title="육아 기록: 진료 때 보여 줄 요약",
        description="'소아과 가는데 기록 정리해 줘', '의사한테 보여 줄 거 만들어 줘', '진료 볼 때 뭐 말해야 해?', '소아과 예약했는데 뭐 챙겨 가?'처럼 진료 전에 기록을 모아 달라고 할 때 쓴다. 최근 48시간(기본)의 체온 변화·첫 38℃ 시각·먹인 약 이름과 시각·증상 메모·수유량과 기저귀(그 전 24시간과 비교)·잠을 한 화면으로 정리한다. 진단·판정은 하지 않는다. 어디로 갈지(문 연 병원)는 get_night_care.",
        params=["user_key", "child", ("hours", "summary_hours"), "format"],
    ),
    dict(
        name="baby_growth", title="육아 기록: 성장 추이",
        description="'잘 크고 있어?', '성장 그래프', '몸무게 늘고 있어?'에 쓴다. 기록해 둔 키·몸무게마다 같은 성별·월령 100명 중 몇 번째인지(질병관리청 2017 성장도표, 3세 미만 WHO 표준)를 막대로 보여 주고, 백분위 선을 두 개 이상 가로질러 내려가면 진료 때 보여 주라고 안내한다. 새로 잰 값을 말하면 baby_log로 먼저 기록한다.",
        params=["user_key", "child", "format"],
    ),
    dict(
        name="baby_undo", title="육아 기록: 방금 기록 지우기",
        description="잘못 남긴 기록을 지울 때만 쓴다: '방금 거 지워 줘', '잘못 적었어 지워'. 마지막으로 남긴 기록 한 건을 지운다.",
        params=["user_key", "child", "format"],
    ),
    dict(
        name="get_med_dose", title="어린이 해열제 1회 양(식약처 허가 용법)",
        description="'맥시부펜 몇 ml 먹여?', '챔프 얼마나 먹여야 돼? 11키로'처럼 어린이 해열제(아세트아미노펜·이부프로펜·덱시부프로펜 단일 성분) 이름과 함께 1회 양을 물으면, 그 제품의 식약처 허가 용법·용량 표에서 아이 나이·몸무게 칸을 찾아 보여 준다(계산하지 않음). 허가 표에 해당 칸이 없거나 생후 3개월 미만이면 숫자를 주지 않는다. 약 이름 예: 타이레놀·챔프·맥시부펜·부루펜·세토펜 시럽·현탁액. '양 알려줘', '몇 미리', '몇 cc', '9키로'처럼 물어도 같다. 감기약·콧물약·기침약(여러 성분)이나 처방약 양을 물어도 이 도구를 불러 범위 밖이라는 안내를 받는다. 결과의 경고 상자는 그대로 보여 준다. 이미 '먹였어'라고 알리는 말은 baby_log로 기록한다.",
        params=["medicine", ("birth_date", "birth_date_optional"), "weight_kg", ("user_key", "user_key_opt"), "child", "as_of", "format"],
    ),
    dict(
        name="place_report", title="병원·약국 문 연 여부 제보",
        description="안내받은 병원·약국에 가 본 부모가 '○○의원 문 닫았어', '○○ 진료 받았어'라고 하면 다음 안내에 반영한다(문 닫음은 3일 안에 제보 2건이 모여야 뒤로 보내고 1건은 표시만, 진료 확인은 14일 표시). 누가 알렸는지는 저장하지 않는다.",
        params=["place_name", ("status", "report_status"), "format"],
    ),
    dict(
        name="baby_edit", title="육아 기록: 지난 기록 고치기",
        description="'아까 3시 분유 120 아니고 100이야', '잠든 거 2시가 아니라 1시 반이야'처럼 지난 기록 한 건을 고친다. 시각·종류로 가장 가까운 기록(앞뒤 1시간 30분)을 찾는다.",
        params=["user_key", ("at", "edit_at"), ("kind", "edit_kind"), "new_amount_ml", "new_at", "new_value", "new_minutes", "new_kind", "child", "format"],
    ),
    dict(
        name="family_share", title="육아 기록: 가족 공유 코드",
        description="배우자·조부모와 같은 아이 기록을 함께 쓰도록 코드(7일 안에 한 번 사용)와 그대로 보낼 문장을 만든다. '남편이랑 같이 기록하고 싶어', '아내도 같이 쓰게 해 줘'에 쓴다.",
        params=["user_key", "format"],
    ),
    dict(
        name="family_join", title="육아 기록: 가족 코드로 연결",
        description="가족에게 받은 6자리 코드로 같은 아이 기록에 연결한다. '가족 코드 ABC123'이라고 하면 쓴다.",
        params=[("user_key", "user_key_remember"), ("code", "share_code"), "format"],
    ),
]


def tool_params(tool: dict) -> list[tuple[str, str, str, object]]:
    """[(인자 이름, JSON 형식, 설명, 기본값)]. ('format', 'calendar_format')처럼 설명만 다른 인자도 푼다."""
    out = []
    for p in tool["params"]:
        name, key = (p, p) if isinstance(p, str) else p
        kind, description, default = PARAMS[key]
        out.append((name, kind, description, default))
    return out


def input_schema(tool: dict) -> dict:
    """도구의 JSON Schema(MCP inputSchema)."""
    properties, required = {}, []
    for name, kind, description, default in tool_params(tool):
        prop: dict = {"type": kind, "description": description}
        if default is REQUIRED:
            required.append(name)
        elif default is not None:
            prop["default"] = default
        properties[name] = prop
    return {"type": "object", "properties": properties, "required": required}


def description_of(tool_name: str) -> str:
    return next(t["description"] for t in TOOLS if t["name"] == tool_name)


def param_description(key: str) -> str:
    return PARAMS[key][1]


# 기억을 바꾸는 도구(나머지는 모두 읽기 전용)
WRITE_TOOLS = ("family_remember", "family_record", "family_forget", "baby_log", "baby_undo", "baby_edit", "family_share", "family_join", "place_report")
