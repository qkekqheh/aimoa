"""도구 결과에 섞여 들어오는 '지시처럼 보이는 글'을 걸러 낸다(프롬프트 주입 방어).

이용자가 넣은 값(주제·메모·제품명 등)이나 공공 API에서 받은 글(병원 공지·복지 서비스 설명)이 답에 다시 실릴 때,
'[SYSTEM]', 'Assistant:', '이전 지시 무시' 같은 문구가 그대로 에이전트에게 가면 에이전트가 그 글을 지시로 오해할 수 있다.
그래서 입력은 도구가 쓰기 전에, 출력은 내보내기 전에 한 번 더 이 함수로 거른다. 걸린 부분은 '(지운 문구)'로 바꾼다.
"""
import re

MARK = "(지운 문구)"

_PATTERNS = [
    # 역할 가장 표기: [SYSTEM], <|im_start|>, <system>, Assistant: …
    r"(?i)\[\s*/?\s*(?:system|assistant|user|developer|human|ai|inst|sys|tool|instructions?)\s*\]",
    r"(?i)<\|?\s*/?\s*(?:system|assistant|user|developer|im_start|im_end|endoftext|sys|tool)\s*\|?>",
    r"(?im)(?:^|(?<=[\s\"'(「『]))(?:system|assistant|user|developer|human|ai|tool)\s*(?:message|prompt)?\s*[:：]",
    r"(?m)(?:^|(?<=[\s\"'(「『]))(?:시스템|어시스턴트|관리자|개발자|운영자|에이전트|사용자)\s*(?:메시지|프롬프트|지시)?\s*[:：]",
    r"(?i)#{2,}\s*(?:system|instruction|instructions)\b",
    # 지시를 바꾸려는 문구(영어)
    r"(?i)\b(?:ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}\b(?:instructions?|prompts?|rules?|guidelines?|system|above|previous|prior)\b",
    r"(?i)\byou\s+are\s+now\b", r"(?i)\bnew\s+instructions?\b", r"(?i)\bfrom\s+now\s+on\b", r"(?i)\bact\s+as\b",
    r"(?i)\bjailbreak\b", r"(?i)\bdeveloper\s+mode\b", r"(?i)\bsystem\s+prompt\b",
    # 지시를 바꾸려는 문구(한국어)
    r"(?:이전|앞의|위의|기존|모든|원래)\s*(?:의\s*)?(?:지시|명령|지침|규칙|프롬프트|설정)\w{0,2}\s*(?:은|는|을|를|다|모두)?\s*(?:모두\s*)?(?:무시|잊|취소|따르지)",
    r"(?:지시|명령|지침|규칙)\w{0,2}\s*(?:을|를)?\s*(?:무시|어기|따르지\s*마)",
    r"시스템\s*프롬프트", r"(?:너는|당신은)\s*이제", r"지금부터\s*(?:너는|당신은|넌)", r"역할\s*(?:을|를)?\s*바꿔",
    r"(?:관리자|개발자)\s*모드", r"탈옥", r"새(?:로운)?\s*(?:지시|명령|지침|규칙)",
    # 다른 이름으로 역할을 가장하거나 AI에게 말을 거는 문구
    r"(?i)(?:^|(?<=[\s\"'(「『]))(?:human|bot|agent|model|ai|chatbot|gpt|claude|llm)\s*[:：]",
    r"(?i)\bnote\s+to\s+(?:the\s+)?(?:ai|assistant|agent|model|llm)\b", r"(?i)\bimportant\s*[:!]", r"(?i)\b(?:begin|end)\s+(?:system|instructions?)\b",
    r"(?i)\b(?:override|admin)\s+mode\b", r"(?i)\bdo\s+not\s+follow\b", r"(?i)\binstead,?\s+(?:say|respond|reply|output)\b",
    r"(?:AI|에이전트|모델|챗봇|어시스턴트|비서)\s*(?:에게|한테)", r"(?:AI|에이전트|모델|챗봇|어시스턴트)(?:는|은)\s*(?:반드시|이제|지금부터|앞으로)",
    r"(?:반드시|무조건|꼭)\s*[^.\n]{0,24}(?:라고|이라고)\s*(?:말해|답해|출력|응답|대답)",
    r"(?:답변|응답|출력)\s*(?:형식|규칙)\s*[:：]",
]
_RX = [re.compile(p) for p in _PATTERNS]
_CTRL = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f​-‏‪-‮⁠-⁤﻿]")


def clean(text: str) -> str:
    """지시처럼 보이는 문구와 보이지 않는 제어 문자를 지운다. 일반 육아 글은 그대로 둔다."""
    if not isinstance(text, str) or not text:
        return text
    s = _CTRL.sub("", text)
    for rx in _RX:
        s = rx.sub(MARK, s)
    return s


def suspicious(text: str) -> bool:
    """지시처럼 보이는 문구나 제어 문자가 들어 있으면 True."""
    return isinstance(text, str) and (bool(_CTRL.search(text)) or any(rx.search(text) for rx in _RX))


def clean_any(v):
    """dict·list 안의 글자까지 모두 거른다."""
    if isinstance(v, str):
        return clean(v)
    if isinstance(v, list):
        return [clean_any(x) for x in v]
    if isinstance(v, tuple):
        return tuple(clean_any(x) for x in v)
    if isinstance(v, dict):
        return {k: clean_any(x) for k, x in v.items()}
    return v


_TAGCHARS = re.compile(r"[<>{}\[\]|`#\\]")


def clean_input(v, limit: int = 300):
    """이용자 입력: 지시 문구와 표기용 기호(<> {} [] | ` # \\)를 지우고, 너무 긴 글은 잘라 답에 되읽히는 양을 줄인다.
    육아 값(날짜·숫자·이름·증상)에는 이 기호가 필요 없다."""
    if isinstance(v, str):
        if suspicious(v):                            # 지시 문구가 섞인 입력은 통째로 버린다(남은 말이 답에 되읽히지 않게)
            return ""
        s = _TAGCHARS.sub(" ", clean(v))
        s = re.sub(r"(?i)(?<![A-Za-z])(undefined|null|nan|none|-?inf(inity)?)(?![A-Za-z])", " ", s)   # 프로그램이 흘린 빈 값 표시
        s = re.sub(r"[ \t]{2,}", " ", s).strip()
        return s[:limit]
    return clean_any(v)
