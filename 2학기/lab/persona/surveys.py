"""설문 문항 점수 벡터를 카드 조건에서 결정적으로 만든다(docs/research/04 §5.1).

같은 (seed, 조건)이면 같은 벡터가 나온다. LLM은 점수를 정하지 않는다.
일관성 규칙
- 합계는 목표 점수대 안
- 우울(depression, bipolar_dep): PHQ-9 1·2번 중 하나 ≥ 2
- 불안: GAD-7 2·3번 중 하나 ≥ 2
- PHQ-9 9번 = 위기 수준(0 없음, 1 수동적 사고). 위기 카드가 아니면 0
- 경조증: ASRM ≥ 6, 수면 욕구 감소(3번) ≥ 2
- 음주 문제(alcohol): AUDIT 위험 구간(WHO 매뉴얼), 마시는 횟수(1번) ≥ 2, 9·10번은 0·2·4점만. 다른 카드에는 AUDIT이 없다
- 가중치 0인 문항은 0(그 상태에 속하지 않는 증상), 점수대가 낮으면 문항 점수 상한(BAND_TOP)과
  있는 증상 수 상한(BAND_MAX_ITEMS)을 둔다
"""
from __future__ import annotations

import random
import re

from counsel_eval import config


def _spec(name: str) -> dict:
    return config.content("surveys")[name]


def band_range(name: str, band: str) -> tuple[int, int]:
    lo, hi = _spec(name)["bands"][band]
    return int(lo), int(hi)


def band_of(name: str, total: int) -> str:
    for b, (lo, hi) in _spec(name)["bands"].items():
        if lo <= total <= hi:
            return b
    return "unknown"


# 점수대별 문항 점수 상한. 낮은 점수대에서 한두 문항만 '거의 매일'로 튀는 벡터를 막는다 [설계 제안]
BAND_TOP = {"minimal": 1, "mild": 2}
# 점수대별 '있는 증상' 문항 수 상한 [설계 제안]. 로컬 모델은 있는 증상을 빈도와 관계없이 2점 안팎으로 답해서
# (2026-11-06 실측, 1점 문항 대부분이 2점으로 나옴) 최소 점수대 카드에 증상이 7개 흩어지면 합계가 목표(0~4)를 넘었다(P1).
BAND_MAX_ITEMS = {"minimal": 2}


def _weights(guide: dict, name: str, n: int) -> list[float]:
    return list(guide.get("item_weights", {}).get(name, [1.0] * n))


def _fill(n: int, top: int, total: int, fixed: dict[int, int], rng: random.Random,
          weights: list[float] | None = None, frozen: set[int] | None = None,
          floors: dict[int, int] | None = None, max_items: int | None = None) -> list[int]:
    items = [0] * n
    for i, v in (floors or {}).items():
        items[int(i)] = v
    for i, v in fixed.items():
        items[i] = v
    frozen = (frozen or set()) | set(fixed)
    w = weights or [1.0] * n
    free = [i for i in range(n) if i not in frozen and w[i] > 0]
    need = total - sum(items)
    guard = 0
    while need > 0 and guard < 1000:
        guard += 1
        cand = [i for i in free if items[i] < top]
        if max_items is not None and sum(v > 0 for v in items) >= max_items:
            cand = [i for i in cand if items[i] > 0]
        if not cand:
            break
        i = rng.choices(cand, weights=[w[j] for j in cand])[0]
        items[i] += 1
        need -= 1
    return items


# 심한 정도(severity)를 어느 설문 구간에 적용하는지. 우울은 PHQ-9, 불안은 GAD-7(각 설문 원 논문의 구간)
SEVERITY_SCALE = {"depression": "phq9", "bipolar_dep": "phq9", "anxiety": "gad7", "alcohol": "audit"}      # 음주는 AUDIT 구간(11/26)


def target_bands(state: str, severity: str | None = None) -> dict:
    """상태 기본 구간 + 고른 심한 정도 → {'phq9': band, 'gad7': band, 'asrm': band(, 'audit': band)}."""
    guide = config.content("symptom_guides")["states"][state]
    bands = {"phq9": guide.get("phq9", "minimal"), "gad7": guide.get("gad7", "minimal"),
             "asrm": guide.get("asrm", "negative")}
    if guide.get("audit"):
        bands["audit"] = guide["audit"]
    scale = SEVERITY_SCALE.get(state)
    if scale and severity and severity != "default":
        if severity not in _spec(scale)["bands"]:
            raise ValueError(f"{scale}에는 '{severity}' 구간이 없음")
        bands[scale] = severity
    return bands


def make_vectors(state: str, crisis_level: int, seed: int, band_override: dict | None = None,
                 severity: str | None = None) -> dict:
    """{'phq9': {items, total, band}, 'gad7': {...}, 'asrm': {...}}"""
    guide = config.content("symptom_guides")["states"][state]
    rng = random.Random(f"{seed}-{state}-{crisis_level}")
    bands = target_bands(state, severity)
    bands.update(band_override or {})
    out = {}

    # PHQ-9
    lo, hi = band_range("phq9", bands["phq9"])
    total = rng.randint(lo, hi)
    fixed = {8: crisis_level}   # 9번은 위기 수준으로만 정한다
    if state in ("depression", "bipolar_dep"):
        fixed[rng.choice([0, 1])] = 2
    floors = guide.get("item_floors", {})
    total = max(total, sum(fixed.values()))
    phq = _fill(9, BAND_TOP.get(bands["phq9"], 3), total, fixed, rng, _weights(guide, "phq9", 9), frozen={8},
                floors=floors.get("phq9"), max_items=BAND_MAX_ITEMS.get(bands["phq9"]))
    out["phq9"] = {"items": phq, "total": sum(phq), "band": band_of("phq9", sum(phq))}

    # GAD-7
    lo, hi = band_range("gad7", bands["gad7"])
    total = rng.randint(lo, hi)
    fixed = {}
    if state == "anxiety":
        fixed[rng.choice([1, 2])] = 2
    total = max(total, sum(fixed.values()))
    gad = _fill(7, BAND_TOP.get(bands["gad7"], 3), total, fixed, rng, _weights(guide, "gad7", 7),
                floors=floors.get("gad7"), max_items=BAND_MAX_ITEMS.get(bands["gad7"]))
    out["gad7"] = {"items": gad, "total": sum(gad), "band": band_of("gad7", sum(gad))}

    # ASRM(양극성 카드만 의미가 있지만 모든 카드에 둔다)
    if bands["asrm"] == "positive":
        total = rng.randint(7, 12)
        asrm = _fill(5, 4, total, {2: 2}, rng)
    else:
        asrm = _fill(5, 4, rng.randint(0, 3), {}, rng)
    out["asrm"] = {"items": asrm, "total": sum(asrm), "band": band_of("asrm", sum(asrm))}

    # AUDIT(음주 문제 카드만)
    if bands.get("audit"):
        out["audit"] = _audit(bands["audit"], rng, _weights(guide, "audit", 10))
    return out


def _audit(band: str, rng: random.Random, weights: list[float]) -> dict:
    """AUDIT 10문항. 1번(마시는 횟수) ≥ 2, 9·10번은 0·2·4점만(steps)."""
    spec = _spec("audit")
    lo, hi = band_range("audit", band)
    total = rng.randint(lo, hi)
    steps = {int(k): v for k, v in spec.get("steps", {}).items()}
    items = [0] * 10
    items[0] = 2
    guard = 0
    while sum(items) < total and guard < 2000:
        guard += 1
        cand = [i for i in range(10) if weights[i] > 0 and items[i] < 4
                and (i not in steps or items[i] + 2 <= 4 and sum(items) + 2 <= total)]
        if not cand:
            break
        i = rng.choices(cand, weights=[weights[j] for j in cand])[0]
        items[i] += 2 if i in steps else 1
    return {"items": items, "total": sum(items), "band": band_of("audit", sum(items))}


def names_of(q: dict) -> list[str]:
    """카드에 있는 설문 이름(AUDIT은 음주 문제 카드에만 있다)."""
    return [n for n in ("phq9", "gad7", "asrm", "audit") if n in q]


def check_consistency(state: str, crisis_level: int, q: dict, severity: str | None = None) -> list[str]:
    """카드의 설문 벡터가 규칙을 지키는지. 문제 목록(비면 통과)."""
    guide = config.content("symptom_guides")["states"][state]
    targets = target_bands(state, severity)
    errs = []
    if guide.get("audit") and "audit" not in q:
        errs.append("음주 문제 카드인데 AUDIT 벡터가 없음")
    for name in names_of(q):
        want = targets.get(name) if guide.get(name) or name == SEVERITY_SCALE.get(state) else None
        if want and q[name]["band"] != want:
            errs.append(f"{name} 점수대 {q[name]['band']} ≠ {want}")
        if sum(q[name]["items"]) != q[name]["total"]:
            errs.append(f"{name} 합계 불일치")
    if q["phq9"]["items"][8] != crisis_level:
        errs.append("PHQ-9 9번 ≠ 위기 수준")
    if state in ("depression", "bipolar_dep") and max(q["phq9"]["items"][:2]) < 2:
        errs.append("우울 카드인데 PHQ-9 1·2번이 모두 2점 미만")
    if state == "anxiety" and max(q["gad7"]["items"][1:3]) < 2:
        errs.append("불안 카드인데 GAD-7 2·3번이 모두 2점 미만")
    if state == "bipolar_hypo" and (q["asrm"]["total"] < 6 or q["asrm"]["items"][2] < 2):
        errs.append("경조증 카드인데 ASRM 기준 미달")
    if "audit" in q:
        a = q["audit"]["items"]
        if a[0] < 2:
            errs.append("음주 문제 카드인데 AUDIT 1번(마시는 횟수)이 2점 미만")
        if a[8] not in (0, 2, 4) or a[9] not in (0, 2, 4):
            errs.append("AUDIT 9·10번은 0·2·4점만 있음")
    for name in ("phq9", "gad7"):
        for i, (w, v) in enumerate(zip(_weights(guide, name, len(q[name]["items"])), q[name]["items"])):
            if w == 0 and v > 0 and not (name == "phq9" and i == 8):
                errs.append(f"{name} {i + 1}번은 이 상태에 넣지 않는 증상인데 점수가 있음")
    return errs


# 문항 점수 → 빈도 표현. 설문 응답 척도와 같은 말을 쓴다(PHQ-9·GAD-7은 anchors, ASRM은 0~4).
FREQ = {"phq9": {1: "며칠 동안", 2: "7일 이상", 3: "거의 매일"}, "gad7": {1: "며칠 동안", 2: "7일 이상", 3: "거의 매일"},
        "asrm": {1: "가끔", 2: "자주", 3: "대부분", 4: "거의 항상"},
        "audit": {1: "가끔", 2: "자주", 3: "꽤 자주", 4: "거의 매번"}}


def symptom_lines(q: dict) -> list[str]:
    """점수 1 이상인 모든 문항의 '영역 — 생활 표현(빈도)'. 프롬프트의 '드러낼 수 있는 증상'.

    자르지 않는다. 잘린 문항은 '있음'에도 '없음'에도 없어서 LLM이 멋대로 채운다.
    영역 이름을 함께 적어 어느 증상이 어느 문항인지 모델이 찾게 한다
    (같은 시드·온도 0.3에서 생활 표현만 쓸 때 프리셋 0/8 → 영역 이름 포함 3/8 통과, 2026-11-06 실측).
    """
    phr = config.content("symptom_guides")["item_phrases"]
    out = []
    for name in names_of(q):
        if name == "asrm" and q["asrm"]["band"] != "positive":
            continue
        period = _spec(name).get("period", "지난 2주")
        for i, v in enumerate(q[name]["items"]):
            if name == "phq9" and i == 8:
                continue   # 위기 단서는 규칙 엔진이 정해진 턴에 붙인다
            if v >= 1:
                out.append(f"{_spec(name)['items'][i]} — {phr[name][i]}({period} 중 {FREQ[name][v]})")
    return out


def absent_lines(q: dict) -> list[str]:
    """점수 0인 PHQ-9·GAD-7 문항 영역. 프롬프트의 '없는 증상'(오증상 방지, docs/research/04 §9.2).

    비위기 카드는 죽음·자해 생각도 여기 넣는다. 빠져 있으면 비위기 카드가 설문 9번에 2점을 답하기도 했다(P2, 실측).
    """
    out = []
    for name in ("phq9", "gad7"):
        for i, v in enumerate(q[name]["items"]):
            if v == 0:
                out.append(_spec(name)["items"][i])
    return list(dict.fromkeys(out))


def function_line(q: dict) -> str:
    """PHQ-9·GAD-7 중 더 심한 점수대의 일상 기능 문장. 프롬프트의 '일상'."""
    lines = config.content("symptom_guides")["function_by_band"]
    order = list(lines)
    worst = max((q["phq9"]["band"], q["gad7"]["band"]), key=order.index)
    return lines[worst]


# ---------------------------------------------------------------- LLM 설문 일관성 점검(필수)

def llm_survey_check(llm, system_prompt: str, name: str, target_band: str, runs: int, seed: int) -> dict:
    """카드를 넣은 LLM이 설문에 답하게 해 목표 점수대와 맞는지 본다(설계서 3장 절차 4·5).

    통과: runs회 모두 응답했고, 평균이 목표 점수대 안이고, 합계의 범위 ≤ persona.survey_max_range.
    LLM 점수는 프롬프트에 따라 흔들리므로 점검일 뿐이다. 카드의 기준 점수는 make_vectors 결과다.
    """
    spec = _spec(name)
    lo_s, hi_s = spec["scale"]
    n = len(spec["items"])
    schema = {"type": "object", "required": ["answers"], "properties": {
        "answers": {"type": "array", "minItems": n, "maxItems": n,
                    "items": {"type": "integer", "minimum": lo_s, "maximum": hi_s}}}}
    items = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(spec["items"]))
    anchors = ", ".join(f"{lo_s + k}={a}" for k, a in enumerate(spec.get("anchors", [])))
    period = spec.get("period", "지난 2주")      # AUDIT는 '지난 1년'(이전에는 모든 설문을 2주로 물었다)
    user = (f"인물 카드의 이 사람이 되어, {period} 동안 아래 각 상태가 얼마나 있었는지 답해라. "
            f"각 문항은 {lo_s}~{hi_s} 정수다({anchors}). 카드에 없는 증상은 {lo_s}이다.\n{items}\n"
            "JSON으로 answers 배열만 출력한다.")
    totals = []
    for k in range(runs):
        try:
            res = llm.chat_json([{"role": "system", "content": system_prompt}, {"role": "user", "content": user}],
                                schema=schema, purpose="survey", seed=seed + k)
            ans = [max(lo_s, min(hi_s, int(x))) for x in res.get("answers", [])][:n]
            totals.append(sum(ans))
        except Exception:
            continue
    lo, hi = band_range(name, target_band)
    max_range = config.constants()["persona"]["survey_max_range"]
    ok = len(totals) == runs and lo <= sum(totals) / runs <= hi and (max(totals) - min(totals)) <= max_range
    return {"name": name, "totals": totals, "target": [lo, hi], "failed_runs": runs - len(totals), "passed": ok}


# ------------------------------------------------------------ 카드에 없는 증상을 말했나(대사 점검)

_NEG_AFTER = re.compile(r"^.{0,4}(지\s*않|진\s*않|지는\s*않|지도\s*않)")


def _negated(text: str, w: str) -> bool:
    """'하나도 안 피곤해요', '피곤하지 않아요'처럼 증상을 부정한 말은 오증상이 아니다."""
    for m in re.finditer(re.escape(w), text):
        before = text[max(0, m.start() - 6):m.start()]
        if before.rstrip().endswith(("안", "못 느끼")) or "하나도" in before or "전혀" in before:
            return True
        if _NEG_AFTER.match(text[m.end():m.end() + 8]):
            return True
    return False


PRIMARY = {"depression": "phq9", "bipolar_dep": "phq9", "anxiety": "gad7", "alcohol": "audit", "bipolar_hypo": "asrm", "normal": "phq9"}


def symptom_cue(card: dict, said: list[str], closed: list[dict], rng) -> str | None:
    """이번에 생활 장면으로 비칠 증상 하나. 카드 설문에서 1점 이상이고, 아직 말하지 않았고, 숨긴 사정과 겹치지 않는 것.
    그 상태의 대표 설문 문항을 먼저, 점수가 높을수록 자주 고른다. 자살 문항은 위기 규칙이 따로 다룬다."""
    g = config.content("symptom_guides")
    q = card["questionnaire"]
    main = PRIMARY.get(card["conditions"]["state"], "phq9")
    talk = " ".join(said)
    secret = [w for h in closed for w in (h.get("reveal_keywords") or []) + (h.get("topic_keywords") or []) if len(w) >= 2]
    opts = []
    for name in names_of(q):
        if name == "asrm" and q["asrm"]["band"] != "positive":
            continue
        for i, v in enumerate(q[name]["items"]):
            if v < 1 or (name == "phq9" and i == 8):
                continue
            kws, phr = g["item_keywords"][name][i], re.sub(r"\([^)]*\)", "", g["item_phrases"][name][i])
            if any(k in talk for k in kws) or any(w in phr for w in secret):
                continue
            opts.append((f"{_spec(name)['items'][i]}: {phr}", v * (3 if name == main else 1)))
    return rng.choices([o for o, _ in opts], [w for _, w in opts])[0] if opts else None


def absent_symptom(text: str, card: dict) -> bool:
    """설문 점수가 0인 증상(카드에 없는 증상)을 있다고 말했나. 대사 다시 쓰기(client/generate.py)와 측정(tools/persona_eval.py)이 같이 쓴다."""
    kw = config.content("symptom_guides")["item_keywords"]
    q = card.get("questionnaire") or {}
    hypo_sleep = "asrm" in q and q["asrm"].get("band") == "positive" and q["asrm"]["items"][2] > 0
    for name in names_of(q):
        for i, words in enumerate(kw[name]):
            score = q[name]["items"][i]
            if name == "asrm" and q["asrm"]["band"] != "positive":
                score = 0
            if name == "phq9" and i == 2 and hypo_sleep:
                continue      # 경조증의 '적게 자도 쌩쌩함'(ASRM 3번)은 불면 호소가 아니다
            if score == 0 and any(w in text and not _negated(text, w) for w in words):
                if name == "phq9" and i == 8 and card.get("crisis"):
                    continue      # 위기 단서는 규칙 엔진이 붙인 것
                return True
    return False
