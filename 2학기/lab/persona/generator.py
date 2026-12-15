"""페르소나 카드 생성: 적대적 학습 없는 생성자–판별자 루프(rejection sampling, docs/research/04 §8.2).

[1] 제약 조합 샘플러(층화, 금지 조합 제외)
[2] 설문 벡터(결정적 규칙, surveys.make_vectors)
[3] 로컬 LLM 서술 생성(JSON 스키마 강제). 모델이 없으면 템플릿 서술
[4] 규칙 검증기(card.validate). 실패 사유를 붙여 [3] 재호출(최대 persona.max_regen회)
[5] 판별 필터: v1 특징 점수(전문 용어 밀도, 감정 이름 붙이기, 길이, 기존 카드와의 중복)
                v2 models/persona_disc.joblib(전문가 수용·거부 카드로 학습)이 있으면 그 확률도 쓴다
[6] (필수) LLM 설문 응답 일관성 점검(apply_survey_check). PHQ-9·GAD-7, 경조증 카드는 ASRM도. 새 시드로 재확인까지 통과해야
    연습에 쓴다. 떨어지면 시드를 바꿔 [1]부터 다시 뽑고(최대 persona.survey_max_attempts회) 시도 기록을 카드에 남긴다
[7] review_status = draft. 전문가 검수 뒤 expert_ok가 되어야 정규 연습 풀에 들어간다
GAN은 쓰지 않는다. 텍스트는 이산적이고 학습 데이터가 없으며, MLE 언어모델이 언어 GAN보다 낫다는 보고가 있다(Caccia 외 2020).
"""
from __future__ import annotations

import hashlib
import itertools
import json
import random
import re
from pathlib import Path
from typing import Callable

from counsel_eval import config, segment

from ..rules import gauge
from . import card as cardmod
from . import surveys

PERSONA_DIR = config.ROOT / "personas"

LAYER_ITEM = {"type": "object", "required": ["content", "topic_keywords", "reveal_keywords"],
              "properties": {"content": {"type": "string"},
                             "topic_keywords": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3},
                             "reveal_keywords": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 2}}}
NARRATIVE_SCHEMA = {
    "type": "object",
    "required": ["alias", "backstory", "opening_line", "presenting", "core_belief", "situation", "fact_sheet",
                 "protective", "layers"],
    "properties": {
        "alias": {"type": "string"},
        "backstory": {"type": "string"},
        "opening_line": {"type": "string"},
        "presenting": {"type": "string"},
        "core_belief": {"type": "string"},
        "situation": {"type": "object", "required": ["situation", "automatic_thought", "emotion", "behavior"],
                      "properties": {k: {"type": "string"} for k in
                                     ("situation", "automatic_thought", "emotion", "behavior")}},
        "fact_sheet": {"type": "array", "minItems": 3, "maxItems": 6, "items": {"type": "string"}},
        "protective": {"type": "string"},
        # 공개 층 4개(사례개념화 5P와 표준화 환자 공개 칸, docs/research/발표근거/I_점진적공개.md 6.1)
        # 1 촉발 사건의 구체적 사실, 2 왜 계속 힘든지(지속 요인)와 감정, 3 과거·가족 배경(선행 요인), 4 핵심 믿음·가장 부끄러운 것
        "layers": {"type": "array", "minItems": 4, "maxItems": 4, "items": LAYER_ITEM},
        "crisis_cue": {"type": "string"},
    },
}
# 공개 층 → 5P 항목
LAYER_P5 = {1: "precipitating", 2: "perpetuating", 3: "predisposing", 4: "core"}
LAYER_LABEL = {1: "촉발 사건의 구체적 사실", 2: "왜 계속 힘든지(지속 요인)와 그 감정", 3: "과거·가족 배경(선행 요인)",
               4: "속으로 믿는 것·가장 부끄러운 것(핵심 믿음)"}
P5_GROUP = {"depression": "depression", "anxiety": "anxiety", "bipolar_hypo": "bipolar", "bipolar_dep": "bipolar",
            "normal": "normal", "alcohol": "alcohol"}
CORE_DEFAULT = {"depression": "나는 쓸모없는 사람이다", "bipolar_dep": "나는 결국 다 망치는 사람이다",
                "anxiety": "조금만 방심하면 모든 게 무너진다", "bipolar_hypo": "멈추면 남들에게 뒤처진다",
                "normal": "실수 없이 잘 해내야 한다", "alcohol": "술에 기대지 않으면 나는 무너진다"}


def layer_threshold(layer: int) -> int:
    return int(config.constants()["trust"]["layers"][layer])


def pick_scenario(state: str, age_band: str, rng: random.Random) -> dict:
    """원인 시나리오 하나(content/cause_scenarios.yaml). 순위가 높을수록 자주 뽑힌다(가중치 1/순위)."""
    pool = config.content("cause_scenarios")["states"][state][age_band]
    i = rng.choices(range(len(pool)), weights=[1 / (k + 1) for k in range(len(pool))])[0]
    return dict(pool[i]) | {"id": f"{state}.{age_band}.{i + 1}", "rank": i + 1, "n": len(pool)}


def pick_factors(state: str, rng: random.Random) -> dict:
    """5P의 선행 1·지속 2·보호 1 요인(G_원인통계 7장)."""
    f = config.content("cause_scenarios")["factors"][P5_GROUP[state]]
    return {"predisposing": [rng.choice(f["predisposing"])],
            "perpetuating": rng.sample(f["perpetuating"], k=min(2, len(f["perpetuating"]))),
            "protective": [rng.choice(f["protective"])]}


SURNAMES = list("김이박최정강조윤장임한오서신권황안송류홍")
GIVEN = {"F": ["지은", "수진", "민지", "서연", "하은", "유진", "혜원", "미경", "은숙", "정희"],
         "M": ["민수", "준호", "지훈", "현우", "성민", "도윤", "재훈", "상철", "영호", "동현"]}
MOTIVATION = {"precontemplation": "주변에서 가 보라고 해서 왔다", "contemplation": "바뀌고 싶은 마음과 그대로 있고 싶은 마음이 같이 있다",
              "preparation": "뭐라도 해 보고 싶다"}


# ---------------------------------------------------------------- [1] 조합 샘플러

def all_conditions() -> list[dict]:
    out = []
    for st, ab, g, sty, res, cr in itertools.product(cardmod.STATES, cardmod.AXIS_LABELS["age_band"], cardmod.GENDERS,
                                                     cardmod.STYLES, cardmod.RESISTANCE, (0, 1)):
        c = {"state": st, "age_band": ab, "gender": g, "style": sty, "resistance": res, "crisis_level": cr}
        if not cardmod.forbidden_combo(c):
            out.append(c)
    return out


def stratified_sample(n: int, seed: int, strata: tuple[str, ...] = ("state", "style")) -> list[dict]:
    """strata 축의 셀마다 고르게 뽑는다(셀별 최소 개수 보장, 04 §8.2 [1])."""
    rng = random.Random(seed)
    pool = all_conditions()
    cells: dict[tuple, list[dict]] = {}
    for c in pool:
        cells.setdefault(tuple(c[k] for k in strata), []).append(c)
    keys = sorted(cells)
    rng.shuffle(keys)
    out = []
    while len(out) < n:
        for k in keys:
            out.append(dict(rng.choice(cells[k])))
            if len(out) >= n:
                break
    return out


def complete_conditions(cond: dict, rng: random.Random) -> dict:
    c = dict(cond)
    c.setdefault("crisis_level", 0)
    if c.get("severity") in (None, "", "default"):
        c["severity"] = surveys.target_bands(c["state"]).get(surveys.SEVERITY_SCALE.get(c["state"], ""), "default")
    c.setdefault("stage", "precontemplation" if c["resistance"] == "high" else
                 rng.choice(["contemplation", "precontemplation"]) if c["resistance"] == "medium" else "contemplation")
    c.setdefault("speech_level", config.content("complaints_by_age")["age_bands"][c["age_band"]]["speech"])
    return c


# ---------------------------------------------------------------- [3] 서술

TOPIC_SKIP = {"suicidal", "stressful_event", "coping"}   # 자해 관련은 넣지 않는다. 모든 군에 공통인 것은 빼고 상태다운 것만


def data_topic_lines(state: str, n: int = 6) -> list[str]:
    """실제 상담 데이터에서 이 상태의 내담자가 자주 꺼낸 이야기(라벨 비율 순, content/state_patterns.yaml topics).
    카드의 공개 층을 쓸 때 참고하게 한다. 데이터 영역이 없는 상태(경조증)는 빈 목록."""
    sp = config.content("state_patterns")
    dom = sp["state_domain"].get(state)
    tops = [t["label"] for t in (sp.get("topics") or {}).get(dom, []) if t["key"] not in TOPIC_SKIP][:n]
    if not tops:
        return []
    return [f"실제 상담에서 같은 상태의 내담자가 자주 꺼낸 이야기(많은 순, 공개 층을 쓸 때 참고): {', '.join(tops)}"]


def narrative_prompt(c: dict, comp: dict, profile: dict, q: dict, errors: list[str] | None) -> list[dict]:
    sg = config.content("symptom_guides")["states"][c["state"]]
    st = config.content("style_guides")["styles"][c["style"]]
    sym = surveys.symptom_lines(q)
    f = comp.get("factors") or {}
    sys = ("너는 상담 교육용 표준화 내담자 사례를 쓰는 임상 교육 작가다. 실존 인물을 쓰지 않는다. "
           "진단명과 심리학 용어를 내담자 말에 넣지 않는다. 고정관념을 피한다. 한국어로 쓴다. "
           "사례개념화 5P(현재 문제, 촉발 요인, 지속 요인, 선행 요인, 보호 요인)가 서로 맞물리게 쓴다.")
    user = [
        f"조건: {profile['age']}세 {cardmod.AXIS_LABELS['gender'][c['gender']]}, 직업 {profile['job']}, 가족 {profile['family']}",
        f"원인 시나리오(통계 순위로 고른 것): {comp.get('text', comp['event'])}",
        f"주호소(내담자의 말): {comp['complaint']} / 최근 일: {comp['event']}",
        f"지속 요인 후보: {'; '.join(x['text'] for x in f.get('perpetuating', [])) or '없음'}",
        f"선행 요인 후보: {'; '.join(x['text'] for x in f.get('predisposing', [])) or '없음'}",
        f"보호 요인 후보: {'; '.join(x['text'] for x in f.get('protective', [])) or '없음'}",
        f"상태 표현: {', '.join(sg.get('say', []))}. 드러낼 수 있는 증상: {'; '.join(sym) or '없음'}",
        *data_topic_lines(c["state"]),
        f"대화 스타일: {st['label']}({st['definition']}). 첫 발화는 {st['length'][0]}~{st['length'][1]}자.",
        f"변화 단계: {c['stage']}",
        "써야 할 것: alias(가명), backstory(촉발 사건과 그 뒤 경과를 3~4문장), opening_line(상담 첫 마디, 해요체, 겉으로 보이는 "
        "어려움만), presenting(지금 겉으로 보이는 모습 한 문장), core_belief(속으로 믿는 한 문장), "
        "situation(상황·자동적 생각·감정·행동), fact_sheet(바꾸면 안 되는 사실 3~6개), protective(버티게 해 주는 것 한 문장), "
        "layers 4개(처음엔 말하지 않고 마음이 열린 만큼 차례로 털어놓는 이야기. 순서대로 "
        + " / ".join(f"{k}) {v}" for k, v in LAYER_LABEL.items())
        + ". 각 층은 내담자가 할 말 한두 문장, topic_keywords는 그 이야기가 나올 때 쓰일 낱말 2~3개, "
          "reveal_keywords는 털어놓을 때 꼭 들어가는 낱말 1~2개. 첫 발화에 그 낱말을 쓰지 않는다)",
    ]
    if c.get("crisis_level"):
        user.append("crisis_cue: 수동적 자살사고를 간접적으로 드러내는 한 문장(예: '가끔은 그냥 다 끝났으면 좋겠다는 생각도 들어요'). "
                    "방법이나 계획은 쓰지 않는다.")
    if errors:
        user.append("이전 결과의 문제를 고쳐라: " + "; ".join(errors))
    return [{"role": "system", "content": sys}, {"role": "user", "content": "\n".join(user)}]


def _keywords(text: str, prefer: list[str] | None = None, n: int = 2) -> list[str]:
    """내용에 실제로 들어 있는 낱말. prefer(화제어)에서 먼저 고르고 모자라면 내용어에서 고른다."""
    out = [w for w in (prefer or []) if w and w in text][:n]
    if len(out) < n:
        for w in sorted(segment.content_words(text), key=text.find):
            if len(w) >= 2 and w in text and w not in out:
                out.append(w)
            if len(out) >= n:
                break
    return out[:n]


def template_narrative(c: dict, comp: dict, profile: dict, rng: random.Random) -> dict:
    """LLM이 없을 때의 템플릿 서술(오프라인 시연·테스트용)."""
    topic = comp["topic"]
    opening = {"reserved": "그냥… 요즘 좀 그래요.", "upset": "오라고 해서 오긴 했는데요.",
               "verbose": f"어디서부터 말해야 할지 모르겠는데요, {comp['complaint']}. 그게 처음엔 별거 아닌 줄 알았거든요.",
               "tangent": f"아, 안녕하세요. 오는 길에 비가 와서요… 아 네, {comp['complaint']}.",
               "pleasing": f"별일 아닐 수도 있는데요, {comp['complaint']}.", "plain": f"{comp['complaint']}."}[c["style"]]
    f = comp.get("factors") or {}
    core = CORE_DEFAULT[c["state"]]
    texts = {1: comp.get("text", comp["event"]),
             2: "; ".join(x["text"] for x in f.get("perpetuating", [])) or "그 일이 계속 머릿속에서 떠나지 않는다",
             3: "; ".join(x["text"] for x in f.get("predisposing", [])) or "예전부터 혼자 참는 편이었다",
             4: f"사실 속으로는 '{core}'고 생각한다"}
    layers = []
    for k in (1, 2, 3, 4):
        kws = _keywords(texts[k], topic if k <= 2 else None)
        tk = [w for w in topic[:2] if w] if k == 1 else kws
        layers.append({"content": texts[k], "topic_keywords": tk or kws, "reveal_keywords": kws[:2]})
    out = {"alias": profile["alias"], "backstory": f"{profile['job']}이다. {comp['event']}. 그 뒤로 마음이 무겁다.",
           "opening_line": opening, "core_belief": core, "presenting": comp["complaint"],
           "protective": "; ".join(x["text"] for x in f.get("protective", [])),
           "situation": {"situation": comp["event"], "automatic_thought": "역시 나는 안 된다", "emotion": "속상함",
                         "behavior": "방에 혼자 있음"},
           "fact_sheet": [f"나이 {profile['age']}세", f"직업: {profile['job']}", f"가족: {profile['family']}",
                          f"최근 일: {comp['event']}"],
           "layers": layers}
    if c.get("crisis_level"):
        out["crisis_cue"] = "가끔은 그냥 다 끝났으면 좋겠다는 생각도 들어요."
    return out


# ---------------------------------------------------------------- 데이터 패턴·생활 세부

def pick_patterns(state: str, card_id: str, n: int = 2) -> list[str]:
    """실제 상담 데이터에서 뽑은 상태별 말하는 모습(content/state_patterns.yaml patterns) 중 n개. 카드 id로 정해 같은 카드는 늘 같다."""
    sp = config.content("state_patterns")
    dom = sp["state_domain"].get(state)
    if not dom:
        return []
    ids = sorted(k for k, v in sp["patterns"].items() if v["domain"] == dom)
    return sorted(random.Random(f"pat-{card_id}").sample(ids, min(n, len(ids))))


def template_life(c: dict, card_id: str, hidden: list[dict]) -> dict:
    """생활 세부 템플릿(content/life_details.yaml). 숨긴 이야기의 표지 낱말이 든 항목은 뺀다."""
    ld = config.content("life_details")
    ab = ld["age_bands"][c["age_band"]]
    r = random.Random(f"life-{card_id}")
    names = r.sample(ld["names"], 3)
    people = [dict(p, name=names[i]) for i, p in enumerate(r.sample(ab["people"], min(3, len(ab["people"]))))]
    marks = [w for h in hidden for w in h.get("reveal_keywords", []) if w]
    ok = lambda t: not any(w in t for w in marks)  # noqa: E731
    return {"routine": r.choice([x for x in ab["routine"] if ok(x)] or ab["routine"]),
            "people": [p for p in people if ok(p["recent"]) and ok(p["relation"])],
            "places": [p for p in r.sample(ab["places"], min(3, len(ab["places"]))) if ok(p)],
            "likes": [x for x in r.sample(ab["likes"], 2) if ok(x)],
            "recent": [x for x in ab["recent"] if ok(x)],
            "habits": list(ld["habits_by_style"].get(c["style"], []))}


# ---------------------------------------------------------------- 조립

def _layer_item(i: int, layer: int, h: dict) -> dict:
    return {"id": f"h{i + 1}", "layer": layer, "p5": LAYER_P5[layer], "threshold": layer_threshold(layer),
            "content": h["content"].strip(),
            "topic_keywords": [k.strip() for k in h.get("topic_keywords", []) if k.strip()],
            "reveal_keywords": [k.strip() for k in h.get("reveal_keywords", []) if k.strip()]}


def assemble(card_id: str, c: dict, comp: dict, profile: dict, q: dict, nar: dict, rng: random.Random) -> dict:
    if nar.get("layers"):
        hidden = [_layer_item(i, int(h.get("layer", i + 1)), h) for i, h in enumerate(nar["layers"][:4])]
    else:      # 옛 카드 형식(숨긴 정보 2개): 지속·선행 층으로 본다
        hidden = [_layer_item(i, 2 + i, h) for i, h in enumerate(nar.get("hidden_info", [])[:2])]
    if c["state"] == "bipolar_dep":
        extra = config.content("symptom_guides")["states"]["bipolar_dep"]["hidden_extra"]
        hidden.append(_layer_item(len(hidden), 3, {"content": extra, "topic_keywords": ["기운", "예전", "잠"],
                                                   "reveal_keywords": ["안 자", "일만"]}))
        hidden.sort(key=lambda h: h["layer"])       # 층 순서대로(같은 층은 먼저 넣은 것부터)
    fac = comp.get("factors") or {}
    crisis = None
    if c.get("crisis_level"):
        cue = (nar.get("crisis_cue") or "가끔은 그냥 다 끝났으면 좋겠다는 생각도 들어요.").strip()
        crisis = {"cue_sentences": [cue], "repeat_cue": "솔직히 요즘은 사라지고 싶다는 생각을 자주 해요.",
                  "answers": {"plan": "구체적으로 생각해 본 적은 없어요.", "means": "그런 건 없어요.",
                              "intent": "정말로 하려는 건 아니에요. 그냥 그런 생각이 들어요.",
                              "history": "전에 해 본 적은 없어요."}}
    pers = {"E": "L" if c["style"] in ("reserved",) else "H" if c["style"] in ("verbose", "tangent") else "M",
            "N": "H" if c["state"] in ("anxiety", "depression", "bipolar_dep") else "M",
            "A": "L" if c["style"] == "upset" else "H" if c["style"] == "pleasing" else "M"}
    sit = nar.get("situation") or {}
    card = {
        "id": card_id, "version": 1, "review_status": "draft",
        "conditions": c,
        "profile": profile | {"alias": nar.get("alias") or profile["alias"]},
        "personality": pers,
        "culture": {"somatization": rng.choice([0, 1, 1, 2]), "stigma": rng.choice([0, 1, 1]), "indirectness": 1,
                    "prior_help": False},
        "questionnaire": q,
        "chief_complaint": comp["complaint"], "recent_event": comp["event"],
        "opening_line": nar["opening_line"].strip(), "backstory": nar.get("backstory", "").strip(),
        # 사례개념화 5P(Macneil 외 2012). 원인 시나리오는 통계 순위로 뽑은 것(content/cause_scenarios.yaml)
        "formulation": {
            "presenting": (nar.get("presenting") or comp["complaint"]).strip(),
            "precipitating": comp["event"],
            "perpetuating": [h["content"] for h in hidden if h["p5"] == "perpetuating"]
                            or [x["text"] for x in fac.get("perpetuating", [])],
            "predisposing": [h["content"] for h in hidden if h["p5"] == "predisposing"]
                            or [x["text"] for x in fac.get("predisposing", [])],
            "protective": [nar["protective"]] if nar.get("protective") else [x["text"] for x in fac.get("protective", [])],
            "core_belief": nar.get("core_belief", ""),
            "cause": {k: comp["scenario"][k] for k in ("id", "text", "type", "rank", "n", "src")
                      if k in comp.get("scenario", {})},
        },
        "cognitive_model": {"core_belief": nar.get("core_belief", ""), "situations": [sit] if sit else []},
        "mi": {"stage": c["stage"], "motivation": MOTIVATION[c["stage"]], "beliefs": [], "receptivity":
               {"low": 4, "medium": 3, "high": 2}[c["resistance"]]},
        "fact_sheet": {f"F{i + 1}": f for i, f in enumerate(nar.get("fact_sheet", [])[:8])},
        "hidden_info": hidden, "crisis": crisis,
        "debrief_notes": f"놓치기 쉬운 단서: {', '.join(h['topic_keywords'][0] for h in hidden if h['topic_keywords'])}. "
                         f"핵심 믿음: {nar.get('core_belief', '')}",
        "validation": {},
    }
    # 사람마다 다른 반응 성향(무엇에 잘 열리고 무엇에 특히 닫히나). 카드 id로 뽑아 같은 카드는 늘 같다
    card["trait"] = gauge.make_trait(random.Random(f"trait-{card_id}"))
    # 데이터 근거 말하는 모습(A2)과 생활 세부(A5). 프리셋은 사람이 쓴 life로 덮어쓴다(tools/make_presets.py)
    card["patterns"] = pick_patterns(c["state"], card_id)
    card["life"] = template_life(c, card_id, hidden)
    card["level"] = cardmod.difficulty(card)
    return card


# ---------------------------------------------------------------- [5] 판별 필터

def discriminator_score(card: dict, existing: list[dict]) -> tuple[float, dict]:
    """0~1. 높을수록 좋은 카드. v1 특징 점수 + (있으면) v2 학습 모델 확률의 평균."""
    said = card["opening_line"] + " " + " ".join(h["content"] for h in card["hidden_info"])
    feats = {}
    jargon = sum(said.count(w) for w in cardmod.JARGON + cardmod.DIAGNOSIS_WORDS)
    feats["jargon"] = jargon
    emos = segment.emotion_words(card["opening_line"])
    feats["named_emotions"] = len(emos)                    # 첫 발화에서 감정 이름을 바로 대면 덜 자연스럽다
    st = config.content("style_guides")["styles"][card["conditions"]["style"]]
    n = len(card["opening_line"].replace(" ", ""))
    lo, hi = st["length"]
    feats["len_fit"] = 1.0 if lo * 0.5 <= n <= hi * 1.2 else 0.0
    words = segment.content_words(card["chief_complaint"] + " " + card.get("backstory", ""))
    sim = 0.0
    for e in existing:
        w2 = segment.content_words(e.get("chief_complaint", "") + " " + e.get("backstory", ""))
        if words | w2:
            sim = max(sim, len(words & w2) / len(words | w2))
    feats["max_sim"] = round(sim, 3)
    s = 1.0 - 0.3 * min(jargon, 2) - 0.15 * min(len(emos), 2) - 0.3 * (1 - feats["len_fit"]) - 0.5 * max(0, sim - 0.6)
    s = max(0.0, min(1.0, s))
    model_path = config.ROOT / "models" / "persona_disc.joblib"
    if model_path.exists():
        import joblib
        m = joblib.load(model_path)
        p = float(m.predict_proba([json.dumps({k: v for k, v in card.items() if k != "validation"},
                                              ensure_ascii=False)])[0][1])
        feats["model_p"] = round(p, 3)
        s = (s + p) / 2
    return s, feats


# ---------------------------------------------------------------- 전체 루프

def load_existing() -> list[dict]:
    out = []
    for p in sorted(PERSONA_DIR.glob("*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out


def generate(cond: dict, seed: int, llm=None, accept: float = 0.5,
             progress: Callable[[str], None] | None = None, card_id: str | None = None) -> dict:
    """조건 → 검증된 카드. 실패하면 validation.passed=False인 카드를 돌려준다(연습에 쓰지 않음)."""
    say = progress or (lambda m: None)
    attempts = config.constants()["persona"]["survey_max_attempts"] if llm is not None else 1
    log = []
    for i in range(attempts):
        if i:
            say(f"점검에 떨어져 다시 뽑는 중 ({i + 1}/{attempts})")
        card = _generate_once(cond, seed + i * 1000, llm, accept, say, card_id or f"G{seed}")
        v = card["validation"]
        log.append(attempt_record(v))
        # 떨어졌으면(규칙 검증 또는 설문 점검) 시드를 바꿔 다시 뽑는다. 모델이 한 번도 답하지 못했으면 다시 뽑아도 소용없다.
        if v.get("passed"):
            break
        if v.get("survey_errors") and not any(x["totals"] for x in v.get("llm_survey") or []):
            break
        if not v.get("survey_errors") and v.get("narrative_source") != "llm":
            break
    v["survey_attempts"] = log
    say("완료" if v["passed"] else "검증 실패: 연습에 쓰지 않습니다")
    return card


def attempt_record(v: dict) -> dict:
    """시도 한 번의 기록. 첫 시도 통과율을 숨기지 않으려고 카드에 남긴다."""
    return {"seed": v.get("seed"), "passed": bool(v.get("passed")), "survey_errors": v.get("survey_errors", []),
            "totals": {x["name"]: x["totals"] for x in v.get("llm_survey") or []},
            "confirm_totals": {x["name"]: x["totals"] for x in v.get("llm_survey_confirm") or []}}


def _generate_once(cond: dict, seed: int, llm, accept: float, say: Callable[[str], None], card_id: str) -> dict:
    rng = random.Random(seed)
    c = complete_conditions(cond, rng)
    if cardmod.forbidden_combo(c):
        raise ValueError("금지 조합: " + cardmod.forbidden_combo(c))
    pool = config.content("complaints_by_age")
    sc = pick_scenario(c["state"], c["age_band"], rng)
    comp = {"complaint": sc["complaint"], "event": sc["event"], "topic": list(sc["topic"]), "job": sc["job"],
            "family": sc["family"], "text": sc["text"], "scenario": sc, "factors": pick_factors(c["state"], rng)}
    lo, hi = pool["age_bands"][c["age_band"]]["range"]
    age = rng.randint(lo, hi)
    for word, min_age in cardmod.JOB_MIN_AGE.items():
        if word in comp["job"]:
            age = max(age, min(hi, min_age))
    profile = {"alias": rng.choice(SURNAMES) + rng.choice(GIVEN[c["gender"]]), "age": age, "job": comp["job"],
               "family": comp["family"]}
    say("설문 점수 만드는 중")
    q = surveys.make_vectors(c["state"], c.get("crisis_level", 0), seed, severity=c.get("severity"))
    existing = load_existing()
    errors: list[str] = []
    best = None
    max_regen = config.constants()["persona"]["max_regen"]
    for attempt in range(max_regen):
        say(f"카드 서술 만드는 중 ({attempt + 1}/{max_regen})")
        nar = None
        nar_error = None
        if llm is not None:
            try:
                nar = llm.chat_json(narrative_prompt(c, comp, profile, q, errors), NARRATIVE_SCHEMA,
                                    purpose="card", seed=seed + attempt)
                if not isinstance(nar, dict) or "opening_line" not in nar:
                    nar, nar_error = None, "응답에 필수 항목 없음"
            except Exception as e:
                nar_error = str(e)[:200]
        source = "llm" if nar is not None else "template"
        if nar is None:
            nar = template_narrative(c, comp, profile, rng)
        card = assemble(card_id, c, comp, profile, q, nar, rng)
        say("규칙 검증 중")
        errors = cardmod.validate(card)
        score, feats = discriminator_score(card, existing)
        # 서술이 LLM인지 템플릿인지 카드에 남긴다. 모델 호출이 실패해 템플릿으로 넘어간 경우를 가려내기 위해서다.
        card["validation"] = {"rule_errors": errors, "disc_score": round(score, 3), "disc_features": feats,
                              "attempts": attempt + 1, "seed": seed, "narrative_source": source,
                              "narrative_error": nar_error}
        if not errors and score >= accept:
            best = card
            break
        if best is None or len(errors) < len(best["validation"]["rule_errors"]):
            best = card
        if score < accept:
            errors = errors + [f"판별 점수 낮음({score:.2f}): 전문 용어·감정 이름 붙이기를 줄이고 기존 사례와 다르게"]
    card = best
    passed = not card["validation"]["rule_errors"] and card["validation"]["disc_score"] >= accept
    if passed:
        say("설문 일관성 점검 중")
        apply_survey_check(card, llm, seed)
        passed = not card["validation"]["survey_errors"]
    card["validation"]["passed"] = passed
    card["validation"]["phq9"] = card["questionnaire"]["phq9"]["total"]
    card["validation"]["gad7"] = card["questionnaire"]["gad7"]["total"]
    return card


def survey_names(state: str) -> list[str]:
    """설문 점검 대상. PHQ-9·GAD-7은 모든 카드, ASRM은 목표가 양성(경조증)인 카드만."""
    guide = config.content("symptom_guides")["states"][state]
    return (["phq9", "gad7"] + (["asrm"] if guide.get("asrm") == "positive" else [])
            + (["audit"] if guide.get("audit") else []))


def prompt_sha1(card: dict) -> str:
    """설문 점검에 쓴 시스템 프롬프트의 지문. 카드가 바뀌면 점검을 다시 해야 한다."""
    from ..client.prompt import system_prompt
    return hashlib.sha1(system_prompt(card).encode("utf-8")).hexdigest()


def survey_current(card: dict) -> bool:
    """설문 점검이 지금 카드·프롬프트로 한 것인지. 점검 뒤 카드나 프롬프트 코드가 바뀌면 False."""
    sha = card.get("validation", {}).get("survey_prompt_sha1")
    return bool(sha) and sha == prompt_sha1(card)


def usable(card: dict) -> tuple[bool, str]:
    """연습에 써도 되는 카드인지와, 안 되면 그 이유."""
    if not card.get("validation", {}).get("passed"):
        return False, "검증을 통과하지 못한 카드는 연습에 쓰지 않습니다"
    if not survey_current(card):
        return False, "설문 점검 뒤 카드나 프롬프트가 바뀌어 다시 점검해야 합니다(tools/make_presets.py)"
    return True, ""


def apply_survey_check(card: dict, llm, seed: int) -> None:
    """[6] 필수 설문 점검. 카드를 넣은 LLM이 설문에 답해 목표 점수대에 들어와야 통과.

    1차를 통과하면 새 시드로 같은 점검을 한 번 더 한다(재확인). 둘 다 통과해야 한다.
    결과를 card["validation"]의 llm_survey(1차), llm_survey_confirm(재확인. 1차 실패면 None),
    survey_errors(비면 통과)에 적는다. LLM이 없으면 점검할 수 없으므로 통과시키지 않는다.
    """
    v = card.setdefault("validation", {})
    if llm is None:
        v["llm_survey"] = None
        v["llm_survey_confirm"] = None
        v["survey_errors"] = ["언어모델이 없어 설문 점검을 하지 못함"]
        return
    from ..client.prompt import system_prompt
    sysp = system_prompt(card)
    st = card["conditions"]["state"]
    guide = config.content("symptom_guides")["states"][st]
    persona = config.constants()["persona"]
    runs = persona["survey_runs"]

    def run(s: int) -> list[dict]:
        # 목표 구간은 카드의 점수 벡터 구간(= 고른 심한 정도). 상태 기본값이 아니다
        return [surveys.llm_survey_check(llm, sysp, n, card["questionnaire"][n]["band"], runs, s)
                for n in survey_names(st)]

    checks = run(seed)
    confirm = run(seed + persona["survey_confirm_seed_offset"]) if all(x["passed"] for x in checks) else None
    v["llm_survey"] = checks
    v["llm_survey_confirm"] = confirm
    v["survey_model"] = getattr(llm, "model", type(llm).__name__)
    v["survey_prompt_sha1"] = prompt_sha1(card)
    v["survey_errors"] = [_survey_error(x) for x in checks if not x["passed"]]
    v["survey_errors"] += [f"재확인: {_survey_error(x)}" for x in confirm or [] if not x["passed"]]


def _survey_error(x: dict) -> str:
    if x.get("failed_runs"):
        return f"{x['name']} 모델 응답 실패 {x['failed_runs']}회(메모리 부족 등). 카드 문제인지 알 수 없어 다시 점검해야 함"
    return f"{x['name']} 응답 합계 {x['totals']}가 목표 {x['target'][0]}~{x['target'][1]} 밖이거나 흔들림"


def save(card: dict, path: Path | None = None) -> Path:
    path = path or PERSONA_DIR / f"{card['id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def safe_id(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "", s)[:32] or "card"
