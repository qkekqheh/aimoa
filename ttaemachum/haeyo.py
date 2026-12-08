"""우리 글의 '~습니다/~ㅂ니다'를 '~해요'체로 맞춘다(짧게 볼 때만).

원문 인용(「」, 따옴표 안, '(질병관리청)'처럼 기관 문장을 옮긴 줄)은 바꾸지 않는다.
모르는 꼴은 바꾸지 않고 그대로 둔다(틀리게 바꾸느니 두는 편이 낫다).
"""
from __future__ import annotations

import re

_B = 0xAC00
_JONG_SS, _JONG_B = 20, 17
_A_VOWELS = {0, 2, 8}          # ㅏ, ㅑ, ㅗ → '아요'

# 'ㅂ니다' 앞 음절(받침 ㅂ) → 해요체 꼴
_BNIDA = {"합": "해", "됩": "돼", "갑": "가", "줍": "줘", "립": "려", "옵": "와", "봅": "봐", "씁": "써", "집": "져",
          "납": "나", "깁": "겨", "랍": "라", "셉": "세", "냅": "내", "춥": "춰", "킵": "켜", "칩": "쳐", "듭": "들어",
          "뀝": "뀌어", "립니": "려", "닙": "녀", "십": "셔", "웁": "워", "깝": "까워", "습": None, "업": "어", "섭": "서"}


def _split(ch: str):
    c = ord(ch) - _B
    if not 0 <= c < 11172:
        return None
    return c // 588, (c % 588) // 28, c % 28


def _has_jong(ch: str) -> bool:
    s = _split(ch)
    return bool(s and s[2])


def _conv(text: str) -> str:
    def seumnida(m):
        stem = m.group(1)
        s = _split(stem)
        if not s:
            return m.group(0)
        tail = "어요" if s[2] == _JONG_SS or s[1] not in _A_VOWELS else "아요"
        return stem + tail + m.group(2)

    def bnida(m):
        syl = m.group(1)
        rep = _BNIDA.get(syl)
        return (rep + "요" + m.group(2)) if rep else m.group(0)

    def imnida(m):
        prev = m.group(1)
        return prev + ("이에요" if _has_jong(prev) else "예요") + m.group(2)

    for w, r in (("다릅니다", "달라요"), ("모릅니다", "몰라요"), ("고릅니다", "골라요"), ("부릅니다", "불러요"),
                 ("오릅니다", "올라요"), ("흐릅니다", "흘러요"), ("엽니다", "열어요"), ("만듭니다", "만들어요"), ("듭니다", "들어요")):
        text = text.replace(w, r)
    text = re.sub(r"([가-힣])입니다([.!]?)", imnida, text)
    text = re.sub(r"([가-힣])습니다([.!]?)", seumnida, text)
    text = re.sub(r"([가-힣])니다([.!]?)", lambda m: bnida(m) if _split(m.group(1)) and _split(m.group(1))[2] == _JONG_B else m.group(0), text)
    return text


def haeyo(md: str) -> str:
    out = []
    for line in md.split("\n"):
        if "「" in line or "(질병관리청" in line or "질병관리청)" in line or line.startswith(("|", "```")):
            out.append(line)
            continue
        parts = re.split(r'("[^"\n]*")', line)          # 따옴표 안(허가 표 문장·예시 말)은 그대로
        out.append("".join(p if p.startswith('"') else _conv(p) for p in parts))
    return "\n".join(out)
