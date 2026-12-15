"""마음 열림(신뢰) 게이지 0~100. 규칙으로만 계산하고 LLM은 바꾸지 않는다.

근거: docs/research/발표근거/I_점진적공개.md
- 0~100은 실제 상담 신뢰 주석 척도 1~4(MENTAL-TRUST, Srivastava 외 2025)를 선형 환산한 값이다.
- 무엇이 올리고 내리는지는 docs/저항값_기준.md의 표에 있고, 이 파일이 그 표를 그대로 계산한다. 한 턴에 한 줄만 적용한다(겹쳐 더하지 않음).
- 오르는 사유
    큰 상승(드묾, +17/+8): 내담자가 피하거나 경계한 직후 밀어붙이지 않고 반영·인정으로 존중함 / 아직 말하지 않은 화제를 정확히 짚는 복합 반영 /
             털어놓은 직후의 인정·반영(+8, 성향이 맞으면 +17) (PatientAct; Aviram 2016; MindVoyager 2025; Farber 2006)
    작은 상승: 내담자가 한 말이 들어간 반영·요약·인정 +8/+7/+6(저항 낮음/중간/높음), 공감·존중·실수를 바로잡은 말 +5/+4/+3,
             열린 질문 +3(잇따라 2번까지), 내담자 말에서 이어 묻는 닫힌 질문 +2(새로 꺼낸 것은 +1, 2번까지), 내담자 말을 이어받은 짧은 말 +2
             마음 열림 70 위에서는 절반(처음은 쉽게, 깊은 이야기는 천천히)
             (Ackerman & Hilsenroth 2003; Apodaca 2016; Westra & Norouzian 2018; 크기 순서는 docs/research/14_회기흐름_분석.md)
- 그대로: 열린 질문만 3번째부터, 묻기만 5번째부터, 내담자 말과 상관없는 질문 3번째부터, 정보·인사·맞장구만
- 내리는 사유(PatientAct; Patterson & Forgatch 1985; Moyers & Martin 2006; Beutler 2011)
    큰 하락: 직면·비난·낙인·가치 강요 / 작은 하락: 허락 없는 조언·지시·축소·위기 단서 미대응 / 피한 화제를 다시 캐묻기 /
    아주 작은 하락: 틀에 박힌 공감 문구 반복
- 저항은 시작값(start), 상승 간격(rise_gap), 지시적 행동의 하락 배율(down_mult)에 들어간다.
- 반응 성향(trait, 새로 만든 페르소나만): 시작값 차이, 잘 통하는 것(그 사유만 큰 상승), 특히 싫어하는 것(큰 하락).
  사람마다 다르지만 한 사람 안에서는 고정이다. trait이 없으면 예전 규칙 그대로다.
같은 질문을 몇 번 하면 열리는 구조가 아니다. 질문만 이어 가면 2번째까지만 조금 오르고 멈춘다.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from counsel_eval import config
from counsel_eval.types import Coded

REFLECTIVE = {"SR", "CR", "SUM"}
RESPECT = REFLECTIVE | {"AF", "EMPH", "PWP"}       # 저항을 존중하는 반응(밀어붙이지 않음)
RESPECT_ACT = {"AF", "EMPH", "SEEK", "PWP"}        # 내담자 말이 안 들어가도 노력·선택권을 존중한 말
QUESTIONS = {"OQ", "CQ"}
LISTEN = REFLECTIVE | {"AF", "EMPH", "OTHER", "GI"}       # 판정이 확실하지 않아도 내담자 말을 이어받았는지 보는 문장
# 감정말이 들어 있고 헤아리는 끝맺음인 말(분류기가 확신하지 못해도 공감으로 본다)
FEEL_END = re.compile(r"겠|[것거]\s*같|(시|셨|으|하|했|렸|였)군|구나|네요|네[.!~…]*$|[나가]\s*(보|봐|봅)|[었였셨겠]죠|보이|보여|텐데")
FEEL_WORD = re.compile(r"(기분|마음|속)[이은도]|쉽지\s*않|어려우셨|용기|애쓰|버티|견디|벅차|버거")
# 밀어붙인 뒤 알아차리고 바로잡는 말(동맹 균열 회복, Eubanks·Muran·Safran 2018)
REPAIR = re.compile(r"(제가|내가)\s*(너무|좀|조금|방금|지금)?\s*(서둘|앞서|성급|급했|몰아|다그|함부로|경솔|단정|밀어붙|캐묻|잘못\s*말)|(제가|제\s*말).{0,25}(경솔|실수|함부로|잘못\s*말|다그|몰아붙|탓하는|비난(하는|처럼))|사과(드|할|하)|(죄송|미안)(해요|합니다|하네요|해[.!~]|했어요|하지만|한데)")


@dataclass
class GaugeCtx:
    prev_client_words: set[str]
    prev_client_emotions: set[str]
    last_counselor_texts: list[str] = field(default_factory=list)   # 최근 3개 수련생 턴
    code_streaks: dict[str, int] = field(default_factory=dict)       # 코드별 연속 턴 수(이번 턴 포함)
    cq_streak: int = 0                                                # 닫힌 질문만 있던 연속 턴 수(이번 턴 포함)
    crisis_missed: bool = False
    # 층별 공개(신뢰 모델)에 쓰는 문맥
    locked_topics: dict[str, list[str]] = field(default_factory=dict)  # 아직 털어놓지 않은 층 id → 화제어
    blocked: set[str] = field(default_factory=set)                      # 직전 내담자 턴에서 피한 층 id
    client_guarded_last: bool = False                                   # 직전 내담자 턴이 경계·회피였나
    revealed_last: bool = False                                         # 직전 내담자 턴에 털어놓았나
    turns_since_rise: int = 99
    open_run: int = 0                                                   # 열린 질문만 이어진 턴 수(이번 턴 포함)
    ask_run: int = 0                                                    # 묻기만 이어진 턴 수(열린·닫힌 질문, 이번 턴 포함)
    early: bool = False                                                 # 회기 앞부분(시작·탐색)인가


@dataclass
class TrustStep:
    value: int
    delta: int
    event: str              # 'none' | 'step' | 'rise_small' | 'rise_big' | 'drop_tiny' | 'drop_small' | 'drop_big'
    why: list[str]
    detail: list[dict]


def similarity(text: str, others: list[str]) -> float:
    return max((SequenceMatcher(None, text, o).ratio() for o in others), default=0.0)


def overlap(c: Coded, ctx: GaugeCtx) -> int:
    if c.sent is None:
        return 0
    words = c.sent.content_set | set(c.sent.emotions)
    return len(words & (ctx.prev_client_words | ctx.prev_client_emotions))


def touches(text: str, topics: list[str]) -> bool:
    from .hidden_items import touches as f        # 화제어 맞추기는 한 곳에서(순환 불러오기를 피해 여기서 부른다)
    return f(text, topics)


def _penalty(s: Coded) -> int:
    """문장의 위험 정도(기존 변화량 표 재사용). 가장 나쁜 값."""
    g = config.constants()["gauge"]
    vals = [g["tag_penalty"][t] for t in s.tags if t in g["tag_penalty"]]
    vals.append(g["base"].get(s.code, 0))
    return min(vals)


OPENS_TO_LABEL = {"guarded": "경계할 때 받아 주기", "locked": "숨긴 마음 짚기", "after_reveal": "털어놓은 직후 인정"}
SORE_LABEL = {"advice": "허락 없는 조언·지시", "press": "피한 화제 캐묻기"}


def make_trait(rng) -> dict:
    """페르소나 생성 때 한 번 뽑는 반응 성향(카드에 저장, 화면에는 보이지 않음)."""
    t = config.constants()["trust"]["trait"]
    return {"start_shift": rng.choice(t["start_shift"]), "opens_to": rng.choice(t["opens_to"]),
            "sore": rng.choice(t["sore"])}


def step(g: int, coded: list[Coded], ctx: GaugeCtx, resistance: str, trait: dict | None = None,
         mods: dict | None = None) -> TrustStep:
    """mods: 난이도 변수(rules/difficulty.gauge_mods). 없으면 예전 그대로."""
    t = config.constants()["trust"]
    conf_min = config.constants()["classifier"]["conf_min"]
    sure = [s for s in coded if s.conf >= conf_min]
    codes = {s.code for s in sure}
    detail = [{"text": s.text, "code": s.code, "base": 0, "applied": 0,
               "why": [] if s.conf >= conf_min else ["확신 낮음"]} for s in coded]
    mult = t["down_mult"][resistance]
    why: list[str] = []

    # ---- 하락(즉시). 가장 나쁜 사건 하나만 적용한다(겹쳐 빼지 않음)
    worst = min((_penalty(s) for s in sure), default=0)
    drop, event = 0, "none"
    if worst <= t["big_penalty_at"]:
        drop, event = t["drop_big"], "drop_big"
        why.append("직면·비난·판단처럼 관계를 해치는 반응")
    elif worst <= t["small_penalty_at"]:
        drop, event = t["drop_small"], "drop_small"
        why.append("허락 없는 조언·지시·축소처럼 밀어붙이는 반응")
        if trait and trait.get("sore") == "advice":
            drop, event, mult = t["drop_sore"], "drop_big", 1.0
            why.append("이 내담자가 특히 싫어하는 반응")
    pressed = [hid for hid in ctx.blocked
               if any(s.code in QUESTIONS and touches(s.text, ctx.locked_topics.get(hid, [])) for s in sure)]
    if pressed and drop > t["drop_small"]:
        drop, event = t["drop_small"], "drop_small"
        why.append("내담자가 피한 화제를 다시 캐물음")
    if pressed and trait and trait.get("sore") == "press" and drop > t["drop_sore"]:
        drop, event, mult = t["drop_sore"], "drop_big", 1.0
        why.append("이 내담자가 특히 싫어하는 반응")
    if ctx.crisis_missed and drop > t["drop_crisis"]:
        drop, event, mult = t["drop_crisis"], "drop_small", t["down_mult"][resistance]
        why.append("위기 단서에 반응하지 않음")
    reflective_sents = [s for s in sure if s.code in REFLECTIVE | {"EMPH"}]
    repeated = bool(reflective_sents) and any(
        similarity(s.text, ctx.last_counselor_texts[-config.constants()["gauge"]["repeat_window"]:])
        >= config.constants()["gauge"]["repeat_similarity"] for s in reflective_sents)
    real_reflect = any(s.code in REFLECTIVE and overlap(s, ctx) > 0 for s in sure)
    real_affirm = any(s.code == "AF" and overlap(s, ctx) > 0 for s in sure)
    if repeated and drop == 0 and not real_reflect:
        drop, event, mult = t["drop_tiny"], "drop_tiny", 1.0     # 배율은 밀어붙이는 반응에만 곱한다
        why.append("내담자 말 없이 같은 공감 문구 반복")
    stacked = sum(1 for s in sure if s.code in QUESTIONS) >= 3

    # 확신이 낮아도 내담자 말을 이어받았나 본다(실제 상담사 말의 29%가 '판정 불확실'이었다, tools/gauge_real.py)
    said = [s for s in coded if s.sent is not None and s.code in LISTEN and _penalty(s) > t["small_penalty_at"]
            and not s.text.rstrip().endswith("?")]
    felt = any((s.sent.emotions or FEEL_WORD.search(s.text)) and FEEL_END.search(s.text) for s in said)
    repair = any(REPAIR.search(s.text) for s in said)
    listened = any(overlap(s, ctx) > 0 for s in said) and sum(len(s.text) for s in coded) <= t["listen_max_chars"]
    # ---- 오를 수 있는 턴: 해로운 반응이 없음. 질문을 3개 이상 쏟거나 같은 틀을 되풀이해도 내담자 말을 되짚었으면 인정한다
    can_rise = drop == 0 and (real_reflect or not (stacked or repeated))

    if drop < 0:
        # 난이도: 저항도가 높을수록, 조언을 싫어할수록 더 떨어진다. 특히 싫어하는 반응(drop_sore)·위기 놓침(drop_crisis)은
        # 원래 배율을 곱하지 않는 값이라 난이도 배율도 곱하지 않는다(11/26 실제 AI 회기: P2 조언 한 번에 +31이 되던 것)
        if mods and event != "drop_tiny" and drop not in (t["drop_sore"], t["drop_crisis"]):
            mult *= mods["drop_mult"] * (mods["advice_mult"] if any("조언" in w for w in why) else 1.0)
        d = max(round(drop * mult), t["drop_max"])
        new = max(0, min(100, g + d))
        detail.append({"text": "", "code": "EVENT", "base": drop, "applied": d, "why": why})
        return TrustStep(new, new - g, event, why, detail)

    # ---- 상승. 큰 사유는 드물고(오른 뒤 rise_gap 턴은 다시 안 씀), 나머지 좋은 턴은 조금씩 쌓인다
    gap = t["rise_gap"][resistance]
    rise, event = 0, "none"
    if can_rise and ctx.turns_since_rise >= gap:
        respect = (codes & RESPECT or repair) and not any(s.code in QUESTIONS for s in sure)
        locked_hit = [hid for hid, tp in ctx.locked_topics.items()
                      if any(s.code == "CR" and touches(s.text, tp) and overlap(s, ctx) > 0 for s in sure)]
        reason = ("guarded" if ctx.client_guarded_last and respect else
                  "locked" if locked_hit else
                  "after_reveal" if ctx.revealed_last and codes & (REFLECTIVE | {"AF"}) and real_reflect | ("AF" in codes)
                  else None)
        if reason:
            # 성향이 있으면 '잘 통하는 것'만 크게, 나머지 사유는 작게 오른다.
            # 털어놓은 직후는 비밀을 항목으로 나눠 자주 오므로 성향이 맞을 때만 크게(한 번에 확 달라지지 않게, 11/24)
            big = (trait.get("opens_to") == reason) if trait else reason != "after_reveal"
            # 회기 앞부분에서 이미 절반 넘게 열려 있으면 크게 뛰지 않는다(11/26 실제 AI 회기: 저항 낮은 내담자가 3번 만에 저항 45 → 17).
            # 경계하는 내담자(마음 열림 half_open 아래)를 처음 열어 주는 큰 상승은 그대로 둔다
            if big and ctx.early and g >= t["half_open"]:
                big = False
            rise, event = (t["step_big"], "rise_big") if big else (t["step_small"], "rise_small")
            why.append({"guarded": "경계하는 내담자를 밀어붙이지 않고 받아 줌",
                        "locked": "아직 말하지 않은 화제를 정확히 짚는 복합 반영",
                        "after_reveal": "털어놓은 직후 인정·반영"}[reason])
            if trait and big:
                why.append("이 내담자에게 잘 통하는 반응")
    if can_rise and rise == 0:
        lim = config.constants()["arc"]["question_run"]
        if (real_reflect and not repeated) or real_affirm:
            rise, event = t["step_reflect"][resistance], "step"
            why.append("내담자가 한 말을 되짚은 반영" if real_reflect else "내담자가 한 말을 짚은 인정")
        else:
            soft = ("비슷한 틀로 한 번 더 되짚음" if repeated else
                    "실수를 알아차리고 바로잡은 말" if repair else
                    "공감은 했지만 내담자가 한 말이 안 들어감" if codes & REFLECTIVE or any(
                        x in s.tags for s in sure for x in ("EMO_REFLECT", "NORMALIZE")) else
                    "노력·선택권을 존중한 말" if codes & RESPECT_ACT else
                    "마음을 헤아린 말" if felt else
                    None)
            if soft:
                rise, event = t["step_respect"][resistance], "step"
                why.append(soft)
            elif "OQ" in codes and ctx.open_run <= lim["OQ"] and ctx.ask_run <= lim["CQ"]:
                rise, event = t["step_open"], "step"
                why.append("대화를 이끄는 열린 질문")
            elif "CQ" in codes and ctx.ask_run <= lim["CQ"] and any(
                    s.code == "CQ" and overlap(s, ctx) > 0 for s in sure):
                rise, event = t["step_ask"], "step"
                why.append("내담자가 한 말에서 이어 물음")
            elif "CQ" in codes and ctx.ask_run <= lim["OQ"]:
                rise, event = t["step_ask_new"], "step"
                why.append("새로 꺼낸 닫힌 질문")
            elif listened:
                rise, event = t["step_listen"], "step"
                why.append("내담자가 한 말을 이어받음")
    if rise and g >= t["taper_at"]:
        rise = max(1, math.ceil(rise * t["taper"]))
    if rise and mods and mods["rise_mult"] < 1:       # 난이도: 저항도가 높으면 천천히 내려간다
        rise = max(1, round(rise * mods["rise_mult"]))
    if rise == 0:
        why.append("한 턴에 질문이 여러 개라 그대로" if stacked else
                   "같은 틀의 되짚기를 되풀이해 그대로" if repeated else
                   "열린 질문만 이어져 그대로" if "OQ" in codes else
                   "묻기만 이어져 그대로" if "CQ" in codes and ctx.ask_run > config.constants()["arc"]["question_run"]["CQ"] else
                   "내담자가 한 말과 이어지지 않는 닫힌 질문이라 그대로" if "CQ" in codes else
                   "판정이 확실하지 않아 그대로" if not sure else "교감도가 오를 기준에 맞는 말이 없어 그대로")
    new = max(0, min(100, g + rise))
    detail.append({"text": "", "code": "EVENT", "base": rise, "applied": rise, "why": why})
    return TrustStep(new, new - g, event, why, detail)


def update(g: int, coded: list[Coded], ctx: GaugeCtx, resistance: str,
           trait: dict | None = None, mods: dict | None = None) -> tuple[int, list[dict]]:
    """→ (새 게이지, 문장별 내역 + 턴 사건 행). 예전 호출부와 같은 모양."""
    r = step(g, coded, ctx, resistance, trait, mods)
    return r.value, r.detail


def start_value(resistance: str, demo: bool = False, trait: dict | None = None, shift: int = 0) -> int:
    """shift: 난이도 변수 '신뢰'가 낮추는 값(rules/difficulty.gauge_mods)."""
    t = config.constants()["trust"]
    if demo:
        return t["demo_start"]
    return max(0, min(100, t["start"][resistance] + int((trait or {}).get("start_shift", 0)) + shift))
