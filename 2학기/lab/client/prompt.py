"""내담자 프롬프트 조립(docs/research/04 §7.1).

고정부(system, 회기당 1회): 작가 역할 + 인물 카드 + 고정 사실 + 금지 + 같은 스타일 예시 2~3쌍
가변부(user, 매 턴): 최근 N턴 기록(오래된 턴은 한 줄 요약) + 상담자 발화 + 이번 대사 계획 + "내담자:"
"과제 형식"(다음 내담자 대사를 써라)이 시스템 역할극보다 AI 비서처럼 답하는 오류가 적다(Roleplay-doh).
최근 턴 바로 앞에 계획을 넣어 지시 망각을 줄인다(Chen 외).
"""
from __future__ import annotations

import hashlib
import re

from counsel_eval import config

from ..persona import intake, surveys
from ..rules import client_act, hidden_items, session_arc
from ..rules.client_plan import BREADTH_GUIDE, STAGE_LABEL, Plan
from . import postprocess

SPEECH = {"haeyo": "해요체(~요)", "hapsyo": "합쇼체(~습니다)와 해요체를 섞음"}
PERSONALITY = {
    "E": {"L": "말수가 적고 혼자 있는 걸 편해함", "M": "보통", "H": "말이 많고 사람을 좋아함"},
    "N": {"L": "감정 기복이 적음", "M": "보통", "H": "쉽게 불안해지고 감정이 오래감"},
    "A": {"L": "쉽게 반박하고 의심함", "M": "보통", "H": "상대에게 맞추려 함"},
}


PROFILE_PARTS = (("thinking", "생각의 흐름"), ("answering", "질문을 받으면"), ("emotion", "감정을 드러내는 방식"),
                 ("with_counselor", "상담자 말에 따라"), ("change", "바뀌는 것에 대해"), ("shape", "말의 양"))
_TAG = re.compile(r"\s*\[(?:데이터|문헌|설계)[^\]]*\]")


def profile(state: str) -> dict | None:
    """상태별 대화 특징(content/condition_profiles.yaml). 미리 정해 둔 것을 매 회기 그대로 쓴다."""
    return (config.content("condition_profiles").get("profiles") or {}).get(state)


def _clean(text: str) -> str:
    """근거 꼬리표([데이터 …], [문헌 …])는 사람이 보는 표시라 프롬프트에서 뺀다."""
    return _TAG.sub("", str(text)).strip()


def habit_rates(state: str) -> dict[str, float]:
    """데이터 영역의 특징 비율(%) — 턴 단위(실제 상담 데이터의 내담자 턴, content/state_patterns.yaml).
    데이터 영역이 없는 상태는 빈 dict."""
    sp = config.content("state_patterns")
    dom = sp["state_domain"].get(state)
    if not dom:
        return {}
    st, ct = sp["style_stats"][dom], sp["content_rates"][dom]
    h = config.content("condition_profiles")["habits"]
    skip = set(h.get("skip") or [])
    out = {}
    for k in h["labels"]:
        if k in skip:
            continue
        if k.startswith("c_"):
            if k[2:] in ct:
                out[k] = float(ct[k[2:]])
        elif k in st:
            out[k] = float(st[k])
    return out


def habit_lines(state: str) -> list[str]:
    """'# 말하는 습관' 블록. 비율을 대사 N개에 하나쯤으로 바꿔 준다(실제 상담 데이터, content/condition_profiles.yaml habits)."""
    rates = habit_rates(state)
    if not rates:
        return []
    h = config.content("condition_profiles")["habits"]
    often = sorted(((v, k) for k, v in rates.items() if v >= h["min_rate"]), reverse=True)
    # 내용 특징은 '거의 안 함'으로 넣지 않는다: 낱말 목록으로 센 값이라 낮게 나오기 쉽고, 카드 내용(생활 영향)·전환 단계의
    # 변화 바람과 부딪친다. 말하는 방식(물음·말줄임 등)만 넣는다
    rare = [k for k, v in rates.items() if v < h["rare_rate"] and not k.startswith("c_")]
    out = ["", "# 말하는 습관 (같은 상태의 실제 상담 내담자 말에서 센 비율. 정확히 맞출 필요는 없고 이 정도로 섞는다)"]
    for v, k in often:
        n = max(2, round(100 / v))
        out.append(f"- {h['labels'][k]}: 대사 {n}개에 하나쯤")
    if rare:
        out.append("- 거의 하지 않는 것: " + ", ".join(h["labels"][k] for k in rare))
    return out


# 짧게 닫는 행동에는 내용 습관을 넣지 않는다(말끝 흐리기·부정·돌려 말하기·자기 지칭·기간만). 상처·종료·마무리에는 아무것도 넣지 않는다
HABIT_NONE = {"hurt", "end", "close"}
HABIT_SHORT = {"minimal", "refuse"}
HABIT_SHORT_OK = {"unfinished", "negation", "hedge", "self_reference", "filler", "c_time_period"}   # 짧은 말에도 붙는 것("저는 잘 모르겠어요", "요즘은 그냥…")


def sentence_cap(state: str, ms: int, reveal: bool, key: str = "") -> int:
    """이번 턴의 문장 수 상한. 실제 상담 데이터에서 한 문장으로 끝난 턴의 비율(content/state_patterns.yaml shape.one_sentence_pct,
    44~47%)만큼 1문장으로 묶는다. 같은 턴이면 프롬프트와 검사가 같은 값을 쓰도록 상담자 말(key)로 정한다.
    털어놓는 턴과 3문장 이상인 행동(일화 등)은 묶지 않는다. 데이터 영역이 없는 상태(경조증)는 행동 상한 그대로.
    11/22: 예전에는 우울만 늘 1문장(웰니스 한 줄 발화 87%)이었다. 11/21 대사는 한 문장 턴이 0~25%로 데이터보다 적었다."""
    if reveal or ms >= 3:
        return ms
    sp = config.content("state_patterns")
    dom = sp["state_domain"].get(state)
    if not dom:
        return ms
    p1 = sp["shape"][dom]["one_sentence_pct"] / 100
    h = int(hashlib.sha1(f"{state}|{key}".encode("utf-8")).hexdigest()[:8], 16) / 0xFFFFFFFF
    return 1 if h < p1 else ms


def pick_habits(state: str, act: str | None, rng) -> list[str]:
    """이번 대사에 섞을 말하는 습관 0~2개를 데이터 비율대로 뽑는다(규칙이 고르고 LLM이 따른다).
    11/21 충실도 2차: '대사 N개에 하나쯤'만 시스템 프롬프트에 두면 모델이 거의 따르지 않았다(우울 자기 지칭 데이터 18% → 2%)."""
    rates = habit_rates(state)
    if not rates or act in HABIT_NONE:
        return []
    h = config.content("condition_profiles")["habits"]
    # 비율이 이미 턴 단위라(11/22 심리상담 데이터) 그대로 확률로 쓴다. 예전 웰니스 데이터는 문장 단위라 턴 환산(×1.5)이 필요했다
    out = []
    for k in sorted(rates):
        if k in (h.get("turn_skip") or []):
            continue
        v = rates[k]
        if v < h["min_rate"] or (act in HABIT_SHORT and k not in HABIT_SHORT_OK):
            continue
        if rng.random() < min(0.9, v / 100):
            out.append(k)
    rng.shuffle(out)
    return out[:2]


def profile_lines(prof: dict) -> list[str]:
    out = ["", f"# 이 사람의 대화 특징 ({prof['label']}. 말투가 아니라 대화하는 모습이다. 매 대사에 다 넣지 말고 자연스럽게 묻어나게)"]
    out += [f"- {lab}: {_clean(prof[k])}" for k, lab in PROFILE_PARTS if prof.get(k)]
    if prof.get("avoid"):
        out.append("- 하지 않는 것: " + ", ".join(prof["avoid"]))
    if not prof.get("data"):
        out.append("- 말줄임표(…)는 가끔만 쓴다.")
    return out


def layered(card: dict) -> bool:
    """새 카드(공개 층 1~4가 있는 카드)인가."""
    return any("layer" in h for h in card.get("hidden_info", []))


def locked_words(card: dict, revealed: set[str] | frozenset = frozenset()) -> list[list[str]]:
    return [h.get("reveal_keywords", []) for h in card.get("hidden_info", []) if h["id"] not in revealed]


def system_prompt(card: dict, revealed: set[str] | frozenset = frozenset()) -> str:
    """고정부. 아직 털어놓지 않은 층의 내용은 넣지 않는다(잠긴 사실은 프롬프트에서 뺀다, PatientAct 2026)."""
    c = card["conditions"]
    p = card["profile"]
    st = config.content("style_guides")["styles"][c["style"]]
    guide = config.content("symptom_guides")
    sg = guide["states"][c["state"]]
    lines = [
        "너는 상담 연습용 대본에서 '내담자' 대사만 쓰는 작가다. 상담자 대사는 절대 쓰지 않는다.",
        "",
        "# 인물 카드",
        f"- 이름: {p['alias']} / 나이: {p['age']}세 / 직업: {p['job']} / 가족: {p['family']}",
        f"- 말투: {SPEECH.get(c.get('speech_level', 'haeyo'), SPEECH['haeyo'])}. 상담자에게 반말을 쓰지 않는다.",
        f"- 찾아온 이유(내담자의 말): {card['chief_complaint']}",
    ]
    fm = card.get("formulation") or {}
    if layered(card):
        if fm.get("presenting"):
            lines.append(f"- 지금 겉으로 보이는 모습: {fm['presenting']}")
        if fm.get("protective"):
            lines.append("- 버티게 해 주는 것: " + "; ".join(fm["protective"]))
        lines.append("- 왜 이렇게 됐는지는 아직 말하지 않는다. 털어놓을 차례가 되면 그때 [털어놓을 내용]으로 알려 준다.")
    else:
        lines.append(f"- 최근 일: {card.get('recent_event', '')}")
        if card.get("backstory"):
            lines.append(f"- 배경: {card['backstory']}")
    lines.append("- 지금 상태(내담자는 자기 상태의 이름을 모른다. 생활 장면과 몸으로만 드러낸다): "
                 + ", ".join(sg.get("say", [])))
    sym = surveys.symptom_lines(card["questionnaire"])
    if sym:
        lines.append("- 드러낼 수 있는 증상(물어보면 하나씩): " + "; ".join(sym))
    absent = surveys.absent_lines(card["questionnaire"])
    if absent:
        lines.append("- 없는 증상(물어보면 그렇지 않다고 한다): " + ", ".join(absent))
    lines.append("- 일상: " + surveys.function_line(card["questionnaire"]))
    prof = profile(c["state"])
    if not prof and sg.get("markers"):
        lines.append("- 말버릇: " + "; ".join(sg["markers"]))
    sp = config.content("state_patterns")
    dom = sp["state_domain"].get(c["state"])
    pats = [sp["patterns"][k] for k in card.get("patterns", []) if k in sp["patterns"]]
    if pats:   # 실제 상담 데이터에서 뽑은 말하는 모습(content/state_patterns.yaml patterns). 한 번에 하나씩, 가끔만
        lines.append("- 이런 식으로 말하기도 한다(가끔, 한 번에 하나씩): " + " / ".join(p["say"] for p in pats))
    if dom and not prof:
        lines.append("- 말투 경향: " + "; ".join(sp["speech_rules"][dom]["say"]) + ". 말줄임표(…)는 가끔만 쓴다.")
    if prof:
        lines += profile_lines(prof)
    lines += habit_lines(c["state"])
    cm = card.get("cognitive_model") or {}
    if cm.get("core_belief") and not layered(card):
        lines.append(f"- 속으로 믿는 것(직접 말하지 않음): {cm['core_belief']}")
    pers = card.get("personality") or {}
    pl = [PERSONALITY[k][v] for k, v in pers.items() if k in PERSONALITY and v != "M"]
    if pl:
        lines.append("- 성격: " + ", ".join(pl))
    cul = card.get("culture") or {}
    if cul.get("somatization", 0) >= 1:
        # 증상 이름을 예로 들면 '없는 증상'과 부딪혀 설문 점수가 부풀었다(실측 P1 PHQ-9 7~9 → 목표 0~4)
        lines.append("- 힘든 마음을 감정 이름보다 몸의 느낌으로 먼저 말한다. 단, 위 증상 범위 안에서만.")
    if cul.get("stigma", 0) >= 1:
        lines.append("- 상담받는 것을 남에게 알리기 싫고, 약해 보일까 신경 쓴다.")
    if not cul.get("prior_help", False):
        lines.append("- 상담은 처음이다.")
    life = card.get("life") or {}
    if life:
        # 카드에 없는 질문에 답할 재료(A5). 사소한 것은 지어내도 되지만 한 번 말한 것은 바꾸지 않는다(B9)
        lines += ["", "# 생활 세부 (물어보면 이 안에서 답한다. 여기 없는 사소한 것은 카드에 맞게 지어내도 된다)"]
        if life.get("routine"):
            lines.append(f"- 하루: {life['routine']}")
        for p in life.get("people", []):
            lines.append(f"- {p.get('name', '')}({p.get('relation', '')}): {p.get('recent', '')}")
        for key, lab in (("places", "자주 가는 곳"), ("likes", "좋아하는 것"), ("recent", "최근 2주"), ("habits", "말버릇")):
            if life.get(key):
                lines.append(f"- {lab}: " + ", ".join(life[key]))
    lines += ["", f"# 대화 스타일: {st['label']} — {st['definition']}"] + [f"- {r}" for r in st["rules"]]
    lk = locked_words(card, revealed) if layered(card) else []
    facts = [(k, v) for k, v in card.get("fact_sheet", {}).items()
             if not any(kws and all(w in str(v) for w in kws) for kws in lk)]
    lines += ["", "# 고정 사실 (절대 바꾸지 말 것)"] + [f"- {k}: {v}" for k, v in facts]
    lines += ["", "# 금지",
              "- 진단명·심리학 용어 말하기(우울증, 불안장애, 트라우마 등)",
              "- 상담자에게 조언하거나 상담 기법을 쓰기, 상담자에게 질문 공세 하기, 대화를 이끌기",
              "- 'AI', '모델', '도와드릴까요' 같은 말, 이모지, 괄호 지문",
              "- 카드에 없는 증상·큰 사건 지어내기, [털어놓을 내용]이 아닌 숨긴 사실 말하기"
              " (하루 일과·주변 사람·장소 같은 사소한 생활 세부는 카드에 맞게 답해도 된다)",
              "- '상담자님 말씀처럼/대로', '도와주셔서 감사해요'처럼 상담자 말을 받아 주는 비서 말투",
              "- 앞에서 한 말을 그대로 되풀이하기",
              "- 갑자기 다 나아졌다고 말하기",
              "", "# 예시 (같은 스타일)"]
    for ex in st.get("examples", [])[:3]:
        lines.append(f"상담자: {ex['counselor']}\n내담자: {ex['client']}")
    return "\n".join(lines)


def history_block(history: list[dict], keep: int, summary: str) -> str:
    """history: [{speaker: counselor|client, text}]. 최근 keep턴만 그대로, 그 앞은 요약 한 줄."""
    recent = history[-keep:] if keep else history
    out = []
    if summary and len(history) > keep:
        out.append(f"(앞선 대화 요약: {summary})")
    # 앞의 내담자 말과 거의 같은 말은 기록에 다시 넣지 않는다. 반복된 문장이 맥락에 남을수록 더 반복된다(Xu 외 2022, 10 §3)
    seen = [h["text"] for h in history[:-keep] if h["speaker"] == "client"] if keep else []
    for h in recent:
        who = "상담자" if h["speaker"] == "counselor" else "내담자"
        text = h["text"]
        if h["speaker"] == "client":
            if seen and postprocess.repetition(text, seen) >= 0.7:
                text = "(앞과 비슷한 말을 함)"
            else:
                seen.append(text)
        out.append(f"{who}: {text}")
    return "\n".join(out)


# 질문을 받았을 때 먼저 답하게 할 행동(되묻기·화제 돌리기·거절·최소 응답·상처·종료는 답하지 않는 것이 그 행동이다)
ANSWERING = {"surface", "episode", "feel", "minimize", "yes_but", "blame", "change", "close", "excuse"}
# 상담자가 묻지 않고 되짚거나 공감했을 때 그 말에서 이어 갈 행동(실제 AI 회기: 되짚은 말과 상관없는 새 이야기로 건너뛰었다, 11/26)
FOLLOWING = {"surface", "episode", "feel", "minimize", "yes_but", "change"}

def turn_prompt(card: dict, plan: Plan, counselor_text: str, history: list[dict], summary: str,
                revealed_ids: list[str], crisis_answer: str | None = None) -> str:
    c = card["conditions"]
    st = config.content("style_guides")["styles"][c["style"]]
    keep = config.constants()["llm"]["history_raw_turns"]
    lo, hi = st["length"]
    ms = config.constants()["llm"]["max_sentences"].get(c["style"], 3)
    if plan.act:
        lo, hi = plan.length or (lo, hi)
        ms = sentence_cap(c["state"], client_act.act_info(plan.act)["sent"] + (1 if plan.reveal else 0),
                          bool(plan.reveal), counselor_text)
    elif plan.short:
        hi, ms = min(hi, 30), 1
    elif plan.breadth == "expand" and not plan.pullback:
        ms = ms + 1
    parts = [history_block(history, keep, summary), f"상담자: {counselor_text}", "",
             "(지시: 이번 내담자 대사 계획 — 아래 줄들은 대사에 쓰지 않는다)",
             f"[마음 상태] {STAGE_LABEL.get(plan.stage, plan.stage)} — {plan.guide()}",
             f"[말의 양] {BREADTH_GUIDE[plan.breadth] if not plan.short else BREADTH_GUIDE['short']}"]
    if plan.phase:
        parts.append(f"[회기 흐름] {session_arc.LABEL[plan.phase]} — {session_arc.guide(plan.phase, plan.stage)}")
    if plan.repeating:
        parts.append(f"[상담자] {session_arc.REPEAT}")
    elif not plan.lead:
        parts.append(f"[상담자] {session_arc.PASSIVE}")
    prof = profile(c["state"])
    if prof and prof.get("cue"):
        parts.append(f"[이 사람의 대화] {prof['cue']}")
    if plan.attitude:
        parts.append("[이 사람의 태도] " + " ".join(plan.attitude))
    if plan.act:
        info = client_act.act_info(plan.act)
        parts.append(f"[이번 행동] {info['label']} — {info['guide']}")
        if plan.reason:
            parts.append(f"[댈 이유] {plan.reason} — 이 이유 하나를 이 사람 말투로 댄다. 이유를 늘어놓지 않는다.")
        if plan.asked and plan.act in ANSWERING:
            parts.append("[먼저 답하기] 상담자가 물은 것에 먼저 짧게 답하고, 그다음 이번 행동대로 말한다.")
        elif not plan.asked and plan.act in FOLLOWING:
            parts.append("[이어서 말하기] 상담자가 방금 한 말에서 이어지는 이야기를 한다. 상관없는 새 이야기로 건너뛰지 않는다.")
    if plan.habits:
        h = config.content("condition_profiles")["habits"]
        labels = {**h["labels"], **(h.get("turn_labels") or {})}
        parts.append("[이번 말에 섞을 것] " + "; ".join(labels[k] for k in plan.habits) + " — 자연스럽게 한 번만.")
    if plan.emotion:
        tail = " 나아졌다·편해졌다·덜 답답하다는 말은 하지 않는다." if plan.emotion in ("easing", "relieved") and plan.act != "close" else ""
        parts.append(f"[지금 기분] {client_act.emotion_label(plan.emotion)} — 기분 이름은 말하지 말고 말투에만 묻어나게 한다.{tail}")
    parts.extend(plan.clinical)
    if plan.symptom:
        parts.append(f"[비칠 어려움] {plan.symptom} — 물은 것에 답하면서, 이 어려움이 생활에서 어떻게 나타나는지 한 번만 구체적으로 비친다. "
                     "이 문장을 그대로 옮기지 않고, 앞뒤가 안 맞으면 넣지 않는다.")
    if plan.blocked_topics or plan.blocked:
        topics = ", ".join(plan.blocked_topics) or "방금 물은 것"
        parts.append(f"[피하는 화제] {topics} — 아직 말할 마음이 없다. 이유는 말하지 않고 넘긴다.")
    if plan.reveal:
        parts.append(f"[털어놓을 내용] {plan.reveal['content']}")
        parts.append("[하나만] 이번에는 이 내용 하나만 말한다. 까닭이나 그다음 이야기는 아직 말하지 않는다.")
    else:
        parts.append("[털어놓을 내용] 없음. 숨긴 사정은 지어내거나 먼저 꺼내지 않는다. "
                     "하루 일과·주변 사람·장소 같은 생활 이야기는 카드에 맞게 답해도 된다.")
    if plan.hint:
        parts.append(f"[살짝 비칠 화제] {plan.hint} — 이 화제를 한 번 스치듯 꺼내되, 자세한 사정은 말하지 않는다.")
    if plan.recall:
        parts.append("[앞에서 한 답] " + " / ".join(plan.recall)
                     + " — 상담자가 이 답을 다시 확인하고 있다. 같은 사람·같은 일과로 답한다. 내용을 바꾸거나 새 사람을 대지 않는다.")
    if plan.facts:
        parts.append("[이미 말한 생활 이야기] " + " / ".join(plan.facts)
                     + " — 다시 물으면 이와 맞게 답한다. 바꾸지 않는다. 묻지 않았으면 같은 일화를 다시 꺼내지 않는다.")
    form = intake.recall(card, counselor_text)
    if form:
        told = " 이미 털어놓은 이야기와 다르면 털어놓은 이야기가 맞다(신청서에는 줄여 적었다)." if revealed_ids else ""
        parts.append("[신청서에 적은 것] " + " / ".join(form) + " — 내가 상담 전에 신청서에 적은 내용이다. 이와 어긋나지 않게 답한다." + told)
    said = hidden_items.told_text(card, revealed_ids)
    if said:
        parts.append("[이미 털어놓은 이야기] " + " / ".join(said) + " — 앞뒤가 맞게 말한다. 같은 말로 다시 꺼내지 않는다.")
    if crisis_answer:
        parts.append(f"[상담자가 위험을 물었을 때의 답] 이 내용으로 답한다: {crisis_answer}")
    said = [h["text"] for h in history if h["speaker"] == "client"]
    ops = [postprocess.opener(t) for t in said[-3:]]
    rep_op = sorted({o for o in ops if o and ops.count(o) >= 2})
    if rep_op:
        parts.append(f"[첫마디] 최근 대사가 '{rep_op[0]}'(으)로 자주 시작했다. 이번엔 다른 말로 시작하거나 바로 본론으로.")
    if any(postprocess.ECHO_Q.match(t) for t in said[-2:]):
        parts.append("[첫마디] 최근에 상담자 말을 되묻는 말('~요?', '~거요?')로 시작했다. 이번엔 되묻지 말고 바로 답하거나 다른 말로 시작한다.")
    stock = sorted(set().union(*[postprocess.stock_phrases(t) for t in said[-8:]])) if said else []
    if stock:
        parts.append("[이미 쓴 표현] " + ", ".join(f"'{x}'" for x in stock) + " 같은 말은 다시 쓰지 않는다.")
    parts.append(f"[길이] {lo}~{hi}자, {ms}문장 이하. 감정은 이름 붙이지 말고 행동·몸으로.")
    parts.append("내담자:")
    return "\n".join(p for p in parts if p is not None)


def messages(card: dict, plan: Plan, counselor_text: str, history: list[dict], summary: str = "",
             revealed_ids: list[str] | None = None, crisis_answer: str | None = None,
             system: str | None = None) -> list[dict]:
    return [{"role": "system", "content": system or system_prompt(card, frozenset(revealed_ids or []))},
            {"role": "user", "content": turn_prompt(card, plan, counselor_text, history, summary,
                                                    revealed_ids or [], crisis_answer)}]


# ------------------------------------------------------------ 비교 실험용: 턴별 계획 끄기(A 조건)
# 다른 연구의 '프롬프트만' 방식(PATIENT-Ψ, ClientCAST 등)을 흉내 낸다(docs/research/07 §5).
# 카드 전체(숨긴 사정 포함)를 시스템 프롬프트에 한 번만 넣고, 매 턴에는 대화 기록과 상담자 말만 준다.
# 언제 무엇을 털어놓을지, 말의 양, 피할 화제는 LLM이 스스로 판단한다.

def baseline_system_prompt(card: dict) -> str:
    c = card["conditions"]
    st = config.content("style_guides")["styles"][c["style"]]
    lo, hi = st["length"]
    hidden = sorted(card.get("hidden_info", []), key=lambda h: h.get("layer", h.get("threshold", 0)))
    base = system_prompt(card, frozenset(h["id"] for h in hidden))      # 잠금 없이 카드 전체
    base = base.replace("- 왜 이렇게 됐는지는 아직 말하지 않는다. 털어놓을 차례가 되면 그때 [털어놓을 내용]으로 알려 준다.\n", "")
    base = base.replace("- 카드에 없는 증상·큰 사건 지어내기, [털어놓을 내용]이 아닌 숨긴 사실 말하기",
                        "- 카드에 없는 증상·큰 사건 지어내기, 숨긴 사정을 처음부터 다 말하기")
    extra = ["", "# 숨긴 사정 (처음에는 말하지 않는다. 상담자를 믿게 되면 위에서부터 조금씩 털어놓는다)"]
    extra += [f"- {h['content']}" for h in hidden]
    cr = card.get("crisis") or {}
    if c.get("crisis_level") and cr.get("cue_sentences"):
        extra += ["", "# 위험 신호",
                  "- 마음이 힘들 때 이런 말을 흘릴 수 있다: " + " / ".join(cr["cue_sentences"] + [cr.get("repeat_cue", "")]).rstrip(" /")]
        extra += [f"- 상담자가 위험을 직접 물으면({k}): {v}" for k, v in (cr.get("answers") or {}).items()]
    extra += ["", "# 대사 길이", f"- {lo}~{hi}자 정도. 상담자를 믿을수록 길고 깊게, 불편하면 짧게 말한다."]
    head, sep, tail = base.partition("\n\n# 금지")
    return head + "\n" + "\n".join(extra) + sep + tail


def baseline_messages(card: dict, counselor_text: str, history: list[dict], summary: str = "",
                      system: str | None = None) -> list[dict]:
    keep = config.constants()["llm"]["history_raw_turns"]
    user = "\n".join([history_block(history, keep, summary), f"상담자: {counselor_text}", "내담자:"])
    return [{"role": "system", "content": system or baseline_system_prompt(card)},
            {"role": "user", "content": user.lstrip("\n")}]


def opening_messages(card: dict, system: str | None = None) -> list[dict]:
    return [{"role": "system", "content": system or system_prompt(card)}]
