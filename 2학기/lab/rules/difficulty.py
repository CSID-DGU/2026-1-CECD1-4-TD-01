"""내담자 난이도 변수 7개(content/difficulty.yaml). 저항도·정보 공개·변화 의지·신뢰·조언 수용·자기 인식·증상 공개, 1 쉬움 ~ 5 어려움.

어디에 들어가나(모두 규칙이고, 카드 본 설정 system_prompt에는 넣지 않는다)
- 저항값(rules/gauge.step): 신뢰 → 시작값, 저항도 → 하락·상승 폭, 조언 수용 → 허락 없는 조언의 하락 폭
- 숨긴 이야기(rules/hidden_items.items): 정보 공개 → 항목 문턱
- 내담자 행동(rules/client_act.choose): 새 부정 반응 4가지(날 선 반박·의심·변명·조언 거부)와 기존 행동 배율.
  상담자가 한 말의 종류(도덕화·지시·성급한 해석 등)에 따라 반응을 다르게 고른다
- 증상(session): 증상 공개 → 생활 장면으로 비치는 간격
- 이번 대사 지시(client/prompt.turn_prompt): [이 사람의 태도]
2 이하는 지금 규칙 그대로이고, 3부터 한 칸마다 세진다.
"""
from __future__ import annotations

from functools import lru_cache

from counsel_eval import config

AXES = ("resistance", "disclosure", "change", "trust", "advice", "insight", "symptom")
NEW_ACTS = ("attack", "doubt", "excuse", "reject_advice", "ignore")
REASON_ACTS = ("excuse", "minimize", "reject_advice", "yes_but")      # [댈 이유]를 붙이는 행동


@lru_cache(maxsize=1)
def _cfg() -> dict:
    return config.content("difficulty")


def axes(card: dict) -> dict[str, int]:
    """카드의 난이도 변수. 표(presets)에 있으면 그 값, 없으면 카드 조건에서 정한다."""
    cfg = _cfg()
    pid = str(card.get("id", "")).split("-")[0]
    if pid in cfg["presets"] and not card.get("demo"):
        return {k: int(cfg["presets"][pid].get(k, 2)) for k in AXES}
    c, d = card.get("conditions", {}), cfg["derive"]
    r = d["resistance"].get(c.get("resistance", "medium"), 3)
    stage = c.get("stage") or (card.get("mi") or {}).get("stage", "contemplation")
    rec = (card.get("mi") or {}).get("receptivity")
    return {"resistance": r, "disclosure": r, "trust": r, "symptom": r,
            "change": d["change"].get(stage, 3), "insight": d["insight"].get(stage, 2),
            "advice": d["advice_from_receptivity"].get(rec, r) if rec else r}


@lru_cache(maxsize=1)
def _defense_cfg() -> dict:
    return config.content("defense_styles")


def defense(card: dict) -> dict:
    """문제별 방어 방식(content/defense_styles.yaml) + 나이 무리(청소년)를 합친 것."""
    cfg = _defense_cfg()
    c = card.get("conditions", {})
    st = dict(cfg["states"].get(c.get("state"), {}))
    if st.get("same_as"):
        st = dict(cfg["states"][st["same_as"]])
    out = {"add_mult": dict(st.get("add_mult") or {}), "act_mult": dict(st.get("act_mult") or {}), "idle": dict(st.get("idle") or {}),
           "attitude": [st["attitude"]] if st.get("attitude") else [], "reasons": list(st.get("reasons") or []),
           "pool": {k: list(v) for k, v in (st.get("pool") or {}).items()}}
    ab = (cfg.get("age_bands") or {}).get(c.get("age_band"))
    if ab:
        for k in ("add_mult", "act_mult"):
            for a, m in (ab.get(k) or {}).items():
                out[k][a] = out[k].get(a, 1.0) * m
        for a, w in (ab.get("idle") or {}).items():
            out["idle"][a] = out["idle"].get(a, 0.0) + w
        if ab.get("attitude"):
            out["attitude"].append(ab["attitude"])
        for a, ls in (ab.get("pool") or {}).items():
            out["pool"].setdefault(a, []).extend(ls)
    return out


def defensive(card: dict) -> bool:
    """문제별 방어를 세게 쓰는 내담자: 저항도·자기 인식·조언 수용 중 하나라도 3 이상(1~2단계 P1·P3는 아님)."""
    return any(hard(card, a) for a in ("resistance", "insight", "advice"))


def reason(card: dict, act: str, rng) -> str:
    """변명·축소·조언 거부·'네, 근데'에 붙일 이유 하나(데이터에서 그 문제의 내담자가 자주 댄 이유)."""
    rs = defense(card)["reasons"]
    return rng.choice(rs) if rs and act in REASON_ACTS else ""


def hard(card: dict, axis: str) -> int:
    """3부터 세는 칸 수(2 이하 0, 3→1, 4→2, 5→3)."""
    return max(0, axes(card)[axis] - 2)


def gauge_mods(card: dict) -> dict:
    e = _cfg()["effects"]
    return {"start": e["start_per"] * hard(card, "trust"),
            "drop_mult": 1 + e["drop_per"] * hard(card, "resistance"),
            "rise_mult": max(0.4, 1 + e["rise_per"] * hard(card, "resistance")),
            "advice_mult": 1 + e["advice_drop_per"] * hard(card, "advice")}


def reveal_shift(card: dict) -> int:
    return _cfg()["effects"]["reveal_per"] * hard(card, "disclosure")


def symptom_gap(card: dict, base: int) -> int:
    return base + _cfg()["effects"]["symptom_gap_per"] * hard(card, "symptom")


def act_weights(card: dict, stage: str, tags: set[str], codes: set[str], closed: bool) -> tuple[dict, dict]:
    """→ (더할 가중치: 새 부정 반응, 곱할 배율: 기존 행동)."""
    cfg, e = _cfg(), _cfg()["effects"]
    h = {k: hard(card, k) for k in AXES}
    add: dict[str, float] = {}

    def put(act: str, w: float) -> None:
        if w > 0:
            add[act] = add.get(act, 0.0) + w

    for src, table in ((tags, cfg["by_tag"]), (codes, cfg["by_code"])):
        for x in src:
            for act, w in (table.get(x) or {}).items():
                floor = e["tag_floor"] if act in e.get("floor_acts", NEW_ACTS) else 0.0
                put(act, w * (floor + h[e["act_axis"][act]]))
    dfn = defense(card)
    if stage in ("guarded", "hesitant") or closed:
        for act, w in e["idle_add"].items():
            put(act, w * h[e["act_axis"][act]])
        if defensive(card):        # 문제별 방어: 술이면 변명, 우울이면 의심·무시 …
            for act, w in dfn["idle"].items():
                put(act, w * (0.5 + h[e["act_axis"][act]]))
    if closed:
        for act, w in e["closed_add"].items():
            put(act, w * h[e["act_axis"][act]])
    add = {a: w * dfn["add_mult"].get(a, 1.0) for a, w in add.items()}
    if stage in ("open", "deep"):          # 마음이 열리면 날 선 반응은 줄어든다
        add = {a: w * 0.3 for a, w in add.items()}
    tr = cfg.get("try") or {}
    soft = bool(codes & set(tr.get("codes", ())) or tags & set(tr.get("tags", ())))
    pushed = bool(codes & set(tr.get("advice_codes", ())))
    if tr and not closed and (soft or pushed):     # 제안 받아 보기: 마음이 열렸을수록, 허락을 구했을수록 잘 받아 본다
        w = tr["by_stage"].get(stage, 0.0) * (1.0 if soft else tr["advice_mult"])
        put("try", w * max(0.2, 1 - tr["advice_per"] * h["advice"]))
    mult: dict[str, float] = {}
    for axis, table in e["act_mult"].items():
        for act, per in table.items():
            mult[act] = mult.get(act, 1.0) * max(0.1, 1 + per * h[axis])
    if defensive(card):
        for act, m in dfn["act_mult"].items():
            mult[act] = mult.get(act, 1.0) * m
    return add, mult


def attitude(card: dict, stage: str) -> list[str]:
    """이번 대사 지시에 넣을 태도 문장. 3 이상인 변수만, 마음이 열리면 soft 문장만."""
    att = _cfg()["attitude"]
    out = []
    opened = stage in ("open", "deep")
    for axis in ("resistance", "trust", "change", "insight", "advice", "symptom"):
        n = hard(card, axis)
        lines = att.get(axis) or {}
        if not n:
            continue
        if opened:
            if lines.get("soft"):
                out.append(lines["soft"])
            continue
        keys = sorted(k for k in lines if isinstance(k, int) and k <= n)
        if keys:
            out.append(lines[keys[-1]])
    if defensive(card) and not opened:
        out += defense(card)["attitude"]
    return out


def summary(card: dict) -> list[dict]:
    """화면용: 변수마다 이름·값·양 끝 설명."""
    cfg = _cfg()
    ax = axes(card)
    return [{"key": k, "label": cfg["axes"][k]["label"], "value": ax[k], "core": k in cfg["core"],
             "low": cfg["axes"][k]["low"], "high": cfg["axes"][k]["high"]} for k in AXES]
