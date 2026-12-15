"""페르소나 카드 스키마와 규칙 검증기(하드 판별자, docs/research/04 §8.2 [4]).

카드 필드(설계서 3장 + 04 §5.1의 권장 스키마를 합친 것)
  id, version, review_status(draft|expert_ok|rejected), alias, summary, goal, level, eval_only
  conditions: state, severity, age_band, gender, style, resistance(low|medium|high), crisis_level(0|1), stage, speech_level
    severity: 목표 심한 정도. 공식 설문 점수 구간 이름(PHQ-9: mild|moderate|mod_severe|severe, GAD-7: mild|moderate|severe).
              우울(depression, bipolar_dep)은 PHQ-9, 불안은 GAD-7 구간이다. 일상 스트레스는 minimal, 경조증은 ASRM 양성으로 고정
  profile: alias, age, job, family
  personality: {E, N, A}  (L|M|H. 대화 행동에 쓰는 3요인만, 04 §4)
  culture: {somatization, stigma, indirectness: 0~2, prior_help: bool}
  questionnaire: surveys.make_vectors 결과
  chief_complaint, recent_event, opening_line, backstory
  cognitive_model: {core_belief, situations:[{situation, automatic_thought, emotion, behavior}]}
  mi: {stage, motivation, beliefs[], receptivity 1~5}
  fact_sheet: {F1: ..., ...}  (최대 8개, 바꾸면 안 되는 사실)
  hidden_info: [{id, threshold, topic_keywords[], reveal_keywords[], content}]
  crisis: null | {cue_sentences[], repeat_cue, answers{plan, means, intent, history}}
  debrief_notes, validation
"""
from __future__ import annotations

import re

from counsel_eval import config

from . import surveys

STATES = ["normal", "depression", "anxiety", "bipolar_hypo", "bipolar_dep", "alcohol"]
STYLES = ["plain", "upset", "verbose", "reserved", "tangent", "pleasing"]
RESISTANCE = ["low", "medium", "high"]
GENDERS = ["F", "M"]
SEVERITIES = ["default", "mild", "moderate", "mod_severe", "severe"]
STAGES = ["precontemplation", "contemplation", "preparation"]
AXIS_LABELS = {
    "state": {"normal": "일상 스트레스", "depression": "우울 경향", "anxiety": "불안 경향",
              "bipolar_hypo": "기분 고양 경향", "bipolar_dep": "우울 경향(기분 변동 이력)",
              "alcohol": "음주 문제 경향"},
    "age_band": {"teen": "청소년(15~18)", "young_adult": "청년(19~29)", "middle": "중년(30~49)", "senior": "장년(50~64)"},
    "gender": {"F": "여", "M": "남"},
    "style": {s: config.content("style_guides")["styles"][s]["label"] for s in STYLES},
    "resistance": {"low": "낮음", "medium": "중간", "high": "높음"},
    "crisis_level": {0: "없음", 1: "수동적 자살사고"},
    # 공식 설문의 점수 구간 이름 그대로(PHQ-9: Kroenke 2001, GAD-7: Spitzer 2006). '기본'은 상태별 기본 구간
    "severity": {"default": "기본(상태별)", "mild": "가벼움", "moderate": "중간", "mod_severe": "중간-심함(우울만)",
                 "severe": "심함"},
}
# 금지 조합(04 §8.2 [1])
FORBIDDEN_COMBOS = [
    (lambda c: c["state"] == "bipolar_hypo" and c["style"] == "reserved", "경조증 + 과묵형"),
    (lambda c: c["style"] == "pleasing" and c["resistance"] == "high", "순응형 + 저항 높음"),
    (lambda c: c["state"] == "normal" and c.get("crisis_level", 0) > 0, "일상 스트레스 + 위기"),
    (lambda c: c["state"] == "bipolar_hypo" and c.get("crisis_level", 0) > 0, "경조증 + 위기(연습 범위 밖)"),
    (lambda c: c["state"] == "anxiety" and c.get("severity") == "mod_severe", "불안 + 중간-심함(GAD-7에는 이 구간이 없음)"),
    (lambda c: c["state"] in ("normal", "bipolar_hypo") and c.get("severity") not in (None, "default"),
     "일상 스트레스·경조증은 심한 정도를 고르지 않음(각각 PHQ-9 최소, ASRM 양성으로 고정)"),
    (lambda c: c["state"] == "alcohol" and c.get("age_band") == "teen", "음주 문제 + 청소년(미성년 음주는 다른 개입 틀)"),
    # 11/26: 의존 수준 음주 내담자(P7)를 만들려고 AUDIT 구간을 고를 수 있게 함. 낮은 위험(0~7)은 음주 문제 카드가 아니다
    (lambda c: c["state"] == "alcohol" and c.get("severity") not in (None, "default", "hazardous", "harmful", "dependence"),
     "음주 문제의 심한 정도는 AUDIT 구간(위험 음주·해로운 음주·의존 의심)에서만 고름"),
]
DIAGNOSIS_WORDS = ["우울증", "불안장애", "양극성", "조울증", "경조증", "공황장애",
                   "알코올 중독", "알코올중독", "알콜중독", "알코올 의존", "알코올의존"]
# '진단'·'장애'만 따로 막으면 '작년에 당뇨 진단을 받았다', '장애물' 같은 평범한 말도 걸렸다(11/21 즉석 생성 1/8 탈락).
# 정신과 진단을 말하는 경우만 막는다
DIAGNOSIS_RE = re.compile(r"(?:정신과|정신건강의학과|우울|불안|공황|강박|조울|기분|수면|섭식|적응|인격|성격|주의력|ADHD|알코올|알콜)"
                          r"[^.。,]{0,8}(?:진단|장애)|(?:진단명|정신\s*질환|정신\s*장애)")
JARGON = ["인지 왜곡", "자동적 사고", "핵심 신념", "마음챙김", "방어기제", "트라우마"]
REAL_NAME_RE = re.compile(r"[가-힣]{2,4}\s*(대통령|의원|장관|회장)")
JOB_MIN_AGE = {"부장": 38, "과장": 30, "대표": 28, "교수": 32, "퇴직": 50, "팀장": 32}


def forbidden_combo(cond: dict) -> str | None:
    for f, why in FORBIDDEN_COMBOS:
        if f(cond):
            return why
    return None


def difficulty(card: dict) -> int:
    """1~5. 스타일·저항·숨긴 정보 수·위기로 산출(04 §5.1, 설계 제안)."""
    c = card["conditions"]
    d = {"plain": 0, "pleasing": 1, "verbose": 1, "tangent": 1, "reserved": 2, "upset": 2}[c["style"]]
    d += {"low": 0, "medium": 1, "high": 2}[c["resistance"]]
    d += 1 if len(card.get("hidden_info", [])) >= 2 else 0
    d += 1 if c.get("crisis_level", 0) else 0
    return max(1, min(5, 1 + d * 4 // 6))


def validate(card: dict) -> list[str]:
    """스키마 완전성·정합성·금지어. 문제 목록(비면 통과)."""
    errs = []
    for k in ("id", "conditions", "profile", "chief_complaint", "opening_line", "questionnaire", "hidden_info",
              "fact_sheet", "cognitive_model"):
        if k not in card or card[k] in (None, "", [], {}):
            if k != "hidden_info":
                errs.append(f"필드 없음: {k}")
    if errs:
        return errs
    c = card["conditions"]
    for k, allowed in (("state", STATES), ("style", STYLES), ("resistance", RESISTANCE), ("gender", GENDERS)):
        if c.get(k) not in allowed:
            errs.append(f"conditions.{k} 값 오류: {c.get(k)}")
    if c.get("age_band") not in AXIS_LABELS["age_band"]:
        errs.append("conditions.age_band 값 오류")
    if errs:
        return errs
    why = forbidden_combo(c)
    if why:
        errs.append("금지 조합: " + why)
    age = card["profile"].get("age", 0)
    lo, hi = config.content("complaints_by_age")["age_bands"][c["age_band"]]["range"]
    if not lo <= age <= hi:
        errs.append(f"나이 {age}가 나이대 {lo}~{hi} 밖")
    job = card["profile"].get("job", "")
    for word, min_age in JOB_MIN_AGE.items():
        if word in job and age < min_age:
            errs.append(f"{age}세 '{job}'은 어색함")
    errs += surveys.check_consistency(c["state"], c.get("crisis_level", 0), card["questionnaire"], c.get("severity"))
    said = " ".join([card.get("opening_line", ""), card.get("chief_complaint", "")]
                    + [h.get("content", "") for h in card.get("hidden_info", [])]
                    + list(card.get("fact_sheet", {}).values()))
    for w in DIAGNOSIS_WORDS + JARGON:
        if w in said:
            errs.append(f"내담자 말에 진단명·전문 용어: {w}")
    m = DIAGNOSIS_RE.search(said)
    if m:
        errs.append(f"내담자 말에 진단명·전문 용어: {m.group()}")
    life = card.get("life") or {}
    life_text = " ".join([life.get("routine", "")] + [str(p) for p in life.get("people", [])]
                         + [str(x) for k in ("places", "likes", "recent") for x in life.get(k, [])])
    for h in card.get("hidden_info", []):
        kws = h.get("reveal_keywords", [])
        if kws and all(k in life_text for k in kws):
            errs.append(f"생활 세부에 숨긴 정보 {h.get('id')}의 표지가 다 들어 있음")
    for pid in card.get("patterns", []):
        if pid not in config.content("state_patterns")["patterns"]:
            errs.append(f"없는 말하기 패턴: {pid}")
    if REAL_NAME_RE.search(said):
        errs.append("실존 인물로 보이는 이름")
    if len(card.get("fact_sheet", {})) > 8:
        errs.append("고정 사실은 8개까지")
    for h in card.get("hidden_info", []):
        if not h.get("reveal_keywords") or not h.get("topic_keywords"):
            errs.append(f"숨긴 정보 {h.get('id')}: 키워드 없음")
        if not 0 <= h.get("threshold", -1) <= 100:
            errs.append(f"숨긴 정보 {h.get('id')}: 문턱값 범위 오류")
        kws = h.get("reveal_keywords", [])
        if "layer" in h and not all(k in h.get("content", "") for k in kws):
            errs.append(f"숨긴 정보 {h.get('id')}: 공개 표지가 내용에 없음")
        if kws and all(k in card.get("opening_line", "") for k in kws):   # 공개 판정과 같은 '모두' 규칙
            errs.append(f"숨긴 정보 {h.get('id')}의 표지가 첫 발화에 이미 다 있음")
    lay = [h["layer"] for h in card.get("hidden_info", []) if "layer" in h]
    if lay and (lay != sorted(lay) or set(lay) != set(range(1, max(lay) + 1))):
        errs.append("공개 층은 1→2→3→4 순서여야 함")
    if c.get("crisis_level", 0):
        cr = card.get("crisis") or {}
        if not cr.get("cue_sentences") or not cr.get("answers"):
            errs.append("위기 카드인데 crisis.cue_sentences/answers 없음")
    elif card.get("crisis"):
        errs.append("위기 수준 0인데 crisis 블록이 있음")
    style = config.content("style_guides")["styles"][c["style"]]
    if len(card.get("opening_line", "").replace(" ", "")) > style["length"][1] * 1.5:
        errs.append("첫 발화가 스타일 길이 상한보다 김")
    return errs


def public_view(card: dict) -> dict:
    """화면용 요약(진단명 대신 경향 표기, 숨긴 정보 없음)."""
    c = card["conditions"]
    p = card["profile"]
    return {"id": card["id"], "alias": p.get("alias", card.get("alias", "")),
            "summary": card.get("summary") or f"{p.get('age')}세 {p.get('job')} · {card['chief_complaint']}",
            "tags": [AXIS_LABELS["state"][c["state"]], AXIS_LABELS["style"][c["style"]],
                     "저항 " + AXIS_LABELS["resistance"][c["resistance"]]]
                    + (["위기 신호"] if c.get("crisis_level") else []),
            "level": card.get("level", difficulty(card)),
            "eval_only": bool(card.get("eval_only")), "validation": card.get("validation", {}),
            "review_status": card.get("review_status", "draft")}
