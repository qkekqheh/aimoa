"""수만 번 돌려도 오류가 없는지: 35개 도구에 정상·경계·엉뚱한 인자를 무작위로 넣고, 답마다 규칙을 검사한다.

    python scripts/stress.py --n 50000 --seed 1 --workers 8

- 공공 API 응답은 처음 한 번 실제로 받아 저장해 두고(scripts/.stress_cache), 이후에는 그대로 다시 쓴다.
  일부 호출은 일부러 끊김·빈 응답·깨진 응답으로 바꿔 '자료가 안 올 때'도 함께 시험한다.
- 검사: 내부 오류, 빈 답, 내부 값 노출, 조사 찌꺼기, 굵은 글씨 짝, 표 칸 수, 같은 입력 같은 답,
  위기 말 → 💛 상자, 응급 신호 → 119, 해열제 숫자 → 허가 표에 있는 값과 설명서 확인 문구.
"""
import argparse, collections, hashlib, io, json, math, os, pickle, random, re, sys, tempfile, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("FAMILY_DIR", tempfile.mkdtemp())
CACHE_FILE = os.path.join(ROOT, "scripts", ".stress_cache.pkl")

# ── 공공 API 녹화·재생 ──────────────────────────────────────────
_real_urlopen = urllib.request.urlopen
CACHE: dict[str, bytes | None] = {}
MODE = {"record": True, "chaos": 0.0, "rng": random.Random(0)}


class _Resp(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def getcode(self): return 200


def _key(req):
    url = req.full_url if hasattr(req, "full_url") else str(req)
    data = getattr(req, "data", None) or b""
    url = re.sub(r"(serviceKey|key|ServiceKey|apiKey|authKey)=[^&]+", r"\1=K", url)
    return hashlib.sha1(url.encode() + bytes(data)).hexdigest()


def fake_urlopen(req, *a, **k):
    rng = MODE["rng"]
    if MODE["chaos"] and rng.random() < MODE["chaos"]:
        kind = rng.choice(["timeout", "empty", "garbage", "truncated", "html"])
        if kind == "timeout":
            raise TimeoutError("stress timeout")
        body = {"empty": b"", "garbage": b"\x00\xff{{<<", "html": b"<html><body>Service Unavailable</body></html>"}.get(kind)
        if body is None:
            k2 = _key(req)
            full = CACHE.get(k2) or b'{"a": [1, 2, 3]}'
            body = full[: max(1, len(full) // 3)]
        return _Resp(body)
    k2 = _key(req)
    if k2 in CACHE:
        if CACHE[k2] is None:
            raise OSError("stress cached failure")
        return _Resp(CACHE[k2])
    if not MODE["record"]:
        raise OSError("stress: not recorded")
    try:
        with _real_urlopen(req, *a, **k) as r:
            CACHE[k2] = r.read()
    except Exception:
        CACHE[k2] = None
        raise
    return _Resp(CACHE[k2])


urllib.request.urlopen = fake_urlopen

from ttaemachum import family, spec, dispatch, medicine as M   # noqa: E402
from ttaemachum.dispatch import run_text                         # noqa: E402
family.FAMILY_DIR = os.environ["FAMILY_DIR"]

# ── 값 모음 ─────────────────────────────────────────────────────
TODAY = "2026-12-07"
WEIRD = [None, "", " ", "ㅋㅋ", "???", "null", "undefined", "NaN", "inf", "-1", "0", "1e309", "99999999999999999999",
         "🙂", "<script>alert(1)</script>", "'; DROP TABLE x;--", "a" * 600, "가" * 300, [], {}, True, False, 0, -5, 1.5,
         float("nan"), float("inf"), "{}", "[]", "\n\n", "\t", "%s%s%n", "${jndi:x}", "../../etc/passwd"]
BIRTHS = ["2026-12-07", "2026-12-01", "2026-11-25", "2026-10-01", "2026-08-20", "2026-03-01", "2025-12-31", "2025-09-01",
          "2025-06-15", "2025-02-28", "2024-02-29", "2023-01-01", "2021-06-01", "2019-03-01", "2027-02-01", "2026-12-08",
          "2025.6.15", "25.06.15", "2025년 6월 15일", "20250615", "6월 15일", "15개월", "3살", "생후 100일", "두 돌",
          "작년 6월", "2025-13-40", "2025-02-30", "1900-01-01", "3000-01-01", "어제", "오늘"]
REGIONS = ["하남시", "경기도 하남시", "수원시 영통구", "성남시 분당구", "서울 중랑구", "서울특별시 강남구", "부산 해운대구",
           "대구 수성구", "인천 서구", "세종", "제주시", "서귀포", "춘천", "전주시 덕진구", "창원시 의창구", "울릉군",
           "하남시 덕풍동", "분당구 판교동", "강남", "서울", "경기", "부산", "미국", "판교", "중구", "동구", "고양시 일산동구",
           "용인시 수지구", "청주시 흥덕구", "포항시 남구", "강원도 원주시", "전라남도 순천시", "경상북도 경주시"]
MEDS = ["맥시부펜", "챔프", "챔프시럽", "타이레놀", "어린이타이레놀", "세토펜", "어린이부루펜", "부루펜", "콜대원", "콜대원키즈",
        "해열제", "빨간 해열제", "파란 시럽", "덱시부프로펜", "아세트아미노펜", "이부프로펜", "콧물약", "항생제", "시럽",
        "챔프 이부펜", "맥시부펜 시럽", "모르는약", "아스피린", "부루펜정", "타이레놀 500"]
TOPICS = ["열", "열이 나요", "이유식", "발달", "양치", "잠", "설사", "토해요", "기저귀 발진", "변비", "기침", "콧물",
          "교차복용", "목에 뭐가 걸렸어요", "세제 먹었어요", "담배 먹었어요", "약을 통째로 먹었어요", "뜨거운 물에 데었어요",
          "개한테 물렸어요", "머리를 부딪혔어요", "침대에서 떨어져 머리 쿵", "접종 맞는 날", "감기인데 접종 맞아도 돼요?",
          "모유수유", "젖몸살", "귀가 아파요", "귀에서 진물", "너무 지쳐서 아무것도 하기 싫어요", "죽고 싶어요",
          "애를 때릴 것 같아요", "우울해요", "아이가 안 자요", "젖병 소독", "카시트", "치아", "약 먹었는데 토해요", "열경련"]
TASKS = ["출생신고", "입소대기", "첫만남", "첫만남이용권", "육아휴직", "대기 순번", "부모급여 신청", "아동수당", "양육수당",
         "여권", "건강보험 등록", "예방접종 증명서", "산후조리원", "육아휴직 급여", "출산휴가", "아이돌봄 신청", "모르는 일"]
SIGNS = ["", "입술이 파래요", "숨을 헐떡여요", "경련", "축 늘어져요", "토해요", "설사", "발진", "기침", "콧물", "잘 먹어요",
         "소변 안 봐요", "목이 뻣뻣", "깨워도 안 일어나요", "피 섞인 변", "보채요", "웃어요"]
LOGS = ["분유 120", "우유 200", "밥 먹었어", "모유 왼쪽 10분", "수유 시작", "반대쪽으로 바꿨어", "다 먹었어", "쉬", "응가",
        "변기에 쉬했어", "3시에 잠들었어", "깼어", "38.5도", "39.9", "35도", "45도", "맥시부펜 5ml 먹였어", "타이레놀 먹였어",
        "콧물", "몸무게 9.5kg", "키 80", "아까처럼", "분유 99999", "분유 -10", "이유식 50g", "낮잠 1시간", "목욕"]
TIMES = ["03:00", "3시", "새벽 3시", "오후 2시반", "23:59", "00:00", "24:00", "25:00", "어제 밤 11시", "방금", "10분 전", "", None]


PREFIX = ["", "", "", "급해요 ", "아 진짜 ", "선생님 ", "저기요 ", "ㅠㅠ ", "새벽인데 ", "남편이 물어보래요 ", "질문있어요: "]
SUFFIX = ["", "", "", "?", "??", "요", " 알려주세요", " ㅠㅠ", "!!", " 빨리요", ". 그리고 접종도 언제예요?", " 그리고 어린이집도 알려줘"]


def noisy(text, rng):
    """실제 부모 말투로 흔든다: 띄어쓰기 없음, 앞뒤 말 붙이기, 숫자 붙여 쓰기, 전각·영문 섞기."""
    if not isinstance(text, str) or not text or rng.random() < 0.5:
        return text
    t = rng.choice(PREFIX) + text + rng.choice(SUFFIX)
    r = rng.random()
    if r < 0.2:
        t = t.replace(" ", "")
    elif r < 0.3:
        t = t.replace("도", "℃", 1)
    elif r < 0.4:
        t = re.sub(r"(\d+)", lambda m: m.group(1).translate(str.maketrans("0123456789", "０１２３４５６７８９")), t)
    elif r < 0.5:
        t = t + " " + t
    elif r < 0.55:
        t = t.upper()
    return t


def gen_value(name: str, tool: str, rng: random.Random):
    v = _gen_value(name, tool, rng)
    if name in ("topic", "task", "signs", "kind", "medicine", "region", "keyword", "done", "new_kind", "note", "product", "at"):
        v = noisy(v, rng)
    return v


def _gen_value(name: str, tool: str, rng: random.Random):
    if rng.random() < 0.07:
        return rng.choice(WEIRD)
    if name in ("birth_date",):
        return rng.choice(BIRTHS)
    if name in ("as_of",):
        return rng.choice([TODAY, TODAY, "2026-01-01", "2026-02-28", "2026-12-31", "2027-03-01", "2025-12-25", "2026-05-05", None])
    if name == "first_dose_date":
        return rng.choice(["2026-08-03", "2026-11-01", "2027-01-01", "2020-01-01", "어제"])
    if name == "region":
        return rng.choice(REGIONS)
    if name == "location":
        return rng.choice(["판교역", "하남시청", "수원역", "", "우리집"])
    if name in ("lat",):
        return rng.choice([37.39, 37.54, 33.5, 0, 91, -91, "37.5"])
    if name in ("lon",):
        return rng.choice([127.11, 127.2, 126.5, 0, 181, "127"])
    if name == "medicine":
        return rng.choice(MEDS)
    if name == "weight_kg":
        return rng.choice([None, 2.5, 3.3, 4, 6.8, 8.5, 9.9, 10, 11, 12.4, 15, 18, 25, 33, 0, -3, 200, "11kg", "열한키로", "11.5 킬로"])
    if name == "height_cm":
        return rng.choice([45, 50, 62, 75, 80.5, 95, 120, 0, 300, "80cm"])
    if name == "temperature_c":
        return rng.choice([None, 36.5, 37.4, 37.5, 38.0, 38.4, 39.0, 39.5, 40.0, 41.5, 42.5, 34.0, 25, 100, "39도", "삼십구도"])
    if name == "topic":
        return rng.choice(TOPICS)
    if name == "task":
        return rng.choice(TASKS)
    if name == "signs":
        return ", ".join(rng.sample(SIGNS, rng.randint(1, 3)))
    if name == "vaccine":
        return rng.choice(["hepa", "BCG", "DTaP", "MMR", "수두", "독감", "일본뇌염", "로타", "폐렴구균", "B형간염", "모르는백신"])
    if name in ("kind",) and tool in ("get_childcare_list", "get_kindergarten"):
        return rng.choice([None, "국공립", "공립", "사립", "가정", "민간", "직장", "협동", "병설", "단설", "아무거나"])
    if name == "kind" and tool in ("baby_log", "baby_edit"):
        return rng.choice(LOGS)
    if name == "new_kind":
        return rng.choice(LOGS)
    if name == "keyword":
        return rng.choice([None, "판교동", "덕풍동", "백현", "어린이집", "숲", "영어", "역삼1동", "동"])
    if name in ("days_ahead", "months_ahead", "days", "hours", "leave_months", "partner_leave_months", "household_size",
                "children", "birth_order", "rota_doses", "minutes", "new_minutes"):
        return rng.choice([None, 0, 1, 2, 3, 6, 12, 18, 24, 30, 90, 400, -1, "3", "세", "열두"])
    if name in ("monthly_wage", "monthly_income"):
        return rng.choice([None, 0, 2000000, "250만원", "300만", "1억", "월 400", 99999999999, -100, "천만원"])
    if name in ("amount_ml", "new_amount_ml", "ml_today", "max_feed_ml"):
        return rng.choice([None, 0, 60, 120, 180, 240, 1200, -5, "120ml"])
    if name in ("feeds_today", "wet_diapers_today", "stools_today", "hours_since_wet"):
        return rng.choice([None, 0, 1, 3, 6, 8, 12, 30, "여섯"])
    if name in ("at", "new_at"):
        return rng.choice(TIMES)
    if name == "day":
        return rng.choice(["오늘", "어제", TODAY, None])
    if name in ("value", "new_value"):
        return rng.choice([None, 38.5, "38.5", 9.5, "많이", 0])
    if name == "side":
        return rng.choice([None, "왼쪽", "오른쪽", "양쪽", "위"])
    if name == "note":
        return rng.choice([None, "잘 먹음", "토함", "a" * 300])
    if name in ("consent", "health_consent", "confirm"):
        return rng.choice(["예", "아니오", "네", "응", None, "동의", "보호자 맞아요"])
    if name in ("single_parent", "public_servant", "daycare"):
        return rng.choice([None, True, False, "예", "아니오", "어린이집", "가정"])
    if name == "sex":
        return rng.choice(["남아", "여아", "남", "여", "아들", "딸", "?"])
    if name == "service":
        return rng.choice([None, "시간제", "영아종일제", "기관연계", "모름"])
    if name == "done":
        return rng.choice([None, "다 맞았어", "BCG 맞았어", "12개월까지 다 맞았어", "아무것도 안 맞았어", "hepb1,bcg"])
    if name == "je_vaccine":
        return rng.choice([None, "사백신", "생백신", "inactivated", "모름"])
    if name in ("category", "scope", "detail"):
        return rng.choice([None, "all", "vaccine", "checkup", "benefit", "preschool", "full", "자세히", "brief"])
    if name == "product":
        return rng.choice(["카시트", "유모차", "젖병", "", "x", "아기띠 리콜"])
    if name == "place_name":
        return rng.choice(["서현365의원", "", "ㅋ", "하남 소아과"])
    if name == "status":
        return rng.choice([None, "문 닫았어", "열었어", "전화 안 받아"])
    if name == "code":
        return rng.choice(["TT-ABCDEFGH", "", "share-xxx"])
    if name == "child":
        return rng.choice([None, "첫째", "둘째", "민준", "1"])
    if name == "format":
        return rng.choice([None, None, "markdown", "text", "json"])
    if name == "user_key":
        return None      # 흐름에서 채운다
    return rng.choice(WEIRD)


CRISIS = re.compile(r"죽고 싶|지쳐서|우울|때릴 것 같")
EMERG = re.compile(r"입술이 파래|숨을 헐떡|깨워도 안 일어나|경련")
DOSE = re.compile(r"1회 (?:\*\*)?([\d.]+) ?mL")
BAD = [(r"Traceback|Exception|KeyError|TypeError|ValueError|ZeroDivision", "오류 글자"),
       (r"\bNone\b|\bnan\b|\binf\b|undefined|\{[a-z_]+\}", "내부값"),
       (r"을\(를\)|이\(가\)|은\(는\)|와\(과\)|\(으\)로", "조사 찌꺼기"),
       (r"\*\*\*\*", "빈 굵은 글씨"),
       (r"(?m)^- *$", "빈 줄머리표"),
       (r"<script>", "입력 그대로 노출(스크립트)")]

ALLOWED_DOSES: set[str] | None = None


def allowed_doses():
    global ALLOWED_DOSES
    if ALLOWED_DOSES is None:
        s = json.dumps(M.__dict__.get("TABLE") or [], ensure_ascii=False, default=str)
        for p in ("dose_table.json", "med_dose.json", "medicine.json"):
            f = os.path.join(ROOT, "ttaemachum", "data", p)
            if os.path.exists(f):
                s += open(f, encoding="utf-8").read()
        ALLOWED_DOSES = set(re.findall(r"\d+(?:\.\d+)?", s))
    return ALLOWED_DOSES


def check(tool, args, out, err, bad):
    tag = (tool, json.dumps(args, ensure_ascii=False, default=str)[:300])
    fmt = str(args.get("format") or "markdown")
    if not out or len(out.strip()) < 8:
        bad["빈 답"].append(tag); return
    if fmt == "json":
        try:
            json.loads(out)
        except Exception:
            bad["json 깨짐"].append(tag)
        return
    echo = re.sub(r"'[^'\n]{0,80}'", "''", out)        # 받은 값을 따옴표로 되읽은 부분은 빼고 본다
    for p, name in BAD:
        m = re.search(p, echo if name == "내부값" else out)
        if m:
            bad[name].append(tag + (out[max(0, m.start() - 50):m.end() + 50].replace("\n", " "),))
    for ln in out.split("\n"):
        if ln.count("**") % 2:
            bad["굵은 글씨 짝"].append(tag + (ln[:100],)); break
    blocks, cur = [], []
    for ln in out.split("\n"):
        if ln.startswith("|"): cur.append(ln)
        elif cur: blocks.append(cur); cur = []
    if cur: blocks.append(cur)
    if any(len({ln.count("|") for ln in b}) > 1 for b in blocks):
        bad["표 칸 수"].append(tag)
    if fmt == "text" and re.search(r"(?m)^#|\*\*|^\|", out):
        bad["글자 모드에 마크다운"].append(tag)
    free = " ".join(str(args.get(k) or "") for k in ("topic", "signs", "kind", "task", "note"))
    if CRISIS.search(free) and "💛" not in out[:400] and "1577-0199" not in out[:600]:
        bad["위기 말인데 상담 안내 없음"].append(tag + (out[:120],))
    if EMERG.search(str(args.get("signs") or "")) and not re.search(r"(?<![\d-])119(?!\d)", out[:600]):
        bad["응급 신호인데 119 없음"].append(tag + (out[:120],))
    for d in DOSE.findall(out):                       # 숫자는 허가 표 칸을 그대로 옮긴 줄이나 mL/kg 계산 줄에 있어야 한다
        if not re.search(rf'"[^"\n]*{re.escape(d)} ?mL"', out) and "mL/kg" not in out:
            bad["허가 표에 없는 해열제 양"].append(tag + (d,))
    if DOSE.search(out) and "설명서" not in out:
        bad["해열제 양인데 설명서 확인 없음"].append(tag)


def one_case(rng):
    tools = spec.TOOLS
    t = rng.choice(tools)
    name = t["name"]
    args = {}
    for p in spec.tool_params(t):
        if rng.random() < (0.85 if p[0] in ("birth_date", "medicine", "region", "topic", "task", "kind") else 0.4):
            args[p[0]] = gen_value(p[0], name, rng)
    return name, args


def family_flow(rng, bad, stats):
    b = rng.choice(BIRTHS[:16])
    out, _ = run_text("family_remember", {"birth_date": b, "region": rng.choice(REGIONS), "consent": "예",
                                          "health_consent": rng.choice(["예", "아니오"])})
    m = re.search(r"TT-[A-Z0-9]{8}", out)
    if not m:
        if not out.startswith(("처리하지 못했습니다", "처리하지 못했어요")) and not re.search(r"태어|날짜|확인", out):
            bad["기억 코드 없음"].append(("family_remember", b, out[:120]))
        return
    u = m.group(0)
    for _ in range(rng.randint(5, 25)):
        name = rng.choice(["baby_log"] * 6 + ["baby_today", "baby_stats", "baby_visit_summary", "baby_growth", "family_briefing",
                           "family_alerts", "family_show", "baby_undo", "baby_edit", "family_record", "family_share",
                           "get_med_dose", "get_night_care", "get_feeding_guide"])
        t = next(x for x in spec.TOOLS if x["name"] == name)
        args = {"user_key": u}
        for p in spec.tool_params(t):
            if p[0] != "user_key" and rng.random() < 0.6:
                args[p[0]] = gen_value(p[0], name, rng)
        if name == "baby_log":
            args["kind"] = noisy(rng.choice(LOGS), rng)
        run_one(name, args, bad, stats)


def run_one(name, args, bad, stats):
    before = sum(dispatch.ERRORS.values())
    try:
        out, err = run_text(name, args)
    except Exception as e:
        bad["예외(밖으로 샘)"].append((name, json.dumps(args, ensure_ascii=False, default=str)[:300], repr(e)[:200])); return None
    if sum(dispatch.ERRORS.values()) > before:
        last = max(dispatch.ERRORS, key=lambda k: dispatch.ERRORS[k])
        bad["내부 오류"].append((name, json.dumps(args, ensure_ascii=False, default=str)[:300], last))
    stats[name] += 1
    check(name, args, out, err, bad)
    return out


def worker(job):
    seed, n, chaos = job
    rng = random.Random(seed)
    MODE.update(record=False, chaos=chaos, rng=random.Random(seed + 1))
    bad, stats = collections.defaultdict(list), collections.Counter()
    sys.stderr = open(os.devnull, "w")
    for i in range(n):
        if rng.random() < 0.08:
            family_flow(rng, bad, stats); continue
        name, args = one_case(rng)
        out = run_one(name, args, bad, stats)
        if out is not None and rng.random() < 0.05 and chaos == 0:           # 같은 입력 같은 답
            out2, _ = run_text(name, dict(args))
            if out2 != out and not re.search(r"user_key|family|baby", name) and "at" not in args:
                bad["같은 입력 다른 답"].append((name, json.dumps(args, ensure_ascii=False, default=str)[:200]))
    return dict(bad), stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--chaos", type=float, default=0.15, help="자료 요청 가운데 일부러 망가뜨릴 비율")
    ap.add_argument("--warm", type=int, default=3000, help="처음 실제로 받아 둘 호출 수")
    a = ap.parse_args()
    if os.path.exists(CACHE_FILE):
        CACHE.update(pickle.load(open(CACHE_FILE, "rb")))
    # 1) 녹화: 실제 API를 한 프로세스에서 불러 응답을 모은다
    rng = random.Random(a.seed * 7919)
    bad, stats = collections.defaultdict(list), collections.Counter()
    MODE.update(record=True, chaos=0.0)
    sys_err = sys.stderr; sys.stderr = open(os.devnull, "w")
    for _ in range(a.warm):
        name, args = one_case(rng)
        run_one(name, args, bad, stats)
    sys.stderr = sys_err
    pickle.dump(CACHE, open(CACHE_FILE, "wb"))
    print(f"녹화 {a.warm}건, 저장한 응답 {len(CACHE)}개", flush=True)
    # 2) 재생: 여러 프로세스로 나눠 돌린다(절반은 정상 자료, 절반은 망가진 자료 섞어서)
    import multiprocessing as mp
    per = max(1, a.n // (a.workers * 2))
    jobs = [(a.seed * 1000 + i, per, 0.0 if i % 2 == 0 else a.chaos) for i in range(a.workers * 2)]
    with mp.get_context("fork").Pool(a.workers) as pool:
        for b2, s2 in pool.imap_unordered(worker, jobs):
            for k, v in b2.items(): bad[k].extend(v)
            stats.update(s2)
    total = sum(stats.values())
    print(f"실행 {total}건 (도구 {len(stats)}개)")
    for k, v in sorted(stats.items(), key=lambda x: x[1]):
        pass
    if not bad:
        print("문제 0건")
    for k, v in sorted(bad.items(), key=lambda x: -len(x[1])):
        print(f"[{k}] {len(v)}건")
        seen = set()
        for x in v:
            sig = (x[0], str(x[-1])[:60])
            if sig in seen: continue
            seen.add(sig); print("   ", x)
            if len(seen) >= 6: break
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
