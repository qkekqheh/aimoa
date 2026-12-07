/*
 * 아이모아 — 체험 화면용 계산 엔진
 *
 * 파이썬 패키지 ttaemachum(dates · engine · records · render · ics · tools · dispatch)을 그대로 옮긴 파일이다.
 * 같은 입력이면 파이썬 도구와 글자 하나까지 같은 글이 나온다(확인: python scripts/check_web.py).
 *
 *   const engine = Ttaemachum.create(rules);            // rules = web/rules.json의 내용
 *   engine.runText("get_due_now", { birth_date: "2025-06-15", as_of: "2026-12-15" });
 *   // → { text: "## 지금 챙길 일\n…", failed: false }
 *
 * - 접종 시기·문구·별칭 같은 데이터는 여기에 옮겨 적지 않는다. scripts/export_rules.py가
 *   파이썬 쪽 값을 web/rules.json으로 내보내고, 이 파일은 그것을 받아 계산만 한다.
 * - 의존성이 없고 네트워크를 쓰지 않는다. 아무것도 저장하지 않는다.
 * - 날짜는 Date 객체의 현지 시간으로 계산하지 않는다(브라우저 시간대에 따라 하루가 밀리지 않게).
 * - 계산하다 생긴 오류는 예외가 아니라 { text: "계산하지 못했습니다: …", failed: true }로 돌려준다.
 * - format: "markdown"(기본), "text"(표 없는 글), "ics"(캘린더 파일)를 받는다.
 *   "json"은 옮기지 않았다(체험 화면은 글과 캘린더 파일만 쓴다). 넣으면 예외를 던진다.
 * - 함수 이름은 파이썬 것을 낙타 표기로 바꿨다(add_months → addMonths). 순서도 파이썬 파일과 같다.
 */
function create(rules) {
  "use strict";

  // ═════════════════════════════════════════════════════════════
  // 0. 파이썬과 같은 결과를 내기 위한 도우미
  // ═════════════════════════════════════════════════════════════
  class ValueError extends Error {}               // 파이썬의 ValueError·TypeError 자리
  class OverflowError extends Error {}            // 파이썬의 OverflowError 자리(ValueError와 따로 잡힌다)
  class DateInputError extends ValueError {}      // 사용자가 준 날짜를 해석할 수 없을 때

  const has = (obj, key) => obj !== null && obj !== undefined && Object.prototype.hasOwnProperty.call(obj, key);
  // dict.get(key, 기본값). obj[key]로 바로 읽으면 "constructor" 같은 입력이 걸려들기 때문에 꼭 이 함수로 읽는다.
  const get = (obj, key, fallback = null) => (has(obj, key) ? obj[key] : fallback);
  // str.replace(a, b): 나오는 곳을 모두 바꾼다
  const replaceAll = (text, from, to) => text.split(from).join(to);
  const pad = (n, width) => String(n).padStart(width, "0");

  /** 파이썬의 참·거짓. None, False, 0, "", [], {}가 거짓이다. */
  function truthy(v) {
    if (v === null || v === undefined) return false;
    if (typeof v === "boolean") return v;
    if (typeof v === "number") return v !== 0;                 // NaN도 파이썬에서는 참
    if (typeof v === "string" || Array.isArray(v)) return v.length > 0;
    if (typeof v === "object") return Object.keys(v).length > 0;
    return true;
  }

  /** repr(문자열). 목록·사전이 잘못 들어왔을 때 오류 글에 파이썬과 같은 모양으로 보이게 한다. */
  function reprString(s) {
    const quote = s.includes("'") && !s.includes('"') ? '"' : "'";
    let out = "";
    for (const ch of s) {
      const cp = ch.codePointAt(0);
      if (ch === quote || ch === "\\") out += "\\" + ch;
      else if (ch === "\n") out += "\\n";
      else if (ch === "\r") out += "\\r";
      else if (ch === "\t") out += "\\t";
      else if (ch !== " " && /[\p{C}\p{Z}]/u.test(ch)) {      // 찍을 수 없는 글자
        if (cp < 0x100) out += "\\x" + pad(cp.toString(16), 2);
        else if (cp < 0x10000) out += "\\u" + pad(cp.toString(16), 4);
        else out += "\\U" + pad(cp.toString(16), 8);
      } else out += ch;
    }
    return quote + out + quote;
  }

  /** str(값). JSON으로 들어올 수 있는 값(문자열, 수, 참·거짓, null, 배열, 객체)을 다룬다. */
  function pyStr(v, nested = false) {
    if (typeof v === "string") return nested ? reprString(v) : v;
    if (v === null || v === undefined) return "None";
    if (typeof v === "boolean") return v ? "True" : "False";
    if (typeof v === "number") {
      if (Number.isNaN(v)) return "nan";
      if (!Number.isFinite(v)) return v > 0 ? "inf" : "-inf";
      if (Number.isInteger(v)) return String(v);
      const [mantissa, exp] = v.toExponential().split("e");     // 파이썬은 1e-05, 자바스크립트는 0.00001
      return Number(exp) >= -4 ? String(v) : `${mantissa}e-${pad(-Number(exp), 2)}`;
    }
    if (Array.isArray(v)) return "[" + v.map((x) => pyStr(x, true)).join(", ") + "]";
    return "{" + Object.keys(v).map((k) => `${reprString(k)}: ${pyStr(v[k], true)}`).join(", ") + "}";
  }

  // str.strip(): 파이썬이 공백으로 보는 글자를 앞뒤에서 뗀다(자바스크립트 trim()과 조금 다르다).
  // int()는 이 가운데 \x1c~\x1f를 공백으로 보지 않는다.
  const SPACE = "\\t-\\r \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
  const PY_SPACE = SPACE + "\\x1c-\\x1f";                 // 파이썬 정규식의 \s와 같은 글자들(자바스크립트의 \s와 조금 다르다)
  const bothEnds = (chars) => new RegExp(`^[${chars}]+|[${chars}]+$`, "g");
  const STRIP_RE = bothEnds(PY_SPACE);
  const INT_STRIP_RE = bothEnds(SPACE);
  const strip = (text) => text.replace(STRIP_RE, "");
  const SPACES_RE = new RegExp(`[${PY_SPACE}]+`, "g");
  /** re.sub(r"\s+", "", text): 공백을 모두 없앤다 */
  const removeSpaces = (text) => text.replace(SPACES_RE, "");

  // str.isdigit(): 십진 숫자(전각 숫자 등)에 더해 위첨자·원문자 같은 숫자 모양 글자도 참이다
  const DIGIT_RE = new RegExp(
    "^[\\p{Nd}\\xb2\\xb3\\xb9\\u1369-\\u1371\\u19da\\u2070\\u2074-\\u2079\\u2080-\\u2089\\u2460-\\u2468" +
    "\\u2474-\\u247c\\u2488-\\u2490\\u24ea\\u24f5-\\u24fd\\u24ff\\u2776-\\u277e\\u2780-\\u2788\\u278a-\\u2792" +
    "\\u{10a40}-\\u{10a43}\\u{10e60}-\\u{10e68}\\u{11052}-\\u{1105a}\\u{1f100}-\\u{1f10a}]+$", "u");
  const isdigit = (text) => DIGIT_RE.test(text);

  /** 유니코드 십진 숫자(예: 전각 ２０２５)를 0~9로 바꾼다. 십진 숫자는 문자표에 0부터 9까지 이어서 놓여 있다. */
  function asciiDigits(text) {
    return text.replace(/\p{Nd}/gu, (ch) => {
      const cp = ch.codePointAt(0);
      let zero = cp;
      while (/\p{Nd}/u.test(String.fromCodePoint(zero - 1))) zero -= 1;
      return String((cp - zero) % 10);
    });
  }

  /** int(값). 문자열은 앞뒤 공백·부호·밑줄(1_000)·전각 숫자를 받는다. 숫자로 읽을 수 없으면 ValueError. */
  function pyInt(v) {
    if (typeof v === "boolean") return v ? 1 : 0;
    if (typeof v === "number") {
      if (Number.isNaN(v)) throw new ValueError("cannot convert float NaN to integer");
      if (!Number.isFinite(v)) throw new OverflowError("cannot convert float infinity to integer");
      return Math.trunc(v);
    }
    if (typeof v !== "string") throw new ValueError("int() argument must be a string or a number");
    const text = asciiDigits(v.replace(INT_STRIP_RE, ""));
    if (!/^[+-]?[0-9]+(_[0-9]+)*$/.test(text)) throw new ValueError(`invalid literal for int(): ${v}`);
    if (text.replace(/[^0-9]/g, "").length > 4300) throw new ValueError("Exceeds the limit (4300 digits)");
    return Number(replaceAll(text, "_", ""));
  }

  /** str(int(숫자열)): 정수로 읽어 다시 적은 글. 앞의 0을 떼고, 아주 큰 수도 자릿수를 잃지 않는다. */
  function intText(digits) {
    pyInt(digits);                                          // 읽을 수 없는 숫자열이면 파이썬처럼 ValueError
    return asciiDigits(digits).replace(/^0+(?=[0-9])/, "");
  }

  /** sorted(words, key=len, reverse=True): 긴 것부터. 길이가 같으면 원래 순서를 지킨다. */
  const longestFirst = (words) => words.slice().sort((a, b) => Array.from(b).length - Array.from(a).length);

  /** 파이썬의 값 비교. 문자열은 코드포인트 순서로 견준다. */
  function compare(a, b) {
    if (typeof a === "string" && typeof b === "string") {
      const x = Array.from(a), y = Array.from(b);
      for (let i = 0; i < Math.min(x.length, y.length); i++) {
        if (x[i] !== y[i]) return x[i].codePointAt(0) - y[i].codePointAt(0);
      }
      return x.length - y.length;
    }
    return a < b ? -1 : a > b ? 1 : 0;
  }

  /** sorted(list, key=…). key는 배열(파이썬의 튜플)을 돌려주고, 앞 칸부터 견준다. 같으면 원래 순서를 지킨다. */
  function sortedBy(list, key) {
    return list.map((x) => [key(x), x]).sort((p, q) => {
      for (let i = 0; i < p[0].length; i++) {
        const c = compare(p[0][i], q[0][i]);
        if (c !== 0) return c;
      }
      return 0;
    }).map((p) => p[1]);
  }

  /** 순서를 지키며 겹치는 값을 뺀다. */
  function unique(values) {
    const seen = [];
    for (const v of values) if (!seen.includes(v)) seen.push(v);
    return seen;
  }

  // ═════════════════════════════════════════════════════════════
  // 1. dates.py — 날짜 계산
  //    날짜는 '0001-01-01을 1로 센 날 수'(파이썬 date.toordinal()) 정수 하나로 다룬다.
  //    그래서 날짜 빼기는 그냥 뺄셈이고, 시간대가 끼어들 틈이 없다.
  // ═════════════════════════════════════════════════════════════
  const MIN_DAY = 1;              // 0001-01-01
  const MAX_DAY = 3652059;        // 9999-12-31
  // 받는 연도 범위. 이 밖의 날짜는 계산 도중 오류가 나지 않도록 입력 단계에서 돌려보낸다.
  const MIN_YEAR = rules.dates.MIN_YEAR;
  const MAX_YEAR = rules.dates.MAX_YEAR;

  const isLeap = (y) => y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0);
  const daysInMonth = (y, m) => [31, isLeap(y) ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1];

  /** date(y, m, d). 없는 날짜면 ValueError. (파이썬은 아주 큰 수에 OverflowError를 내지만 받는 쪽에서 같이 잡는다.) */
  function date(y, m, d) {
    if (!(y >= 1 && y <= 9999 && m >= 1 && m <= 12 && d >= 1 && d <= daysInMonth(y, m))) {
      throw new ValueError(`없는 날짜: ${y}-${m}-${d}`);
    }
    const p = y - 1;
    let n = p * 365 + Math.floor(p / 4) - Math.floor(p / 100) + Math.floor(p / 400) + d;
    for (let k = 1; k < m; k++) n += daysInMonth(y, k);
    return n;
  }

  /** 날 수 → [년, 월, 일] */
  function ymd(day) {
    let r = day - 1;
    const n400 = Math.floor(r / 146097); r -= n400 * 146097;                // 400년 = 146,097일
    const n100 = Math.min(3, Math.floor(r / 36524)); r -= n100 * 36524;
    const n4 = Math.floor(r / 1461); r -= n4 * 1461;
    const n1 = Math.min(3, Math.floor(r / 365)); r -= n1 * 365;
    const y = n400 * 400 + n100 * 100 + n4 * 4 + n1 + 1;
    let m = 1;
    while (r >= daysInMonth(y, m)) { r -= daysInMonth(y, m); m += 1; }
    return [y, m, r + 1];
  }

  /** date + timedelta(days=n). 0001년~9999년을 벗어나면 파이썬처럼 OverflowError. */
  function addDays(day, n) {
    const r = day + n;
    if (r < MIN_DAY || r > MAX_DAY) throw new OverflowError("date value out of range");
    return r;
  }

  /** 서버·브라우저가 어느 나라에 있든 '오늘'은 한국 날짜로 본다. "YYYY-MM-DD" */
  function todayKst() {
    const t = new Date(Date.now() + 9 * 60 * 60 * 1000);       // 9시간 민 뒤 UTC 값으로 읽는다(한국은 서머타임이 없다)
    return `${pad(t.getUTCFullYear(), 4)}-${pad(t.getUTCMonth() + 1, 2)}-${pad(t.getUTCDate(), 2)}`;
  }

  /**
   * d에 months개월을 더한다.
   * 해당 일이 없는 달이면(예: 8월 31일 + 6개월, 2월 29일 + 1년) 다음 달 1일로 넘긴다.
   * '생후 O개월이 되는 날'을 하루라도 이르게 잡지 않기 위해서다.
   */
  function addMonths(d, months) {
    const [year, month, day] = ymd(d);
    const y = year + Math.floor((month - 1 + months) / 12);
    const m = (((month - 1 + months) % 12) + 12) % 12 + 1;
    if (day <= daysInMonth(y, m)) return date(y, m, day);
    return date(y + Math.floor(m / 12), (m % 12) + 1, 1);
  }

  const addYears = (d, years) => addMonths(d, 12 * years);

  function monthStart(d) {
    const [y, m] = ymd(d);
    return date(y, m, 1);
  }

  function monthEnd(d) {
    const [y, m] = ymd(d);
    return date(y, m, daysInMonth(y, m));
  }

  /** '2025-06-15', '2025.6.15', '20250615', '2025년 6월 15일' 형식을 받는다. */
  function parseDate(text, field = "날짜") {
    if (text === null || text === undefined) throw new DateInputError(`${field}가 비어 있습니다. 예: 2025-06-15`);
    const raw = strip(pyStr(text));
    let cleaned = raw;
    for (const [from, to] of [["년", "-"], ["월", "-"], ["일", ""], [".", "-"], ["/", "-"], [" ", ""]]) {
      cleaned = replaceAll(cleaned, from, to);
    }
    cleaned = cleaned.replace(/^-+|-+$/g, "");
    const chars = Array.from(cleaned);                           // 글자 수는 파이썬처럼 코드포인트로 센다
    let parts;
    if (isdigit(cleaned) && chars.length === 8) {
      parts = [chars.slice(0, 4).join(""), chars.slice(4, 6).join(""), chars.slice(6).join("")];
    } else {
      parts = cleaned.split("-").filter((p) => p !== "");
    }
    if (parts.length !== 3 || !parts.every((p) => isdigit(p))) {
      throw new DateInputError(`${field} '${raw}'을(를) 날짜로 읽을 수 없습니다. 예: 2025-06-15`);
    }
    if (Array.from(parts[0]).length !== 4) {
      // '25-06-15'를 서기 25년으로 읽지 않는다
      throw new DateInputError(`${field} '${raw}'의 연도를 네 자리로 적어 주세요. 예: 2025-06-15`);
    }
    let result;
    try {
      const [y, m, d] = parts.map((p) => pyInt(p));
      result = date(y, m, d);
    } catch (exc) {
      if (!(exc instanceof ValueError || exc instanceof OverflowError)) throw exc;
      throw new DateInputError(`${field} '${raw}'은(는) 없는 날짜입니다. 예: 2025-06-15`);
    }
    const year = ymd(result)[0];
    if (!(MIN_YEAR <= year && year <= MAX_YEAR)) {
      throw new DateInputError(
        `${field} '${raw}'은(는) 계산할 수 있는 범위(${MIN_YEAR}~${MAX_YEAR}년)를 벗어납니다. 예: 2025-06-15`);
    }
    return result;
  }

  /** date.isoformat() */
  function iso(d) {
    const [y, m, day] = ymd(d);
    return `${pad(y, 4)}-${pad(m, 2)}-${pad(day, 2)}`;
  }

  // date.strftime("%Y-%m"), ("%Y%m%d"). 연도는 입력 단계에서 걸러져 늘 네 자리다.
  function yearMonth(d) {
    const [y, m] = ymd(d);
    return `${y}-${pad(m, 2)}`;
  }

  function compactDate(d) {
    const [y, m, day] = ymd(d);
    return `${y}${pad(m, 2)}${pad(day, 2)}`;
  }

  /** 기준일의 나이를 '생후 17개월 13일, 만 1세'처럼 적는다. */
  function ageText(birth, on) {
    if (on < birth) return `출생 ${birth - on}일 전`;
    const [birthYear, birthMonth] = ymd(birth);
    const [onYear, onMonth] = ymd(on);
    let months = (onYear - birthYear) * 12 + (onMonth - birthMonth);
    if (addMonths(birth, months) > on) months -= 1;
    const days = on - addMonths(birth, months);
    const years = Math.floor(months / 12);
    if (months < 1) return `생후 ${on - birth}일`;
    if (years >= 6) return `만 ${years}세, 생후 ${months}개월`;
    return `생후 ${months}개월 ${days}일, 만 ${years}세`;
  }

  // ═════════════════════════════════════════════════════════════
  // 2. engine.py — 일정 계산
  //    생년월일 하나로 접종·검진·지원금 일정을 만든다. 같은 입력이면 언제나 같은 결과가 나온다.
  // ═════════════════════════════════════════════════════════════
  const MAX_AGE_YEARS = rules.engine.MAX_AGE_YEARS;        // 만 13세 생일부터는 대상이 아니다
  const MAX_FUTURE_DAYS = rules.engine.MAX_FUTURE_DAYS;    // 출산 예정일은 이만큼 뒤까지만 받는다
  const ROTA_IDS = rules.engine.ROTA_IDS;
  const ALL_CATEGORIES = ["접종", "검진", "지원금"];

  /** 이용자에게 그대로 보여 줄 수 있는 입력 오류. hint는 어떻게 고치면 되는지. */
  class InputError extends ValueError {
    constructor(message, hint) {
      super(message);
      this.hint = hint || ("아이 생년월일을 2025-06-15 같은 형식으로 알려 주세요. " +
                           "기준일을 함께 말한다면 같은 형식으로 알려 주세요.");
    }
  }

  /**
   * 항목 하나(파이썬의 Item).
   *   category: "접종" | "검진" | "지원금"
   *   kind    : "action"(기간 안에 할 일) | "deadline"(넘기면 손해) | "period"(지급 기간 안내)
   *   showEnd : 종료일을 근거 있는 날짜로 말할 수 있는지
   *   order   : 표에 보여 줄 순서(같은 날 시작하는 항목끼리)
   *   done    : 이용자가 맞았다고(받았다고) 알려 준 항목
   */
  function makeItem(fields) {
    return Object.assign({ notes: [], sources: [], stage: "preschool", showEnd: true, order: 0, done: false }, fields);
  }

  /**
   * Item.status(): ["예정"|"지금"|"지남"|"확인", 날 수].
   * 예정=시작까지 남은 날, 지금=끝까지 남은 날, 지남=끝난 뒤 지난 날.
   * 종료일을 근거 있게 말할 수 없는 항목은 '지남' 대신 '확인'을 돌려주고 날 수를 세지 않는다.
   */
  function itemStatus(it, asOf) {
    if (it.start !== null && asOf < it.start) return ["예정", it.start - asOf];
    if (it.end === null) return ["지금", null];
    if (asOf <= it.end) return ["지금", it.showEnd ? it.end - asOf : null];
    if (!it.showEnd) return ["확인", null];
    return ["지남", asOf - it.end];
  }

  // ── 입력 확인 ──────────────────────────────────────────────
  /** [생년월일, 기준일, 출산 예정일 여부]를 돌려준다. */
  function resolveInputs(birthDate, asOf) {
    let birth, ref;
    try {
      birth = parseDate(birthDate, "생년월일");
      ref = truthy(asOf) ? parseDate(asOf, "기준일") : parseDate(api.todayKst(), "기준일");
    } catch (exc) {
      if (!(exc instanceof DateInputError)) throw exc;
      throw new InputError(exc.message);
    }
    if (birth > addDays(ref, MAX_FUTURE_DAYS)) {
      throw new InputError(
        `${iso(birth)}은(는) 기준일(${iso(ref)})에서 너무 먼 미래입니다. ` +
        "출산 예정일은 약 10개월 뒤까지만 계산할 수 있습니다.",
        "출산 예정일이나 생년월일을 다시 확인해 알려 주세요.");
    }
    if (addYears(birth, MAX_AGE_YEARS) <= ref) {
      throw new InputError(
        `생년월일 ${iso(birth)}은(는) 기준일(${iso(ref)})에 이미 만 ${MAX_AGE_YEARS}세 이상이라 ` +
        "계산 범위를 벗어납니다. 이 도구는 출생부터 만 12세까지의 일정을 다룹니다.",
        "만 12세 이하 아이의 생년월일을 알려 주세요.");
    }
    return [birth, ref, birth > ref];
  }

  // ── 기간 계산 ──────────────────────────────────────────────
  /**
   * 공식 시기 표현을 [시작일, 종료일, 종료일을 날짜로 말할 수 있는지]로 바꾼다.
   * (파이썬의 window(). 브라우저의 전역 window와 헷갈리지 않게 이름만 바꿨다.)
   *
   * 근거: 2026년 국가예방접종 지침 '접종 시기 기준'
   *   - 주: 1주=7일. '생후 4주 이내'는 출생일을 포함해 28일째까지
   *   - 개월: O개월은 O개월이 되는 날부터 (O+1)개월이 되기 전날까지
   *   - 세: 4~6세는 4세 생일부터 6세 생일 전날까지(지침 예시)
   */
  function windowOf(birth, timing) {
    const kind = timing[0];
    if (kind === "w") return [birth, addDays(birth, 7 * timing[1] - 1), true];
    if (kind === "d") return [addDays(birth, timing[1]), addDays(birth, timing[2]), true];
    if (kind === "m") return [addMonths(birth, timing[1]), addDays(addMonths(birth, timing[2] + 1), -1), true];
    if (kind === "y") {
      const first = timing[1], last = timing[2];
      if (first === last) {
        // 한 해만 적힌 항목('만 6세'): 지침에 계산 예시가 없어 시작일만 근거 있는 날짜로 본다
        return [addYears(birth, first), addDays(addYears(birth, first + 1), -1), false];
      }
      const upto = rules.YEAR_RANGE_END_INCLUSIVE ? last + 1 : last;
      return [addYears(birth, first), addDays(addYears(birth, upto), -1), true];
    }
    if (kind === "from_m") return [addMonths(birth, timing[1]), null, false];
    if (kind === "cohort_year") return [date(ymd(birth)[0] + timing[1], 1, 1), null, false];
    throw new Error(`알 수 없는 시기 형식: ${JSON.stringify(timing)}`);
  }

  // ── 항목 만들기 ────────────────────────────────────────────
  /** 로타바이러스 백신을 맞을 수 있는 마지막 날(생후 8개월 0일). */
  const rotaCompleteBy = (birth) => addMonths(birth, rules.ROTA_COMPLETE_BY_MONTHS);

  function vaccineItems(birth, jeVaccine = "inactivated", rotaDoses = 0, scope = "preschool") {
    const items = [];
    rules.VACCINES.forEach((v, index) => {
      if (scope !== "all" && v.stage !== "preschool") return;
      const only = v.only || {};
      if (has(only, "je") && only.je !== jeVaccine) return;
      if (has(only, "rota") && rotaDoses === 2) return;            // 2회 접종 백신이면 3차는 없다
      const [start, end, endKnown] = windowOf(birth, v.timing);
      let notes = (v.notes || []).slice();
      if (v.id === "rv3" && rotaDoses === 3) notes = [];            // 3회 백신이라고 알려 준 경우 조건 설명은 뺀다
      if (v.timing[0] === "y" && v.timing[1] !== v.timing[2]) notes.push(rules.YEAR_RANGE_NOTE);
      const name = get(rules.DISPLAY_NAME, v.vaccine, v.vaccine);
      items.push(makeItem({
        id: v.id, category: "접종", kind: "action",
        title: `${name} ${v.dose}`, subject: v.disease, label: v.label,
        start, end, notes, sources: rules.VACCINE_SOURCES.slice(),
        stage: v.stage, showEnd: endKnown && !v.approx, order: index,
      }));
    });
    // 로타바이러스 1차를 시작할 수 있는 마지막 날 (넘기면 접종 자체를 시작할 수 없다)
    const earliest = addDays(birth, rules.ROTA_FIRST_DOSE_MIN_DAYS);
    items.push(makeItem({
      id: "rv_start_limit", category: "접종", kind: "deadline",
      title: "로타바이러스 1차를 시작할 수 있는 마지막 날", subject: "로타바이러스",
      label: "생후 14주 6일까지",
      start: birth, end: addDays(birth, rules.ROTA_FIRST_DOSE_MAX_DAYS),
      notes: [`로타바이러스 백신은 생후 6주(${iso(earliest)})부터 맞을 수 있고, 생후 14주 6일까지 1차를 ` +
              `시작해 생후 8개월 0일(${iso(rotaCompleteBy(birth))})까지 마쳐야 합니다.`],
      sources: ["NIP_GUIDE"], order: rules.VACCINES.length,
    }));
    return items;
  }

  function checkupItems(birth) {
    return rules.CHECKUPS.map((c, index) => {
      const [start, end] = windowOf(birth, c.timing);
      const name = c.kind === "건강검진" ? "영유아 건강검진" : "영유아 구강검진";
      return makeItem({
        id: c.id, category: "검진", kind: "deadline",
        title: `${name} ${c.round}`, subject: name, label: c.label,
        start, end, sources: rules.CHECKUP_SOURCES.slice(), order: index,
      });
    });
  }

  /** 태어난 달을 0으로 세어 months번째 달의 1일. 날짜(일)에 영향받지 않는다. */
  const monthIndex = (birth, months) => addMonths(monthStart(birth), months);

  /**
   * 출생신고·지원금 항목.
   * - 출생 관련 기한, 부모급여, 첫만남이용권은 현행 금액으로 안내할 수 있는 출생아에게만 만든다.
   * - asOf를 주면 끝난 지 1년이 넘은 기한은 뺀다(지난 일을 길게 늘어놓지 않기 위해).
   * - 2027-01-21 이후 출생아는 60일 신청 기한이 없다(개정 아동수당법).
   */
  function benefitItems(birth, birthOrder = 1, asOf = null) {
    const b = rules.BENEFIT;
    const items = [];
    const manwon = (amount) => Math.floor(amount / 10000);
    const currentRules = birth >= parseDate(b.birth_benefits_from);
    const newLaw = birth >= parseDate(b.new_law_from);
    const newLawNote = rules.NEW_LAW_NOTE;
    const keep = (end) => asOf === null || end >= addDays(asOf, -b.deadline_keep_days);

    if (currentRules) {
      // 출생신고: 출생 후 1개월 이내, 출생일부터 센다(가족관계등록법 제37조·제44조)
      let end = addDays(addMonths(birth, b.birth_report_months), -1);
      if (keep(end)) {
        items.push(makeItem({
          id: "birth_report", category: "지원금", kind: "deadline",
          title: "출생신고", subject: "출생신고", label: "출생 후 1개월 이내",
          start: birth, end,
          notes: ["출생신고 기간은 태어난 날부터 셉니다. 표의 날짜가 마지막 날입니다."],
          sources: ["FAMILY_ACT"], order: 0,
        }));
      }
      // 아동수당·부모급여 소급 신청: 출생일 포함 60일 이내 (2027-01-21 전 출생아)
      end = addDays(birth, b.retro_apply_days - 1);
      if (!newLaw && keep(end)) {
        const late = addDays(end, 1);
        let lossNote;
        if (asOf !== null && asOf >= late) {
          // 기한이 이미 지났다: 놓친 금액보다 지금 할 일을 말한다
          lossNote = "기한이 지났으니 아직 신청하지 않았다면 바로 신청하세요.";
        } else {
          // 기한 다음 날 신청하면 신청한 달 치부터 받으므로, 태어난 달부터 그 전달까지가 빠진다
          const [lateYear, lateMonth] = ymd(late);
          const [birthYear, birthMonth] = ymd(birth);
          const lost = [];
          for (let k = 0; k < (lateYear - birthYear) * 12 + lateMonth - birthMonth; k++) lost.push(monthIndex(birth, k));
          const pay = lost.length * b.parent_pay_0, allowance = lost.length * b.child_allowance;
          lossNote = `기한 다음 날(${iso(late)}) 신청하면 ` +
                     `${lost.map((m) => yearMonth(m)).join("·")}분 부모급여 ${manwon(pay)}만원과 ` +
                     `아동수당 ${manwon(allowance)}만원, 모두 ${manwon(pay + allowance)}만원을 ` +
                     "받지 못합니다(기본 금액 기준).";
        }
        items.push(makeItem({
          id: "retro_apply", category: "지원금", kind: "deadline",
          title: "아동수당·부모급여 신청(태어난 달부터 받는 기한)", subject: "아동수당·부모급여",
          label: "출생일 포함 60일 이내", start: birth, end,
          notes: ["아동수당·부모급여는 표의 날짜까지 신청하면 태어난 달 치부터 받습니다. " +
                  "넘기면 신청한 달 치부터 받습니다. " + lossNote],
          sources: ["CHILD_ACT", "BOKJIRO_PARENT"], order: 1,
        }));
      }
      // 부모급여
      const paySources = ["CHILD_ACT", "CHILD_DECREE", "BOKJIRO_PARENT"].concat(newLaw ? ["CHILD_ACT_2027"] : []);
      items.push(makeItem({
        id: "parent_pay_0", category: "지원금", kind: "period",
        title: `부모급여 월 ${manwon(b.parent_pay_0)}만원`, subject: "부모급여",
        label: "0~11개월", start: birth, end: monthEnd(monthIndex(birth, 11)),
        notes: [`부모급여는 매월 ${b.pay_day}일에 나옵니다. 0세 때 어린이집을 다니면 보육료를 뺀 차액` +
                "(2026년 기준 월 41만 6천원)을 현금으로 받습니다."].concat(newLaw ? [newLawNote] : []),
        sources: paySources.slice(), order: 2,
      }));
      items.push(makeItem({
        id: "parent_pay_1", category: "지원금", kind: "period",
        title: `부모급여 월 ${manwon(b.parent_pay_1)}만원`, subject: "부모급여",
        label: "12~23개월", start: monthIndex(birth, 12), end: monthEnd(monthIndex(birth, 23)),
        notes: ["1세 때 어린이집을 다니면 부모급여 대신 보육료를 지원받아 현금 차액이 없습니다(2026년 기준)."],
        sources: paySources.slice(), order: 3,
      }));
    }
    // 아동수당: 13세 생일이 속한 달의 전달까지
    const birthYearOnly = ymd(birth)[0];
    if (birthYearOnly >= b.child_allowance_first_birth_year) {
      const until = monthEnd(monthIndex(birth, 12 * b.child_allowance_until_age - 1));
      items.push(makeItem({
        id: "child_allowance", category: "지원금", kind: "period",
        title: `아동수당 월 ${manwon(b.child_allowance)}만원`, subject: "아동수당",
        label: "만 13세 생일이 속한 달의 전달까지", start: birth, end: until,
        notes: ["아동수당은 2026년에 9세 미만까지 지급하고 해마다 한 살씩 넓혀 2030년부터 13세 미만까지 지급합니다. " +
                (birthYearOnly === b.child_allowance_first_birth_year
                  ? `${b.child_allowance_first_birth_year}년에 태어난 아이는 특례로 2026년부터 2029년까지 ` +
                    "나이와 관계없이 매달 받습니다. "
                  : "") +
                "비수도권·인구감소지역은 금액이 더해집니다."],
        sources: ["CHILD_ACT", "CHILD_DECREE"], order: 4,
      }));
    }
    if (currentRules) {
      // 첫만남이용권
      const amount = birthOrder <= 1 ? b.first_meet_first : b.first_meet_later;
      const orderText = birthOrder <= 1 ? "첫째" : "둘째 이후";
      const end = addDays(addYears(birth, b.first_meet_use_years), -1);
      if (keep(end)) {
        let note = "첫만남이용권은 기한이 지나면 남은 금액을 쓸 수 없습니다. " +
                   "표의 날짜는 태어난 날부터 세어 2년이 되는 날입니다.";
        if (newLaw) note += rules.NEW_LAW_FIRST_MEET_NOTE;
        items.push(makeItem({
          id: "first_meet", category: "지원금", kind: "deadline",
          title: `첫만남이용권 ${manwon(amount)}만원(${orderText}) 사용 기한`, subject: "첫만남이용권",
          label: "출생한 날부터 2년이 되는 날까지", start: birth, end, notes: [note],
          sources: ["CHILD_ACT", "CHILD_DECREE"].concat(newLaw ? ["CHILD_ACT_2027"] : []), order: 5,
        }));
      }
    }
    return items;
  }

  function allItems(birth, { jeVaccine = "inactivated", rotaDoses = 0, birthOrder = 1, scope = "preschool",
                             asOf = null, categories = ALL_CATEGORIES } = {}) {
    let items = [];
    if (categories.includes("접종")) items = items.concat(vaccineItems(birth, jeVaccine, rotaDoses, scope));
    if (categories.includes("검진")) items = items.concat(checkupItems(birth));
    if (categories.includes("지원금")) items = items.concat(benefitItems(birth, birthOrder, asOf));
    return items;
  }

  /** 지금 진행 중인 인플루엔자 절기 안내(대상일 때만). 없으면 null. */
  function fluSeasonNote(birth, asOf) {
    for (const s of rules.FLU_SEASONS) {
      const start = parseDate(s.start), end = parseDate(s.end);
      const bornFrom = parseDate(s.born_from), bornTo = parseDate(s.born_to);
      if (start <= asOf && asOf <= end && bornFrom <= birth && birth <= bornTo && addMonths(birth, 6) <= asOf) {
        return s.text;
      }
    }
    return null;
  }

  // ── 묶기: 같은 날 같은 기간인 접종은 한 번 방문으로 묶는다 ──
  function groupVisits(items) {
    const groups = new Map();                 // 처음 나온 순서를 지킨다(파이썬 dict와 같다)
    for (const it of items) {
      const key = JSON.stringify([it.category, it.kind, it.start, it.end, it.label]);
      if (!groups.has(key)) {
        groups.set(key, { category: it.category, kind: it.kind, label: it.label,
                          start: it.start, end: it.end, showEnd: it.showEnd, items: [] });
      }
      groups.get(key).items.push(it);
    }
    return sortedBy(Array.from(groups.values()), (g) => [
      g.start === null ? MAX_DAY : g.start, Math.min(...g.items.map((i) => i.order)),
      g.end === null ? MAX_DAY : g.end, g.label]);
  }

  // ═════════════════════════════════════════════════════════════
  // 3. records.py — 이용자가 말한 '이미 맞은 접종·받은 검진'을 항목 id로 바꾼다
  //    도구는 접종 기록을 조회하지 않는다. 대신 이용자가 대화에서 말한 기록
  //    ("6개월 접종까지 다 맞았어요", "B형간염, BCG", "DTaP 3차", "건강검진 2차", "5가 2차", "돌 전 접종")을 받아
  //    그 항목을 답에서 빼거나(지금 챙길 일·캘린더) '맞음'으로 표시한다(전체 일정표).
  //
  //    잘못 빼는 것이 남겨 두는 것보다 위험하므로 확실할 때만 뺀다.
  //    - '안 맞았어요', '아직', '빼고'처럼 맞지 않았다는 뜻일 수 있는 말이 있으면 그 기록은 읽지 않는다.
  //    - 이름 뒤에 조사가 아닌 말이 붙으면(예: '치과 검진', 'A형 독감', '15가') 다른 뜻일 수 있어 읽지 않는다.
  //    - 권장 기간이 아직 시작하지 않은 차수는 맞았다고 보지 않는다.
  //    - 알아듣지 못한 말은 그대로 되돌려 알린다.
  //    정규식의 숫자는 파이썬의 \d처럼 유니코드 십진 숫자(\p{Nd}), 공백은 파이썬의 \s와 같은 글자들이다.
  // ═════════════════════════════════════════════════════════════
  const RECORD_NOISE = longestFirst(rules.RECORD_NOISE);                          // 이름을 찾기 전에 지우는 말(긴 것부터)
  const RECORD_ALIAS_NAMES = longestFirst(Object.keys(rules.RECORD_ALIASES));     // 이용자가 쓰는 이름(긴 것부터 찾는다)
  const RECORD_BIRTHDAY_WORDS = longestFirst(Object.keys(rules.RECORD_BIRTHDAY)); // '돌 전', '돌' 같은 말
  const NUMBER_COMMA_RE = new RegExp(`(\\p{Nd})[${PY_SPACE}]*[,，、][${PY_SPACE}]*(?=\\p{Nd})`, "gu");

  /** 기록을 하나씩 나눈다. 쉼표로 이은 글이나 목록(배열)을 받는다. '1,2차'처럼 숫자 사이 쉼표는 나누지 않는다. */
  function doneTokens(done) {
    if (done === null || done === undefined) return [];
    const joined = Array.isArray(done) ? done.map((d) => pyStr(d)).join(",") : pyStr(done);
    const text = joined.replace(NUMBER_COMMA_RE, "$1·");
    return text.split(/[,，、;]/).map((t) => strip(t)).filter((t) => t !== "");
  }

  /** 이름만 남긴다: 띄어쓰기, 'N개월', 'N차·N회'(1·2차, 1~3차 포함), "맞았어요" 같은 말을 지운다. */
  function cleanRecord(text) {
    let s = removeSpaces(text.toLowerCase());
    s = s.replace(/\p{Nd}+개월/gu, "");
    s = s.replace(/[\p{Nd}·~\-]*\p{Nd}+(?:차|회)/gu, "");
    for (const word of RECORD_NOISE) s = replaceAll(s, word, "");
    return s.replace(/^[.!~·-]+|[.!~·-]+$/g, "");
  }

  /** word 그대로이거나, word 뒤에 조사 같은 말(RECORD_TAILS)만 붙었는지. */
  const nameMatches = (name, word) => name.startsWith(word) && rules.RECORD_TAILS.includes(name.slice(word.length));

  /** 이름 → 묶음들. 이름 그대로이거나 이름 뒤에 조사 같은 말만 붙은 경우에만 찾는다. 없으면 null. */
  function findGroups(name) {
    if (name === "") return null;
    if (has(rules.RECORD_ALIASES, name)) return rules.RECORD_ALIASES[name].slice();
    for (const alias of RECORD_ALIAS_NAMES) {
      if (nameMatches(name, alias)) return rules.RECORD_ALIASES[alias].slice();
    }
    return null;
  }

  /** '돌 전'(11개월), '돌'(12개월) 같은 말이면 그 개월 수. 아니면 null. */
  function birthdayMonths(name) {
    for (const word of RECORD_BIRTHDAY_WORDS) {
      if (name === word || nameMatches(name, word)) return rules.RECORD_BIRTHDAY[word];
    }
    return null;
  }

  /** 묶음에 든 항목 가운데 권장 기간이 시작한 것. 차수를 말했으면 그 차수까지만. 항목 id는 앞부분 + 차수 숫자(없으면 1차)다. */
  function groupIds(items, group, dose, asOf) {
    const out = [];
    for (const it of items) {
      for (const prefix of rules.RECORD_GROUPS[group][1]) {
        const rest = it.id.startsWith(prefix) ? it.id.slice(prefix.length) : null;
        if (rest === null || !/^\p{Nd}*$/u.test(rest)) continue;
        const number = rest === "" ? 1 : pyInt(rest);
        const started = it.start !== null && it.start <= asOf;
        if (started && (dose === null || number <= dose)) out.push(it.id);
        break;
      }
    }
    return out;
  }

  /** 일정에 있는 그 묶음의 가장 큰 차수(없으면 0). */
  function maxDose(items, group) {
    let best = 0;
    for (const it of items) {
      for (const prefix of rules.RECORD_GROUPS[group][1]) {
        const rest = it.id.startsWith(prefix) ? it.id.slice(prefix.length) : null;
        if (rest === null || !/^\p{Nd}*$/u.test(rest)) continue;
        best = Math.max(best, rest === "" ? 1 : pyInt(rest));
        break;
      }
    }
    return best;
  }

  /** 일본뇌염 백신 종류를 말했는데 일정의 종류와 다르면 true(그 기록은 읽지 않는다). */
  function jeTypeMismatch(compact, items) {
    const saidLive = compact.includes("생백신") || compact.includes("약독화") || compact.includes("일본뇌염생");
    const saidInactivated = compact.includes("불활성화") || compact.includes("사백신");
    const hasLive = items.some((it) => it.id.startsWith("ljev"));
    const hasInactivated = items.some((it) => it.id.startsWith("ijev"));
    return (saidLive && !hasLive) || (saidInactivated && !hasInactivated);
  }

  /** '생후 N개월까지 다 맞았다': [마친 것으로 볼 접종 id, 기간이 길어 남겨 둔 접종 id]. */
  function throughMonths(items, birth, n, asOf) {
    const limit = Math.min(addMonths(birth, n), asOf);
    const last = addDays(addMonths(birth, n + rules.RECORD_MONTHS_GRACE), -1);
    const done = [], kept = [];
    for (const it of items) {
      if (it.category !== "접종" || it.kind !== "action" || it.id === "flu" || it.start === null || it.start > limit) {
        continue;
      }
      if (it.end !== null && it.end <= last) done.push(it.id);
      else kept.push(it.id);
    }
    return [done, kept];
  }

  /**
   * 이용자가 말한 기록을 읽는다.
   *   given  : 기록을 말했는지              ids    : 마친 것으로 볼 항목 id(Set)
   *   applied: 알아들은 기록(보여 줄 이름)    unknown: 알아듣지 못한 말(쓴 그대로)
   *   kept   : 'N개월까지'에서 기간이 길어 남겨 둔 접종 이름
   */
  function readDone(done, items, birth, asOf) {
    const parts = doneTokens(done);
    const rec = { given: parts.length > 0, ids: new Set(), applied: [], unknown: [], kept: [] };
    let keptIds = [];
    let lastGroups = null;
    for (const raw of parts) {
      const compact = removeSpaces(raw.toLowerCase());
      if (rules.RECORD_NEGATION.some((word) => compact.includes(word))) {
        if (!rec.unknown.includes(raw)) rec.unknown.push(raw);
        lastGroups = null;
        continue;
      }
      // 차수를 모두 읽어 가장 큰 것을 쓴다('1차~3차'는 3차까지)
      const doses = Array.from(compact.matchAll(/(\p{Nd}+)(?:차|회)/gu), (m) => pyInt(m[1]));
      const monthsM = /(\p{Nd}+)개월/u.exec(compact);
      const name = cleanRecord(raw);
      let groups = findGroups(name);
      if (groups === null && name === "" && doses.length > 0 && lastGroups !== null && lastGroups.length > 0) {
        groups = lastGroups;              // 'B형간염 1차, 2차'의 '2차'
      }
      const birthday = groups === null ? birthdayMonths(name) : null;
      let label = null;
      if (groups !== null && groups.length > 0) {
        const n = doses.length > 0 ? doses.reduce((a, b) => (b > a ? b : a)) : null;   // 아주 긴 글에도 펼치기(...)를 쓰지 않는다
        const tooBig = n !== null && (n > rules.RECORD_MAX_DOSE || n < 1 ||
                                      (groups.length > 1 && n > rules.RECORD_COMBO_MAX_DOSE) ||
                                      n > Math.max(...groups.map((g) => maxDose(items, g))));
        const mismatch = groups.length === 1 && groups[0] === "je" && jeTypeMismatch(compact, items);
        if (!tooBig && !mismatch) {
          for (const g of groups) {
            if (g === "flu" && fluSeasonNote(birth, asOf) === null) continue;   // 절기가 아니면 '이번 절기에 맞았다'로 볼 수 없다
            for (const id of groupIds(items, g, n, asOf)) rec.ids.add(id);
          }
          const names = groups.map((g) => rules.RECORD_GROUPS[g][0]).join("·");
          if (n !== null) label = `${names} ${n}차까지`;
          else if (groups.length === 1 && groups[0] === "flu") label = `${names}(이번 절기)`;
          else label = `${names}(지금까지 시작된 차수 모두)`;
          lastGroups = groups;
        }
      } else if ((monthsM && name === "") || birthday !== null) {
        const n = birthday !== null ? birthday : pyInt(monthsM[1]);
        if (n <= rules.RECORD_MAX_MONTHS) {
          const [ids, kept] = throughMonths(items, birth, n, asOf);
          for (const id of ids) rec.ids.add(id);
          keptIds = keptIds.concat(kept);
          if (birthday === null) label = `생후 ${n}개월까지의 접종`;
          else label = birthday === 11 ? "돌 전 접종" : birthday === 12 ? "돌 접종까지" : null;
        }
        lastGroups = null;
      }
      if (label === null) {
        if (!rec.unknown.includes(raw)) rec.unknown.push(raw);
        continue;
      }
      if (!rec.applied.includes(label)) rec.applied.push(label);
    }
    if (rec.ids.has("rv1") && items.some((it) => it.id === "rv_start_limit")) {
      rec.ids.add("rv_start_limit");      // 로타 1차를 맞았으면 '시작할 수 있는 마지막 날'은 지난 일이다
    }
    rec.kept = items.filter((it) => keptIds.includes(it.id) && !rec.ids.has(it.id)).map((it) => it.title);
    return rec;
  }

  /** 답 머리에 붙이는 '알려 주신 기록' 줄. schedule은 전체 일정표인지, short는 짧은 답인지. */
  function recordLines(rec, items, { schedule = false, short = false } = {}) {
    if (!rec.given) return [];
    const out = [];
    if (rec.applied.length > 0) {
      const marked = items.filter((it) => rec.ids.has(it.id) && it.id !== "rv_start_limit");
      const count = marked.length;
      const hasVaccine = marked.some((it) => it.category === "접종");
      const hasCheckup = marked.some((it) => it.category === "검진");
      let tail;
      if (count === 0) {
        tail = "이 답에 해당하는 항목이 없어 그대로 두었습니다.";
      } else if (schedule && !short) {
        const mark = hasVaccine && hasCheckup ? "'맞음'·'받음'" : hasCheckup ? "'받음'" : "'맞음'";
        tail = `${count}건을 표에 ${mark}으로 표시했습니다.`;
      } else if (schedule) {
        tail = `${count}건을 이미 마친 것으로 보고 표에서 뺐습니다.`;
      } else {
        tail = `${count}건을 이미 마친 것으로 보고 뺐습니다.`;
      }
      out.push(`- 알려 주신 기록: ${rec.applied.join(", ")} → ${tail}`);
    }
    if (rec.kept.length > 0) {
      out.push(`- 권장 기간이 길어 맞았는지 알 수 없는 접종은 남겨 두었습니다: ${rec.kept.join(", ")}`);
    }
    if (rec.unknown.length > 0) out.push(`- 알아듣지 못한 기록: ${rec.unknown.join(", ")} (그대로 두었습니다)`);
    return out;
  }

  // ═════════════════════════════════════════════════════════════
  // 4. render.py — 계산 결과를 사람이 읽을 글(마크다운)로 바꾼다
  // ═════════════════════════════════════════════════════════════
  const RECENT_PAST_DAYS = rules.render.RECENT_PAST_DAYS;     // '최근 끝난 항목'으로 자세히 보여 줄 범위
  // 최근 끝난 항목이 없을 때 꺼내 보일 수 있는 범위(그보다 오래된 것은 건수만 알린다)
  const PROMOTE_PAST_DAYS = rules.render.PROMOTE_PAST_DAYS;
  // '먼저 챙길 일'에 올릴 수 있는 지원금 기한(이보다 먼 기한은 올리지 않는다)
  const FIRST_LINE_DEADLINE_DAYS = rules.render.FIRST_LINE_DEADLINE_DAYS;

  // ── 공통 조각 ──────────────────────────────────────────────
  function statusText(g, asOf) {
    const showEnd = g.showEnd !== false;
    if (g.start !== null && asOf < g.start) return `D-${g.start - asOf}`;
    if (g.end === null) return "지금 가능";
    if (asOf <= g.end) {
      if (!showEnd) return "지금 가능";
      const left = g.end - asOf;
      return left === 0 ? "오늘까지" : `지금 · ${left}일 남음`;
    }
    return showEnd ? "기간 지남" : "접종 여부 확인";
  }

  function periodText(start, end, showEnd) {
    if (start === null) return "-";
    if (end === null || !showEnd) return `${iso(start)}부터`;
    if (start === end) return iso(start);
    return `${iso(start)} ~ ${iso(end)}`;
  }

  const titles = (items) => items.map((it) => it.title).join(" · ");

  function header(birth, asOf, expected) {
    if (expected) {
      return [`- 출산 예정일: ${iso(birth)} (기준일 ${iso(asOf)}에서 ${birth - asOf}일 뒤)`,
              "- 예정일 기준 예상 일정입니다. 태어난 뒤 실제 출생일로 다시 계산하세요."];
    }
    return [`- 생년월일: ${iso(birth)}`,
            `- 기준일: ${iso(asOf)} (${ageText(birth, asOf)})`];
  }

  /** 출산 예정일 보기에서 쓰는 상태 표현(태어난 날 기준). */
  function birthRelative(g, birth) {
    if (g.start !== null && birth < g.start) return `출생 ${g.start - birth}일 뒤부터`;
    if (g.end === null || g.showEnd === false) return "출생 직후부터";
    return `출생 ${g.end - birth}일 뒤까지`;
  }

  function sourcesBlock(sourceIds) {
    const lines = ["**근거**"];
    for (const sid of unique(sourceIds)) {
      const src = rules.SOURCES[sid];
      lines.push(`- ${src.title} — ${src.org} (${src.url})`);
    }
    return lines;
  }

  /** 'DTaP 5차(추가)' → 'DTaP 5차(추가·맞음)', 'B형간염 1차' → 'B형간염 1차(맞음)'. */
  const doneTitle = (title) => (title.endsWith(")") ? title.slice(0, -1) + "·맞음)" : title + "(맞음)");

  /** 절기 안내문에 맞는 근거 문서. 절기가 바뀌어도 rules.FLU_SEASONS만 고치면 된다. */
  const fluSource =(note) => rules.FLU_SEASONS.find((s) => s.text === note).source;

  const sourcesLine = (sourceIds) => "근거: " + unique(sourceIds.map((sid) => rules.SOURCES[sid].short)).join(" · ");

  /** 답 끝의 '이어서 물어볼 수 있어요'. 모델이 다음 제안을 따로 지어내지 않게 도구가 만든다. */
  function followUps(keys) {
    const out = ["### 이어서 물어볼 수 있어요"];
    for (const key of keys) {
      const [ask, what] = rules.FOLLOW_UPS[key];        // [이용자가 할 말, 그러면 무엇을 해 주는지]
      out.push(`- ${ask} — ${what}`);
    }
    out.push("");
    return out;
  }

  /** A형간염 1차를 맞았을 수 있고 2차 권장 기간이 아직 끝나지 않았으면, 1차 접종일로 2차를 계산하자고 권한다. */
  function hepaFollowUp(items, asOf, expected) {
    let first = null, second = null;
    for (const it of items) {
      if (it.id === "hepa1") first = it;
      if (it.id === "hepa2") second = it;
    }
    return !expected && first !== null && second !== null && !second.done &&
           first.start <= asOf && asOf <= second.end;
  }

  /** 표와 강조 기호가 없는 글로 바꾼다. 표를 그리지 못하는 대화 화면을 위한 형식(format: "text"). */
  function toPlain(md) {
    const lines = md.split("\n");
    const out = [];
    const separatorRow = new RegExp(`^[${PY_SPACE}|:\\-]+$`);       // 표 머리 아래의 |---|---| 줄
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (line.startsWith("|")) {
        const block = [];
        while (i < lines.length && lines[i].startsWith("|")) {
          block.push(lines[i]);
          i += 1;
        }
        // 표 머리가 있으면 칸마다 머리 이름을 붙인다: "- 시기: 생후 2개월 / 기간: … / 상태: …"
        const cellsOf = (row) => strip(row).replace(/^\|+|\|+$/g, "").split("|").map((c) => strip(c));
        const hasHead = block.length >= 2 && separatorRow.test(block[1]);
        const head = hasHead ? cellsOf(block[0]) : [];
        for (const row of hasHead ? block.slice(2) : block) {
          const cells = cellsOf(row);
          if (head.length > 0 && head.length === cells.length) {
            out.push("- " + cells.map((c, k) => `${head[k]}: ${c}`).join(" / "));
          } else {
            out.push("- " + cells.join(" / "));
          }
        }
        continue;
      }
      if (line.startsWith("## ")) out.push(`[${line.slice(3)}]`);
      else if (line.startsWith("### ")) out.push(`■ ${line.slice(4)}`);
      else if (line === "**근거**") out.push("■ 근거");
      else out.push(line);
      i += 1;
    }
    return out.map((o) => replaceAll(o, "**", "")).join("\n");
  }

  /**
   * 맨 위의 '먼저 챙길 일' 한 줄. 모델이 요약을 따로 쓰지 않아도 되게 도구가 만든다.
   *
   * 기한(검진 마감·신청 기한)과 daysAhead일 안에 권장 기간이 끝나는 접종을, 끝나는 날이 빠른 순서로
   * 두 날짜까지 보여 준다. 그런 일이 없으면 가장 먼저 시작하는 일을 '다음에 챙길 일'로 보여 준다.
   * parts는 splitDue()의 결과. 해당하는 일이 없으면 null.
   */
  function firstLine(parts, asOf, birth, expected, daysAhead) {
    const horizon = addDays(asOf, daysAhead);
    const byEnd = new Map();           // 끝나는 날 → [[종류(0=기한, 1=접종), 순서, 이름], …]
    const add = (end, entry) => {
      if (!byEnd.has(end)) byEnd.set(end, []);
      byEnd.get(end).push(entry);
    };
    for (const it of parts.near) add(it.end, [0, it.order, it.title]);
    for (const g of groupVisits(parts.nowOpen)) {
      if (g.end !== null && g.showEnd && g.end <= horizon) {
        add(g.end, [1, Math.min(...g.items.map((i) => i.order)), titles(g.items)]);
      }
    }
    if (byEnd.size > 0) {
      const picks = [];
      let hasVaccine = false;
      const ends = Array.from(byEnd.keys()).sort((a, b) => a - b).slice(0, 2);
      for (const end of ends) {
        const entries = sortedBy(byEnd.get(end), (entry) => entry);
        hasVaccine = hasVaccine || entries.some((entry) => entry[0] === 1);
        let when;
        if (expected) {
          when = `출생 ${end - birth}일 뒤까지`;
        } else {
          const left = end - asOf;
          when = left === 0 ? "오늘까지" : `${left}일 남음`;
        }
        picks.push(`${entries.map((entry) => entry[2]).join(" · ")} — ${iso(end)}까지(${when})`);
      }
      let text = `**${expected ? "태어나면 먼저 챙길 일" : "먼저 챙길 일"}**: ` + picks.join(", 그다음 ") + ".";
      if (hasVaccine && !expected) text += " 접종은 이미 맞혔다면 넘어가세요.";
      return text;
    }
    // 기간 안에 끝나는 일이 없으면, 지금 할 수 있는 일과 지원금 기한 가운데 가장 먼저 끝나는 것.
    // 후보는 [끝나는 날, 종류(0=지원금 기한, 1=지금 할 수 있는 일), 순서, 이름, 분야]이고 앞 칸부터 견줘 가장 작은 것을 고른다.
    const later = groupVisits(parts.nowOpen).filter((g) => g.end !== null && g.showEnd)
      .map((g) => [g.end, 1, Math.min(...g.items.map((i) => i.order)), titles(g.items), g.category])
      .concat(parts.info.filter((it) => it.kind === "deadline" && it.end <= addDays(asOf, FIRST_LINE_DEADLINE_DAYS))
        .map((it) => [it.end, 0, it.order, it.title, it.category]));
    if (later.length > 0) {
      const [end, , , title, category] = sortedBy(later, (entry) => entry)[0];     // 파이썬의 min(later)
      const when = expected ? `출생 ${end - birth}일 뒤까지` : `${end - asOf}일 남음`;
      const label = expected ? "태어나면 먼저 챙길 일" : "먼저 챙길 일";
      let text = `**${label}**: ${title} — ${iso(end)}까지(${when}).`;
      if (category === "접종" && !expected) text += " 접종은 이미 맞혔다면 넘어가세요.";
      return text;
    }
    if (parts.upcoming.length > 0) {
      const g = groupVisits(parts.upcoming)[0];
      const when = expected ? `출생 ${g.start - birth}일 뒤` : `D-${g.start - asOf}`;
      return `**다음에 챙길 일**: ${titles(g.items)} — ${iso(g.start)}부터(${when}).`;
    }
    return null;
  }

  function collectNotes(items) {
    let notes = [];
    for (const it of items) notes = notes.concat(it.notes);
    return unique(notes);
  }

  function collectSources(items) {
    let src = [];
    for (const it of items) src = src.concat(it.sources);
    return src;
  }

  function benefitPeriod(it) {
    if (it.kind === "deadline") return `${iso(it.end)}까지`;
    if (it.id === "child_allowance") return `${yearMonth(it.end)}분까지`;
    return `${yearMonth(it.start)} ~ ${yearMonth(it.end)}`;
  }

  function benefitStatus(it, asOf) {
    const [state, days] = itemStatus(it, asOf);
    if (state === "예정") return `D-${days}`;
    if (state === "지남") return it.kind === "deadline" ? "기한 지남" : "끝남";
    if (it.kind === "deadline") return days === 0 ? "오늘까지" : `${days}일 남음`;
    return "지급 기간";
  }

  function benefitTable(items, asOf) {
    if (items.length === 0) return ["이 생년월일에 해당하는 전국 공통 항목이 없습니다."];
    const out = ["| 항목 | 기준 | 기한·기간 | 상태 |", "|---|---|---|---|"];
    for (const it of items) {
      out.push(`| ${it.title} | ${it.label} | ${benefitPeriod(it)} | ${benefitStatus(it, asOf)} |`);
    }
    return out;
  }

  function benefitFooter(birth, items) {
    const out = collectNotes(items).map((n) => `- ${n}`);
    if (!items.some((i) => i.id === "parent_pay_0")) {
      out.push("- 출생신고 기한, 부모급여, 첫만남이용권은 2024년 이후에 태어난 아이만 계산합니다" +
               "(그 전에는 금액과 기준이 달랐습니다).");
    }
    out.push(`- 어디서: ${rules.WHERE["지원금"]}`);
    out.push("- 지자체가 따로 주는 출산지원금 등은 지역마다 달라 이 표에 없습니다. 사는 곳 행정복지센터에 확인하세요.");
    out.push("- 금액과 기준은 2026년 11월 현행 법령 기준입니다. 법령이 바뀌면 달라질 수 있습니다.");
    return out;
  }

  // ── 1) 전체 일정표 ─────────────────────────────────────────
  /**
   * 전체 일정표. short이면 지났거나 마친 항목과 알아둘 점을 빼고 남은 일만 보여 준다.
   * recordsHead는 머리에 붙일 '알려 주신 기록' 줄, recordsGiven은 이용자가 기록을 말했는지.
   */
  function renderSchedule(birth, asOf, expected, items,
                          { jeVaccine, scope, categories = ALL_CATEGORIES, recordsHead = [], recordsGiven = false,
                            short = false }) {
    const out = ["## 우리 아이 일정표", ...header(birth, asOf, expected), ...recordsHead];
    const jeText = jeVaccine === "inactivated" ? "불활성화 백신" : "약독화 생백신";
    const scopeText = scope === "all" ? "출생 ~ 만 12세" : "출생 ~ 취학 전(만 6세)";
    out.push(`- 범위: ${scopeText} · 일본뇌염은 ${jeText} 기준`);
    out.push("");
    let hidden = 0;
    const noRecord = recordsGiven ? rules.NO_RECORD_PARTIAL_NOTE : rules.NO_RECORD_NOTE;
    const PAST_STATES = ["기간 지남", "접종 여부 확인"];

    const vaccines = items.filter((i) => i.category === "접종" && i.kind === "action");
    const flu = fluSeasonNote(birth, asOf);
    let anyVaccinePast = false;
    if (vaccines.length > 0) {
      const rows = [];
      for (const g of groupVisits(vaccines)) {
        const allDone = g.items.every((i) => i.done);
        let state = statusText(g, asOf);
        const isFlu = g.items.some((i) => i.id === "flu");
        if (state === "지금 가능" && isFlu && !flu) state = "매년 가을 절기";
        const past = PAST_STATES.includes(state);
        if (past && !allDone) anyVaccinePast = true;
        let names;
        if (short) {
          const left = g.items.filter((i) => !i.done);       // 짧은 답: 마친 항목은 조용히 뺀다
          if (left.length === 0) continue;
          if (past) {
            hidden += left.length;
            continue;
          }
          names = titles(left);
        } else if (allDone) {
          state = isFlu ? "이번 절기 맞음" : "맞음";
          names = titles(g.items);
        } else {
          names = g.items.map((i) => (i.done ? doneTitle(i.title) : i.title)).join(" · ");
        }
        rows.push(`| ${g.label} | ${periodText(g.start, g.end, g.showEnd)} | ${names} | ${state} |`);
      }
      out.push("### 예방접종 (국가예방접종)");
      if (rows.length > 0) out.push("| 시기 | 기간 | 맞을 접종 | 상태 |", "|---|---|---|---|", ...rows);
      else out.push("남은 접종이 없습니다.");
      out.push("");
      let notes;
      if (short) {
        notes = [noRecord];
      } else {
        const rota = items.find((i) => i.id === "rv_start_limit");
        notes = [noRecord].concat(rota && !rota.done ? rota.notes : [], collectNotes(vaccines));
        if (flu) notes.push(flu);
        notes.push(rules.NOT_COVERED_NOTE, rules.DELAY_GUIDE, `어디서: ${rules.WHERE["접종"]}`);
      }
      for (const n of unique(notes)) out.push(`- ${n}`);
      out.push("");
    }

    const checkups = items.filter((i) => i.category === "검진");
    if (checkups.length > 0) {
      const rows = [];
      for (const it of sortedBy(checkups, (i) => [i.start, i.order])) {
        const g = { start: it.start, end: it.end, showEnd: true };
        const state = it.done ? "받음" : statusText(g, asOf);
        if (short && it.done) continue;
        if (short && state === "기간 지남") {
          hidden += 1;
          continue;
        }
        rows.push(`| ${it.title} | ${it.label} | ${periodText(it.start, it.end, true)} | ${state} |`);
      }
      out.push("### 영유아 건강검진·구강검진");
      if (rows.length > 0) out.push("| 검진 | 시기 | 검진 기간 | 상태 |", "|---|---|---|---|", ...rows);
      else out.push("남은 검진이 없습니다.");
      out.push("");
      if (!short) out.push(`- ${rules.CHECKUP_NOTE}`, `- 어디서: ${rules.WHERE["검진"]}`, "");
    }

    const benefits = items.filter((i) => i.category === "지원금");
    if (categories.includes("지원금")) {
      if (short) {
        const left = benefits.filter((i) => itemStatus(i, asOf)[0] !== "지남");
        hidden += benefits.length - left.length;
        const table = left.length > 0 || benefits.length === 0 ? benefitTable(left, asOf)
                                                               : ["남은 기한·지급 기간이 없습니다."];
        out.push("### 출생신고와 지원금", ...table, "");
      } else {
        out.push("### 출생신고와 지원금", ...benefitTable(benefits, asOf), "",
                 ...benefitFooter(birth, benefits), "");
      }
    }

    if (short && hidden) out.push(`기간이 지난 항목 ${hidden}건은 표에서 뺐습니다.`, "");
    let asks;
    if (short) {
      asks = ["detail_schedule", "due", "calendar"];
    } else {
      asks = categories.includes("접종") && hepaFollowUp(items, asOf, expected) ? ["hepa"] : [];
      if (anyVaccinePast && !recordsGiven && !expected) asks.push("done");
      asks = asks.concat(["due", "calendar"]).slice(0, 3);
    }
    out.push(...followUps(asks));
    out.push(rules.DISCLAIMER);
    let src = [];
    if (vaccines.length > 0) src = src.concat(rules.VACCINE_SECTION_SOURCES, flu ? [fluSource(flu)] : []);
    src = src.concat(collectSources(checkups.concat(benefits)));
    if (src.length > 0) {
      if (short) out.push("", sourcesLine(src));
      else out.push("", ...sourcesBlock(src));
    }
    return out.join("\n");
  }

  // ── 2) 지금 챙길 일 ────────────────────────────────────────
  /**
   * 항목을 여섯 묶음으로 나눈다.
   *   near     : 기한이 daysAhead일 안에 끝나는 일(검진 마감, 신청·사용 기한, 로타 시작 기한)
   *   nowOpen  : 지금 권장 기간인 접종과, 아직 기한이 넉넉한 검진
   *   upcoming : daysAhead일 안에 시작하는 일
   *   recentPast / oldPast : 기간이 지난 일(최근 180일 / 그 이전)
   *   info     : 지금 받는 지원금, 기한이 넉넉한 이용권
   */
  function splitDue(items, asOf, daysAhead, birth) {
    const horizon = addDays(asOf, daysAhead);
    const recent = addDays(asOf, -RECENT_PAST_DAYS);
    const fluNow = fluSeasonNote(birth, asOf) !== null;
    const rotaClosed = asOf > rotaCompleteBy(birth);
    let near = [], upcoming = [], recentPast = [], oldPast = [];
    const nowOpen = [], info = [];
    for (const it of items) {
      const [state] = itemStatus(it, asOf);
      if (it.kind === "period") {
        if (state === "지금") info.push(it);
        continue;
      }
      if (it.id === "flu") {
        if (state === "지금" && fluNow) nowOpen.push(it);
        continue;
      }
      if (it.id === "hepa2" && items.some((x) => x.id === "hepa1" && itemStatus(x, asOf)[0] !== "지남")) continue;
      if (state === "지금") {
        if (it.kind === "deadline" && it.end <= horizon) near.push(it);
        else if (it.kind === "deadline" && it.category === "지원금") info.push(it);
        else if (it.id !== "rv_start_limit") nowOpen.push(it);
      } else if (state === "예정") {
        if (it.start <= horizon && it.id !== "rv_start_limit") upcoming.push(it);
      } else if (state === "지남") {
        if (it.id === "rv_start_limit") continue;                    // 지나간 로타 시작 기한은 다시 알리지 않는다
        if (ROTA_IDS.includes(it.id) && rotaClosed) continue;        // 생후 8개월 0일이 지나면 로타는 따라잡을 수 없다
        if (it.category === "지원금") {
          recentPast.push(it);                                       // 지원금 기한은 따로 확인할 곳이 없어 늘 구체적으로 보여 준다
          continue;
        }
        (it.end >= recent ? recentPast : oldPast).push(it);
      }
      // state === "확인": 종료일을 근거 있게 말할 수 없는 항목은 '지났다'고 하지 않는다
    }
    // 최근 180일 안에 끝난 항목이 없는 분야는, 가장 최근에 끝난 묶음 하나를 꺼내 구체적으로 보여 준다
    for (const category of ["접종", "검진"]) {
      if (recentPast.some((i) => i.category === category)) continue;
      // 지난 검진은 다시 받을 수 없으니 오래된 것은 꺼내지 않는다(지난 접종은 늦게라도 맞으므로 꺼낸다)
      const older = oldPast.filter((i) => i.category === category &&
                                          (category === "접종" || i.end >= addDays(asOf, -PROMOTE_PAST_DAYS)));
      if (older.length > 0) {
        const latest = Math.max(...older.map((i) => i.end));
        const moved = older.filter((i) => i.end === latest);
        recentPast = recentPast.concat(moved);
        oldPast = oldPast.filter((i) => !moved.includes(i));
      }
    }
    near = sortedBy(near, (i) => [i.end, i.order, i.id]);
    upcoming = sortedBy(upcoming, (i) => [i.start, i.order, i.id]);
    recentPast = sortedBy(recentPast, (i) => [i.end, i.order, i.id]);
    return { near, nowOpen, upcoming, recentPast, oldPast, info };
  }

  /**
   * asOf는 계산 기준일(출산 예정일이면 예정일), askedOn은 이용자가 물은 날.
   * items에서 이용자가 마쳤다고 한 항목은 이미 빠져 있다(allItems는 빼기 전의 전체 목록). short이면 지금 할 일만 보여 준다.
   */
  function renderDue(birth, asOf, expected, items, daysAhead, askedOn = null,
                     { recordsHead = [], recordsGiven = false, short = false, allItems: everyItem = null } = {}) {
    const parts = splitDue(items, asOf, daysAhead, birth);
    const out = [expected ? "## 태어나면 챙길 일" : "## 지금 챙길 일",
                 ...header(birth, askedOn === null ? asOf : askedOn, expected), ...recordsHead, ""];
    const first = firstLine(parts, asOf, birth, expected, daysAhead);
    if (first) out.push(first, "");
    let shown = [];

    if (parts.near.length > 0) {
      out.push(expected ? `### 태어난 뒤 ${daysAhead}일 안에 끝나는 기한`
                        : `### 기한이 가까운 일 (앞으로 ${daysAhead}일 안에 끝나요)`);
      for (const it of parts.near) {
        const left = it.end - asOf;
        let leftText = left === 0 ? "오늘까지" : `${left}일 남음`;
        if (expected) leftText = `출생 ${left}일 뒤까지`;
        out.push(`- **${it.title}** — ${iso(it.end)}까지 (${leftText}) · ${it.label}`);
      }
      shown = shown.concat(parts.near);
      out.push("");
    }

    if (parts.nowOpen.length > 0) {
      out.push(expected ? "### 태어나면 바로 챙길 접종"
                        : "### 지금 권장 기간인 접종·검진 (이미 했다면 넘어가세요)");
      for (const g of groupVisits(parts.nowOpen)) {
        const state = expected ? birthRelative(g, birth) : statusText(g, asOf);
        out.push(`- **${titles(g.items)}** — ${g.label} · ` +
                 `${periodText(g.start, g.end, g.showEnd)} · ${state}`);
      }
      shown = shown.concat(parts.nowOpen);
      out.push("");
    }

    if (parts.upcoming.length > 0) {
      out.push(expected ? `### 태어난 뒤 ${daysAhead}일 안에 시작하는 일`
                        : `### 앞으로 ${daysAhead}일 안에 시작하는 일`);
      for (const g of groupVisits(parts.upcoming)) {
        const when = expected ? `출생 ${g.start - birth}일 뒤` : `D-${g.start - asOf}`;
        out.push(`- **${titles(g.items)}** — ${iso(g.start)}부터 (${when}) · ${g.label}`);
      }
      shown = shown.concat(parts.upcoming);
      out.push("");
    }

    if (parts.info.length > 0 && !short) {
      out.push(expected ? "### 받게 될 지원금" : "### 지금 받을 수 있는 지원금");
      for (const it of parts.info) {
        if (it.kind === "deadline") out.push(`- ${it.title} — ${iso(it.end)}까지`);
        else out.push(`- ${it.title} — ${yearMonth(it.end)}분까지 (${it.label})`);
      }
      shown = shown.concat(parts.info);
      out.push("");
    }

    const past = parts.recentPast.concat(parts.oldPast);
    if (past.length > 0 && !short) {
      out.push("### 기간이 지난 일 (했는지 확인하세요)");
      const pastGroups = sortedBy(groupVisits(parts.recentPast),      // 끝난 날이 빠른 순서로
                                  (g) => [g.end, g.start, Math.min(...g.items.map((i) => i.order))]);
      for (const g of pastGroups) {
        out.push(`- ${titles(g.items)} — ${iso(g.end)}에 기간이 끝났어요 (${g.label})`);
      }
      if (parts.oldPast.length > 0) {
        out.push(`- 그보다 앞선 항목 ${parts.oldPast.length}건은 예방접종도우미(https://nip.kdca.go.kr)의 ` +
                 "접종 내역과 국민건강보험공단 검진 내역에서 확인하세요.");
      }
      if (past.some((i) => i.id === "retro_apply")) {
        out.push("- 아동수당·부모급여를 아직 신청하지 않았다면 바로 신청하세요. 신청한 달 치부터 받습니다.");
      }
      if (past.some((i) => i.category === "접종")) {
        let guideText = rules.DELAY_GUIDE;
        if (asOf > rotaCompleteBy(birth)) guideText = guideText.split(" 다만 로타바이러스")[0];
        out.push(`- ${guideText}`);
      }
      if (past.some((i) => ROTA_IDS.includes(i.id))) {
        out.push("- 이 아이가 로타바이러스 백신을 맞을 수 있는 마지막 날은 " +
                 `${iso(rotaCompleteBy(birth))}(생후 8개월 0일)입니다.`);
      }
      shown = shown.concat(parts.recentPast);
      out.push("");
    }

    if (parts.near.length === 0 && parts.nowOpen.length === 0 && parts.upcoming.length === 0) {
      out.push(`기준일부터 ${daysAhead}일 안에 새로 챙길 접종·검진·기한은 없습니다.`);
      out.push("");
    }

    const flu = shown.some((i) => i.id === "flu") ? fluSeasonNote(birth, asOf) : null;
    let tips = collectNotes(parts.near.concat(parts.nowOpen, parts.upcoming));
    tips = tips.concat(collectNotes(parts.info).filter(          // 법 개정 안내는 빠뜨리지 않는다
      (n) => n.includes(rules.NEW_LAW_NOTE) || n.includes(rules.NEW_LAW_FIRST_MEET_NOTE)));
    if (flu) tips.push(flu);
    const active = parts.near.concat(parts.nowOpen, parts.upcoming);
    if (active.some((i) => i.category === "검진")) tips.push(rules.CHECKUP_NOTE);
    // 지난 검진은 이제 받을 수 없으므로 '어디서(검진)'을 붙이지 않는다(지난 접종은 늦게라도 맞으므로 붙인다)
    const cats = unique(shown.filter((i) => !parts.info.includes(i) && (active.includes(i) || i.category !== "검진"))
      .map((i) => i.category));
    if (!expected) {
      const by = ymd(birth)[0];
      const entry = date(by + 7, 3, 1), notice = date(by + 6, 12, 20);
      if (date(by + 6, 3, 1) <= asOf && asOf < entry) {
        out.push("### 초등학교 입학",
          `- ${iso(entry)}에 초등학교에 입학합니다(만 6세가 된 해의 다음 해 3월 1일, 「초·중등교육법」 제13조).`,
          `- 취학통지서는 ${iso(notice)}까지 주민센터(읍·면·동)에서 보냅니다(같은 법 시행령 제17조). 예비소집 날짜는 통지서와 학교 안내를 확인하세요.`,
          "- 입학 전에 DTaP 5차·폴리오 4차·MMR 2차·일본뇌염 추가 접종을 맞았는지 예방접종도우미(https://nip.kdca.go.kr)에서 확인하세요.", "");
      }
    }
    if ((tips.length > 0 || cats.length > 0) && !short) {
      out.push("### 알아둘 점");
      for (const t of unique(tips)) out.push(`- ${t}`);
      for (const c of cats) out.push(`- 어디서(${c}): ${rules.WHERE[c]}`);
      out.push("");
    }
    let asks;
    if (short) {
      asks = ["detail_due", "calendar", "schedule"];
    } else {
      asks = hepaFollowUp(everyItem !== null ? everyItem : items, asOf, expected) ? ["hepa"] : [];
      if (!recordsGiven && !expected && past.some((i) => i.category === "접종")) asks.push("done");
      asks = asks.concat(["calendar", "schedule"]).slice(0, 3);
    }
    out.push(...followUps(asks));
    out.push(rules.DISCLAIMER);
    const src = collectSources(shown);
    if (flu) src.push(fluSource(flu));
    if (src.length > 0) out.push("", sourcesLine(src));
    return out.join("\n");
  }

  // ── 3) 출생신고·지원금 기한 ────────────────────────────────
  function renderBenefits(birth, asOf, expected, items, birthOrder) {
    const orderText = birthOrder <= 1 ? "첫째" : (birthOrder === 2 ? "둘째" : (({3: "셋째", 4: "넷째", 5: "다섯째"})[birthOrder] || `${birthOrder}번째`) + " (둘째 이후 기준)");
    const alert = [];
    for (const it of items) {
      if (it.kind !== "deadline") continue;
      const [state, days] = itemStatus(it, asOf);
      if (it.id.startsWith("birth_report") && state === "지남") {
        alert.push("출생신고 기한이 지났습니다. 아직이면 바로 신고하세요(늦으면 5만원 이하 과태료가 붙을 수 있고, 출생신고가 돼야 지원금을 신청할 수 있습니다).");
      } else if (state !== "지남" && state !== "예정" && days <= 3) {
        const day = days === 0 ? "오늘" : `${days}일 뒤(${iso(it.end)})`;
        const [y, m, dd] = ymd(it.end);
        const wd = new Date(Date.UTC(y, m - 1, dd)).getUTCDay();
        let closed = (wd === 0 || wd === 6 || days === 0) ? " 주민센터가 쉬는 날이면 복지로·정부24 온라인으로 신청하세요." : "";
        alert.push(`${it.title}: ${day}까지입니다.${closed}`);
      }
    }
    const out = ["## 출생신고와 지원금 기한", ...header(birth, asOf, expected),
                 `- 출생 순위: ${orderText}`, "",
                 ...(alert.length ? [`**⚠️ 지금 바로**: ${alert.join(" ")}`, ""] : []),
                 ...benefitTable(items, asOf), "", ...benefitFooter(birth, items), "",
                 ...followUps(asOf - birth < 60 ? ["howto_birth", "local", "calendar"] : ["local", "due", "calendar"])];
    const src = collectSources(items);
    if (src.length > 0) out.push(...sourcesBlock(src));
    while (out.length > 0 && out[out.length - 1] === "") out.pop();     // 근거가 없을 때 끝에 빈 줄을 남기지 않는다
    return out.join("\n");
  }

  // ── 4) 다음 접종일 (1차 접종일로 정해지는 백신) ────────────
  function renderNextDose(birth, asOf, firstDose, rule, rows) {
    const out = ["## 다음 접종일",
                 `- 생년월일: ${iso(birth)}`,
                 `- ${rule.name} 1차 접종일: ${iso(firstDose)} (${ageText(birth, firstDose)})`,
                 `- 기준일: ${iso(asOf)}`];
    if (firstDose > asOf) {
      out.push("- 1차 접종일이 기준일보다 뒤라서 맞을 예정인 날로 보고 계산했습니다. " +
               "실제로 맞은 날이 달라지면 다시 계산하세요.");
    }
    out.push("", "| 다음 접종 | 맞을 수 있는 가장 이른 날 | 권장 시기 | 상태 |", "|---|---|---|---|");
    for (const r of rows) {
      const state = asOf < r.earliest ? `D-${r.earliest - asOf}` : "지금 가능";
      out.push(`| ${r.title} | ${iso(r.earliest)} (${r.basis}) | ${r.recommended} | ${state} |`);
    }
    out.push("");
    const notes = rule.notes.concat([
      "접종 간격은 앞 접종일과 같은 날짜로 셉니다. 예를 들어 8월 3일에 맞았다면 6개월 뒤는 2월 3일입니다.",
      "늦어져도 처음부터 다시 맞지 않습니다. 권장 시기가 지났다면 가능한 한 빨리 맞히세요.",
      "실제 접종일은 의료기관에서 예진한 뒤 정합니다.",
      replaceAll(replaceAll(rules.NO_RECORD_NOTE, "이 표는", "이 계산은 알려 주신 1차 접종일만 쓰고 그 밖의"),
                 " 이미 맞은 접종은 넘어가세요.", ""),
      `어디서: ${rules.WHERE["접종"]}`,
    ]);
    for (const n of notes) out.push(`- ${n}`);
    out.push("", ...followUps(["due", "schedule"]), rules.DISCLAIMER, "", sourcesLine(rules.NEXT_DOSE_SOURCES));
    return out.join("\n");
  }

  // ═════════════════════════════════════════════════════════════
  // 5. ics.py — 캘린더 파일(.ics, RFC 5545) 만들기
  //    같은 입력이면 글자 하나까지 같은 파일이 나오도록 UID와 DTSTAMP를 입력값으로만 만든다.
  // ═════════════════════════════════════════════════════════════
  const PRODID = rules.ics.PRODID;

  /** 문자열을 UTF-8 바이트 배열로. 짝이 맞지 않는 대리 문자(surrogate)는 파이썬처럼 오류로 본다. */
  function utf8Bytes(text) {
    const bytes = [];
    for (const ch of text) {
      const cp = ch.codePointAt(0);
      if (cp >= 0xd800 && cp <= 0xdfff) throw new ValueError("surrogates not allowed");
      if (cp < 0x80) bytes.push(cp);
      else if (cp < 0x800) bytes.push(0xc0 | (cp >> 6), 0x80 | (cp & 0x3f));
      else if (cp < 0x10000) bytes.push(0xe0 | (cp >> 12), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
      else bytes.push(0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3f), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
    }
    return bytes;
  }

  /** SHA-1(바이트 배열) → 16진수 40자. 브라우저의 WebCrypto는 비동기라서 직접 계산한다. */
  function sha1Hex(bytes) {
    const msg = bytes.slice();
    const bitLength = bytes.length * 8;
    msg.push(0x80);
    while (msg.length % 64 !== 56) msg.push(0);
    for (let shift = 56; shift >= 0; shift -= 8) msg.push(Math.floor(bitLength / 2 ** shift) % 256);

    const rotl = (x, n) => (x << n) | (x >>> (32 - n));
    const h = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0];
    const w = new Array(80);
    for (let offset = 0; offset < msg.length; offset += 64) {
      for (let t = 0; t < 16; t++) {
        const i = offset + 4 * t;
        w[t] = (msg[i] << 24) | (msg[i + 1] << 16) | (msg[i + 2] << 8) | msg[i + 3];
      }
      for (let t = 16; t < 80; t++) w[t] = rotl(w[t - 3] ^ w[t - 8] ^ w[t - 14] ^ w[t - 16], 1);
      let [a, b, c, d, e] = h;
      for (let t = 0; t < 80; t++) {
        let f, k;
        if (t < 20) { f = (b & c) | (~b & d); k = 0x5a827999; }
        else if (t < 40) { f = b ^ c ^ d; k = 0x6ed9eba1; }
        else if (t < 60) { f = (b & c) | (b & d) | (c & d); k = 0x8f1bbcdc; }
        else { f = b ^ c ^ d; k = 0xca62c1d6; }
        const next = (rotl(a, 5) + f + e + k + w[t]) | 0;
        e = d; d = c; c = rotl(b, 30); b = a; a = next;
      }
      h[0] = (h[0] + a) | 0; h[1] = (h[1] + b) | 0; h[2] = (h[2] + c) | 0;
      h[3] = (h[3] + d) | 0; h[4] = (h[4] + e) | 0;
    }
    return h.map((x) => pad((x >>> 0).toString(16), 8)).join("");
  }

  function esc(text) {
    let out = text;
    for (const [from, to] of [["\\", "\\\\"], [";", "\\;"], [",", "\\,"], ["\r\n", "\\n"], ["\n", "\\n"]]) {
      out = replaceAll(out, from, to);
    }
    return out;
  }

  /** 한 줄이 75옥텟을 넘으면 접는다(RFC 5545 3.1). 한글이 깨지지 않게 글자 단위로 센다.
   *  접힌 줄 끝의 공백은 복사할 때 사라지기 쉬우므로 다음 줄 앞(접기 표시 공백 뒤)으로 옮긴다. */
  function fold(line) {
    const out = [];
    let cur = "", size = 0, head = "";
    for (const ch of line) {
      const n = utf8Bytes(ch).length;
      if (size + n > 73) {
        const body = cur.slice(head.length);
        let kept = body.replace(/[ \t]+$/, "");
        let moved = body.slice(kept.length);
        if (!kept || 1 + moved.length + n > 73) { kept = body; moved = ""; }
        out.push(head + kept);
        head = " ";
        cur = head + moved + ch;
        size = 1 + moved.length + n;
      } else {
        cur += ch;
        size += n;
      }
    }
    out.push(cur);
    return out.join("\r\n");
  }

  const uid = (birth, key) => `${sha1Hex(utf8Bytes(`${iso(birth)}|${key}`)).slice(0, 20)}@aittaemachum`;

  function eventLines(birth, asOf, key, day, summary, description) {
    return [
      "BEGIN:VEVENT",
      `UID:${uid(birth, key)}`,
      `DTSTAMP:${compactDate(asOf)}T000000Z`,
      `DTSTART;VALUE=DATE:${compactDate(day)}`,
      `DTEND;VALUE=DATE:${compactDate(addDays(day, 1))}`,
      `SUMMARY:${esc(summary)}`,
      `DESCRIPTION:${esc(description)}`,
      "TRANSP:TRANSPARENT",
      "BEGIN:VALARM",
      "ACTION:DISPLAY",
      `DESCRIPTION:${esc(summary)}`,
      "TRIGGER:-PT15H",          // 전날 오전 9시
      "END:VALARM",
      "END:VEVENT",
    ];
  }

  /**
   * 캘린더에 넣을 일정 목록. 기준일 이후에 시작하거나 끝나는 것만 담는다.
   * 기간(monthsAhead)은 보통 기준일부터 세고, countFrom을 주면(출산 예정일) 그날부터 센다.
   */
  function buildEvents(birth, asOf, items, monthsAhead, countFrom = null) {
    const horizon = addMonths(countFrom === null ? asOf : countFrom, monthsAhead);
    const inRange = (d) => asOf <= d && d <= horizon;
    const events = [];

    const actions = items.filter((i) => i.kind === "action" && i.id !== "flu" && i.start !== null && inRange(i.start));
    for (const g of groupVisits(actions)) {
      const period = g.end !== null && g.showEnd
        ? `권장 기간: ${iso(g.start)} ~ ${iso(g.end)} (${g.label})`
        : `${iso(g.start)}부터 (${g.label})`;
      let notes = [];
      for (const i of g.items) notes = notes.concat(i.notes.filter((n) => !notes.includes(n)));
      events.push({
        key: "v|" + g.items.map((i) => i.id).join("|"), date: g.start,
        summary: `[접종 시작] ${titles(g.items)}`,
        description: [period, ...notes, rules.WHERE["접종"], rules.DISCLAIMER].join("\n"),
      });
    }

    // 기준일에 이미 권장 기간이 시작된 접종은 '권장 기간 마지막 날'로 넣어 잊지 않게 한다
    const openNow = items.filter((i) => i.kind === "action" && i.id !== "flu" && i.showEnd &&
                                        i.start !== null && i.end !== null &&
                                        i.start < asOf && asOf <= i.end && i.end <= horizon);
    for (const g of groupVisits(openNow)) {
      events.push({
        key: "ve|" + g.items.map((i) => i.id).join("|"), date: g.end,
        summary: `[접종 권장 기간 끝] ${titles(g.items)}`,
        description: [`권장 기간: ${iso(g.start)} ~ ${iso(g.end)} (${g.label})`,
                      "이미 맞았다면 이 일정은 지우세요.", rules.WHERE["접종"], rules.DISCLAIMER].join("\n"),
      });
    }

    if (items.some((i) => i.id === "flu")) {
      for (const fs of rules.FLU_SEASONS) {
        const start = parseDate(fs.start), end = parseDate(fs.end);
        if (!(parseDate(fs.born_from) <= birth && birth <= parseDate(fs.born_to))) continue;
        const six = addMonths(birth, 6);
        if (six > end) continue;
        const first = Math.max(start, six);
        const desc = [fs.text, "처음 맞는 해(9세 미만)에는 4주 간격으로 2회 맞습니다. 1차를 맞은 날로부터 4주 뒤 2차를 예약하세요.",
                      rules.WHERE["접종"], rules.DISCLAIMER].join("\n");
        if (asOf <= first && first <= horizon) {
          events.push({ key: `flu|s|${fs.name}`, date: first, summary: `[접종 시작] 인플루엔자(${fs.name})`, description: desc });
        }
        if (asOf <= end && end <= horizon) {
          events.push({ key: `flu|e|${fs.name}`, date: end, summary: `[접종 마감] 인플루엔자 무료 접종 마지막 날(${fs.name})`, description: desc });
        }
      }
    }

    for (const it of items) {
      if (it.kind !== "deadline" || it.end === null) continue;
      const where = rules.WHERE[it.category];
      if (it.category === "검진") {
        const description = [`검진 기간: ${iso(it.start)} ~ ${iso(it.end)} (${it.label})`,
                             rules.CHECKUP_NOTE, where].join("\n");
        if (inRange(it.start)) {
          events.push({ key: `s|${it.id}`, date: it.start, summary: `[검진 시작] ${it.title}`, description });
        }
        if (inRange(it.end)) {
          events.push({ key: `e|${it.id}`, date: it.end, summary: `[검진 마감] ${it.title} 마지막 날`, description });
        }
      } else if (inRange(it.end)) {
        events.push({
          key: `e|${it.id}`, date: it.end, summary: `[기한] ${it.title}`,
          description: [`${it.label} · ${iso(it.end)}까지`, ...it.notes, where].join("\n"),
        });
      }
    }
    return sortedBy(events, (e) => [e.date, e.key]);
  }

  function buildIcs(birth, asOf, events) {
    let lines = ["BEGIN:VCALENDAR", "VERSION:2.0", `PRODID:${PRODID}`, "CALSCALE:GREGORIAN",
                 "METHOD:PUBLISH", "X-WR-CALNAME:우리 아이 접종·검진·지원금 일정"];
    for (const e of events) {
      lines = lines.concat(eventLines(birth, asOf, e.key, e.date, e.summary, e.description));
    }
    lines.push("END:VCALENDAR");
    return lines.map(fold).join("\r\n") + "\r\n";
  }

  // ═════════════════════════════════════════════════════════════
  // 6. tools.py — 에이전트가 부르는 도구
  //    성공: { ok: true, markdown, … }   실패: { ok: false, error, how_to_fix }
  //    인자 이름은 파이썬 도구와 같게 밑줄 표기를 그대로 쓴다.
  // ═════════════════════════════════════════════════════════════
  const JE_ALIASES = rules.tools.JE_ALIASES;
  const SCOPE_ALIASES = rules.tools.SCOPE_ALIASES;
  const CATEGORY_ALIASES = rules.tools.CATEGORY_ALIASES;
  const DETAIL_ALIASES = rules.tools.DETAIL_ALIASES;
  const USE_DEFAULT = "그 값을 빼고 다시 부르면 기본값으로 계산합니다.";

  function fail(exc) {
    if (!(exc instanceof InputError)) throw exc;          // 입력 오류가 아닌 예외는 그대로 올린다(runRaw가 받는다)
    return { ok: false, error: exc.message, how_to_fix: exc.hint || "입력값을 확인해 다시 알려 주세요." };
  }

  /** value or fallback */
  const orDefault = (value, fallback) => (truthy(value) ? value : fallback);

  /** int(value or fallback). 숫자로 읽을 수 없으면 message로 입력 오류를 낸다. */
  function intOr(value, fallback, message) {
    try {
      return pyInt(orDefault(value, fallback));
    } catch (exc) {
      if (!(exc instanceof ValueError)) throw exc;
      throw new InputError(message, USE_DEFAULT);
    }
  }

  function categoriesOf(category) {
    const cats = get(CATEGORY_ALIASES, strip(pyStr(orDefault(category, "all"))).toLowerCase());
    if (cats === null) {
      throw new InputError("분야는 전체(all), 접종(vaccine), 검진(checkup), 지원금(benefit) 중 하나여야 합니다.",
                           "분야를 빼고 다시 부르면 전체를 보여 줍니다.");
    }
    return cats;
  }

  /** 답의 길이: "full"(모두) 또는 "short"(지금 할 일만). */
  function detailOf(detail) {
    const value = get(DETAIL_ALIASES, strip(pyStr(orDefault(detail, "full"))).toLowerCase());
    if (value === null) {
      throw new InputError("답의 길이는 전체(full) 또는 짧게(short) 중 하나여야 합니다.", USE_DEFAULT);
    }
    return value;
  }

  /** [일본뇌염 백신 종류, 로타 접종 횟수, 출생 순위, 범위]를 확인해 돌려준다. */
  function options(jeVaccine, rotaDoses, birthOrder, scope = "preschool") {
    const je = get(JE_ALIASES, replaceAll(pyStr(orDefault(jeVaccine, "inactivated")), " ", "").toLowerCase());
    if (je === null) {
      throw new InputError("일본뇌염 백신 종류는 불활성화(inactivated) 또는 생백신(live) 중 하나여야 합니다.", USE_DEFAULT);
    }
    const rotaMessage = "로타바이러스 백신 접종 횟수는 0(모름), 2, 3 중 하나여야 합니다.";
    const rota = intOr(rotaDoses, 0, rotaMessage);
    if (![0, 2, 3].includes(rota)) throw new InputError(rotaMessage, USE_DEFAULT);
    const order = intOr(birthOrder, 1, "출생 순위는 1(첫째), 2(둘째) 같은 숫자여야 합니다.") || 1;   // 0은 '말하지 않음'으로 본다
    if (order < 1) throw new InputError("출생 순위는 1 이상의 숫자여야 합니다.", USE_DEFAULT);
    const sc = get(SCOPE_ALIASES, replaceAll(pyStr(orDefault(scope, "preschool")), " ", "").toLowerCase());
    if (sc === null) {
      throw new InputError("범위는 취학 전(preschool) 또는 만 12세까지(all) 중 하나여야 합니다.", USE_DEFAULT);
    }
    return [je, rota, order, sc];
  }

  /** 출생부터 취학 전(또는 만 12세)까지 접종·검진·지원금 전체 일정표. */
  function getChildSchedule({ birth_date, as_of, scope, je_vaccine, rota_doses, birth_order, category, done, detail }) {
    let birth, ref, expected, je, rota, order, sc, cats, short;
    try {
      [birth, ref, expected] = resolveInputs(birth_date, as_of);
      [je, rota, order, sc] = options(je_vaccine, rota_doses, birth_order, scope);
      cats = categoriesOf(category);
      short = detailOf(detail) === "short";
    } catch (exc) {
      return fail(exc);
    }
    const items = allItems(birth, { jeVaccine: je, rotaDoses: rota, birthOrder: order, scope: sc, asOf: ref,
                                    categories: cats });
    const rec = readDone(done, items, birth, ref);
    for (const it of items) it.done = rec.ids.has(it.id);       // 마쳤다고 한 항목은 표에 '맞음'·'받음'으로 표시한다
    return { ok: true,
             markdown: renderSchedule(birth, ref, expected, items, {
               jeVaccine: je, scope: sc, categories: cats,
               recordsHead: recordLines(rec, items, { schedule: true, short }),
               recordsGiven: rec.applied.length > 0, short }) };
  }

  /** 기준일에 챙겨야 할 일: 기한 있는 일, 지금 맞을 접종, 곧 시작하는 일, 지나간 일. */
  function getDueNow({ birth_date, as_of, days_ahead, je_vaccine, rota_doses, birth_order, category, done, detail }) {
    let birth, ref, expected, je, rota, order, cats, days, short;
    try {
      [birth, ref, expected] = resolveInputs(birth_date, as_of);
      [je, rota, order] = options(je_vaccine, rota_doses, birth_order);
      cats = categoriesOf(category);
      days = intOr(days_ahead, 90, "앞으로 볼 기간은 7~365일 사이 숫자여야 합니다.") || 90;   // 0은 '말하지 않음'으로 본다
      days = Math.max(7, Math.min(365, days));
      short = detailOf(detail) === "short";
    } catch (exc) {
      return fail(exc);
    }
    // 출산 예정일이면 '기준일'을 예정일로 옮겨 출생 직후 할 일을 미리 보여 준다
    const viewRef = expected ? birth : ref;
    const allList = allItems(birth, { jeVaccine: je, rotaDoses: rota, birthOrder: order, scope: "all", asOf: viewRef,
                                      categories: cats });
    const rec = readDone(done, allList, birth, ref);
    for (const it of allList) it.done = rec.ids.has(it.id);
    const items = allList.filter((i) => !i.done);                // 마쳤다고 한 항목은 뺀다
    return { ok: true,
             markdown: renderDue(birth, viewRef, expected, items, days, ref, {
               recordsHead: recordLines(rec, allList), recordsGiven: rec.applied.length > 0, short,
               allItems: allList }) };
  }

  /** 출생신고, 아동수당·부모급여 소급 신청 기한, 부모급여·아동수당 기간, 첫만남이용권 사용 기한. */
  function getBenefitDeadlines({ birth_date, as_of, birth_order }) {
    let birth, ref, expected, order;
    try {
      [birth, ref, expected] = resolveInputs(birth_date, as_of);
      [, , order] = options("inactivated", 0, birth_order);
    } catch (exc) {
      return fail(exc);
    }
    const items = benefitItems(birth, order, ref);
    return { ok: true, markdown: renderBenefits(birth, ref, expected, items, order) };
  }

  /** urllib.parse.urlencode: 글자·숫자와 _.-~ 말고는 %XX로 적고 빈칸은 +로 적는다. */
  function urlencode(pairs) {
    const quote = (value) => utf8Bytes(pyStr(value)).map((byte) => {
      const ch = String.fromCharCode(byte);
      if (/[A-Za-z0-9_.~-]/.test(ch)) return ch;
      return ch === " " ? "+" : "%" + pad(byte.toString(16).toUpperCase(), 2);
    }).join("");
    return pairs.map(([key, value]) => `${quote(key)}=${quote(value)}`).join("&");
  }

  /** 기준일부터 months_ahead개월 사이의 일정을 캘린더 파일(.ics)과 일정 목록으로 만든다. */
  function exportCalendar({ birth_date, as_of, months_ahead, je_vaccine, rota_doses, birth_order, done, base_url }) {
    let birth, ref, expected, je, rota, order, months;
    try {
      [birth, ref, expected] = resolveInputs(birth_date, as_of);
      [je, rota, order] = options(je_vaccine, rota_doses, birth_order);
      months = intOr(months_ahead, 12, "캘린더에 담을 기간은 1~36개월 사이 숫자여야 합니다.") || 12;   // 0은 '말하지 않음'으로 본다
      months = Math.max(1, Math.min(36, months));
    } catch (exc) {
      return fail(exc);
    }
    const allList = allItems(birth, { jeVaccine: je, rotaDoses: rota, birthOrder: order, scope: "all", asOf: ref });
    const rec = readDone(done, allList, birth, ref);
    const items = allList.filter((i) => !rec.ids.has(i.id));     // 맞았다고 한 항목은 넣지 않는다
    // 출산 예정일이면 예정일부터 months개월 치를 담는다(기준일부터 세면 태어나기 전 기간만 잡힌다)
    const events = buildEvents(birth, ref, items, months, expected ? birth : null);
    const icsText = buildIcs(birth, ref, events);
    const head = expected
      ? [`- 출산 예정일: ${iso(birth)} · 기준일: ${iso(ref)} · 예정일부터 ${months}개월`,
         "- 예정일 기준 예상 일정입니다. 태어난 뒤 실제 출생일로 다시 만드세요."]
      : [`- 생년월일: ${iso(birth)} · 기준일: ${iso(ref)} · 앞으로 ${months}개월`];
    const lines = ["## 캘린더에 넣을 일정", ...head, ...recordLines(rec, allList),
                   `- 일정 ${events.length}건 (모두 종일 일정, 전날 오전 9시 알림)`, ""];
    for (const e of events) lines.push(`- ${iso(e.date)} ${e.summary}`);
    if (events.length === 0) lines.push("이 기간에 새로 시작하거나 끝나는 일정이 없습니다.");
    const result = { ok: true };
    if (truthy(base_url)) {
      const query = [["birth_date", iso(birth)], ["as_of", iso(ref)], ["months_ahead", months],
                     ["je_vaccine", je], ["rota_doses", rota], ["birth_order", order]];
      if (rec.given) query.push(["done", doneTokens(done).join(", ")]);     // 내려받는 파일에도 같은 기록을 적용한다
      result.download_url = `${base_url.replace(/\/+$/, "")}/calendar.ics?${urlencode(query)}`;
      lines.push("", `캘린더 파일 받기: ${result.download_url}`,
                 "받은 파일을 열면 휴대폰이나 컴퓨터의 캘린더 앱에 일정이 한꺼번에 들어갑니다.");
    } else if (events.length > 0) {
      lines.push("", "캘린더 파일(.ics)이 필요하면 말씀해 주세요. 파일 내용을 드립니다.");
    }
    result.markdown = lines.join("\n");
    result.ics = icsText;
    return result;
  }

  /** 1차 접종일로 다음 접종일이 정해지는 백신(A형간염, 일본뇌염, 인플루엔자)의 다음 접종일. */
  function getNextDose({ birth_date, vaccine, first_dose_date, as_of }) {
    let birth, ref, expected, rule, first;
    try {
      [birth, ref, expected] = resolveInputs(birth_date, as_of);
      const key = get(rules.NEXT_DOSE_ALIASES, replaceAll(pyStr(orDefault(vaccine, "")), " ", "").toLowerCase());
      if (key === null) {
        throw new InputError(rules.NEXT_DOSE_NOT_SUPPORTED,
                             "A형간염(hepa), 일본뇌염 불활성화(je_inactivated), 일본뇌염 생백신(je_live), " +
                             "인플루엔자(flu) 중에서 알려 주세요.");
      }
      rule = rules.NEXT_DOSE[key];
      try {
        first = parseDate(first_dose_date, "1차 접종일");
      } catch (exc) {
        if (!(exc instanceof DateInputError)) throw exc;
        throw new InputError(exc.message, "1차를 맞은 날을 2026-08-03 같은 형식으로 알려 주세요.");
      }
      const check = "접종 기록(예방접종도우미)을 확인하거나 의료기관에 문의하세요.";
      if (expected) {
        throw new InputError(`생년월일 ${iso(birth)}이(가) 기준일 ${iso(ref)}보다 뒤입니다. ` +
                             "다음 접종일은 1차를 맞은 아이만 계산합니다.",
                             "생년월일을 다시 확인해 알려 주세요.");
      }
      if (first < birth) {
        throw new InputError(`1차 접종일 ${iso(first)}이(가) 생년월일 ${iso(birth)}보다 이릅니다.`,
                             "생년월일과 1차 접종일을 다시 확인해 알려 주세요.");
      }
      const earliestFirst = addMonths(birth, rule.first_min_months);
      if (first < earliestFirst) {
        throw new InputError(
          `${rule.name} 1차는 생후 ${rule.first_min_months}개월(${iso(earliestFirst)})부터 맞습니다. ` +
          `알려 주신 1차 접종일 ${iso(first)}은(는) 그보다 이릅니다.`, check);
      }
      if (truthy(rule.standard_first)) {
        const [lo, hi] = rule.standard_first;
        const lastStandard = addDays(addMonths(birth, hi + 1), -1);
        if (first > lastStandard) {
          throw new InputError(
            `${rule.name} 1차를 표준 시기(생후 ${lo}~${hi}개월, ${iso(lastStandard)}까지)보다 늦게 맞은 경우 ` +
            "접종 횟수와 간격이 달라질 수 있어 계산하지 않습니다.", "의료기관에서 남은 접종 일정을 확인하세요.");
        }
      }
      if (truthy(rule.max_first_age_years) && first >= addYears(birth, rule.max_first_age_years)) {
        throw new InputError(
          `${rule.name}를 만 ${rule.max_first_age_years}세 이후에 처음 맞았다면 1회로 끝납니다.`,
          "다음 접종은 다음 절기에 맞으면 됩니다.");
      }
    } catch (exc) {
      return fail(exc);
    }

    const rows = [];
    for (const [title, months, basis, recommend, standard] of rule.doses) {
      const earliest = (typeof months === "string") ? addDays(first, 7 * parseInt(months)) : addMonths(first, months);
      let text;
      if (truthy(recommend)) {
        const [lo, hi, alt] = recommend;
        text = `1차 뒤 ${lo}~${hi}개월: ${iso(addMonths(first, lo))} ~ ${iso(addMonths(first, hi))} ` +
               `(박타 백신은 ${iso(addMonths(first, alt))}까지)`;
      } else if (truthy(standard)) {
        const [lo, hi] = standard;
        text = `생후 ${lo}~${hi}개월: ${iso(addMonths(birth, lo))} ~ ` +
               `${iso(addDays(addMonths(birth, hi + 1), -1))}`;
      } else {
        text = basis;
      }
      rows.push({ title, earliest, basis, recommended: text });
    }
    return { ok: true, markdown: renderNextDose(birth, ref, first, rule, rows) };
  }

  // ═════════════════════════════════════════════════════════════
  // 7. dispatch.py — 도구 이름과 인자를 받아 '돌려줄 글'을 만든다
  // ═════════════════════════════════════════════════════════════
  const TOOL_FUNCS = {
    get_due_now: getDueNow,
    get_child_schedule: getChildSchedule,
    get_benefit_deadlines: getBenefitDeadlines,
    get_next_dose: getNextDose,
    export_calendar: exportCalendar,
  };
  const REQUIRED = rules.dispatch.REQUIRED;       // 꼭 있어야 하는 인자: 이름 → [이용자에게 보일 말, 고치는 법]
  const TOOL_ARGS = rules.dispatch.TOOL_ARGS;     // 도구별 인자 목록: { allowed: 받는 인자, required: 꼭 있어야 하는 인자 }

  /**
   * 도구를 실행해 결과 객체를 돌려준다. 모르는 인자와 빈 값(null, "")은 버린다.
   * 계산 도중 예상하지 못한 오류가 나도 멈추지 않고 안내 문장을 돌려준다. 모르는 도구 이름일 때만 예외를 던진다.
   */
  function runRaw(toolName, args, baseUrl = null) {
    if (typeof toolName !== "string" || !has(TOOL_FUNCS, toolName)) throw new Error(`알 수 없는 도구: ${String(toolName)}`);
    const spec = TOOL_ARGS[toolName];
    const kwargs = {};
    for (const k of spec.allowed) {
      if (has(args, k) && args[k] !== null && args[k] !== undefined && args[k] !== "") kwargs[k] = args[k];
    }
    for (const name of Object.keys(REQUIRED)) {
      const [label, hint] = REQUIRED[name];
      if (spec.required.includes(name) && !has(kwargs, name)) {
        return { ok: false, error: `${label}이(가) 필요합니다.`, how_to_fix: hint };
      }
    }
    if (toolName === "export_calendar") kwargs.base_url = baseUrl;
    try {
      return TOOL_FUNCS[toolName](kwargs);
    } catch (exc) {           // 예상하지 못한 계산 오류도 안내 문장으로 돌려준다(어느 길로 불러도 멈추지 않게)
      return { ok: false, error: "입력값으로 계산하는 중 문제가 생겼습니다.",
               how_to_fix: "생년월일과 기준일을 2025-06-15 같은 형식으로 다시 알려 주세요." };
    }
  }

  // 답의 기본 형식. 파이썬 서버는 환경 변수 ANSWER_FORMAT으로 바꿀 수 있지만 체험 화면은 늘 markdown이다.
  const DEFAULT_FORMAT = "markdown";

  /**
   * 도구를 실행해 { text: 글, failed: 오류 여부 }를 돌려준다.
   * format: "markdown"(기본) | "text"(표와 강조 기호가 없는 글) | "ics"(export_calendar만, 캘린더 파일 내용).
   * 예외를 던지는 것은 파이썬과 같이 두 경우뿐이다: 모르는 도구 이름, 객체가 아닌 args.
   */
  function runText(toolName, args, baseUrl = null) {
    if (truthy(args) && (typeof args !== "object" || Array.isArray(args))) {
      throw new TypeError("args는 { birth_date: … } 같은 객체여야 합니다.");
    }
    const given = truthy(args) ? args : {};
    const fmt = pyStr(orDefault(get(given, "format"), DEFAULT_FORMAT)).toLowerCase();
    const result = runRaw(toolName, given, baseUrl);
    if (result.ok && toolName === "export_calendar" && fmt === "ics") return { text: result.ics, failed: false };
    if (fmt === "json") throw new Error("format: \"json\"은 체험 화면용 엔진에서 지원하지 않습니다.");
    if (!result.ok) return { text: `계산하지 못했습니다: ${result.error}\n${result.how_to_fix}`, failed: true };
    if (fmt === "text") return { text: toPlain(result.markdown), failed: false };
    return { text: result.markdown, failed: false };
  }

  const api = { runText, todayKst };
  return api;
}

if (typeof module !== "undefined" && module.exports) module.exports = { create };
else globalThis.Ttaemachum = { create };
