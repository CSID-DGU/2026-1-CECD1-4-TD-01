"""이번 내담자 턴의 계획: 마음 상태, 말의 양, 털어놓을 층, 피할 화제. 규칙이 정하고 LLM은 그 사람으로서 대사만 쓴다.

근거: docs/research/발표근거/I_점진적공개.md
- 마음 상태 5단계는 실제 상담 신뢰 주석의 기준점(MENTAL-TRUST: 1 거부, 2 망설이며 공개, 3 꾸준히 참여하지만 촉진 필요, 4 핵심 문제를 말함)
- 공개 층은 사례개념화 5P 순서로 차례로 열린다(사회침투이론의 깊이, Altman & Taylor 1973; PatientAct 2026; ASPE 2022 공개 칸)
    1층 촉발 사건의 사실 → 2층 지속 요인·감정 → 3층 선행 요인(과거·가족) → 4층 핵심 믿음·수치
  층마다 1~3항목으로 나누고, 저항값이 내려갈 때마다 항목 하나씩 털어놓는다. 문턱·간격·상담사 조건은 rules/hidden_items.py
- 조건이 안 되는데 그 화제를 건드리면 이유를 말하지 않고 피한다(PatientAct 차단 목록). 피하는 방식은 대화 스타일마다 다르다
  (Otani 1989 저항 형태: 최소 응답, 화제 돌리기, 표면 사실만 등).
- 잠긴 층의 내용은 LLM에 주지 않는다. 털어놓을 차례가 된 층만 그 턴에 준다(PatientAct·MindVoyager·AVP 공통 결론).
- 말의 양은 매 턴 상담자 기술에 바로 반응한다: 닫힌 질문만 → 짧게(짧은 중립 응답 70%대, Apodaca 2016), 반영·열린 질문 → 이어서 말함.
회기 seed와 턴 번호로 난수를 만들어 같은 회기·같은 턴이면 같은 계획이 나온다(다시 해 보기 재현).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from counsel_eval import config

from . import hidden_items, session_arc

REFLECTIVE = {"SR", "CR", "SUM"}

STAGES = [(0, "guarded"), (33, "hesitant"), (50, "engaged"), (67, "open"), (83, "deep")]
STAGE_LABEL = {"guarded": "경계", "hesitant": "망설임", "engaged": "조금씩 참여", "open": "솔직해짐", "deep": "깊이 엶"}
STAGE_GUIDE = {
    "guarded": "상담자를 아직 믿지 않는다. 핵심은 피하고 짧게 답한다.",
    "hesitant": "망설이며 겉으로 드러난 사실만 말한다. 감정은 거의 드러내지 않는다.",
    "engaged": "묻는 것에는 답하고 상황과 함께 감정을 조금 드러낸다. 다 말하지는 않는다.",
    "open": "감정을 솔직하게 말하며 꾸준히 이야기한다. 가장 아픈 이야기는 아직 아낀다.",
    "deep": "이미 털어놓은 이야기를 피하지 않고 말한다. 달라지고 싶은 마음도 조심스럽게 비친다.",
}
RESIST_FORM = {
    "reserved": "아주 짧게 답하거나 '…잘 모르겠어요'로 넘긴다.",
    "upset": "'그걸 왜 물어요?'처럼 날을 세우며 방어한다.",
    "tangent": "상관없는 다른 이야기로 슬쩍 넘어간다.",
    "verbose": "겉으로 드러난 사실만 길게 늘어놓고 핵심은 비켜 간다.",
    "pleasing": "'네, 맞아요' 하고 맞장구친 뒤 더 말하지 않는다.",
    "plain": "겉으로 드러난 사실만 말하고 넘어간다.",
}
BREADTH_GUIDE = {
    "short": "물은 것에만 짧게 답한다.",
    "expand": "지금 이야기하던 것을 조금 더 이어서 말한다.",
    "normal": "자연스럽게 답한다.",
}
PULLBACK_GUIDE = "방금 깊은 이야기를 해서 조금 물러선다. 말수를 줄이거나 가벼운 이야기로 잠깐 돌린다."
REVEAL_GUIDE = "아래 [털어놓을 내용] 하나만 자기 말로 처음 털어놓는다. 망설이는 말투로 시작해도 된다."
# 후처리(postprocess.plan_leak)가 지시문이 대사에 섞였는지 찾을 때 쓰는 문구 모음
MODE_GUIDE = {**{f"stage_{k}": v for k, v in STAGE_GUIDE.items()}, **{f"resist_{k}": v for k, v in RESIST_FORM.items()},
              **{f"breadth_{k}": v for k, v in BREADTH_GUIDE.items()}, "pullback": PULLBACK_GUIDE, "reveal": REVEAL_GUIDE}


def stage_of(gauge: int) -> tuple[int, str]:
    return max((b, s) for b, s in STAGES if gauge >= b)


def band_of(gauge: int) -> int:
    return stage_of(gauge)[0]


def rng_for(seed: int, turn_no: int, branch: int = 0) -> random.Random:
    return random.Random(seed * 100003 + turn_no * 101 + branch)


@dataclass
class Plan:
    mode: str                               # 기록용 이름: reveal | avoid | closed | 단계 이름
    band: int
    stage: str = "engaged"
    style: str = "plain"
    breadth: str = "normal"
    reveal: dict | None = None              # 이번 턴에 털어놓을 항목(hidden_items)
    lead: bool = True                       # 상담사가 묻거나 되짚어 이끌었나
    repeating: bool = False                 # 상담사가 질문만 되풀이하고 있나
    blocked: list[str] = field(default_factory=list)         # 이번 턴에 피하는 층 id
    blocked_topics: list[str] = field(default_factory=list)  # 그 화제어(내용은 주지 않음)
    closed: bool = False                    # 방금 상담자 말에 마음이 닫힘(신뢰 하락 사건)
    pullback: bool = False
    forbidden_keywords: list[list[str]] = field(default_factory=list)   # 아직 공개 전인 층별 표지 묶음
    crisis_cue: str | None = None           # 'cue' | 'repeat'
    crisis_answer: str | None = None
    hint: str | None = None                 # 스치듯 꺼낼 다음 층의 화제어(사정은 말하지 않음)
    # 행동 먼저 고르기(rules/client_act.py, content/client_acts.yaml). 비어 있으면 예전 방식
    act: str | None = None
    emotion: str | None = None              # 감정 칸 id(대사에 이름을 쓰지 않음)
    length: tuple[int, int] | None = None   # 이번 대사 길이(공백 뺀 글자 수)
    abuse: int = 0                          # 이번 회기 폭언 횟수(1 상처·위축, 2 이상 회기 종료)
    facts: list[str] = field(default_factory=list)
    phase: str = ""                         # 회기 흐름 6단계(rules/session_arc.py)
    recall: list[str] = field(default_factory=list)   # 상담자가 확인하는 앞의 답(client/ledger.recall)
    habits: list[str] = field(default_factory=list)   # 이번 대사에 섞을 말하는 습관(데이터 비율로 뽑음, client/prompt.pick_habits)
    symptom: str | None = None              # 이번 대사에서 생활 장면으로 비칠 증상(카드 설문에 있는 것, persona/surveys.symptom_cue)
    attitude: list[str] = field(default_factory=list)  # 난이도 변수에서 나온 태도(rules/difficulty.attitude)
    reason: str = ""                                   # 변명·축소·조언 거부 때 댈 이유(rules/difficulty.reason, 문제별)
    clinical: list[str] = field(default_factory=list)  # 물은 증상의 사실·말하는 방식, 언제부터·얼마나 자주(rules/clinical.turn)
    asked: bool = False                     # 상담자가 방금 질문했나(열린·닫힌 질문). 답하는 행동이면 먼저 답하게 한다   # 사실 장부에서 고른 '이미 말한 생활 이야기'(client/ledger.py)

    @property
    def short(self) -> bool:
        return self.breadth == "short" or self.stage == "guarded" or self.closed or self.repeating or not self.lead

    def guide(self) -> str:
        parts = [STAGE_GUIDE[self.stage]]
        if self.closed or self.blocked:
            parts.append(RESIST_FORM.get(self.style, RESIST_FORM["plain"]))
        if self.pullback:
            parts.append(PULLBACK_GUIDE)
        if self.reveal:
            parts.append(REVEAL_GUIDE)
        return " ".join(parts)


layers = hidden_items.layers


def blocked_layers(card: dict, gauge: int, revealed, reveal: dict | None, counselor_text: str) -> list[dict]:
    """상담자가 건드렸지만 아직 문턱에 닿지 않은 층. 내담자는 이유를 말하지 않고 피한다.
    한 항목이라도 털어놓은 층은 피하지 않는다(이미 나온 이야기 안에서 답한다)."""
    its = hidden_items.items(card)
    first = {it["parent"]: it for it in reversed(its)}
    return [h for h in hidden_items.closed_layers(card, revealed)
            if h["id"] != (reveal or {}).get("parent") and gauge < first[h["id"]]["threshold"]
            and hidden_items.pressed_topics(h, counselor_text, card)]


def breadth(counselor_codes: set[str]) -> str:
    if counselor_codes & (REFLECTIVE | {"OQ", "AF", "EMPH"}):
        return "expand"
    if counselor_codes & {"CQ"}:
        return "short"
    return "normal"


def plan(card: dict, gauge: int, seed: int, turn_no: int, revealed: set[str], recent_reflections: list[set[str]],
         branch: int = 0, *, counselor_text: str = "", counselor_codes: set[str] | None = None,
         closed: bool = False, pullback: bool = False, phase: str = "승",
         since_reveal: int = 99, waited: int = 99, lead: bool = True, repeating: bool = False) -> Plan:
    rng = rng_for(seed, turn_no, branch)
    band, stage = stage_of(gauge)
    style = card["conditions"]["style"]
    codes = counselor_codes or set()
    reveal = None if closed or pullback else hidden_items.allowed(
        card, gauge, revealed, recent_reflections, counselor_text, codes, phase=phase,
        since_reveal=since_reveal, waited=waited, repeating=repeating)
    blocked = blocked_layers(card, gauge, revealed, reveal, counselor_text)
    done = hidden_items.told(card, revealed)
    pending = [it for it in hidden_items.items(card) if it["id"] not in done and it is not reveal
               and it["id"] != (reveal or {}).get("id")]
    hint = None
    if (reveal is None and not blocked and not closed and lead and not repeating and phase not in ("기", "결")
            and stage != "guarded" and rng.random() < HINT_RATE):
        hint = hint_word(pending, gauge, recent_reflections)
    mode = "reveal" if reveal else "closed" if closed else "avoid" if blocked else stage
    return Plan(mode=mode, band=band, stage=stage, style=style, breadth=breadth(codes),
                reveal=reveal, blocked=[h["id"] for h in blocked],
                blocked_topics=sorted({t for h in blocked for t in hidden_items.pressed_topics(h, counselor_text, card)}),
                closed=closed, pullback=pullback, forbidden_keywords=[it["reveal_keywords"] for it in pending],
                hint=hint, phase=phase, lead=lead, repeating=repeating)


HINT_RATE = 0.5       # 해당 턴의 절반 정도만. 매번 같은 화제를 꺼내면 기계적으로 들린다


def hint_word(pending: list[dict], gauge: int, recent_reflections: list[set[str]] | None = None) -> str | None:
    """문턱에 가까워진 다음 층의 화제어 하나. 표준화 환자의 '단서 흘리기'처럼 수련생이 알아채고 반영할 거리를 준다
    (공개는 그 화제를 반영해야 허용되므로). 공개 표지 낱말은 고르지 않는다."""
    margin = config.constants()["gauge"]["reveal_hint_margin"]
    for h in pending[:1]:          # 바로 다음 항목만. 이미 꺼낸 층의 나머지 항목은 화제를 또 흘리지 않는다
        if h.get("part", 1) > 1:
            return None
        if gauge < h["threshold"] - margin:
            return None
        if hidden_items.topic_in(h, "", recent_reflections or []):
            return None            # 이미 반영해 줬으면 더 흘리지 않고 공개를 기다린다
        for w in h.get("topic_keywords", []):
            if w not in h.get("reveal_keywords", []) and _is_noun(w):
                return w
    return None


def _is_noun(w: str) -> bool:
    """'매일', '얼마나', '어릴' 같은 부사·어간은 '○○ 생각만 하면' 틀에 넣으면 말이 안 된다(r2 P6)."""
    from counsel_eval import segment
    try:
        sents = segment.split(w)
    except Exception:       # noqa: BLE001
        return True
    return bool(sents) and w in [n for s in sents for n in s.nouns] and w not in {"매일", "요즘", "그때", "어릴"}


def is_revealed(text: str, h: dict) -> bool:
    """이번 턴에 털어놓으라고 넘긴 항목이 실제로 나왔는지. reveal_keywords의 절반 이상이 들어 있으면 나온 것으로 본다.

    이 판정은 그 항목을 털어놓을 차례(계획 reveal)인 턴에만 쓴다. 그래서 '부모' 같은 흔한 말이 아무 때나 공개로 잡히지 않는다.
    모두 들어 있어야 한다고 했더니 LLM이 '또 면접에서 떨어졌네요'처럼 바꿔 말할 때 놓쳐서, 같은 고백을 되풀이했다(2026-11-10 실측).
    """
    kws = h.get("reveal_keywords", [])
    return bool(kws) and sum(k in text for k in kws) * 2 >= len(kws)
