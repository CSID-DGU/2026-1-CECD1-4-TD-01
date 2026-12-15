"""저항 전등: 내담자 마음 상태(신뢰 게이지)를 회기 내내 색과 칸 수로 보여 준다(선택 기능, 11/22).

- 단계 경계는 내담자 말투를 정하는 단계와 같은 값을 쓴다(lab/rules/client_plan.py STAGES: 0·33·50·67·83).
  전등만을 위한 새 문턱은 만들지 않는다.
- 저항 = 100 − 신뢰 게이지. 링 12칸 중 켜지는 칸 수가 저항에 비례한다(많이 켜질수록 저항이 큼).
- 내담자가 마음을 닫은 턴(reaction_mode 'closed')은 빨강 깜빡임으로 따로 알린다.
- 설계서 2장은 회기 중 게이지를 보여 주지 않는 것이 원칙이다. 그래서 켜고 끌 수 있게 하고(회기 시작 화면),
  평가 회기에서는 기본으로 끈다(config/constants/iot.yaml state_lamp).
"""
from __future__ import annotations

from counsel_eval import config

from .client_plan import STAGE_LABEL, stage_of

# 색은 위기(빨강 255,0,0)·긴장(파랑 0,60,255)·질문(노랑 255,180,0) 신호와 겹치지 않게 고른다.
# 경계에 가까울수록 따뜻한 색, 마음을 열수록 초록 계열
COLORS = {
    "guarded": (230, 40, 20),      # 주홍
    "hesitant": (255, 110, 0),     # 주황
    "engaged": (200, 200, 0),      # 연두빛 노랑
    "open": (40, 200, 60),         # 초록
    "deep": (0, 190, 150),         # 청록
}
CLOSED_COLOR = (255, 0, 0)
RING = 12


def enabled(mode: str, lamp_on: bool | None = None) -> bool:
    """회기 종류별 기본값(iot.yaml) 위에 사용자가 고른 값을 얹는다."""
    if lamp_on is not None:
        return bool(lamp_on)
    defaults = config.constants()["iot"].get("state_lamp", {})
    return bool(defaults.get(mode, False))


def state(gauge: int, reaction_mode: str | None = None) -> dict:
    """신뢰 게이지 → 전등 페이로드(MQTT lab/{desk}/state, 화면 표시 공통)."""
    g = max(0, min(100, int(round(gauge))))
    _, stage = stage_of(g)
    closed = reaction_mode == "closed"
    resist = 100 - g
    lit = max(1, round(resist / 100 * RING))
    r, gg, b = CLOSED_COLOR if closed else COLORS[stage]
    return {"gauge": g, "resist": resist, "stage": stage, "label": "마음 닫음" if closed else STAGE_LABEL[stage],
            "rgb": [r, gg, b], "lit": lit, "ring": RING, "blink": closed}
