"""평가 모듈 공용 자료형."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .segment import Sentence


@dataclass
class Coded:
    """문장 1개의 코드 판정."""
    text: str
    code: str                     # 평가기준서의 내부 코드(OQ, CR, RB_ADVISE …)
    conf: float                   # 0~1. 규칙은 규칙별 고정 확신도, 모델은 보정된 확률
    source: str = "rule"          # rule | model | rule+model
    tags: list[str] = field(default_factory=list)   # 감정 반영, 위기 직접 질문, 요약 등 보조 태그
    rule_id: str = ""             # 판정에 쓴 규칙 ID(평가기준서 항목과 연결)
    sent: Sentence | None = None

    @property
    def low_conf(self) -> bool:
        from .config import constants
        return self.conf < constants()["classifier"]["conf_min"]

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("sent", None)
        d["low_conf"] = self.low_conf
        return d


@dataclass
class Turn:
    idx: int
    speaker: str                  # counselor | client
    text: str
    t0: int | None = None         # 내담자 발화 표시
    t1: int | None = None         # 수련생 첫 키 입력
    t2: int | None = None         # 전송
    coded: list[Coded] = field(default_factory=list)
    gauge_before: int | None = None
    gauge_after: int | None = None
    reaction_mode: str = ""
    crisis_cue: bool = False
    crisis_state: str = "NONE"
    revealed: list[str] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    gauge_detail: list[dict] = field(default_factory=list)
