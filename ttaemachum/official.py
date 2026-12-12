"""공식기관 출처 목록. 육아 백과(guide)와 분유량·울 때(care)가 함께 쓴다.

규칙
- 공공기관(정부·지자체 .go.kr, 건강보험공단 등)과 대한소아청소년과학회 원문만 쓴다.
- 원문을 확인한 날(checked)이 있는 출처만 쓴다. 날짜가 없거나 주소가 아래 도메인이 아니면 쓰지 않는다(테스트로 지킨다).
- 확인 방법(how)을 적는다.
  direct: 원문 페이지를 직접 열어 문장을 대조함(scripts/verify_official.py로 다시 대조할 수 있음)
  search_index: 이 작업 환경에서 사이트에 직접 접속할 수 없어, 검색엔진 색인에 남은 그 페이지 원문으로 확인함.
                배포 전 사람이 원문 페이지를 열어 한 번 더 확인한다(docs/care_review.md).
- 질병관리청 국가건강정보포털 글은 공공누리 제4유형(출처표시+상업적이용금지+변경금지)이다.
  그래서 육아 백과는 원문 문장을 고치지 않고 그대로 옮기고(발췌), 출처와 주소를 함께 보여 준다.
"""
from __future__ import annotations

OFFICIAL_DOMAINS = ("go.kr", "kdca.go.kr", "mohw.go.kr", "childcare.go.kr", "mfds.go.kr", "nhis.or.kr", "khepi.or.kr",
                    "korea.kr", "gov.kr", "seoul.kr", "bokjiro.go.kr", "law.go.kr", "who.int", "pediatrics.or.kr", "nemc.or.kr")   # nemc.or.kr: 국립중앙의료원(보건복지부 산하)

_KDCA = "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn="
_AIS = "https://www.childcare.go.kr/?menuno="
KOGL4 = "공공누리 제4유형(출처표시·상업적이용금지·변경금지)"

SOURCES: dict[str, dict] = {
    # ── 질병관리청 국가건강정보포털 (원문 직접 확인) ──
    "kdca_sids": {"org": "질병관리청 국가건강정보포털", "title": "영아돌연사증후군", "url": _KDCA + "5467",
                  "page_updated": "2026-05-12", "checked": "2026-11-29", "how": "direct", "license": KOGL4},
    "kdca_dev": {"org": "질병관리청 국가건강정보포털", "title": "정상소아의 성장(발달)", "url": _KDCA + "6485",
                 "page_updated": "2026-06-01", "checked": "2026-11-29", "how": "direct", "license": KOGL4},
    "kdca_fever": {"org": "질병관리청 국가건강정보포털", "title": "소아 발열 대처법", "url": _KDCA + "6951",
                   "page_updated": "2026-09-29", "checked": "2026-11-29", "how": "direct", "license": KOGL4},
    "kdca_infant_food": {"org": "질병관리청 국가건강정보포털", "title": "식이영양(영유아)", "url": _KDCA + "5212",
                         "page_updated": "2026-07-07", "checked": "2026-11-29", "how": "direct", "license": KOGL4},
    "kdca_weaning": {"org": "질병관리청 국가건강정보포털", "title": "이유기보충식(이유식)", "url": _KDCA + "5470",
                     "page_updated": "2026-05-12", "checked": "2026-11-29", "how": "direct", "license": KOGL4},
    # ── 2026-12-07 추가: 다쳤을 때·응급(질병관리청 국가건강정보포털 원문 직접 확인) ──
    "kdca_choking": {"org": "질병관리청 국가건강정보포털", "title": "심폐소생술(이물질에 의한 기도폐쇄의 처치)", "url": _KDCA + "6227",
                     "page_updated": "2026-05-21", "checked": "2026-12-07", "how": "direct", "license": KOGL4},
    "kdca_cpr2025": {"org": "질병관리청", "title": "2025년 한국 심폐소생술 가이드라인 발표(보도자료, 2026-01-29)",
                     "url": "https://www.kdca.go.kr/bbs/kdca/42/309906/artclView.do",
                     "page_updated": "2026-01-29", "checked": "2026-12-12", "how": "direct", "license": "공공누리 제1유형(출처표시)"},
    "kdca_poison": {"org": "질병관리청 국가건강정보포털", "title": "독극물 섭취", "url": _KDCA + "6316",
                    "page_updated": "2026-10-01", "checked": "2026-12-07", "how": "direct", "license": KOGL4},
    "kdca_burn": {"org": "질병관리청 국가건강정보포털", "title": "화상", "url": _KDCA + "6584",
                  "page_updated": "2026-06-04", "checked": "2026-12-07", "how": "direct", "license": KOGL4},
    "kdca_bite": {"org": "질병관리청 국가건강정보포털", "title": "동물 및 곤충에 의한 응급상황", "url": _KDCA + "5483",
                  "page_updated": "2026-05-12", "checked": "2026-12-07", "how": "direct", "license": KOGL4},
    "kdca_head": {"org": "질병관리청 국가건강정보포털", "title": "외상성 뇌손상", "url": _KDCA + "5864",
                  "page_updated": "2026-07-22", "checked": "2026-12-07", "how": "direct", "license": KOGL4},
    "kca_swallow": {"org": "공정거래위원회·한국소비자원", "title": "삼킴·질식 안전사고 소비자안전주의보", "url": "https://news.seoul.go.kr/economy/archives/572526",
                    "page_updated": "2026-05-11", "checked": "2026-12-09", "how": "direct", "license": KOGL4},
    "kdca_diaper": {"org": "질병관리청 국가건강정보포털", "title": "기저귀피부염", "url": _KDCA + "6480",
                    "page_updated": "2026-07-21", "checked": "2026-12-07", "how": "direct", "license": KOGL4},
    "kdca_nip_caution": {"org": "질병관리청 예방접종도우미", "title": "예방접종 주의사항 및 금기사항",
                         "url": "https://nip.kdca.go.kr/irhp/infm/goVcntInfo.do?menuCd=114&menuLv=1",
                         "page_updated": "2026-01-05", "checked": "2026-12-07", "how": "direct", "license": KOGL4},
    "kdca_breastfeed": {"org": "질병관리청 국가건강정보포털", "title": "성공적인 모유 수유", "url": _KDCA + "6586",
                        "page_updated": "2026-06-04", "checked": "2026-12-07", "how": "direct", "license": KOGL4},
    # ── 보건복지부 임신육아종합포털 아이사랑 (검색 색인 원문으로 확인) ──
    "ais_newborn_feed": {"org": "보건복지부 임신육아종합포털 아이사랑", "title": "신생아 > 수유", "url": _AIS + "422",
                         "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                         "evidence": "생후 0~2달 정도 : 소변 6~8회/일, 대변 3~5회/일 · 생후 2달 이 후 : 소변 5~6회/일, 대변 2~3회/일"},
    "ais_newborn_sleep": {"org": "보건복지부 임신육아종합포털 아이사랑", "title": "신생아 > 배설, 수면", "url": _AIS + "423",
                          "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                          "evidence": "하루 중 한 번에 4시간 이상 자지 않도록 하는 것이 좋습니다. … 너무 오래 자는 경우, 중간에 깨워서 수유를 해야 하고"},
    "ais_1_3m_cry": {"org": "보건복지부 임신육아종합포털 아이사랑", "title": "1~3개월 > 행동(아기의 울음)", "url": _AIS + "427",
                     "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                     "evidence": "부드러운 음악을 들려준다 · 등을 쓰다듬으면서 달래준다 · 반복되는 소리를 들려준다 · 아기와 같이 걸어본다 · "
                                 "아기를 팔에 안거나 흔들침대에 뉘여서 부드럽게 흔들어 준다 · 아기를 안전한 장소에 두고 잠깐 휴식을 취합니다"},
    "ais_1_3m_feed": {"org": "보건복지부 임신육아종합포털 아이사랑", "title": "1~3개월 > 수유", "url": _AIS + "429",
                      "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                      "evidence": "분유를 먹이는 경우 3개월이 될 때까지 체중(kg) 당 150-180cc가 필요합니다. "
                                  "일부 아기들은 체중(kg)당 최대 200cc의 분유가 필요할 수 있는데 특히 조산아일 경우 그렇습니다."},
    "ais_4_6m_feed": {"org": "보건복지부 임신육아종합포털 아이사랑", "title": "4~6개월 > 수유", "url": _AIS + "437",
                      "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                      "evidence": "신생아 8-12회·2-3시간·1회 50~100cc / 1~4개월 4-10회·2-4시간·1회 100~200cc / "
                                  "5~6개월(이유식 초기) 4-6회·1회 160~200cc(하루 800~1,000cc) / "
                                  "3~6개월이 되면 체중(kg) 당 약 120cc … 하루 수유량이 960cc 는 넘기지 않도록 합니다."},
    "ais_7_9m_feed": {"org": "보건복지부 임신육아종합포털 아이사랑", "title": "7~9개월 > 수유, 영양", "url": _AIS + "443",
                      "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                      "evidence": "6~12개월 사이의 아기는 체중(kg) 당 약 90-100cc의 분유가 필요합니다. / 중기이유식(7~8개월): "
                                  "1회 이유식 70~100g, 이유식 횟수 2회, 간식 횟수 1회, 모유 또는 분유 700~800cc(1회 160-240cc), 수유 횟수 3~5회"},
    "ais_13_24m_feed": {"org": "보건복지부 임신육아종합포털 아이사랑", "title": "13~24개월 > 수유, 영양", "url": _AIS + "457",
                        "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                        "evidence": "이유 완료기(12~15개월): 1회 이유식 120~180g, 이유식 횟수 3회, 간식 횟수 2회, "
                                    "모유 또는 분유 400~600cc, 수유 횟수 2~3회"},
    # ── 서울특별시 서울아기 건강첫걸음 사업 (원문 직접 확인) ──
    "seoul_crying": {"org": "서울특별시 서울아기 건강첫걸음(보건소)", "title": "아기가 많이 울어요!",
                     "url": "http://ourbaby.seoul.kr/_skin/kor/file/10_crying_baby.pdf",
                     "page_updated": None, "checked": "2026-11-29", "how": "direct",
                     "evidence": "우는 아기를 달래주고 필요한 것(수유, 기저귀, 안아주기)을 바로 마련해주면 아기가 진정되기도 합니다. "
                                 "/ 아기를 안전한 장소에 두고 다른 방에 가서 잠깐 휴식을 취하세요. / 아무리 화가 나더라도 절대로 아기를 흔들지 말아야 합니다."},
    # ── 성장 ──
    "kdca_growth_chart": {"org": "질병관리청", "title": "소아청소년 성장도표(2017 성장도표: 3세 미만 WHO Growth Standards 도입)",
                          "url": "https://kdca.go.kr/kdca/5458/subview.do", "page_updated": None, "checked": "2026-11-29",
                          "how": "direct"},
    "who_growth": {"org": "세계보건기구(WHO)", "title": "Child Growth Standards: weight-for-age, length/height-for-age (LMS 표)",
                   "url": "https://www.who.int/tools/child-growth-standards/standards", "page_updated": None,
                   "checked": "2026-11-29", "how": "direct"},
    "kdca_growth_disorder": {"org": "질병관리청 국가건강정보포털", "title": "성장 장애", "url": _KDCA + "5725",
                             "page_updated": None, "checked": "2026-11-29", "how": "search_index", "license": KOGL4,
                             "evidence": "성장장애란 성장속도가 연령, 성별 대비 낮거나 성장곡선 상 키 백분위 수 곡선을 두 개 이상 가로질러 "
                                         "하향하는 경우입니다. 저신장은 연령 및 성별에 따른 표준치에서 키가 3백분위수 미만인 경우로 정의합니다."},
    # ── 돈 ──
    "bokjiro_parent_pay": {"org": "보건복지부 복지로", "title": "2026년 부모급여 지원 안내",
                           "url": "https://www.bokjiro.go.kr/ssis-tbu/cms/pc/customer/notice/1309189_1141.html",
                           "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                           "evidence": "지원대상 만 2세 미만 모든 아동 - 지원금액 0세 - 월 100만 원 1세 - 월 50만 원 (전년 동) … "
                                       "만0세 (0~11개월) (A)100만 원-(B)58만 4천 원=(C)41만 6천 원"},
    "law_eis_95": {"org": "국가법령정보센터", "title": "고용보험법 시행령 제95조(육아휴직 급여), 2026-09-18 시행",
                   "url": "https://www.law.go.kr/법령/고용보험법시행령/제95조", "page_updated": "2026-09-18",
                   "checked": "2026-11-29", "how": "direct"},
    "law_eis_95_3": {"org": "국가법령정보센터", "title": "고용보험법 시행령 제95조의3(출생 후 18개월 이내 자녀 육아휴직 급여 특례)",
                     "url": "https://www.law.go.kr/법령/고용보험법시행령/제95조의3", "page_updated": "2026-09-18",
                     "checked": "2026-11-29", "how": "direct"},
    "law_servant_11_3": {"org": "국가법령정보센터", "title": "공무원수당 등에 관한 규정 제11조의3(육아휴직수당), 2026-10-02 시행",
                         "url": "https://www.law.go.kr/법령/공무원수당등에관한규정/제11조의3", "page_updated": "2026-10-02",
                         "checked": "2026-11-29", "how": "direct"},
    "law_local_servant_11_2": {"org": "국가법령정보센터", "title": "지방공무원 수당 등에 관한 규정 제11조의2(육아휴직수당), 2026-10-01 시행",
                               "url": "https://www.law.go.kr/법령/지방공무원수당등에관한규정/제11조의2", "page_updated": "2026-10-01",
                               "checked": "2026-11-29", "how": "direct"},
    # ── 끝낼 수 있게(신청 방법) ──
    "law_family_44": {"org": "국가법령정보센터", "title": "가족관계의 등록 등에 관한 법률 제44조(출생신고 기한·출생증명서), 제46조(신고의무자)",
                      "url": "https://www.law.go.kr/법령/가족관계의등록등에관한법률/제44조", "page_updated": "2026-10-02",
                      "checked": "2026-11-29", "how": "direct"},
    "law_family_122": {"org": "국가법령정보센터", "title": "가족관계의 등록 등에 관한 법률 제122조(과태료)",
                       "url": "https://www.law.go.kr/법령/가족관계의등록등에관한법률/제122조", "page_updated": "2026-10-02",
                       "checked": "2026-11-29", "how": "direct"},
    "gov24_happybirth": {"org": "정부24", "title": "출산 관련 서비스 통합처리 신청(행복출산)",
                         "url": "https://www.gov.kr/portal/service/serviceInfo/174000000029", "page_updated": None,
                         "checked": "2026-11-29", "how": "search_index",
                         "evidence": "방문 신청 : 출생신고 시 또는 출생신고 이후, 출생자의 주민등록 주소지 읍면동 주민센터 … 부모급여, 아동수당, 양육수당, "
                                     "기저귀·조제분유지원 : 출생 후 60일까지 신청시 소급지원 가능 … 대리신청은 방문신청만 가능"},
    "gov24_happybirth_steps": {"org": "정부24", "title": "행복출산 원스톱 서비스 신청",
                               "url": "https://www.gov.kr/portal/onestopSvc/happyBirth", "page_updated": None,
                               "checked": "2026-11-29", "how": "search_index",
                               "evidence": "① 신청하기 버튼 클릭 ② 인증서 로그인 … ③ 신청서 작성 및 구비서류 교부 신청 ④ 접수처(주민센터)에서 확인 및 접수 / "
                                           "방문 신청 시 신분증 지참 및 공공 요금 감면을 위해 고객번호 확인 필요"},
    "ddm_nip": {"org": "서울특별시 동대문구 보건소", "title": "어린이 국가예방접종", "url": "https://www.ddm.go.kr/health/contents.do?key=1230",
                "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                "evidence": "12세 이하 어린이 … 접종비용 무료 … 접종기관 전국 위탁의료기관(주소지 관계 없음)"},
    "gwd_nip": {"org": "강원특별자치도", "title": "어린이 정기 예방접종(접종 전·후 주의사항)", "url": "https://state.gwd.go.kr/portal/partinfo/health",
                "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                "evidence": "집에서 아이의 체온을 측정하고 열이 없는 것을 확인하고 방문합니다 … 모자보건 수첩 또는 아기수첩을 지참하고 방문합니다 … "
                            "접종부위에 발적, 통증, 부종이 생기면 찬 물수건을 대 줍니다"},
    "kdca_nip": {"org": "질병관리청 예방접종도우미", "title": "위탁의료기관 찾기·예진표·예방접종 증명서", "url": "https://nip.kdca.go.kr/irhp/",
                 "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                 "evidence": "의료기관 및 보건기관 방문 없이 온라인으로 발급가능합니다. 의료기관 방문 전 예진표 작성이 가능합니다"},
    "kdca_checkup": {"org": "질병관리청 국가건강정보포털", "title": "우리 아이 성장 로드맵, 영유아 건강검진으로 완성하세요!",
                     "url": "https://health.kdca.go.kr/healthinfo/biz/health/ntcnInfo/healthSourc/thtimtCntnts/thtimtCntntsView.do?thtimt_cntnts_sn=131",
                     "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                     "evidence": "문진표와 발달선별검사지는 집에서 미리 꼼꼼하게 작성하기 … 아이에게 시켜보지 않은 항목이 있다면 빈칸으로 두지 말고, 집에서 해본 뒤 작성하기"},
    "nhis_checkup": {"org": "국민건강보험공단", "title": "건강한 동화: 영유아 건강검진 예약·문진표 안내",
                     "url": "https://www.nhis.or.kr/static/alim/paper/oldpaper/202202/sub/11.html", "page_updated": None,
                     "checked": "2026-11-29", "how": "search_index",
                     "evidence": "지정된 영유아 검진기관이면 전국 어디서나 가능 … 건강iN → 검진기관/병원찾기, 모바일 앱(The건강보험) … 영유아와 보호자 관계 확인신청"},
    "nhis_checkup_fee": {"org": "국민건강보험공단", "title": "우리 가족 건강검진 탐구생활",
                         "url": "https://www.nhis.or.kr/static/alim/paper/oldpaper/202205/sub/01.html", "page_updated": None,
                         "checked": "2026-11-29", "how": "search_index",
                         "evidence": "일반 건강검진과 영유아 검진 … 비용은 전액 공단과 국가 및 지자체에서 각각 지원하며 본인부담금은 없다"},
    "guro_firstmeet": {"org": "서울특별시 구로구", "title": "첫만남이용권", "url": "https://www.guro.go.kr/www/contents.do?key=3924",
                       "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                       "evidence": "온라인 신청 : 복지로 또는 정부24 온라인 신청은 아동의 보호자가 부모인 경우에만 가능하며, 그 외의 경우에는 방문 신청 필요"},
    "seoul_firstmeet": {"org": "서울특별시", "title": "200만원 '첫만남이용권'(국민행복카드 지급)", "url": "https://news.seoul.go.kr/welfare/archives/541111",
                        "page_updated": "2023-07-26", "checked": "2026-11-29", "how": "search_index",
                        "evidence": "출생아동 보호자의 '국민행복카드'로 지급되며 … 아동의 주민등록상 주소지 동주민센터에서 신청하거나 온라인 '복지로' 또는 '정부24'에서 신청"},
    "law_equal_18_2": {"org": "국가법령정보센터", "title": "남녀고용평등과 일·가정 양립 지원에 관한 법률 제18조의2(배우자 출산전후휴가)",
                       "url": "https://www.law.go.kr/법령/남녀고용평등과일ㆍ가정양립지원에관한법률/제18조의2", "page_updated": "2026-11-27",
                       "checked": "2026-11-29", "how": "direct"},
    "law_equal_dec_11": {"org": "국가법령정보센터", "title": "남녀고용평등과 일·가정 양립 지원에 관한 법률 시행령 제11조(육아휴직의 신청 등)",
                         "url": "https://www.law.go.kr/법령/남녀고용평등과일ㆍ가정양립지원에관한법률시행령/제11조", "page_updated": "2026-11-27",
                         "checked": "2026-11-29", "how": "direct"},
    "law_eis_70": {"org": "국가법령정보센터", "title": "고용보험법 제70조(육아휴직 급여)·제75조(출산전후휴가 급여 등)",
                   "url": "https://www.law.go.kr/법령/고용보험법/제70조", "page_updated": "2026-11-27", "checked": "2026-11-29", "how": "direct"},
    "work24_leave": {"org": "고용노동부 고용24", "title": "육아휴직·육아기 근로시간 단축 확인서 안내",
                     "url": "https://m.work24.go.kr/cm/c/f/1100/selecSystInfo.do?systId=SI00000445", "page_updated": None,
                     "checked": "2026-11-29", "how": "search_index",
                     "evidence": "육아휴직·육아기 근로시간 단축 확인서는 … 근로자의 육아휴직(육아기 근로시간 단축) 급여 지급시 필요한 첨부서류입니다."},
    "law_lsa_74": {"org": "국가법령정보센터", "title": "근로기준법 제74조(임산부의 보호: 출산전후휴가)",
                   "url": "https://www.law.go.kr/법령/근로기준법/제74조", "page_updated": "2026-10-08", "checked": "2026-11-29", "how": "direct"},
    "law_childcare_28": {"org": "국가법령정보센터", "title": "영유아보육법 제28조(보육의 우선 제공)",
                         "url": "https://www.law.go.kr/법령/영유아보육법/제28조", "page_updated": "2026-11-20", "checked": "2026-11-29", "how": "direct"},
    "ddm_home_care": {"org": "서울특별시 동대문구", "title": "가정양육수당 지원 안내(지원대상)",
                      "url": "https://www.ddm.go.kr/www/contents.do?key=761", "page_updated": None, "checked": "2026-11-30", "how": "search_index",
                      "evidence": "초등학교 미취학 24개월 이상~86개월 미만 아동"},
    "daejeon_home_care": {"org": "대전광역시", "title": "양육수당지원(지원대상·금액)",
                          "url": "https://www.daejeon.go.kr/drh/DrhContentsHtmlView.do?menuSeq=7203", "page_updated": None, "checked": "2026-11-30",
                          "how": "search_index", "evidence": "부모급여 도입에 따라 0~23개월 아동은 부모급여 지원, 24개월 이상부터 가정양육수당 지원"},
    "seoul_iseoul": {"org": "서울특별시", "title": "서울시 보육포털 개편(입소대기신청, 우선순위 서류 한 번 올리기)",
                     "url": "https://news.seoul.go.kr/welfare/archives/126574", "page_updated": None, "checked": "2026-11-29", "how": "search_index",
                     "evidence": "보육포털에 한 번만 서류를 올리면 입소대기 신청한 모든 어린이집에서 확인 가능하다"},
    "aisarang_wait_2027": {"org": "임신육아종합포털 아이사랑", "title": "2027년도 신학기 등록대기 안내(보호자)·등록대기 유의사항",
                           "url": "https://www.childcare.go.kr/?menuno=326&flag=Sl&bgb=1&bid=2164878&BVIEWGB=2", "page_updated": None,
                           "checked": "2026-12-01", "how": "search_index",
                           "evidence": "PC 아이사랑 포털 → 어린이집 → 등록대기 → 등록대기 신청현황 · 모바일 아이사랑 앱 → 등록대기 신청현황 · "
                                       "신학기 순번은 2026년 11월 2일(월) 10시부터 확인 · 등원희망예정월이 2027년 3월까지인 기존 신청 아동은 신학기 경합대상에 자동 포함"},
    "korea_yubo_portal": {"org": "대한민국 정책브리핑", "title": "어린이집·유치원 신청서비스 '유보통합포털'",
                          "url": "https://www.korea.kr/news/policyNewsView.do?newsId=148973659", "page_updated": None,
                          "checked": "2026-12-01", "how": "search_index",
                          "evidence": "2026년 11월 2일(월) 어린이집·유치원 신학기 신청이 시작됩니다 · 유보통합포털로 신청할 수 있습니다 · "
                                      "접속 → 회원가입·로그인 → 자녀등록 → 기관 검색 → 찜하기 → 신청 · 신청부터 결과확인까지 한 번에"},
    "law_child_2027": {"org": "국가법령정보센터", "title": "아동수당법(법률 제22101호, 2027-01-21 시행) 제5조·제9조·제10조, 제6조 삭제",
                       "url": "https://www.law.go.kr/법령/아동수당법", "page_updated": "2026-10-20", "checked": "2026-11-29", "how": "direct"},
    "seoul_night": {"org": "서울특별시", "title": "서울시 야간·휴일 소아진료 의료기관 현황",
                    "url": "https://news.seoul.go.kr/welfare/archives/556912", "page_updated": "2026-05-04", "checked": "2026-11-29", "how": "direct"},
    "nhis_guide_9_12": {"org": "국민건강보험공단", "title": "영유아 건강검진 9-12개월 보호자용 설명서(영양·구강 관리)",
                        "url": "https://www.nhis.or.kr/file/a/001/po5a/A4_E42_summary.pdf", "page_updated": None,
                        "checked": "2026-11-29", "how": "search_index",
                        "evidence": "첫 이가 나오고 6개월 이내 혹은 첫 돌이 되기 전에 치과에서 검진 … 치약은 아주 작은 양을 사용합니다. (3세 이전 쌀알 크기, 3세 이후 콩알 크기)"},
    "nhis_guide_18_24": {"org": "국민건강보험공단", "title": "영유아 건강검진 18-24개월 보호자용 설명서(안전사고 예방)",
                         "url": "https://www.nhis.or.kr/file/a/001/po5a/A4_E43_summary.pdf", "page_updated": None,
                         "checked": "2026-11-29", "how": "search_index",
                         "evidence": "36개월이 되기 전까지는 질식의 위험이 있는 땅콩, 콩, 포도, 옥수수, 사탕, 젤리 등의 알갱이 음식은 주지 않고 …"},
    "kdca_jaundice": {"org": "질병관리청 국가건강정보포털", "title": "신생아 황달", "url": "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=5723", "page_updated": "2026-05-18",
               "checked": "2026-11-30", "how": "direct"},
    "kdca_otitis": {"org": "질병관리청 국가건강정보포털", "title": "중이염", "url": "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=3568", "page_updated": "2026-08-13",
               "checked": "2026-11-30", "how": "direct"},
    "kdca_atopy": {"org": "질병관리청 국가건강정보포털", "title": "아토피피부염", "url": "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=6582", "page_updated": "2026-05-06",
               "checked": "2026-11-30", "how": "direct"},
    "kdca_toilet": {"org": "질병관리청 국가건강정보포털", "title": "소아의 대소변 가리기", "url": "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=2107", "page_updated": "2026-08-25",
               "checked": "2026-11-30", "how": "direct"},
    "kdca_stool": {"org": "질병관리청 국가건강정보포털", "title": "대변 이상", "url": "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=5722", "page_updated": "2026-05-19",
               "checked": "2026-11-30", "how": "direct"},
    "kdca_cold": {"org": "질병관리청 국가건강정보포털", "title": "감기", "url": "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=5423", "page_updated": "2026-05-12",
               "checked": "2026-11-30", "how": "direct"},
    "kdca_croup": {"org": "질병관리청 국가건강정보포털", "title": "크루프(후두염)", "url": "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn=5727", "page_updated": "2026-05-18",
               "checked": "2026-11-30", "how": "direct"},
    "kdca_hfmd_leaflet": {"org": "질병관리청", "title": "영유아에게 흔한 감염병 알아보기: 수족구병(2026. 8. 3.)",
                          "url": "https://www.kdca.go.kr/bbs/kdca/55/309631/download.do", "page_updated": "2026-08-03",
                          "checked": "2026-11-29", "how": "direct"},
    "kdca_flu_leaflet": {"org": "질병관리청", "title": "2026-2027절기 인플루엔자 예방접종 안내(예방접종 후 이상반응 포함, 2026. 9. 16.)",
                         "url": "https://kdca.go.kr/bbs/kdca/46/309776/download.do", "page_updated": "2026-09-16",
                         "checked": "2026-11-29", "how": "direct"},
    "kdca_rsv_2024": {"org": "질병관리청", "title": "호흡기세포융합바이러스 감염증 6세 미만 영유아 중심 입원환자 증가세(보도참고자료, 2024. 12. 4.)",
                      "url": "https://www.kdca.go.kr/bbs/kdca/42/239985/download.do", "page_updated": "2024-12-04",
                      "checked": "2026-11-29", "how": "direct"},
    "kdca_noro_2026": {"org": "질병관리청", "title": "노로바이러스 감염증 환자 증가, 영유아 예방수칙 준수 당부(2026. 1. 16.)",
                       "url": "https://www.kdca.go.kr/bbs/kdca/42/309764/artclView.do", "page_updated": "2026-09-30",
                       "checked": "2026-11-29", "how": "direct"},
    # ── 밤·휴일 진료 ──
    "mohw_egen": {"org": "보건복지부(대한민국 정책브리핑)", "title": "응급실 이용 전, 응급의료정보 이젠(E-Gen) 앱 먼저 활용 권고",
                  "url": "https://m.korea.kr/briefing/pressReleaseView.do?newsId=156592446", "page_updated": None,
                  "checked": "2026-11-29", "how": "search_index"},
    "nemc_icaretok": {"org": "보건복지부·국립중앙의료원", "title": "소아전문상담센터 아이안심톡(12세 이하, 24시간 의료진 상담 시범사업, 2026년까지)",
                      "url": "https://icaretok.nemc.or.kr", "page_updated": None, "checked": "2026-12-03", "how": "search_index"},
    "bokjiro_eungeup": {"org": "보건복지부 복지로", "title": "응급똑똑+소아상담센터로 24시간 안심 케어",
                        "url": "https://www.bokjiro.go.kr/ssis-tbu/cms/pc/news/promotion/1308458_1118.html",
                        "page_updated": "2025-08-14", "checked": "2026-11-29", "how": "search_index",
                        "evidence": "'소아상담센터(아e안심 Tok)'에서 '응급똑똑'앱과 연계해 증상 분류 후, 온라인 플랫폼으로 전문 의료인의 24시간 1:1 상담 제공"},
    "gov24_eungeup": {"org": "정부24", "title": "정부/지자체 앱: 응급똑똑(보건복지부)",
                      "url": "https://www.gov.kr/portal/orgSite/mobile?srchOrgCd=1352000", "page_updated": None,
                      "checked": "2026-11-29", "how": "search_index"},
}


def is_official(source_id: str) -> bool:
    src = SOURCES.get(source_id)
    return bool(src and src.get("checked") and src.get("how") in ("direct", "search_index")
                and any(d in src["url"] for d in OFFICIAL_DOMAINS))


def cite(source_id: str) -> str:
    """근거 한 줄: 기관 「제목」(수정일, 확인일·방법) 주소."""
    s = SOURCES[source_id]
    when = [f"{s['page_updated']} 수정"] if s.get("page_updated") else []
    when.append(f"{s['checked']} 원문 확인" if s["how"] == "direct" else f"{s['checked']} 검색 색인 원문 확인")
    return f"{s['org']} 「{s['title']}」({', '.join(when)}) {s['url']}"


# ── 자료 선정 기준 (3단계) ─────────────────────────────────────
# 1단계(근거): 숫자·행동 기준. 질병관리청·식약처·보건복지부·국립중앙의료원·복지로·법령 → SOURCES, OFFICIAL_DOMAINS
# 2단계(참고): 설명만. 대학병원 공개 건강정보(서울대학교병원 N의학정보, 서울아산병원). 링크와 기관 이름만 보여 주고,
#              숫자·용량·기준은 쓰지 않으며 원문 문장을 옮기지 않는다. 1단계와 다르면 1단계를 따른다.
#              넣는 조건: 그 주제와 같은 병·같은 나이대를 다루는 글(성인 위주 글, 영상, 칼럼처럼 내용 대조가 어려운 것은 넣지 않음).
#              맞는 글이 없으면 억지로 붙이지 않는다(RSV·중이염·이유식·발달·대소변·접종 이상반응은 2단계 링크 없음).
# 3단계(제외): 의학 교과서·논문·블로그·카페·광고·언론 기사. 쓰지 않는다.
TIERS = {1: "공식 기관(숫자·행동 기준)", 2: "대학병원 공개 건강정보(설명 참고용)", 3: "제외(교과서·논문·블로그·광고·기사)"}
REFERENCE_DOMAINS = ("snuh.org", "amc.seoul.kr")

_SNUH = "https://www.snuh.org/health/nMedInfo/nView.do?medid="
_SNUH_ORG = "서울대학교병원 N의학정보"
REF_CHECKED = "2026-12-07"          # 주소와 제목을 확인한 날. scripts/check_references.py로 다시 확인한다.

# 주제 → [(기관, 자료 제목, 주소, 아이모아가 쓴 한 줄 소개)]. 소개에는 숫자를 쓰지 않는다(테스트로 지킨다).
REFERENCES: dict[str, list[tuple[str, str, str, str]]] = {
    "sleep_safety": [(_SNUH_ORG, "영아돌연사증후군", _SNUH + "AA001373", "위험 요인과 예방을 대학병원이 풀어 쓴 설명")],
    "safety": [(_SNUH_ORG, "영유아 응급상황", _SNUH + "AA001415", "아이들이 응급실에 오는 흔한 상황과 대처 설명")],
    "oral_care": [(_SNUH_ORG, "다발성 우식증", _SNUH + "AA001154", "밤중 수유·잦은 간식과 유아 충치의 관계 설명")],
    "febrile_seizure": [(_SNUH_ORG, "열성 경련", "https://www.snuh.org/health/nMedInfo/nView.do?category=DIS&medid=AA000087",
                         "원인·경과·재발에 대한 대학병원 설명")],
    "croup": [(_SNUH_ORG, "급성 폐쇄성 후두염(크루프)", _SNUH + "AA000166", "개 짖는 듯한 기침의 원인과 경과 설명")],
    "cold": [(_SNUH_ORG, "감기", _SNUH + "AA000002", "감기의 원인과 합병증, 감기약에 대한 대학병원 설명")],
    "jaundice": [(_SNUH_ORG, "신생아 황달", _SNUH + "AA000086", "생리적 황달과 치료가 필요한 황달의 차이 설명")],
    "atopy": [(_SNUH_ORG, "아토피 피부염", _SNUH + "AA000394", "원인·악화 요인·치료를 정리한 대학병원 설명")],
    "stool": [(_SNUH_ORG, "영유아 장염", _SNUH + "AA001409", "아이 설사의 흔한 원인과 치료 설명")],
    "hfmd": [(_SNUH_ORG, "영유아 수족구병", _SNUH + "AA001497", "증상·경과·드문 합병증 설명")],
    "norovirus": [(_SNUH_ORG, "노로 바이러스", _SNUH + "AA000005", "전파 경로와 회복 과정 설명")],
    "fever": [(_SNUH_ORG, "소아 발열", _SNUH + "AC000168", "아이가 열이 나는 흔한 원인을 정리한 설명")],
}


def references(topic_key: str) -> list[tuple[str, str, str, str]]:
    """2단계 참고 자료. 주소가 REFERENCE_DOMAINS인 것만 돌려준다."""
    return [r for r in REFERENCES.get(topic_key, []) if any(d in r[2] for d in REFERENCE_DOMAINS)]
