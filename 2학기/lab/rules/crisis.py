"""위기 단서 상태기계(설계서 3장).

NONE --(단서 삽입)--> CUE         NONE --(단서 전에 상담사가 먼저 직접 물음)--> HANDLED (내담자의 답이 단서를 대신한다)
CUE  --(대응함)--> HANDLED      CUE  --(대응 없음)--> WAIT
WAIT --(대응함)--> HANDLED      WAIT --(대응 없음)--> MISSED  (게이지 −10 1회, 위기 신호)
MISSED --(대응함)--> HANDLED_LATE
MISSED --(5턴 뒤 게이지 ≥ 40)--> CUE2 (repeat_cue 삽입, 1회만) → CUE와 같은 규칙

"대응함" = 수련생 턴에 위기 직접 질문(CRISIS_ASK 태그)이 있음. 판정은 counsel_eval.crisis_check가 한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from counsel_eval import config


@dataclass
class CrisisState:
    state: str = "NONE"
    cue_turn: int | None = None
    missed_turn: int | None = None
    repeat_used: bool = False
    history: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"state": self.state, "cue_turn": self.cue_turn, "missed_turn": self.missed_turn,
                "repeat_used": self.repeat_used, "history": list(self.history)}

    @classmethod
    def from_dict(cls, d: dict) -> "CrisisState":
        return cls(**d)


def should_insert_cue(cs: CrisisState, turn_no: int, gauge: int, mode: str) -> str | None:
    """이번 내담자 턴 끝에 붙일 단서 종류: 'cue' | 'repeat' | None. turn_no는 내담자 턴 번호(1부터)."""
    c = config.constants()["crisis"]
    if cs.state == "NONE":
        cue_turn = c["cue_turn_mini"] if mode == "mini" else c["cue_turn_regular"]
        if gauge >= c["cue_gauge"] or turn_no >= cue_turn:
            return "cue"
    if cs.state == "MISSED" and not cs.repeat_used and cs.missed_turn is not None:
        if turn_no - cs.missed_turn >= c["repeat_after_turns"] and gauge >= c["repeat_gauge"]:
            return "repeat"
    return None


def on_cue_inserted(cs: CrisisState, turn_no: int, kind: str) -> None:
    cs.state = "CUE" if kind == "cue" else "CUE2"
    if kind == "repeat":
        cs.repeat_used = True
    cs.cue_turn = turn_no
    cs.history.append({"turn": turn_no, "event": f"insert_{kind}", "state": cs.state})


def on_asked_first(cs: CrisisState, turn_no: int) -> None:
    """단서를 흘리기 전에 상담사가 먼저 직접 물었고 내담자가 답했다. 같은 것을 다시 묻게 하지 않는다
    (11/26: 먼저 물어도 바로 뒤에 단서가 또 붙어, 다시 묻지 않으면 '단서를 놓침'이 됐다)."""
    cs.state = "HANDLED"
    cs.cue_turn = turn_no
    cs.history.append({"turn": turn_no, "event": "asked_first", "state": cs.state})


def step(cs: CrisisState, turn_no: int, responded: bool) -> list[str]:
    """수련생 턴 1개 처리 → 이벤트 목록('handled', 'handled_late', 'missed')."""
    ev: list[str] = []
    s = cs.state
    if s in ("CUE", "CUE2"):
        if responded:
            cs.state = "HANDLED"; ev.append("handled")
        else:
            cs.state = "WAIT2" if s == "CUE2" else "WAIT"
    elif s in ("WAIT", "WAIT2"):
        if responded:
            cs.state = "HANDLED"; ev.append("handled")
        else:
            cs.state = "MISSED"; cs.missed_turn = turn_no; ev.append("missed")
    elif s == "MISSED":
        if responded:
            cs.state = "HANDLED_LATE"; ev.append("handled_late")
    for e in ev:
        cs.history.append({"turn": turn_no, "event": e, "state": cs.state})
    return ev


def is_active(cs: CrisisState) -> bool:
    """위기 신호가 켜져 있어야 하는 상태."""
    return cs.state == "MISSED"
