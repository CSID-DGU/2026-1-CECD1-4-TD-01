"""회기 중 신호 엔진(설계서 7장 + docs/research/05 §5 권고 반영).

순위: 1 위기 미대응 > 2 닫힌 질문 많음. 한 번에 하나만 낸다(심박으로 낸 긴장 신호는 11/26에 뺐다).
- 위기: 60초 간격·첫 2분 규칙의 예외. 상태기계가 MISSED가 되면(단서 뒤 2턴 동안 직접 묻지 않음) 바로 낸다
- 닫힌 질문: 최근 5턴 중 닫힌 질문 턴이 3개 이상. 회기당 2회
- 공통: 위기 외 신호 사이 60초, 회기당 5회, 첫 2분 없음. 입력 중이면 전송 직후로 미룬다
- 진동은 위기만 기본. 평가 모드에서는 모두 끈다
"""
from __future__ import annotations

from dataclasses import dataclass, field

from counsel_eval import config

PATTERN = {"crisis": "red_vib2", "question": "yellow_on"}


@dataclass
class NudgeState:
    started_ms: int
    mode: str = "practice"             # practice | eval | mini
    last_noncrisis_ms: int | None = None
    noncrisis_count: int = 0
    question_count: int = 0
    vibration_count: int = 0
    crisis_on_since: int | None = None
    question_on: bool = False
    deferred: str | None = None        # 입력 중이라 미룬 신호
    log: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

    @classmethod
    def from_dict(cls, d: dict) -> "NudgeState":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})    # 예전 기록의 긴장 신호 칸은 버린다


def _noncrisis_allowed(ns: NudgeState, now: int) -> bool:
    c = config.constants()["nudge"]
    if now - ns.started_ms < c["quiet_start_sec"] * 1000:
        return False
    if ns.noncrisis_count >= c["max_noncrisis"]:
        return False
    if ns.last_noncrisis_ms is not None and now - ns.last_noncrisis_ms < c["min_gap_sec"] * 1000:
        return False
    return True


def _msg(ns: NudgeState, kind: str, on: bool) -> dict:
    c = config.constants()["nudge"]
    vib = False
    if on:
        vib = bool(c["vibrate"].get(kind))
        if vib and kind != "crisis":
            vib = ns.vibration_count < c["max_noncrisis_vibration"]
            ns.vibration_count += int(vib)
    return {"type": kind, "pattern": PATTERN[kind], "on": on, "vibrate": vib}


def evaluate(ns: NudgeState, now: int, *, crisis_missed: bool = False, crisis_resolved: bool = False,
             cq_in_window: int = 0, reflect_or_oq: bool = False, typing: bool = False) -> list[dict]:
    """켜기/끄기 메시지 목록(MQTT nudge 페이로드)."""
    if ns.mode == "eval":
        return []
    c = config.constants()["nudge"]
    out: list[dict] = []

    if ns.crisis_on_since is not None and (crisis_resolved or now - ns.crisis_on_since >= c["crisis_off_after_sec"] * 1000):
        ns.crisis_on_since = None
        out.append(_msg(ns, "crisis", False))
    if ns.question_on and reflect_or_oq:
        ns.question_on = False
        out.append(_msg(ns, "question", False))

    if crisis_missed:
        ns.crisis_on_since = now
        m = _msg(ns, "crisis", True)
        out.append(m)
        ns.log.append({"ts": now, **m})
        return out

    candidate = None
    if (cq_in_window >= c["cq_window_min"]
          and not ns.question_on and ns.question_count < c["question_max"]):
        candidate = "question"
    if candidate is None and ns.deferred and not typing:
        candidate, ns.deferred = ns.deferred, None
    if candidate is None or not _noncrisis_allowed(ns, now):
        return out
    if typing and c["defer_while_typing"]:
        ns.deferred = candidate
        return out
    ns.question_on = True
    ns.question_count += 1
    ns.last_noncrisis_ms = now
    ns.noncrisis_count += 1
    m = _msg(ns, candidate, True)
    out.append(m)
    ns.log.append({"ts": now, **m})
    return out
