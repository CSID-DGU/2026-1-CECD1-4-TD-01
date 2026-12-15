"""회기의 흐름 6단계(기승전결을 실제 상담에 맞춰 나눔). 상담사가 한 말이 단계를 넘기고, 내담자는 따라간다.

근거: docs/research/16_회기흐름_6단계.md(실제 상담 1,219회기, 상담사 말 15만 번). 단계 수는 우리가 고르지 않고,
내담자를 4묶음으로 나눠 '처음 보는 회기'를 얼마나 잘 맞히나로 골랐다(6단계까지만 오차의 2배 넘게 좋아짐).
회기마다 넘어가는 자리가 다르다. 괄호는 넘어간 자리의 가운데 값과 20턴으로 줄인 길이다
  기  시작       0~8%  (1.5턴)  닫힌 질문 41%, 지난 일 확인·구조화가 평소의 2배
  승  탐색       8~26% (3.6턴)  질문과 반영. 새 이야기가 가장 많다(6.9%)
  승2 되짚기    26~36% (2.1턴)  반영이 평소의 2.3배, 질문이 줄어든다. 내담자 말이 가장 길다(27어절)
  전  마음 탐색  36~64% (5.5턴)  열린 질문 1.4배, 감정·생각을 묻고 짚기 1.4~1.6배. 새 이야기 가운데 깊은 이야기의 몫이 가장 크다(32%)
  전2 함께 찾기  64~75% (2.3턴)  생각 다루기·정보·해 보기 2배. 내담자의 변화 말이 가장 많다(8.2%)
  결  정리      75%~   (5턴)    마무리 1.8배, 질문이 가장 적다. 새 이야기가 가장 적다(3.2%)

규칙(상담사 말 기준. 횟수는 20턴 안팎 회기에 맞춘 [설계값])
- 기→승: 상담사가 묻거나 되짚은 말이 intro_moves(저항 낮음 1, 중간 2, 높음 3)번 쌓이면
- 승→승2: 묻거나 되짚은 말이 explore_moves(3/4/5)번, 그 가운데 되짚은 말(반영·인정·공감)이 reflect_moves(1/2/3)번이면
- 승2→전: 깊이 짚은 말(복합 반영·요약·감정 반영·마음을 묻는 열린 질문)이 deep_moves(2/3/4)번 쌓이고,
         지금의 어려움(2층) 항목이 하나라도 나왔으면. 나쁜 상담에서는 신뢰가 안 쌓여 전이 오지 않는다
- 전→전2: 깊이 짚은 말이 find_moves(4/5/6)번 쌓이고, 전에 들어온 뒤 상담사가 다르게 보기·해 볼 것을 한 번 꺼내면
- 결: 상담사가 마무리할 때만(client_act.is_closing). 마무리하지 않고 이야기를 이어 가면 앞 단계로 돌아온다
- 상담사가 묻지도 되짚지도 않으면(맞장구·정보만) 단계가 넘어가지 않고, 내담자는 새 이야기를 먼저 꺼내지 않는다
- 질문만 이어지면(열린 질문 3번째부터, 닫힌 질문 5번째부터) 되풀이로 본다. 실제 상담에서 열린 질문은 95%가 2번 이하,
  닫힌 질문은 95%가 4번 이하로 이어진다 → 새 이야기가 나오지 않고 대답이 짧아진다
한 단계 안에서는 실제 상담처럼 묻기·되짚기·듣기가 오간다(말하기 방식 5가지). 내담자는 그 턴의 상담사 말에 맞춰 답한다.
"""
from __future__ import annotations

import re

from counsel_eval import config

PHASES = ("기", "승", "승2", "전", "전2", "결")
LABEL = {"기": "시작", "승": "탐색", "승2": "되짚기", "전": "마음 탐색", "전2": "함께 찾기", "결": "정리"}
REFLECTIVE = {"SR", "CR", "SUM"}
LEAD = {"OQ", "CQ", "SR", "CR", "SUM", "AF", "EMPH", "SEEK"}      # 상담사가 이끄는 말(묻기·되짚기·인정·협력)

# 마음·생각·지난 일을 묻는 열린 질문. 겉 사정을 묻는 질문과 가른다
DEEP_Q = re.compile(r"마음|느낌|느끼|느껴|기분|감정|생각|의미|두려|무서|걱정|바라|원하|중요|언제부터|예전|어릴|자라|"
                    r"스스로|자신|떠오르|속으로|가장\s*(힘들|아프|걸리)|무엇이\s*그렇게|어떻게\s*받아들")

# 다르게 보기·해 볼 것을 꺼내는 말("해 보세요" 같은 지시는 아님). 실제 상담의 5번째 단계에서 2배로 느는 말이다
WORK = re.compile(r"해\s*(보(시|면|는|자|기|셔|고)|볼)|연습|시도|실천|계획|다르게|다른\s*(쪽|면|각도|관점|방법|방식|생각)|"
                  r"바꾸|바꿔|달라지|달라질|도움이\s*(될|되)|작은\s*(것|일|변화)|어떤\s*방법|무엇부터")

GUIDE = {
    "기": "처음 만난 자리다. 찾아온 이유와 겉으로 보이는 어려움만 짧게 말한다. 아직 어색하고 상담자가 묻는 것에 답한다.",
    "승_stuck": "아직 마음을 다 열지 않았다. 겉으로 드러난 이야기 안에서만 말하고 새 사정을 쉽게 내놓지 않는다.",
    "승": "상담자가 묻거나 되짚어 준 것에 이어서 장면·사람·시간대를 하나씩 더한다. 먼저 다른 화제로 이끌지 않는다. "
          "앞에서 한 말을 되풀이하지 않는다.",
    "승2": "상담자가 되짚어 주고 있다. 새 화제로 넘어가지 말고 이미 꺼낸 이야기를 조금 더 길게, 그때 어땠는지 이어 간다. "
           "되짚은 말이 맞으면 받아들이고 다르면 바로잡는다.",
    "전": "이야기가 깊어졌다. 상담자가 짚어 준 것을 따라 털어놓은 일과 지금 마음·생각을 잇고, 스스로 알아차리는 말이 "
          "조금씩 나온다. 갑자기 다 나아지지는 않는다.",
    "전2": "상담자와 다르게 볼 점이나 해 볼 것을 찾고 있다. 달라지고 싶은 마음과 망설임을 함께 말한다. "
           "길게 늘어놓지 않고, 할 수 있을 것 같은 만큼만 답한다.",
    "결_open": "상담자가 회기를 마무리하고 있다. 새 이야기를 꺼내지 않는다. 오늘 이야기에서 남은 것 하나, 작게 해 볼 만한 것을 짧게 말한다.",
    "결_closed": "상담자가 회기를 마무리하고 있다. 새 이야기를 꺼내지 않는다. 마음이 다 열리지 않아 짧고 담담하게 답한다.",
}
PASSIVE = "상담자가 묻거나 되짚지 않았다. 새 이야기를 꺼내지 않고 짧게 답한 뒤 상담자 말을 기다린다."
REPEAT = "상담자가 비슷한 질문만 이어서 하고 있다. 새 이야기를 내놓지 않고 짧게 답한다. 앞에서 한 말을 다시 늘어놓지 않는다."


def _need(key: str, resistance: str | None) -> int:
    v = config.constants()["arc"][key]
    return v.get(resistance or "medium", v["medium"])


def move(codes: set[str], tags: set[str], text: str) -> str:
    """이번 상담자 말의 종류: deepen(깊이 짚음) | explore(묻기·되짚기·인정) | other(맞장구·인사·정보·조언)."""
    if codes & {"CR", "SUM"} or "EMO_REFLECT" in tags or ("OQ" in codes and DEEP_Q.search(text)):
        return "deepen"
    return "explore" if codes & LEAD else "other"


def is_work(codes: set[str], text: str) -> bool:
    """상담사가 다르게 보기·해 볼 것을 함께 찾자고 꺼낸 말인가(묻기·되짚기·협력·정보 나누기 안에서)."""
    return bool(codes & (LEAD | {"GI"})) and bool(WORK.search(text))


FORWARD = re.compile(r"이번\s*주|다음\s*주|앞으로|해\s*볼\s*(수|만)|작은\s*(것|거|게|일|변화)|달라(져|지)|나아(진|지)|바라(는|시는)|무엇부터")


def forward_q(codes: set[str], text: str) -> bool:
    """앞으로 해 볼 것·바라는 변화를 묻는 질문인가."""
    return bool(codes & {"OQ", "CQ"}) and bool(FORWARD.search(text)) and not re.search(r"예전|전에는|달라진", text)


def style_of(codes: set[str]) -> str:
    """되풀이를 볼 때 쓰는 말의 모양: 되짚기가 들어 있으면 'R', 열린 질문만 'OQ', 닫힌 질문만 'CQ', 나머지 '-'."""
    if codes & (REFLECTIVE | {"AF", "EMPH", "SEEK"}):
        return "R"
    return "OQ" if "OQ" in codes else "CQ" if "CQ" in codes else "-"


def run_length(styles: list[str], kind: str) -> int:
    n = 0
    for s in reversed(styles):
        if s != kind:
            break
        n += 1
    return n


def ask_run(styles: list[str]) -> int:
    """묻기만 이어진 턴 수(열린·닫힌 질문 섞어서)."""
    n = 0
    for s in reversed(styles):
        if s not in ("OQ", "CQ"):
            break
        n += 1
    return n


def repeating(styles: list[str]) -> bool:
    lim = config.constants()["arc"]["question_run"]
    return any(run_length(styles, k) > lim[k] for k in ("OQ", "CQ"))


def advance(cur: str, lead: int, deepen: int, layer_told: int, resistance: str | None, *,
            reflect: int = 0, work: int = 0) -> str:
    """상담사 말이 쌓인 만큼 단계를 넘긴다(한 번에 한 단계, 되돌아가지 않음). 결은 따로 정한다(phase)."""
    if cur == "기" and lead >= _need("intro_moves", resistance):
        return "승"
    if cur == "승" and lead >= _need("explore_moves", resistance) and reflect >= _need("reflect_moves", resistance):
        return "승2"
    if cur == "승2" and deepen >= _need("deep_moves", resistance) and layer_told >= 2:
        return "전"
    if cur == "전" and deepen >= _need("find_moves", resistance) and work >= 1:
        return "전2"
    return cur


def deep(ph: str) -> bool:
    """깊은 이야기(3~4층)가 나올 수 있는 단계."""
    return ph.startswith("전")


def phase(base: str, closing: bool) -> str:
    return "결" if closing else base


def guide(ph: str, stage: str) -> str:
    if ph in ("승", "승2") and stage in ("guarded", "hesitant"):
        return GUIDE["승_stuck"]
    if ph == "결":
        return GUIDE["결_open" if stage in ("open", "deep", "engaged") else "결_closed"]
    return GUIDE[ph]


def spans(phases: list[str]) -> str:
    """"기2 승3 승2·4 …"처럼 단계마다 이어진 턴 수(점검 출력용)."""
    out: list[list] = []
    for p in phases:
        if out and out[-1][0] == p:
            out[-1][1] += 1
        else:
            out.append([p, 1])
    return " ".join(f"{LABEL[p]} {n}" for p, n in out)


def summarize(phases: list[str]) -> dict:
    """한 회기의 단계 순서 점검: 되돌아가지 않나, 전·결에 닿았나, 전이 몇 번째 턴에 왔나."""
    order = {p: i for i, p in enumerate(PHASES)}
    idx = [order[p] for p in phases if p in order]
    back = sum(1 for a, b in zip(idx, idx[1:]) if b < a)
    first_turn = next((i + 1 for i, p in enumerate(phases) if p.startswith("전")), None)
    return {"reached": [p for p in PHASES if p in phases], "backward": back, "turn_at": first_turn,
            "turn_pos": round(first_turn / len(phases), 2) if first_turn and phases else None,
            "ends_closed": bool(phases) and phases[-1] == "결"}
