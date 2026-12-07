"""육아 비서: 아이 기본 정보와 '맞은 접종·받은 검진' 기록을 기억한다.

- 이용자가 동의(consent)했을 때만 저장한다. 저장하는 것: 아이 부르는 말(첫째·둘째·태명), 생년월일(또는 예정일),
  출생 순위, 사는 시·군·구, 이용자가 말한 접종·검진 완료 기록(말한 그대로의 짧은 문구).
- 저장하지 않는 것: 이름·주민등록번호·주소·연락처, 증상·체온·키·몸무게 같은 건강 상태 기록.
- 사용자 식별값(user_key)은 빌더가 주는 값을 그대로 쓰지 않고 소금을 친 SHA-256으로 바꿔 파일 이름으로 쓴다.
- '잊어줘'(forget)로 언제든 지우고, 마지막으로 쓴 지 FAMILY_TTL_DAYS(기본 365)일이 지나면 읽을 때 지운다.
- 저장소는 FAMILY_DIR(기본 data/family). 서버리스(Lambda)처럼 디스크가 사라지는 곳에서는 지속 저장소 경로를 넣는다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import date

# Lambda의 코드 폴더는 읽기 전용이라, FAMILY_DIR을 넣지 않았으면 /tmp를 쓴다(인스턴스가 바뀌면 사라지므로 운영에서는 꼭 지속 저장소를 넣는다).
FAMILY_DIR = os.environ.get("FAMILY_DIR") or (
    "/tmp/aittaemachum-family" if os.environ.get("AWS_LAMBDA_FUNCTION_NAME") else os.path.join(os.path.dirname(__file__), "data", "family"))


def _writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".write_test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


# 저장소에 쓸 수 없으면(읽기 전용 디스크·잘못된 경로) 임시 폴더로 바꾸고, 그것도 안 되면 WRITABLE=False로 알린다.
WRITABLE = _writable(FAMILY_DIR)
if not WRITABLE:
    import sys as _sys
    import tempfile as _tf
    _fallback = os.path.join(_tf.gettempdir(), "aimoa-family")
    print(f"[아이모아] 경고: 기억 저장소({FAMILY_DIR})에 쓸 수 없어 임시 폴더({_fallback})를 씁니다.", file=_sys.stderr)
    FAMILY_DIR = _fallback
    WRITABLE = _writable(FAMILY_DIR)
# 기록이 서버를 다시 띄워도 남는 곳인지(/health·시작 로그에서 확인)
PERSISTENT = WRITABLE and not FAMILY_DIR.startswith(("/tmp", "/var/tmp"))
if not PERSISTENT and os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
    import sys as _sys
    print(f"[아이모아] 경고: 기억 저장소가 임시 폴더({FAMILY_DIR})입니다. 서버가 바뀌면 기록·기억 코드가 사라집니다. "
          "운영에서는 FAMILY_DIR에 지속 저장소를 넣으세요.", file=_sys.stderr)
MAX_CHILDREN = 6
MAX_RECORDS = 60
NAME_RE = re.compile(r"^[가-힣A-Za-z0-9 ·]{1,12}$")


# ── 저장 파일 암호화(민감정보 안전성 확보, 개인정보 보호법 제23조 제2항·제29조) ─────────
# FAMILY_KEY(Fernet 키, `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`)를
# 환경 변수에 넣으면 저장 파일 내용을 암호화한다. 예전에 평문으로 저장한 파일도 그대로 읽고, 다음 저장 때 암호화한다.
_FERNET = None


def _fernet():
    global _FERNET
    key = os.environ.get("FAMILY_KEY", "").strip()
    if not key:
        return None
    if _FERNET is None:
        from cryptography.fernet import Fernet       # 키를 넣었으면 cryptography가 꼭 있어야 한다(없으면 여기서 멈춘다)
        _FERNET = Fernet(key.encode())
    return _FERNET


def encryption_on() -> bool:
    return bool(os.environ.get("FAMILY_KEY", "").strip())


def _read_json(path: str):
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:1] != b"{" and raw[:1] != b"[":
        fn = _fernet()
        if fn is None:
            raise FamilyError("저장한 기록을 열 열쇠가 없습니다.", "서버의 FAMILY_KEY 설정을 확인해 주세요.")
        raw = fn.decrypt(raw)
    return json.loads(raw.decode("utf-8"))


def _write_json(path: str, data) -> None:
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    fn = _fernet()
    with open(path, "wb") as f:
        f.write(fn.encrypt(raw) if fn else raw)


# 동의 받을 때 알릴 것(개인정보 보호법 제15조제2항: 목적·항목·보유기간·거부할 권리와 불이익,
# 제23조: 민감정보(건강)는 따로 동의, 제22조의2: 만 14세 미만 아동은 법정대리인 동의와 그 확인)
CONSENT_VERSION = "2026-12-01"
CONSENT_TEXT = (
    "### 저장하기 전에 알려 드려요(보호자 동의)\n\n"
    "- **이 아이의 보호자(법정대리인)이신가요?** 만 14세 미만 아이의 정보는 보호자만 동의할 수 있어요.\n"
    "- **① 기억하기** — 목적: 다음에 다시 묻지 않고 접종·검진·지원금 기한과 육아 기록을 챙겨 드리기 위해 · "
    "항목: 아이 부르는 말, 생년월일(또는 예정일), 출생 순위, 사는 시·군·구, 맞혔다고 말한 접종·검진, 수유·잠·기저귀 기록 · "
    "보유 기간: 마지막으로 쓴 날부터 1년(그 전이라도 \"기억한 거 지워 줘\"라고 하면 바로 지워요)\n"
    "- **② 건강 기록(민감정보, ①과 따로 동의)** — 목적: 진료 때 보여 줄 기록, 해열제 간격·하루 최대 확인 · "
    "항목: 체온, 먹인 약의 이름·시각·양, 증상, 병원 방문, 키·몸무게 · 보유 기간: ①과 같음(②만 거두면 건강 기록만 지워요)\n"
    "- **동의하지 않아도 돼요.** 거부하면 기억·기록 기능만 쓸 수 없고, 아플 때 갈 곳·해열제 양·지원금 같은 안내는 그대로 쓸 수 있어요.\n"
    "- 이름·주민등록번호·주소·연락처는 받지 않아요. 기록은 답을 만들 때 이 대화의 AI가 읽는 것 말고는 다른 곳에 주지 않아요.\n\n"
    "\"보호자예요, ① 예 ② 예\"처럼 답해 주세요.\n")


class FamilyError(ValueError):
    def __init__(self, message: str, how_to_fix: str = ""):
        super().__init__(message)
        self.how_to_fix = how_to_fix


def _ttl_days() -> int:
    try:
        return int(os.environ.get("FAMILY_TTL_DAYS") or 365)
    except ValueError:
        return 365


_CODE = re.compile(r"\s*(?:내\s*코드\s*)?tt\s*[-_.·\s]?\s*([a-z0-9]{4})\s*[-_.·\s]?\s*([a-z0-9]{4})\s*", re.I)


def norm_key(user_key) -> str:
    """기억 코드는 대소문자·하이픈·띄어쓰기를 가리지 않는다: 'tt 7ghr rlnp', 'TT7GHRRLNP' → 'TT-7GHRRLNP'."""
    key = str(user_key or "").strip()
    m = _CODE.fullmatch(key)
    if m:
        return f"TT-{m.group(1)}{m.group(2)}".upper()
    squeezed = re.sub(r"^내\s*코드", "", key)
    squeezed = re.sub(r"[\s\-_.·]", "", squeezed)        # 'TT-VUA LNTS9'처럼 아무 데나 띄어 써도
    if re.fullmatch(r"(?i)tt[a-z0-9]{8}", squeezed):
        return "TT-" + squeezed[2:].upper()
    return key


def _path(user_key: str) -> str:
    key = norm_key(user_key)
    if len(key) < 8:
        raise FamilyError("누구의 기록인지 알 수 없어 열지 못했습니다.",
                          "처음이면 아이 생년월일을 알려 주시고 기억에 동의해 주세요(기억 코드를 만들어 드려요). 이미 코드가 있으면 \"내 코드 TT-…\"라고 알려 주세요.")
    salt = os.environ.get("FAMILY_SALT", "aittaemachum")
    h = hashlib.sha256(f"{salt}:{key}".encode("utf-8")).hexdigest()[:40]
    return os.path.join(FAMILY_DIR, f"{h}.json")


_NEW_OK = __import__("threading").local()


# 기억 코드 추측 막기: 없는 코드를 짧은 시간에 많이 넣으면 잠시 모든 코드 조회를 멈춘다
CODE_FAIL_MAX = int(os.environ.get("CODE_FAIL_MAX", "30"))
CODE_FAIL_WINDOW = 600


def _fails_path() -> str:
    return os.path.join(FAMILY_DIR, ".code_fails.json")


def _recent_fails(now: float) -> list:
    try:
        with open(_fails_path(), encoding="utf-8") as f:
            return [t for t in json.load(f) if now - t < CODE_FAIL_WINDOW]
    except (OSError, ValueError, TypeError):
        return []


def _note_fail(now: float) -> None:
    v = _recent_fails(now) + [now]
    try:
        os.makedirs(FAMILY_DIR, exist_ok=True)
        tmp = f"{_fails_path()}.{os.getpid()}.{_th.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(v[-(CODE_FAIL_MAX * 2):], f)
        os.replace(tmp, _fails_path())
    except OSError:
        pass


def load(user_key: str) -> dict:
    p = _path(user_key)
    is_code = norm_key(user_key).startswith("TT-") and not getattr(_NEW_OK, "on", False)
    if not os.path.exists(p):
        # 틀린 코드가 몰리면 틀린 코드에만 잠시 멈춤(맞는 코드를 가진 가족은 막지 않는다: 남이 일부러 틀려도 우리 가족 기록은 계속 쓸 수 있게).
        # 코드는 32가지 글자 8자리(약 1조 가지)라 이 속도로는 맞혀 볼 수 없다.
        if is_code and len(_recent_fails(time.time())) >= CODE_FAIL_MAX:
            raise FamilyError("지금은 기억 코드를 확인할 수 없어요(틀린 코드가 짧은 시간에 너무 많이 들어왔어요).",
                              "10분쯤 뒤에 다시 시도해 주세요. 그동안 기록 없이 쓰는 기능은 그대로 쓸 수 있어요.")
        if is_code:
            _note_fail(time.time())
            raise FamilyError(f"기억 코드 {norm_key(user_key)}를 찾지 못했습니다.",
                              "코드를 다시 확인해 주세요(대소문자·띄어쓰기는 상관없어요). 1년 동안 쓰지 않았다면 지워졌을 수 있어요. "
                              "기억 없이도 바로 쓸 수 있어요: 아이 생년월일만 다시 알려 주시면 그대로 답해 드리고, 원하시면 새로 기억해 둘게요.")
        return {"children": [], "updated": None}
    data = _read_json(p)
    if data.get("link"):                              # 가족 공유로 들어온 이용자: 함께 쓰는 파일을 읽는다
        if not _link_alive(data):
            return {"children": [], "updated": None}
        return _read_json(data["link"])
    if data.get("updated") and time.time() - data["updated"] > _ttl_days() * 86400:
        os.remove(p)                                  # 오래 쓰지 않은 기억은 지운다
        return {"children": [], "updated": None}
    return data


def purge_expired(now: float | None = None, force: bool = False) -> int:
    """보유 기간(마지막으로 쓴 날부터 FAMILY_TTL_DAYS일)이 지난 기억을 디스크에서 지운다.

    다시 들어오지 않는 이용자의 파일도 남지 않게, 하루 한 번(저장할 때) 저장소 전체를 훑는다. 지운 파일 수를 돌려준다.
    """
    now = now or time.time()
    if not os.path.isdir(FAMILY_DIR):
        return 0
    mark = os.path.join(FAMILY_DIR, ".last_purge")
    if not force and os.path.exists(mark) and now - os.path.getmtime(mark) < 86400:
        return 0
    limit, gone = _ttl_days() * 86400, 0
    for name in os.listdir(FAMILY_DIR):
        if not name.endswith(".json") or name.startswith(".") or name == "place_reports.json":
            continue
        fp = os.path.join(FAMILY_DIR, name)
        try:
            d = _read_json(fp)
            last = d.get("updated") or os.path.getmtime(fp)
            if d.get("link"):                         # 가족 연결 파일: 함께 쓰는 기록이 지워졌으면 연결도 지운다
                last = 0 if not os.path.exists(d["link"]) else (_read_json(d["link"]).get("updated") or os.path.getmtime(d["link"]))
            if now - float(last) > limit:
                os.remove(fp); gone += 1
        except Exception:
            continue
    try:
        with open(mark, "w") as f:
            f.write(str(int(now)))
        os.utime(mark, (now, now))
    except OSError:
        pass
    return gone


def _save(user_key: str, data: dict) -> None:
    os.makedirs(FAMILY_DIR, exist_ok=True)
    try:
        purge_expired()
    except Exception:
        pass
    p = _resolve(user_key)
    data["updated"] = time.time()
    tmp = f"{p}.{os.getpid()}.{_th.get_ident()}.tmp"
    _write_json(tmp, data)
    os.replace(tmp, p)


def default_label(order: int) -> str:
    return {1: "첫째", 2: "둘째", 3: "셋째", 4: "넷째", 5: "다섯째"}.get(order, f"{order}째")


def find_child(data: dict, child: str | None) -> dict:
    kids = data.get("children", [])
    if not kids:
        raise FamilyError("기억하고 있는 아이가 없습니다.", "아이 생년월일과 사는 곳을 알려 주시면 기억해 둘게요(동의 필요).")
    if not child:
        if len(kids) == 1:
            return kids[0]
        raise FamilyError("아이가 여럿이라 누구인지 알려 주세요: " + ", ".join(k["label"] for k in kids) + ".",
                          "어느 아이인지 알려 주세요(예: 첫째, 둘째).")
    c = str(child).strip()
    for k in kids:
        if k["label"] == c:
            return k
    m = re.search(r"(\d+)\s*(째|번째)", c)
    order = int(m.group(1)) if m else {"첫": 1, "둘": 2, "셋": 3, "넷": 4}.get(c[:1]) if c.endswith("째") else None
    for k in kids:
        if order and k.get("birth_order") == order:
            return k
    raise FamilyError(f"'{c}'라는 아이를 기억하고 있지 않습니다. 기억한 아이: " + ", ".join(k["label"] for k in kids) + ".",
                      "부르는 말을 다시 알려 주세요.")


def save_child(user_key: str, birth: date, *, label: str | None, birth_order: int, region: str | None,
               consent: bool) -> tuple[dict, bool]:
    """아이를 새로 기억하거나(같은 부르는 말이면) 고친다. (아이, 새로 넣었나)"""
    _NEW_OK.on = True
    try:
        return _save_child(user_key, birth, label=label, birth_order=birth_order, region=region, consent=consent)
    finally:
        _NEW_OK.on = False


def _save_child(user_key: str, birth: date, *, label: str | None, birth_order: int, region: str | None,
                consent: bool) -> tuple[dict, bool]:
    if not consent:
        raise FamilyError("기억하려면 보호자 동의가 필요합니다. 아래 안내를 그대로 보여 주고 답을 받으세요.\n\n" + CONSENT_TEXT,
                          "보호자인지와 ①·② 동의 여부를 알려 주시면 바로 기억해 둘게요.")
    name = (label or "").strip() or default_label(birth_order)
    if not NAME_RE.match(name):
        raise FamilyError("부르는 말은 12자 안의 한글·영문으로 적어 주세요(예: 첫째, 둘째, 태명).",
                          "실명이나 주민번호는 저장하지 않습니다.")
    data = load(user_key)
    kids = data.setdefault("children", [])
    for k in kids:
        if k["label"] == name:
            k.update(birth_date=birth.isoformat(), birth_order=birth_order, **({"region": region} if region else {}))
            _save(user_key, data)
            return k, False
    if len(kids) >= MAX_CHILDREN:
        raise FamilyError(f"아이는 {MAX_CHILDREN}명까지 기억합니다.", "필요 없는 아이를 먼저 지워 주세요.")
    data.setdefault("consent", {"at": time.time(), "version": CONSENT_VERSION, "guardian": True})
    k = {"label": name, "birth_date": birth.isoformat(), "birth_order": birth_order, "region": region, "done": []}
    kids.append(k)
    kids.sort(key=lambda x: x["birth_date"])
    _save(user_key, data)
    return k, True


def add_done(user_key: str, child: str | None, done_tokens: list[str]) -> dict:
    data = load(user_key)
    k = find_child(data, child)
    seen = set(k.get("done", []))
    for t in done_tokens:
        t = t.strip()[:40]
        if t and t not in seen:
            k.setdefault("done", []).append(t)
            seen.add(t)
    k["done"] = k["done"][-MAX_RECORDS:]
    _save(user_key, data)
    return k


def set_region(user_key: str, region: str) -> None:
    data = load(user_key)
    for k in data.get("children", []):
        k["region"] = region
    _save(user_key, data)


def forget(user_key: str, child: str | None = None) -> str:
    p = _path(user_key)
    if not os.path.exists(p):
        return "기억하고 있는 정보가 없습니다."
    mine = _read_json(p)
    if mine.get("link"):                              # 함께 쓰던 이용자는 자기 연결만 끊는다(가족의 기록은 남는다)
        if _link_alive(mine):                         # 대표 가족 쪽의 '함께 쓰는 사람 수'도 줄인다
            try:
                owner = _read_json(mine["link"])
                owner["members"] = max(1, int(owner.get("members", 1)) - 1)
                save_family(mine["link"], owner)
            except (OSError, ValueError):
                pass
        os.remove(p)
        return "함께 쓰던 가족 기록과의 연결을 끊었습니다. 가족의 기록은 그대로 남아 있습니다."
    if not child:
        os.remove(p)
        return "기억하던 아이 정보와 모든 기록을 지웠습니다."
    data = load(user_key)
    k = find_child(data, child)
    data["children"] = [x for x in data["children"] if x is not k]
    if data["children"]:
        _save(user_key, data)
    else:
        os.remove(_resolve(user_key))
    return f"'{k['label']}' 정보를 지웠습니다."


# ── 육아 기록(수유·수면·기저귀·체온·약·성장·메모) ─────────────────
# 건강에 관한 기록(체온·약·증상·병원·성장)은 민감정보라 별도 동의(health_consent)를 받은 뒤에만 저장한다.
LOG_KINDS = {
    "formula": "분유", "milk": "우유", "breast": "모유", "pump": "유축", "solid": "이유식·밥", "snack": "간식·물",
    "sleep": "잠", "wake": "깸", "diaper_wet": "기저귀(소변)", "diaper_dirty": "기저귀(대변)", "diaper_both": "기저귀(소변+대변)",
    "bath": "목욕", "play": "놀이", "memo": "메모",
    "temp": "체온", "med": "약", "symptom": "증상", "hospital": "병원", "growth": "성장",
}
HEALTH_KINDS = {"temp", "med", "symptom", "hospital", "growth"}
MAX_LOGS = 5000
LOG_TTL_DAYS = 800


def _resolve(user_key: str) -> str:
    """가족 공유: 함께 쓰는 이용자는 같은 가족 파일을 본다."""
    p = _path(user_key)
    if os.path.exists(p):
        d = _read_json(p)
        if d.get("link"):
            if _link_alive(d):
                return d["link"]
            os.remove(p)                               # 가족이 기록을 모두 지웠으면(같은 파일을 새로 만들었어도) 연결은 끊는다
    return p


def _link_alive(member: dict) -> bool:
    """연결한 가족 파일이 있고, 그 파일의 가족 번호(fid)가 연결할 때와 같아야 한다(지우고 새로 만든 파일에 다시 붙지 않게)."""
    t = member.get("link")
    if not t or not os.path.exists(t):
        return False
    try:
        return _read_json(t).get("fid") == member.get("fid") and member.get("fid")
    except (OSError, ValueError):
        return False


def is_member(user_key: str) -> bool:
    p = _path(user_key)
    if not os.path.exists(p):
        return False
    return bool(_read_json(p).get("link"))


def load_family(user_key: str) -> tuple[str, dict]:
    p = _resolve(user_key)
    if p != _path(user_key):
        return p, _read_json(p)
    return p, load(user_key)


def save_family(path: str, data: dict) -> None:
    os.makedirs(FAMILY_DIR, exist_ok=True)
    data["updated"] = time.time()
    tmp = f"{path}.{os.getpid()}.{_th.get_ident()}.tmp"
    _write_json(tmp, data)
    os.replace(tmp, path)


def set_health_consent(user_key: str, yes: bool) -> None:
    if is_member(user_key):
        raise FamilyError("건강 기록 동의는 처음 아이를 기억한 가족(대표)만 바꿀 수 있습니다.", "대표 가족에게 동의 여부를 정해 달라고 해 주세요.")
    p, data = load_family(user_key)
    if not data.get("children"):
        raise FamilyError("먼저 아이를 기억해야 합니다.", "아이 생년월일을 알려 주시고 기억에 동의해 주세요.")
    data["health_consent"] = bool(yes)
    data["health_consent_log"] = (data.get("health_consent_log") or [])[-9:] + [{"at": time.time(), "yes": bool(yes), "version": CONSENT_VERSION}]
    if not yes:                                    # 동의를 거두면 건강 기록은 지운다
        for k in data["children"]:
            k["logs"] = [l for l in k.get("logs", []) if l["kind"] not in HEALTH_KINDS]
    save_family(p, data)


def add_log(user_key: str, child: str | None, entry: dict, sex: str | None = None) -> tuple[dict, dict]:
    p, data = load_family(user_key)
    k = find_child(data, child)
    if sex:
        k["sex"] = sex
    if entry["kind"] in HEALTH_KINDS and not data.get("health_consent"):
        raise FamilyError("체온·약·증상·병원·성장 기록은 건강 정보(민감정보)라 따로 동의를 받아야 저장할 수 있습니다.",
                          "건강 기록도 저장할까요? 목적: 진료 때 보여 줄 기록, 해열제 간격·하루 최대 확인 · 항목: 체온, 먹인 약의 이름·시각·양, "
                          "증상, 병원 방문, 키·몸무게 · 보유: 마지막으로 쓴 날부터 1년(언제든 지울 수 있어요) · "
                          "동의하지 않아도 되고, 그러면 건강 기록만 저장하지 않아요. 보호자이시면 '예' 또는 '아니오'로 답해 주세요.")
    entry["by"] = os.path.basename(_path(user_key))[:10]     # 누가 적었는지(되돌리기는 자기 기록만)
    logs = k.setdefault("logs", [])
    logs.append(entry)
    logs.sort(key=lambda l: l["t"])
    cutoff = __import__("ttaemachum.dates", fromlist=["x"]).kst_str("%Y-%m-%d", time.time() - LOG_TTL_DAYS * 86400)
    k["logs"] = [l for l in logs if l["t"][:10] >= cutoff][-MAX_LOGS:]
    save_family(p, data)
    return k, entry


def undo_last(user_key: str, child: str | None) -> dict | None:
    p, data = load_family(user_key)
    k = find_child(data, child)
    me = os.path.basename(_path(user_key))[:10]
    mine = [l for l in k.get("logs", []) if l.get("by", me) == me]
    if not mine:
        return None
    last = max(mine, key=lambda l: l.get("saved", 0))
    k["logs"].remove(last)
    save_family(p, data)
    return last


def share_code(user_key: str) -> str:
    """가족(배우자·조부모)이 같은 기록을 함께 쓰도록 6자리 코드를 만든다(7일 유효, 한 번만)."""
    import secrets
    p, data = load_family(user_key)
    if not data.get("children"):
        raise FamilyError("먼저 아이를 기억해야 합니다.", "아이 생년월일을 알려 주시고 기억에 동의해 주세요.")
    if is_member(user_key):
        raise FamilyError("가족 코드는 처음 아이를 기억한 가족(대표)만 만들 수 있습니다.", "대표 가족에게 코드를 받아 달라고 해 주세요.")
    data.setdefault("fid", secrets.token_hex(8))
    code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
    data.setdefault("share_codes", {})[code] = time.time() + 7 * 86400
    save_family(p, data)
    return code


def join(user_key: str, code: str) -> dict:
    _NEW_OK.on = True
    try:
        return _join(user_key, code)
    finally:
        _NEW_OK.on = False


def _join(user_key: str, code: str) -> dict:
    code = str(code or "").strip().upper()
    if not os.path.isdir(FAMILY_DIR):
        raise FamilyError("코드를 찾지 못했습니다.", "가족에게 받은 6자리 코드를 다시 확인해 주세요.")
    me = _path(user_key)
    if os.path.exists(me):
        cur = _read_json(me)
        if cur.get("children") and not cur.get("link"):
            raise FamilyError("이미 이 계정에 기억한 아이가 있어 가족 기록과 합칠 수 없습니다.",
                              "가족 기록에 연결하려면 먼저 \"기억한 거 지워 줘\"로 이 계정의 기록을 지운 뒤 코드를 다시 알려 주세요.")
    for name in os.listdir(FAMILY_DIR):
        p = os.path.join(FAMILY_DIR, name)
        if not name.endswith(".json") or p == me or name.startswith("."):
            continue
        d = _read_json(p)
        exp = d.get("share_codes", {}).get(code)
        if exp and exp > time.time():
            del d["share_codes"][code]
            d.setdefault("members", 1)
            d["members"] += 1
            save_family(p, d)
            save_family(me, {"link": p, "fid": d.get("fid"), "children": []})
            return d
    raise FamilyError("코드를 찾지 못했습니다(이미 쓴 코드이거나 7일이 지났을 수 있어요).", "가족에게 새 코드를 받아 다시 알려 주세요.")


# ── 동시에 쓰기(엄마·아빠가 같은 순간 기록) 대비: 읽고-고치고-쓰기를 한 번에 하나씩 ──
import fcntl as _fcntl
import functools as _ft
import threading as _th
_TLOCK = _th.RLock()
_HELD = _th.local()


def _locked(fn):
    @_ft.wraps(fn)
    def run(*a, **kw):
        with _TLOCK:
            if getattr(_HELD, "n", 0):
                return fn(*a, **kw)
            os.makedirs(FAMILY_DIR, exist_ok=True)
            with open(os.path.join(FAMILY_DIR, ".lock"), "w") as lf:
                _fcntl.flock(lf, _fcntl.LOCK_EX)
                _HELD.n = 1
                try:
                    return fn(*a, **kw)
                finally:
                    _HELD.n = 0
                    _fcntl.flock(lf, _fcntl.LOCK_UN)
    return run

save_child = _locked(save_child)
add_done = _locked(add_done)
set_region = _locked(set_region)
forget = _locked(forget)
set_health_consent = _locked(set_health_consent)
add_log = _locked(add_log)
undo_last = _locked(undo_last)
share_code = _locked(share_code)
join = _locked(join)


def edit_log(user_key: str, child: str | None, match, changes: dict) -> tuple[dict, dict, dict] | None:
    """match(entry)->bool 로 고를 기록(가장 가까운 한 건)을 찾아 changes로 고친다."""
    p, data = load_family(user_key)
    k = find_child(data, child)
    cands = [l for l in k.get("logs", []) if match(l)]
    if not cands:
        return None
    target = min(cands, key=lambda l: match.score(l))
    before = dict(target)
    if "kind" in changes and changes["kind"] in HEALTH_KINDS and not data.get("health_consent"):
        raise FamilyError("건강 기록으로 바꾸려면 따로 동의가 필요합니다.", "체온·약 같은 건강 기록 저장에 동의하시면 바꿔 둘게요.")
    target.update({kk: v for kk, v in changes.items() if v is not None})
    for kk, v in changes.items():
        if v is None:
            target.pop(kk, None)
    k["logs"].sort(key=lambda l: l["t"])
    save_family(p, data)
    return k, before, target


edit_log = _locked(edit_log)


# ── 부모 제보: "○○의원 문 닫았어요 / 진료 받았어요" ──────────────────────────
REPORT_DAYS = 14


def _reports_path() -> str:
    return os.path.join(FAMILY_DIR, "place_reports.json")


def _norm_place(name: str) -> str:
    return re.sub(r"[\s()·\-]", "", str(name or ""))


def load_reports() -> dict:
    try:
        return _read_json(_reports_path())
    except (OSError, ValueError):
        return {}


def _add_report(name: str, status: str, when: float | None = None) -> dict:
    data = load_reports()
    now = when or time.time()
    data = {k: [x for x in v if now - x["t"] < REPORT_DAYS * 86400] for k, v in data.items()}
    data = {k: v for k, v in data.items() if v}
    key = _norm_place(name)
    data.setdefault(key, []).append({"t": now, "s": status})
    data[key] = data[key][-20:]
    os.makedirs(FAMILY_DIR, exist_ok=True)
    tmp = f"{_reports_path()}.{os.getpid()}.{_th.get_ident()}.tmp"
    _write_json(tmp, data)
    os.replace(tmp, _reports_path())
    return data[key][-1]


add_report = _locked(_add_report)


REPORT_CONFIRM = 2          # '문 닫음'은 서로 다른 제보 2건이 모여야 목록 순서를 바꾼다(한 건은 표시만)
REPORT_CLOSED_DAYS = 3      # 문 닫음 제보는 최근 3일 것만 센다(다음 날 다시 여는 곳이 많다)


def report_for(name: str, now: float | None = None) -> dict | None:
    """최근 제보 요약. 마지막 제보가 '진료 확인'이면 open. '문 닫음'은 최근 3일 안에 2건 이상이고
    그 뒤에 '진료 확인'이 없을 때만 closed(뒤로 보냄), 1건이면 closed_one(표시만)."""
    v = load_reports().get(_norm_place(name))
    now = now or time.time()
    v = [x for x in (v or []) if now - x["t"] < REPORT_DAYS * 86400]
    if not v:
        return None
    last = v[-1]
    if last["s"] == "open":
        return last
    last_open = max((x["t"] for x in v if x["s"] == "open"), default=0)
    closed = [x for x in v if x["s"] == "closed" and x["t"] > last_open and now - x["t"] < REPORT_CLOSED_DAYS * 86400]
    if not closed:
        return None
    return {"t": closed[-1]["t"], "s": "closed" if len(closed) >= REPORT_CONFIRM else "closed_one", "n": len(closed)}


def _set_timer(user_key: str, child: str | None, name: str, value: dict | None) -> dict | None:
    """아이별 진행 중 타이머(예: 직수 시작 시각). value=None이면 지우고 예전 값을 돌려준다."""
    p, data = load_family(user_key)
    k = find_child(data, child)
    timers = k.setdefault("timers", {})
    old = timers.pop(name, None)
    if value is not None:
        timers[name] = value
    save_family(p, data)
    return old


set_timer = _locked(_set_timer)
