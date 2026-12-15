"""숨긴 이야기를 항목으로 나누고, 저항값이 내려갈 때마다 하나씩 털어놓게 한다.

왜: 예전에는 층(1~4) 하나가 통째로 나오고 신뢰가 한 문턱을 넘으면 이어서 다 나와 사람이 갑자기 바뀐 것처럼 보였다(사용자 의견 11/24).
근거(docs/research/14_회기흐름_분석.md, 실제 상담 1,219회기)
- 한 회기에 새 이야기는 중앙값 7가지, 85%는 한 번에 하나, 새 이야기 사이가 2턴보다 좁은 일은 25%뿐
- 깊은 새 이야기는 상담사의 반영(2.1%)·열린 질문(1.8%) 다음에 가장 많고 정보·구조화(0.9·0.7%) 다음에 가장 적다
층의 순서(사건 → 지금의 어려움 → 과거·가족 → 핵심 믿음)는 그대로다(5P, Altman & Taylor 1973, PatientAct 2026).

규칙
1. 카드의 각 층을 1~3항목으로 나눈다(content/secret_items.yaml, 없으면 문장·절 단위로 나눔). 내용은 카드 그대로다
2. 항목마다 문턱이 있다. 시작 마음 열림에서 reveal_top(92)까지를 항목 수로 똑같이 나눈다 → 저항이 조금 내려갈 때마다 하나
3. 한 번에 하나, 다음 항목은 적어도 reveal_gap(2)턴 뒤
4. 상담사가 묻거나 되짚은 턴에만. 3~4층은 반영·열린 질문에만, 그리고 회기가 '마음 탐색'에 들어선 뒤에만(session_arc)
5. 그 화제를 짚으면 바로, 짚지 않아도 문턱을 넘고 reveal_wait(2)턴이 지나면 상담사가 이끌 때 나온다
6. 저항이 다시 올라가 문턱 아래가 되면 남은 항목은 다시 닫힌다
7. (11/26 두 번째 요청) 항목마다 갈래(kind: 증상·사연·감정·생각)가 있다. 증상은 숨기지 않는다 — 신청서 '현재 증상'에 나오고
   처음부터 털어놓은 것으로 본다(shown). 차례대로 털어놓는 것은 감정·생각·사연뿐이다(items). 갈래가 없으면 사연
"""
from __future__ import annotations

import re
from functools import lru_cache

from counsel_eval import config, segment

from . import difficulty, gauge, session_arc

DOOR_SHALLOW = {"OQ", "SR", "CR", "SUM", "AF", "EMPH", "SEEK"}      # 1~2층: 열린 질문·반영·인정·자율성 존중·협력 구하기
DOOR_DEEP = {"OQ", "SR", "CR", "SUM"}                               # 3~4층: 반영과 열린 질문
MAX_ITEMS = 3


def layers(card: dict) -> list[dict]:
    """공개 층 목록. 옛 카드는 layer가 없으면 문턱값 순서로 2층부터 본다."""
    return sorted(card.get("hidden_info", []), key=lambda h: (h.get("layer", 2), h["threshold"]))


def _finish(clause: str) -> str | None:
    """잘라 낸 앞 절을 끝맺는다. 자연스럽게 못 맺으면 None(나누지 않음)."""
    c = clause.strip()
    if c.endswith("고"):
        last = c[-2] if len(c) > 1 else ""
        has_ss = last and "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 == 20      # 받침 ㅆ: 했고·받았고
        return c[:-1] + "어요" if has_ss else None
    if c.endswith(("는데", "은데", "던데", "지만", "어서", "아서", "해서", "니까")):
        return c + "요"
    return None


def split(text: str) -> list[str]:
    """카드 문장을 항목으로. 문장 끝·쌍반점에서 나누고, 한 문장이면 쉼표 앞이 절로 끝날 때만 나눈다."""
    parts = [p.strip(" .") for p in re.split(r"(?<=[.!?])\s+|;\s*", text.strip()) if p.strip(" .")]
    if len(parts) == 1:
        m = re.match(r"(.{8,}?),\s+(.{6,})$", parts[0])
        head = _finish(m.group(1)) if m else None
        if head:
            parts = [head, m.group(2)]
    if len(parts) > MAX_ITEMS:
        parts = parts[:MAX_ITEMS - 1] + [". ".join(parts[MAX_ITEMS - 1:])]
    return parts


def _keys(text: str, parent: list[str], used: set[str]) -> list[str]:
    """항목이 나왔는지 볼 낱말: 카드의 공개 표지 중 이 항목에 든 것, 없으면 내용 낱말 두 개."""
    ks = [k for k in parent if k in text]
    if ks:
        return ks
    ws = [w for w in sorted(segment.content_words(text), key=text.find) if len(w) >= 2 and w in text and w not in used]
    return ws[:2] or [text[:4]]


@lru_cache(maxsize=256)
def _pieces(content: str, parent_keys: tuple[str, ...]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    tab = (config.content("secret_items") or {}).get("items", {})
    if content in tab:
        return tuple((x["say"], tuple(x["keys"]), x.get("kind", "사연")) for x in tab[content])
    out, used = [], set()
    for p in split(content):
        ks = _keys(p, list(parent_keys), used)
        used |= set(ks)
        out.append((p, tuple(ks), "사연"))
    return tuple(out)


def start_gauge(card: dict) -> int:
    return gauge.start_value(card["conditions"]["resistance"], demo=bool(card.get("demo")), trait=card.get("trait"))


def _all(card: dict) -> list[dict]:
    raw = []
    for h in layers(card):
        ps = _pieces(h["content"], tuple(h.get("reveal_keywords", [])))
        for k, (say, keys, kind) in enumerate(ps, 1):
            raw.append({"id": f"{h['id']}-{k}", "parent": h["id"], "part": k, "parts": len(ps), "layer": h.get("layer", 2),
                        "content": say, "topic_keywords": list(h.get("topic_keywords", [])), "reveal_keywords": list(keys),
                        "kind": kind})
    return raw


def shown(card: dict) -> list[dict]:
    """숨기지 않는 항목(갈래가 증상). 신청서에 나오고 처음부터 털어놓은 것으로 본다."""
    return [it for it in _all(card) if it["kind"] == "증상"]


def initial_revealed(card: dict) -> list[str]:
    """회기 시작 때 이미 털어놓은 것: 증상 항목 id와, 항목이 모두 증상인 층의 id(그 층의 고정 사실도 처음부터 쓴다)."""
    raw = _all(card)
    ids = [it["id"] for it in raw if it["kind"] == "증상"]
    full = [h["id"] for h in layers(card) if all(it["kind"] == "증상" for it in raw if it["parent"] == h["id"])
            and any(it["parent"] == h["id"] for it in raw)]
    return ids + full


def items(card: dict, start: int | None = None) -> list[dict]:
    """차례대로 털어놓을 항목(감정·생각·사연). threshold는 시작 마음 열림에서 reveal_top까지를 똑같이 나눈 값(마음 열림 0~100)."""
    raw = _all(card)
    top = config.constants()["trust"]["reveal_top"]
    s = start_gauge(card) if start is None else start
    # 난이도 '정보 공개': 사연을 숨기는 사람일수록 첫 항목부터 문턱이 높다(마지막 문턱은 그대로)
    s = min(s + difficulty.reveal_shift(card), top - 10)
    # 문턱은 증상 항목까지 모두 넣은 차례로 정하고 증상만 뺀다. 증상이 빠졌다고 남은 사연이 앞당겨 나오지 않게(11/26 실제 AI 회기 P6)
    for i, it in enumerate(raw):
        it["threshold"] = round(s + (top - s) * (i + 1) / len(raw))
    hid = [it for it in raw if it["kind"] != "증상"]
    for i, it in enumerate(hid):
        it["order"], it["total"] = i + 1, len(hid)
    return hid


def told(card: dict, revealed) -> set[str]:
    """이미 털어놓은 항목 id. 층 id(h1)만 적힌 옛 기록은 그 층의 항목을 모두 털어놓은 것으로 본다."""
    r = set(revealed)
    return {it["id"] for it in items(card) if it["id"] in r or it["parent"] in r}


def mark(card: dict, revealed: list[str], item_id: str) -> list[str]:
    """항목 하나를 털어놓은 것으로 적는다. 한 층의 항목이 다 나오면 층 id도 적는다(고정 사실의 잠금이 층 단위라서)."""
    out = list(revealed)
    if item_id not in out:
        out.append(item_id)
    its = items(card)
    parent = next((it["parent"] for it in its if it["id"] == item_id), None)
    if parent and parent not in out and all(it["id"] in out for it in its if it["parent"] == parent):
        out.append(parent)
    return out


def count(card: dict, revealed) -> tuple[int, int]:
    return len(told(card, revealed)), len(items(card))


def next_item(card: dict, revealed) -> dict | None:
    done = told(card, revealed)
    return next((it for it in items(card) if it["id"] not in done), None)


def max_layer(card: dict, revealed) -> int:
    """털어놓은 가장 깊은 층. 신청서에 보이는 증상 층도 센다(11/26 실제 AI 회기: 증상만 있는 1~2층을 빼고 세서
    P6·P7은 '마음 탐색' 단계로 못 넘어가 사연을 하나도 털어놓지 않았다)."""
    r = set(revealed)
    return max((it["layer"] for it in _all(card) if it["id"] in r or it["parent"] in r), default=0)


def told_text(card: dict, revealed) -> list[str]:
    done = told(card, revealed)
    return [it["content"] for it in items(card) if it["id"] in done]


def closed_layers(card: dict, revealed) -> list[dict]:
    """아직 한 항목도 털어놓지 않은 층. 항목이 모두 증상인 층은 처음부터 열려 있어 넣지 않는다(11/26)."""
    done = told(card, revealed)
    its = items(card)
    has = {it["parent"] for it in its}
    open_parents = {it["parent"] for it in its if it["id"] in done}
    return [h for h in layers(card) if h["id"] in has and h["id"] not in open_parents]


def topic_in(h: dict, text: str, words: list[set[str]] = ()) -> bool:
    """상담사 말이나 최근 반영의 낱말에 그 화제어가 들어 있나('부모'가 '부모님'에 들어가도록 부분 일치)."""
    ts = [t for t in h.get("topic_keywords", []) if t]
    return touches(text, ts) or any(t == w if len(t) == 1 else t in w for ws in words for w in ws for t in ts)


# 화제어지만 흔한 말이라 이것만으로는 숨긴 화제를 건드렸다고 볼 수 없는 것(11/26: '집중이 잘 안 되실 때', '가장 힘든 것',
# '전에 상담을 받아 보셨는지'에 말하고 싶지 않다고 답했다). 여는 쪽(allowed)에는 그대로 쓰고, 피하는 쪽에서만 뺀다
VAGUE = {"안 되", "가장", "전에", "예전", "없이"}


def pressed_topics(h: dict, text: str, card: dict | None = None) -> list[str]:
    """상담사 말이 건드린, 아직 피할 화제어. 내담자가 상담에 온 까닭으로 스스로 말한 화제(접수지·첫말)는 피하지 않는다."""
    said = f"{(card or {}).get('chief_complaint', '')} {(card or {}).get('opening_line', '')}"
    return [t for t in h.get("topic_keywords", []) if t and t not in VAGUE and touches(text, [t]) and not touches(said, [t])]


def touches(text: str, topics: list[str]) -> bool:
    """글에 화제어가 들어 있나. 한 글자 화제어는 낱말일 때만 맞는 것으로 본다
    (11/26: '집'이 '집중'에, '방'이 '방법'에, '일'이 '일주일'에 걸려 숨긴 화제를 건드린 것으로 잡힐 수 있었다)."""
    if any(len(t) > 2 and t in text for t in topics if t):
        return True
    # 두 글자 화제어는 형태소가 그 말로 시작할 때만(11/26 실제 AI 회기 P7: '아들'이 '받아들일게요'에 걸려 숨긴 가족 이야기를 건드린 것으로 잡혔다)
    two = {t for t in topics if t and len(t) == 2 and t in text}
    short = {t for t in topics if t and len(t) == 1 and t in text}
    if not (two or short):
        return False
    # 낱말 첫머리에 오면 맞다('어릴 때', '아들도'). 낱말 가운데('받아들일')는 형태소가 그 말로 시작할 때만
    if any(re.search(rf"(?<![가-힣]){t}", text) for t in two):
        return True
    toks = [k for s in segment.split(text) for k in s.tokens]
    if any(k.form.startswith(t) for k in toks for t in two):
        return True
    return any(k.form in short and k.tag[:2] in ("NN", "VV", "VA", "XR") for k in toks)


def door_open(it: dict, codes: set[str], text: str) -> bool:
    """상담사가 이 항목을 꺼낼 자리를 만들었나. 얕은 이야기는 그 화제를 직접 물어도(닫힌 질문) 된다."""
    if it["layer"] >= 3:
        return bool(codes & DOOR_DEEP)
    return bool(codes & DOOR_SHALLOW) or ("CQ" in codes and topic_in(it, text))


def allowed(card: dict, g: int, revealed, recent_reflections: list[set[str]], text: str, codes: set[str], *,
            phase: str = "승", since_reveal: int = 99, waited: int = 99, repeating: bool = False) -> dict | None:
    """이번 턴에 털어놓을 항목(차례가 된 것 하나) 또는 None."""
    t = config.constants()["trust"]
    it = next_item(card, revealed)
    if it is None or g < it["threshold"] or since_reveal < t["reveal_gap"] or repeating:
        return None
    if phase in ("기", "결") or (it["layer"] >= 3 and not session_arc.deep(phase)):
        return None
    if not door_open(it, codes, text):
        return None
    # 한 층을 이미 꺼냈으면 이어지는 항목은 같은 이야기다. 새 층은 그 화제를 짚거나 조금 기다린 뒤
    near = it["part"] > 1 or topic_in(it, text, recent_reflections)
    # 해 볼 것·바라는 변화를 물었는데 상관없는 오래된 이야기를 꺼내면 엉뚱하다(11/26 실제 AI 회기: "이번 주에 해 볼 작은 것" → 어린 시절)
    if session_arc.forward_q(codes, text) and not topic_in(it, text):
        return None
    return it if near or waited >= t["reveal_wait"] else None
