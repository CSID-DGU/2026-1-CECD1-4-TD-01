"""사실 장부(docs/개선목록_1121.md B8). 내담자가 대화 중에 새로 말한 구체적인 생활 사실을 모아 두고, 다음 턴부터 프롬프트에 넣는다.

수련생 의견(11/13): "새로 말한 걸 기억해야 한다." PLATO-LTM(Xu 외 2022)은 대화에서 페르소나 문장을 뽑아 저장해 일관성이
0.40 → 0.87로 올랐다(0–2 척도). 우리는 CPU에서 LLM 호출을 늘리지 않으려고 규칙으로 뽑는다 [설계 제안]:
  - 내담자 대사의 문장 중 시간·사람·장소·숫자 표지가 든 것만 저장한다(구체적인 사실일 가능성이 높은 문장)
  - 거의 같은 문장은 새것으로 바꾼다. 최대 max_items개
  - 프롬프트에는 상담자 말과 낱말이 겹치는 것을 먼저, 모자라면 최근 것으로 k개 넣는다
"""
from __future__ import annotations

import re

from counsel_eval import segment

from . import postprocess

DETAIL = re.compile(
    r"\d|어제|그제|그저께|지난\s*(주|달|번|주말)|이번\s*주|주말|아침|점심|저녁|밤|새벽|오전|오후|매일|맨날|[월화수목금토일]요일"
    r"|친구|엄마|아빠|어머니|아버지|부모|동생|언니|오빠|누나|형|아내|남편|선배|후배|팀장|과장|부장|선생님|담임|이모|삼촌|할머니|할아버지"
    r"|회사|학교|학원|집|카페|편의점|헬스장|공원|도서관|병원|교회|노래방|식당"
    r"|한\s*(번|두|시간|달)|두\s*(번|시간|달)|몇\s*(번|시간|달|주)")


def _marks(card: dict) -> re.Pattern | None:
    life = card.get("life") or {}
    words = [p.get("name", "") for p in life.get("people", []) if isinstance(p, dict)]
    words += [str(x).split("(")[0].strip() for x in life.get("places", [])]
    words = [re.escape(w) for w in words if len(w) >= 2]
    return re.compile("|".join(words)) if words else None


def extract(text: str, card: dict) -> list[str]:
    extra = _marks(card)
    out = []
    for s in segment.split(text):
        t = s.text.strip()
        if not 6 <= len(t) <= 90:
            continue
        if DETAIL.search(t) or (extra and extra.search(t)):
            out.append(t)
    return out


def update(ledger: list[dict], text: str, card: dict, turn: int, max_items: int = 16,
           question: str = "") -> list[dict]:
    """question: 상담자가 이번에 물은 말(질문이었을 때만). 물음에 대한 답은 표지 낱말이 없어도 저장하고, 물음의 낱말을 같이 적어 둔다.
    표지가 있는 문장만 저장하면 '늦잠 자고 드라마 봐요' 같은 답이 빠져, 같은 질문을 다시 받았을 때 처음 답을 못 찾았다
    (11/21 c1: 다시 물었을 때 같은 답 P2·P4·P5 0.33)."""
    led = list(ledger)
    facts = extract(text, card)
    qwords = sorted(segment.content_words(question)) if question else []
    if qwords:
        first = [s.text.strip() for s in segment.split(text) if 4 <= len(s.text.strip()) <= 90][:2]
        facts = first + [f for f in facts if f not in first]
    for s in facts:
        led = [x for x in led if postprocess.repetition(s, [x["fact"]]) < 0.6]
        led.append({"fact": s, "turn": turn, "q": qwords})
    # 오래된 것부터 빼되, 물음에 답한 사실은 되도록 남긴다
    while len(led) > max_items:
        drop = next((i for i, x in enumerate(led) if not x.get("q")), 0)
        led.pop(drop)
    return led


def select(ledger: list[dict], counselor_text: str, k: int = 4) -> list[str]:
    if not ledger:
        return []
    cw = segment.content_words(counselor_text)

    def score(i_x):
        i, x = i_x
        overlap = len(cw & (segment.content_words(x["fact"]) | set(x.get("q") or [])))
        return (overlap, i)

    ranked = sorted(enumerate(ledger), key=score, reverse=True)[:k]
    return [x["fact"] for _, x in sorted(ranked)]


# 상담자가 앞의 답을 확인하는 물음("~라고 하셨죠?", "아까 말씀하신 ~"). 이때는 앞의 답을 앞세워 같은 내용으로 답하게 한다
RECALL_RE = re.compile(r"(라고|다고|이라고)\s*(하셨|말씀하셨|그러셨)(죠|지요|잖아요|던가요|나요)|아까\s*(말씀|얘기|이야기)하신|전에\s*(말씀|얘기)하신")


def recall(ledger: list[dict], counselor_text: str, k: int = 2) -> list[str]:
    """앞의 답을 확인하는 물음이면, 그 물음과 낱말이 겹치는 '물음에 답한 사실'을 돌려준다. 아니면 빈 목록.
    11/21 c2: 다시 물었을 때 같은 답 0.83(P2 '연락 거의 안 해요' → '서연이요', P6 '회사 사람들' → '태호요')."""
    if not ledger or not RECALL_RE.search(counselor_text):
        return []
    cw = segment.content_words(counselor_text)
    hits = [(len(cw & set(x.get("q") or [])), -i, x["fact"]) for i, x in enumerate(ledger) if x.get("q")]
    hits = [h for h in hits if h[0] > 0]
    if not hits:
        return []
    best = max(h[0] for h in hits)
    # 가장 많이 겹치는 물음에 대한 답(그 물음 때 저장한 문장들), 먼저 한 답부터
    return [f for n, _, f in sorted((h for h in hits if h[0] == best), key=lambda h: h[1], reverse=True)][:k]
