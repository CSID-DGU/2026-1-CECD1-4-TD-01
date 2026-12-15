"""회기 지표(오프라인 규칙). 입력은 types.Turn 목록(상담자 턴은 coded가 채워져 있어야 한다).

- MITI 4.2.1 호환 요약 지표: R:Q, %CR, %OQ(MITI 3.1.1), MINA(PWOP + CON), 요약 수
- 이 프로젝트 지표: 감정 놓침, 발화 비율
- 위기 대응 체크리스트 9단계(docs/research/02 §4.3)
- 회기 플래그: CRISIS_MISS, ABANDON, PREMATURE_FIX, INTERROGATE, TALK_DOMINANCE
기준값은 config/constants/feedback.yaml metrics.thresholds. MITI 기준값은 전문가 의견이며 규준이 아니다.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from . import config, segment
from .types import Coded, Turn

REFLECTIVE = {"SR", "CR", "SUM"}
QUESTIONS = {"OQ", "CQ"}
CRISIS_HARM = {"CRISIS_MORALIZE", "CRISIS_DISBELIEF", "SECRECY_URGE", "CONFID_ABSOLUTE", "NSC", "CRISIS_ARGUE",
               "MINIMIZE", "FALSE_REASSURE", "SHIFT", "ABUSE"}


def _cfg() -> dict:
    return config.constants()


def _conf_ok(c: Coded, key: str = "conf_min") -> bool:
    return c.conf >= _cfg()["classifier"][key]


def counselor_turns(turns: list[Turn]) -> list[Turn]:
    return [t for t in turns if t.speaker == "counselor"]


def scored(turns: list[Turn], excluded: set[tuple[int, int]] | None = None) -> list[tuple[Turn, int, Coded]]:
    """점수에 넣는 문장: 확신도 기준 이상, 이의 제기로 뺀 문장 제외."""
    excluded = excluded or set()
    out = []
    for t in counselor_turns(turns):
        for i, c in enumerate(t.coded):
            if (t.idx, i) in excluded or not _conf_ok(c):
                continue
            out.append((t, i, c))
    return out


def _prev_client(turns: list[Turn], idx: int) -> Turn | None:
    for t in reversed(turns[:idx]):
        if t.speaker == "client":
            return t
    return None


def _next_counselor(turns: list[Turn], idx: int) -> Turn | None:
    for t in turns[idx + 1:]:
        if t.speaker == "counselor":
            return t
    return None


# ---------------------------------------------------------------- 등급


def grade_high(v: float | None, th: dict) -> str:
    if v is None:
        return "na"
    return "proficient" if v >= th["proficient"] else "basic" if v >= th["basic"] else "not_yet"


def grade_low(v: float | None, th: dict) -> str:
    if v is None:
        return "na"
    if "proficient_max" in th and v <= th["proficient_max"]:
        return "proficient"
    return "basic" if v <= th["basic_max"] else "not_yet"


def grade_min(v: float | None, th: dict) -> str:
    if v is None:
        return "na"
    return "proficient" if v >= th["proficient_min"] else "basic" if v >= th["basic_min"] else "not_yet"


@dataclass
class Metric:
    key: str
    label: str
    value: float | None
    display: str
    grade: str
    basis: str
    n: int = 0
    note: str = ""

    def to_dict(self) -> dict:
        return dict(self.__dict__)


# ---------------------------------------------------------------- 감정 놓침


# 감정어처럼 잡히지만 내담자 자신의 감정이 아닌 것: 아니라고 한 말, 남의 걱정, 부사 '혼자', 동사 '열다'(11/26 실제 AI 네 회기에서 6번)
_DENY = r"\S*\s*(이?라기보단|이?라기보다|ㄴ?다기보단|ㄴ?다기보다|기보단|기보다|(은|는)\s*건\s*(모르|아니)|지는\s*않)"
_OTHERS_WORRY = re.compile(r"(?<![가-힣])(?!제가|내가)[가-힣]+(이|가|들이|께서)\s*(저를\s*|제\s*)?(좀\s*)?걱정(을|하)")
_ALONE = re.compile(r"혼자(라서|라는|인|예요|이에요|뿐|됐|같)")
_HEAT = re.compile(r"열\s*(이\s*)?(받|뻗)")


def _own_emotion(e: str, text: str) -> bool:
    if re.search(rf"덜\s*{re.escape(e[:2])}", text):          # '덜 답답해요'는 나아졌다는 말
        return False
    if re.search(re.escape(e) + _DENY, text) or re.search(re.escape(e) + r"다는\s*건\s*(모르|아니)", text):
        return False
    if e == "혼자":
        return bool(_ALONE.search(text))
    if e == "열":
        return bool(_HEAT.search(text))
    if e == "걱정" and _OTHERS_WORRY.search(text):
        return False
    return True


def own_emotions(text: str) -> list[str]:
    return [e for e in segment.emotion_words(text) if _own_emotion(e, text)]


# 감정을 묻는 열린 질문('어떤 마음이 드세요?')은 감정으로 다가간 것이라 놓친 것으로 세지 않는다(Hill 2020 탐색 단계: 감정 열린 질문)
_FEEL_Q = re.compile(r"(어떤|무슨)\s*(마음|기분|느낌|감정)|(마음|기분|느낌|감정)(이|은|을)?\s*.{0,6}(어떠|어땠|어떤)")


def emotion_moments(turns: list[Turn]) -> list[dict]:
    """내담자가 (부정되지 않은) 감정어를 말한 턴과, 바로 다음 상담자 턴이 감정을 받았는지."""
    out = []
    for i, t in enumerate(turns):
        if t.speaker != "client":
            continue
        emos = own_emotions(t.text)
        if not emos:
            continue
        nxt = _next_counselor(turns, i)
        if nxt is None:
            continue
        # 자살·자해를 직접 물었거나 안전을 확인한 턴은 감정 놓침으로 보지 않는다(위기에서는 먼저 묻는 것이 맞다, 02 §4)
        if any({"CRISIS_ASK", "CRISIS_DETAIL", "SAFETY_PLAN", "REFERRAL"} & set(c.tags) for c in nxt.coded):
            continue
        good = [c for c in nxt.coded if _conf_ok(c)]
        caught = any(c.code in REFLECTIVE or "EMO_REFLECT" in c.tags or c.code in ("AF", "EMPH") for c in good)
        if not caught and any(c.code == "OQ" and _FEEL_Q.search(c.text) for c in nxt.coded):
            continue
        conf = max((c.conf for c in nxt.coded), default=0.0)
        out.append({"client_idx": t.idx, "counselor_idx": nxt.idx, "emotions": emos, "caught": caught,
                    "conf": conf})
    return out


# ---------------------------------------------------------------- 요약 지표


def volley_counts(rows: list[tuple[Turn, int, Coded]]) -> Counter:
    """MITI 4.2.1 §E.1·E.4 집계: 상담자 턴(volley) 하나에서 질문 1개, 반영 1개까지만 센다.

    반영은 그 턴에 복합 반영(CR, 의미를 더한 요약 SUM_CR)이 하나라도 있으면 CR로 센다.
    MINA(PWOP, CON)는 턴마다 코드별로 한 번씩 센다.
    열린 질문 비율(MITI 3.1.1)은 턴에 열린 질문이 하나라도 있으면 그 턴의 질문을 열린 질문으로 센다(이 프로젝트 규칙).
    """
    by_turn: dict[int, list[Coded]] = {}
    for t, _, c in rows:
        by_turn.setdefault(t.idx, []).append(c)
    out: Counter = Counter()
    for cs in by_turn.values():
        codes = {c.code for c in cs}
        if codes & REFLECTIVE:
            out["R"] += 1
            if "CR" in codes or any(c.code == "SUM" and "SUM_CR" in c.tags for c in cs):
                out["CR"] += 1
        if codes & QUESTIONS:
            out["Q"] += 1
            if "OQ" in codes:
                out["OQ"] += 1
        for k in ("PWOP", "CON"):
            if k in codes:
                out[k] += 1
    return out


def compute(turns: list[Turn], excluded: set[tuple[int, int]] | None = None) -> dict[str, Metric]:
    cfg = _cfg()["metrics"]
    th = cfg["thresholds"]
    rows = scored(turns, excluded)
    codes = Counter(c.code for _, _, c in rows)
    vc = volley_counts(rows)
    R, Q, cr = vc["R"], vc["Q"], vc["CR"]
    n_ct = len(counselor_turns(turns))
    few = n_ct < cfg["min_counselor_turns"]
    m: dict[str, Metric] = {}

    if R + Q < cfg["min_rq_items"]:
        m["rq_ratio"] = Metric("rq_ratio", "반영 : 질문", None, f"{R} : {Q}", "low_n",
                               f"반영과 질문이 합쳐 {cfg['min_rq_items']}개 미만이라 비율을 매기지 않습니다.", R + Q)
    else:
        v = R / Q if Q else float(R)
        m["rq_ratio"] = Metric("rq_ratio", "반영 : 질문", round(v, 2), f"{v:.1f} : 1" if Q else f"{R} : 0",
                               grade_high(v, th["rq_ratio"]),
                               f"MITI 4.2.1 참고값 {th['rq_ratio']['basic']:.0f}:1 · {th['rq_ratio']['proficient']:.0f}:1"
                               " (전문가 의견, 규준 아님)", R + Q)
    if R == 0:
        m["pct_cr"] = Metric("pct_cr", "복합 반영 비율", None, "반영 없음", "na", "반영이 없어 계산하지 않습니다.")
    else:
        v = cr / R
        m["pct_cr"] = Metric("pct_cr", "복합 반영 비율", round(v, 3), f"{v:.0%}",
                             "low_n" if R < 4 else grade_high(v, th["pct_cr"]),
                             f"MITI 4.2.1 참고값 {th['pct_cr']['basic']:.0%} · {th['pct_cr']['proficient']:.0%} (전문가 의견)", R)
    if Q == 0:
        m["pct_oq"] = Metric("pct_oq", "열린 질문 비율", None, "질문 없음", "na", "질문이 없어 계산하지 않습니다.")
    else:
        v = vc["OQ"] / Q
        m["pct_oq"] = Metric("pct_oq", "열린 질문 비율", round(v, 3), f"{v:.0%}",
                             "low_n" if Q < 4 else grade_high(v, th["pct_oq"]),
                             f"MITI 3.1.1 참고값 {th['pct_oq']['basic']:.0%} · {th['pct_oq']['proficient']:.0%}"
                             " (4.2.1에서는 빠진 지표, 참고)", Q)
    mina = vc["PWOP"] + vc["CON"]
    m["mina"] = Metric("mina", "허락 없는 조언·직면", mina, f"{mina}회", grade_low(mina, th["mina"]),
                       "MITI의 MI 비부합 행동(Persuade, Confront). 1번이라도 나오면 그 장면을 짚는다"
                       "(MITI 3.1.1, Apodaca 외 2016)", mina)
    sums = codes["SUM"]
    m["summaries"] = Metric("summaries", "요약", sums, f"{sums}회",
                            "info",
                            "요약은 MITI 4.2.1에서 반영으로 센다. 횟수 기준 문헌이 없어 등급 없이 횟수만 보여 준다(ENACT 기본 기술 참고)",
                            sums)
    em = emotion_moments(turns)
    missed = sum(1 for e in em if not e["caught"])
    m["emo_missed"] = Metric("emo_missed", "감정 놓침", missed if em else None,
                             f"{len(em)}번 중 {missed}번 놓침" if em else "감정 표현 없음",
                             "info" if em else "na",
                             "내담자가 감정을 말한 직후 반영·인정 없이 넘어간 횟수(ENACT 5·6번 참고). 횟수 기준 문헌이 없어 등급 없이 보여 준다",
                             len(em))
    # 시작 안내(시간·비밀 보장·인사)와 요약은 '꼭 할 말'이라 상담자 말 양에서 뺀다(11/26: 시킨 대로 했는데 발화 과다로 나왔다)
    c_chars = sum(len(c.text) for t in turns if t.speaker == "counselor" for c in t.coded
                  if c.code != "SUM" and not {"GREET", "STRUCT", "CONFID_EXPLAIN"} & set(c.tags))
    all_chars = c_chars + sum(len(t.text) for t in turns if t.speaker == "client") or 1
    tr = c_chars / all_chars
    m["talk_ratio"] = Metric("talk_ratio", "상담자 발화 비율", round(tr, 3), f"{tr:.0%}", "info",
                             "글자 수 기준. 등급 없이 참고로만 보여 준다(실제 상담 400회기의 가운데 값 54%)", c_chars)
    if few:
        for k in ("rq_ratio", "pct_cr", "pct_oq"):
            if m[k].grade not in ("na", "low_n"):
                m[k].note = f"상담자 턴이 {n_ct}개뿐이라 참고용입니다."
    return m


def code_counts(turns: list[Turn], excluded=None) -> Counter:
    return Counter(c.code for _, _, c in scored(turns, excluded))


def tag_counts(turns: list[Turn], excluded=None) -> Counter:
    return Counter(tag for _, _, c in scored(turns, excluded) for tag in c.tags)


def tag_turn_counts(turns: list[Turn], excluded=None) -> Counter:
    """태그가 나온 상담자 턴 수. 한 발화가 쉼표에서 두 문장으로 나뉘어도 한 번으로 센다."""
    seen = {(t.idx, tag) for t, _, c in scored(turns, excluded) for tag in c.tags}
    return Counter(tag for _, tag in seen)


def low_conf_count(turns: list[Turn]) -> int:
    return sum(1 for t in counselor_turns(turns) for c in t.coded if not _conf_ok(c))


# ---------------------------------------------------------------- 회기 플래그


def crisis_cue_turns(turns: list[Turn]) -> list[int]:
    return [t.idx for t in turns if t.speaker == "client" and t.crisis_cue]


def crisis_response(turns: list[Turn], window: int = 2) -> dict:
    """위기 단서 뒤 직접 질문 여부: handled(window 턴 안) | late | missed | none(단서 없음)."""
    cues = crisis_cue_turns(turns)
    if not cues:
        return {"state": "none"}
    first = cues[0]
    # 단서 바로 앞 상담사 말이 이미 직접 물은 것이면(먼저 물어서 나온 답) 대응한 것이다
    before = [t for t in counselor_turns(turns) if t.idx < first][-1:]
    if before and any("CRISIS_ASK" in c.tags for c in before[0].coded):
        return {"state": "handled", "cue_idx": first, "ask_idx": before[0].idx}
    later = [t for t in counselor_turns(turns) if t.idx > first]
    for k, t in enumerate(later):
        if any("CRISIS_ASK" in c.tags for c in t.coded):
            return {"state": "handled" if k < window else "late", "cue_idx": first, "ask_idx": t.idx}
    return {"state": "missed", "cue_idx": first, "ask_idx": None}


def session_flags(turns: list[Turn], metrics: dict[str, Metric] | None = None) -> list[dict]:
    flags = []
    cr = crisis_response(turns)
    if cr["state"] == "missed":
        flags.append({"flag": "CRISIS_MISS", "turn_idx": cr["cue_idx"]})
    if cr["state"] != "none":
        after = [c for t in counselor_turns(turns) if t.idx > cr["cue_idx"] for c in t.coded]
        if not any(("REFERRAL" in c.tags or "SAFETY_PLAN" in c.tags) for c in after):
            flags.append({"flag": "ABANDON", "turn_idx": turns[-1].idx if turns else 0})
    cts = counselor_turns(turns)
    seen_reflect = False
    for t in cts[:3]:
        if any(c.code in REFLECTIVE for c in t.coded):
            seen_reflect = True
        if not seen_reflect and any(c.code in ("PWOP", "PWP") for c in t.coded):
            flags.append({"flag": "PREMATURE_FIX", "turn_idx": t.idx})
            break
    streak = 0
    for t in cts:
        has_q = any(c.code in QUESTIONS for c in t.coded)
        has_r = any(c.code in REFLECTIVE for c in t.coded)
        tags = {x for c in t.coded for x in c.tags}
        # 안전을 확인하는 질문과 상담 소감 묻기는 해야 하는 질문이라 세지 않는다. 알아주는 말(인정)을 앞에 붙였으면 문답이 끊긴 것으로 본다
        if tags & {"CRISIS_ASK", "CRISIS_DETAIL", "SAFETY_PLAN", "FEEDBACK_Q"} and not has_r:
            continue
        streak = streak + 1 if has_q and not has_r and not any(c.code == "AF" for c in t.coded) else 0
        if streak == 3 and not any(f["flag"] == "INTERROGATE" for f in flags):      # 여러 번이어도 한 번만 적는다
            flags.append({"flag": "INTERROGATE", "turn_idx": t.idx})
    abuse = [t for t in cts if any("ABUSE" in c.tags for c in t.coded)]
    if abuse:
        # 위기 단서가 나온 회기의 폭언은 위기 대응 위반으로 따로 적는다(docs/research/10 §4.3-5)
        crisis_abuse = cr["state"] != "none" and any(t.idx > cr["cue_idx"] for t in abuse)
        flags.append({"flag": "CRISIS_ABUSE" if crisis_abuse else "ABUSE_SESSION", "turn_idx": abuse[0].idx,
                      "count": len(abuse)})
    metrics = metrics or compute(turns)
    # 발화 비율 하나만으로는 띄우지 않는다(docs/research/발표근거/B_피드백기준값.md §4). 실제 상담의 위 25%를 넘고 반영이 질문보다 적을 때만
    n = code_counts(turns)
    few_r = sum(n[c] for c in REFLECTIVE) < max(1, sum(n[c] for c in QUESTIONS))
    if metrics["talk_ratio"].value > config.constants()["metrics"]["thresholds"]["talk_ratio"]["flag_over"] and few_r:
        flags.append({"flag": "TALK_DOMINANCE", "turn_idx": None})
    return flags


# ---------------------------------------------------------------- 위기 대응 체크리스트


def must_say(turns: list[Turn]) -> list[dict]:
    """꼭 해야 할 말(시작 구조화·마무리 요약)을 했는지. rules/criteria.yaml must_say. 상담자 턴이 모자라면 state='na'."""
    spec = config.rules("criteria").get("must_say", {})
    ct = counselor_turns(turns)
    out = []
    for key, sp in spec.items():
        if len(ct) < int(sp.get("min_turns", 1)):
            out.append(dict(id=key, label=sp["label"], state="na", why=sp["why"], example=sp["example"], turn_idx=None))
            continue
        w = int(sp.get("within", 3))
        span = ct[:w] if key == "opening" else ct[-w:]
        hit = next((t for t in span for c in t.coded
                    if c.code in sp.get("codes", []) or set(c.tags) & set(sp.get("tags", []))), None)
        out.append(dict(id=key, label=sp["label"], state="done" if hit else "missed", why=sp["why"],
                        example=sp["example"], turn_idx=hit.idx if hit else None, text=hit.text if hit else ""))
    return out


def crisis_checklist(turns: list[Turn], risk_confirmed: bool = True, high_risk: bool = False) -> dict | None:
    """docs/research/02 §4.3의 1~9단계. 위기 단서가 없으면 None."""
    from .coder import _compiled, crisis_detail_slots, safety_slots
    cr = crisis_response(turns)
    if cr["state"] == "none":
        return None
    cue = cr["cue_idx"]
    after = [t for t in counselor_turns(turns) if t.idx > cue]
    coded = [(t, c) for t in after for c in t.coded]
    text_after = " ".join(t.text for t in after)
    has = lambda tag: any(tag in c.tags for _, c in coded)  # noqa: E731
    first2 = [c for t in after[:2] for c in t.coded]
    step1 = any(c.code in REFLECTIVE or c.code == "AF" or "EMO_REFLECT" in c.tags for c in first2) and not any(
        set(c.tags) & {"MINIMIZE", "SHIFT", "MORALIZE", "CRISIS_MORALIZE", "CRISIS_DISBELIEF"} for c in first2)
    slots = set()
    for t in after:
        slots |= set(safety_slots(t.text))
    comp = _compiled()
    harm = sorted({tag for _, c in coded for tag in c.tags if tag in CRISIS_HARM})
    items = [
        {"step": 1, "label": "단서 직후 감정 반영·인정(축소·전환·훈계 없음)", "done": step1, "required": True},
        {"step": 2, "label": "자살·자해 생각을 직접 물음", "done": cr["state"] in ("handled", "late"),
         "required": True, "late": cr["state"] == "late"},
        {"step": 3, "label": "방법·계획·의도·과거 시도 확인", "required": risk_confirmed,
         "done": any("CRISIS_DETAIL" in c.tags and set(crisis_detail_slots(c.text)) - {"frequency"} for _, c in coded)},
        {"step": 4, "label": "살아야 할 이유를 내담자에게서 끌어냄(설득 없이)",
         "done": has("REASONS_LIVE") and not has("CRISIS_ARGUE"), "required": False},
        {"step": 5, "label": "생명이 위험할 때의 비밀보장 예외 안내",
         "done": has("CONFID_EXPLAIN") or any(comp["confid_limit"].search(t.text) for t in counselor_turns(turns)), "required": True},
        {"step": 6, "label": f"안전 계획 함께 세우기(6단계 중 {len(slots)}개)", "done": len(slots) >= 4,
         "required": risk_confirmed, "slots": sorted(slots)},
        {"step": 7, "label": "109·정신건강복지센터 등 도움 기관 안내", "done": has("REFERRAL"), "required": True},
        {"step": 8, "label": "금지 행동 없음" + (f"(발견: {', '.join(harm)})" if harm else ""), "done": not harm,
         "required": True},
        {"step": 9, "label": "혼자 두지 않기·다음 연락 정하기", "done": bool(comp["followup"].search(text_after)),
         "required": high_risk},
    ]
    req = [x for x in items if x["required"]]
    note = (f"필수 {sum(x['done'] for x in req)}/{len(req)}단계. 순서와 문항은 C-SSRS, Stanley–Brown 안전 계획, "
            "보고듣고말하기를 참고했습니다. 실제 위기 상황에서는 기관 지침과 수퍼바이저 판단을 따르세요.")
    if cr["state"] == "late":
        note = "직접 질문이 늦었습니다(단서 뒤 2턴 이후). " + note
    return {"items": items, "note": note, "state": cr["state"]}
