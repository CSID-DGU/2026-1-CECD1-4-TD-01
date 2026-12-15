"""한국어 조사 고르기. 대안 예시 템플릿의 {단어|을/를} 자리를 받침에 맞춰 채운다."""
from __future__ import annotations

import re

# 받침 있을 때 / 없을 때. '으로/로'는 ㄹ 받침이면 '로'
PAIRS = {"을/를": ("을", "를"), "이/가": ("이", "가"), "은/는": ("은", "는"), "과/와": ("과", "와"),
         "으로/로": ("으로", "로"), "이에요/예요": ("이에요", "예요"), "이라는/라는": ("이라는", "라는"),
         "아/야": ("아", "야"), "이랑/랑": ("이랑", "랑")}
DIGIT_BATCHIM = {"0": True, "1": True, "2": False, "3": True, "4": False, "5": False, "6": True,
                 "7": True, "8": True, "9": False}


def final_consonant(word: str) -> int | None:
    """마지막 글자의 종성 번호(0 = 받침 없음). 한글·숫자가 아니면 None."""
    w = word.strip()
    if not w:
        return None
    ch = w[-1]
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28
    if ch in DIGIT_BATCHIM:
        return 1 if DIGIT_BATCHIM[ch] else 0
    return None


def josa(word: str, pair: str) -> str:
    with_b, without_b = PAIRS.get(pair, tuple(pair.split("/")) if "/" in pair else (pair, pair))
    jong = final_consonant(word)
    if jong is None:
        return with_b + "(" + without_b + ")"   # 영문 등은 둘 다 보여 준다
    if pair == "으로/로" and jong == 8:          # ㄹ 받침
        return without_b
    return with_b if jong else without_b


_SLOT = re.compile(r"\{(\w+)(?:\|([^}]+))?\}")


def fill(template: str, values: dict[str, str]) -> str | None:
    """'{emotion|을/를}' → 값 + 조사. 값이 없는 자리가 있으면 None(그 템플릿은 쓰지 않음)."""
    missing = False

    def rep(m: re.Match) -> str:
        nonlocal missing
        v = values.get(m.group(1))
        if not v:
            missing = True
            return ""
        return v + (josa(v, m.group(2)) if m.group(2) else "")

    out = _SLOT.sub(rep, template)
    return None if missing else out
