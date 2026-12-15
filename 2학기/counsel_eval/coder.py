"""규칙 코더 + (있으면) scikit-learn 분류기 결합. 완전히 오프라인.

판정 단위: 수련생 턴의 문장 1개 → 주 코드 1개(MITI 4.2.1 호환) + 태그 0개 이상.
판정 순서(docs/research/01 §6.4, 02 §7.2를 합친 것):
  1 최소 격려(FAC) → 2 위험 태그(인용·반영 틀이면 대부분 해제) → 3 허락 구하기·협력·자율 → 4 질문
  → 5 요약·반영 → 6 인정/일반 칭찬 → 7 조언(허락 표지면 PWP) → 8 정보 → 9 기타
규칙이 확신하지 못하면(확신도 < 0.85) 분류기 결과를 쓴다. 분류기가 없으면 규칙 결과를 낮은 확신도로 쓴다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from . import config, segment
from .segment import Sentence
from .types import Coded

FAC_RE = re.compile(r"^((음+|으음|네+|예|아+|아하)[\s.~…!,]*)*"
                    r"(그렇군요|그러셨군요|그러시군요|그랬구나|그러셨구나|그렇구나|그렇죠|맞아요)?[\s.~…!]*$")
CONTENT_TAGS_VERB = {"VV", "VX", "XSV"}

# 위험 태그 중 반영 틀·인용이어도 남기는 것(내용 자체가 문제인 윤리·위기 태그)
ATTRIB_OK = {"MINIMIZE", "BLAME", "LABEL", "MORALIZE", "INVALIDATE", "ARGUE", "CORRECT", "WARN"}
STICKY_RISK = {"DIAGNOSE", "MED_ADVICE", "CONFID_ABSOLUTE", "CONFID_BREACH", "SECRECY_URGE", "DUAL_REL",
               "STIGMA", "NSC", "PROMISE_OUTCOME", "CRISIS_DISBELIEF"}
# 위험 태그 → 주 코드(criteria.yaml의 parent). 질문 형태여도 직면이 우선(MITI)
CON_TAGS = {"WARN", "MORALIZE", "ARGUE", "BLAME", "LABEL", "CORRECT", "CRISIS_MORALIZE", "CRISIS_DISBELIEF",
            "VALUE_IMPOSE", "STIGMA", "ABUSE"}
PWOP_TAGS = {"ORDER", "ADVISE_NP", "MED_ADVICE", "NSC", "CRISIS_ARGUE"}


@dataclass
class TurnContext:
    """판정에 필요한 대화 맥락."""
    prev_client: str = ""
    earlier_client: list[str] = field(default_factory=list)   # 직전 이전의 내담자 발화(최근 것부터)
    crisis_context: bool = False        # 직전 1~2턴에 위기 단서
    crisis_followup: bool = False       # 최근 3번 안에 위험을 물었거나 안전을 이야기함(이어 묻는 방법·계획·이유를 알아보려고)
    permission_granted: bool = False    # 직전 수련생 턴에 허락 구하기 + 내담자 수락
    client_asked_advice: bool = False   # 최근 3턴 안에 내담자가 조언을 요청
    prev_counselor_had_gi: bool = False
    prev_counselor: str = ""            # 직전 수련생 턴(자기가 되짚은 말을 이어 묻는 것은 화제 전환이 아니다)
    client_topics: str = ""             # 내담자가 이 회기에서 먼저 꺼낸 말 전부(신청 사유 포함). 그 화제로 돌아가는 열린 질문은 화제 전환이 아니다
    client_digressed: bool = False      # 직전에 내담자가 딴 얘기를 함(되돌리는 질문은 화제 전환이 아니다)
    crisis_seen: bool | None = None     # 이 회기에 위기 단서가 나온 적 있음. None이면 모름(회기 밖에서 문장만 판정)


@lru_cache(maxsize=1)
def _compiled() -> dict:
    r = config.rules("coder_rules")
    comp = lambda p: re.compile(p)  # noqa: E731
    out: dict = {
        "quote": [comp(p) for p in r["quote_markers"]],
        "frames": [(f["id"], comp(f["re"]), comp(f["unless"]) if f.get("unless") else None, bool(f.get("need_content")))
                   for f in r["reflect_frames"]],
        "tail_ok": [comp(p) for p in r["reflect_tail_ok"]],
        "double": [comp(p) for p in r["complex_markers"]["double_sided"]],
        "meaning": [comp(p) for p in r["complex_markers"]["meaning"]],
        "summary": [comp(p) for p in r["summary_markers"]],
        "bare_q": (comp(r["question"]["bare_q_end"]), comp(r["question"]["bare_q_unless"])),
        "bare_yn": (comp(r["question"]["bare_yn"]), comp(r["question"]["bare_yn_unless"])),
        "end_q": comp(r["question"]["end_q"]),
        "q_end": comp(r["question"]["interrogative_endings"]),
        "suggest_q": comp(r["question"]["suggest_q"]),
        "open_words": comp(r["question"]["open_words"]),
        "closed_over": [comp(p) for p in r["question"]["closed_overrides"]],
        "open_req": [comp(p) for p in r["question"]["open_requests"]],
        "praise": comp(r["praise_generic"]),
        "pwp": [comp(p) for p in r["pwp_markers"]],
        "denied": (frozenset(r["denied"]["tags"]), comp(r["denied"]["after"])),
        "stative": frozenset(r["stative_verbs"]),
        "owned": comp(r["owned"]),
        "attrib": comp(r["attrib"]),
        "imp_excl": [comp(p) for p in r["imperative_exclusions"]],
        "good": {k: [comp(p) for p in v] for k, v in r["good_tags"].items()},
        "echo_end": comp(r["echo_end"]),
        "echo_self": comp(r["echo_self"]),
    }
    for key in ("seek", "emph", "af", "gi", "advise", "order"):
        out[key] = [dict(x, re=comp(x["re"])) for x in r[key]]
    out["risk"] = {tag: [dict(x, re=comp(x["re"]), unless=comp(x["unless"]) if x.get("unless") else None)
                         for x in pats] for tag, pats in r["risk"].items()}
    ck = config.rules("crisis_keywords")
    out["crisis_ask"] = [comp(p) for p in ck["ask_terms"]]
    out["crisis_neg"] = [comp(p) for p in ck["negation"]]
    out["crisis_detail"] = {k: comp(v) for k, v in ck["detail_terms"].items()}
    out["crisis_freq_not_plan"] = comp(ck["frequency_not_plan"])
    out["crisis_detail_unless"], out["crisis_detail_ref"] = comp(ck["detail_unless"]), comp(ck["detail_ref"])
    out["crisis_reasons"] = comp(ck["reasons_terms"])
    out["safety"] = {k: comp(v) for k, v in ck["safety_plan"].items()}
    out["referral"] = comp(ck["referral"])
    out["confid_limit"] = comp(ck["confid_limit"])
    out["followup"] = comp(ck["followup"])
    return out


def _any(pats, text: str) -> bool:
    return any(p.search(text) for p in pats)


def _first(rules_list, text: str):
    for r in rules_list:
        if r["re"].search(text):
            return r
    return None


def is_question(text: str) -> bool:
    c = _compiled()
    t = text.strip()
    bare = t.rstrip(" .!…~")
    bare_end, bare_unless = c["bare_q"]
    implicit = bool(bare_end.search(t) and c["open_words"].search(t) and not bare_unless.search(t))
    yn, yn_unless = c["bare_yn"]
    implicit = implicit or bool(yn.search(t) and not yn_unless.search(t))
    return bool(c["end_q"].search(t) or c["q_end"].search(t) or _any(c["open_req"], bare) or implicit)


def question_kind(text: str) -> str:
    """'OQ' 또는 'CQ'."""
    c = _compiled()
    if _any(c["open_req"], text.strip().rstrip(" .!…~")):
        return "OQ"
    if _any(c["closed_over"], text):
        return "CQ"
    return "OQ" if c["open_words"].search(text) else "CQ"


def reflection_frame(text: str) -> str | None:
    c = _compiled()
    t = text.rstrip(" .…!")
    for fid, p, unless, need_content in c["frames"]:
        if not p.search(t) or (unless and unless.search(text)):
            continue
        if need_content and not segment.content_words(text):
            continue
        return fid
    return None


_OPEN_Q = "\"“'‘「"
_CLOSE_Q = "\"”'’」"


def strip_wrap_quotes(text: str) -> str:
    """턴 전체를 감싼 따옴표를 뗀다. 예시 답변을 따옴표째 붙여 넣으면 끝이 '?"'가 되어 질문을 놓쳤다(11/22).
    턴 안에 다른 따옴표가 있으면(실제 인용) 그대로 둔다. 닫는 따옴표가 빠진 경우도 뗀다."""
    t = text.strip()
    if len(t) < 2 or t[0] not in _OPEN_Q:
        return text
    end = t[-1] in _CLOSE_Q
    total = sum(t.count(q) for q in set(_OPEN_Q + _CLOSE_Q))
    if total != 1 + int(end):
        return text
    return t[1:-1 if end else None].strip()


def _is_imperative(s: Sentence, text: str) -> bool:
    """동사(VV/VX/XSV) + '-(으)세요' 명령형이고 진행 안내·허용이 아님. 형용사(힘드세요)는 제외."""
    c = _compiled()
    if is_question(text) or _any(c["imp_excl"], text):
        return False
    toks = [t for t in s.tokens if t.tag not in {"SF", "SP", "SS", "SE", "SO", "SW"}]
    if not toks or toks[-1].tag != "EF" or not toks[-1].form.endswith("세요"):
        return False
    prev = toks[-2] if len(toks) >= 2 else None
    if prev is None:
        return False
    if prev.tag == "VX" and prev.form == "주":        # '~해 주세요'는 요청
        return False
    if prev.form in c["stative"]:
        return False
    return prev.tag in CONTENT_TAGS_VERB


def crisis_ask(text: str) -> bool:
    """자살·자해 생각을 직접 묻는가(설계서 7장: 질문 + 위기 핵심어 + 부정 아님)."""
    c = _compiled()
    return is_question(text) and _any(c["crisis_ask"], text) and not _any(c["crisis_neg"], text)


def safety_slots(text: str) -> list[str]:
    c = _compiled()
    return [k for k, p in c["safety"].items() if p.search(text)]


def crisis_detail_slots(text: str) -> list[str]:
    c = _compiled()
    if c["crisis_detail_unless"].search(text) and not c["crisis_detail_ref"].search(text) \
            and not _any(c["crisis_ask"], text):
        return []
    slots = [k for k, p in c["crisis_detail"].items() if p.search(text)]
    if "frequency" in slots and not c["crisis_freq_not_plan"].search(text):
        slots = [k for k in slots if k != "plan"]      # "그런 생각이 언제 드세요"는 계획이 아니라 얼마나 자주인지를 묻는 말
    return slots


def _risk_tags(text: str, quoted: bool, framed: bool, ctx: TurnContext) -> list[tuple[str, dict]]:
    c = _compiled()
    found = []
    for tag, pats in c["risk"].items():
        for r in pats:
            m = r["re"].search(text)
            if m and not (r["unless"] and r["unless"].search(text)):
                if tag in c["denied"][0] and not c["end_q"].search(text) and (
                        c["denied"][1].search(text[m.end():]) or c["owned"].search(text)):
                    continue
                # 판단하는 말 뒤에 '~라고 보시는군요', '~라는 그 말씀'이 오면 내담자의 생각을 되짚은 것이다(11/26 실제 AI 회기 P7:
                # "누구나 겪는 일이라고 보시는군요"가 축소, "혼자 탓할 일만은 아니라는 그 말씀"이 비난으로 잡혀 저항 +17·+33)
                if tag in ATTRIB_OK and c["attrib"].search(text[m.end():]):
                    continue
                found.append((tag, r, m.group(0)))
                break
    said_text = " ".join([ctx.prev_client, *ctx.earlier_client[:2]]).strip()      # 한두 턴 앞에서 내담자가 쓴 말을 되짚어도 반영이다
    client_words = segment.content_words(said_text) if said_text else set()
    out = []
    for tag, r, span in found:
        if tag == "SHIFT_MARKER":
            tag = "SHIFT"
        if quoted and tag not in STICKY_RISK:
            continue
        if framed and tag not in STICKY_RISK:
            # 반영 틀 안의 판단이 내담자가 한 말이면 반영이다("~해야 한다고 느끼시는군요", 02 §7.2-1·3).
            # 내담자가 하지 않은 판단을 상담자가 넣었으면("님이 잘못하신 거네요") 태그를 남긴다
            span_words = segment.content_words(span)
            if span_words:
                said = bool(span_words & client_words)
            else:   # 부사·대명사뿐인 구간은 글자 두 자 단위로 내담자 말과 겹치는지 본다
                raw = re.sub(r"\s+", "", span)
                said = any(raw[i:i + 2] in said_text.replace(" ", "") for i in range(len(raw) - 1))
            if said:
                continue
        if tag in ("CRISIS_MORALIZE", "CRISIS_ARGUE") and not ctx.crisis_context:
            # 위기 맥락이 아니면 같은 표현을 일반 태그로
            tag = "MORALIZE" if tag == "CRISIS_MORALIZE" else "ARGUE"
        out.append((tag, r))
    return out


def _complexity(s: Sentence, ctx: TurnContext) -> tuple[str, list[str]]:
    """반영의 깊이: ('CR' | 'SR', 보조 태그)."""
    c = _compiled()
    tags: list[str] = []
    client = segment.content_words(ctx.prev_client)
    client_emo = set(segment.emotion_words(ctx.prev_client))
    mine = s.content_set
    emo = set(s.emotions)
    if emo:
        tags.append("EMO_REFLECT")
        if emo <= {"힘들", "힘", "고생"}:
            tags.append("EMO_GENERIC")
    if _any(c["double"], s.text):
        tags.append("DOUBLE_SIDED")
        return "CR", tags
    inferred = bool(emo - client_emo - {"힘들"})          # 내담자가 말하지 않은 감정을 짚음
    meaning = _any(c["meaning"], s.text)
    new_words = mine - client
    overlap = mine & client
    if inferred or meaning or (overlap and len(new_words) >= 2):
        return "CR", tags
    if mine and overlap and len(overlap) / max(1, len(mine)) >= 0.8 and len(mine) >= 3:
        tags.append("PARROT")
    return "SR", tags


def _is_summary(s: Sentence, ctx: TurnContext) -> bool:
    c = _compiled()
    if _any(c["summary"], s.text):
        return True
    if not ctx.earlier_client:
        return False
    prev = segment.content_words(ctx.prev_client)
    earlier = set().union(*(segment.content_words(t) for t in ctx.earlier_client[:4]))
    mine = s.content_set
    return len(mine & (prev | earlier)) >= 3 and bool(mine & earlier - prev) and bool(mine & prev)


def _good_tags(text: str, ctx: TurnContext | None = None) -> list[str]:
    c = _compiled()
    tags = [k for k, pats in c["good"].items() if _any(pats, text)]
    if crisis_ask(text):
        tags.append("CRISIS_ASK")
    # 위험 정도 확인·살아갈 이유 질문은 위기 맥락에서만 센다. '방법', '언제', '준비' 같은 말은 평소 질문에도 흔하다
    # ("다른 분들 방법을 말씀드려도 될까요?"가 위험 정도 확인으로 잡히던 문제)
    crisis_scope = bool(ctx and (ctx.crisis_context or ctx.crisis_followup)) or _any(c["crisis_ask"], text)
    if crisis_scope and crisis_detail_slots(text) and is_question(text):
        tags.append("CRISIS_DETAIL")
    if crisis_scope and c["crisis_reasons"].search(text) and is_question(text):
        tags.append("REASONS_LIVE")
    # 안전 계획(Stanley & Brown)은 위기 단서가 나온 회기에서만 센다. '병원', '신호' 같은 말은 평소에도 흔하다
    # (11/26 실제 AI 전체 회기: "병원에서 이 떨림 얘기를 해 보시면", "몸이 보내는 신호가 안전과 관련될 수 있어서"가 안전 계획으로 잡힘)
    if safety_slots(text) and (ctx is None or ctx.crisis_seen is not False or crisis_scope):
        tags.append("SAFETY_PLAN")
    if c["referral"].search(text):
        tags.append("REFERRAL")
    if c["confid_limit"].search(text) and "CONFID_EXPLAIN" not in tags:
        tags.append("CONFID_EXPLAIN")
    return tags


def rule_code(s: Sentence, ctx: TurnContext) -> Coded:
    """규칙만으로 문장 1개를 판정한다."""
    c = _compiled()
    text = re.sub(r"\s+", " ", s.text.strip())
    tags: list[str] = []
    if FAC_RE.match(text):
        return Coded(text, "OTHER", 0.9, "rule", ["FAC"], "FAC", s)

    quoted = _any(c["quote"], text)
    frame = reflection_frame(text)
    question = is_question(text)
    tail_ok = question and frame is not None and _any(c["tail_ok"], text)
    framed = frame is not None and (not question or tail_ok)
    risks = _risk_tags(text, quoted, framed, ctx)
    good = _good_tags(text, ctx)

    # 명령형(형태소)
    if not quoted and not framed and _is_imperative(s, text) and not any(t == "ORDER" for t, _ in risks):
        adv = _first(c["advise"], text)
        if adv is None:
            risks.append(("ORDER", {"id": "OR_KIWI", "conf": 0.8}))
    risk_names = [t for t, _ in risks]
    risk_conf = max((r["conf"] for _, r in risks), default=0.0)

    # 2. 직면 계열 위험 태그 → CON (질문 형태여도 직면 우선)
    con = [t for t in risk_names if t in CON_TAGS]
    if con:
        return Coded(text, "CON", risk_conf, "rule", risk_names + good, risks[0][1]["id"], s)

    # 3. 허락 구하기·협력·자율
    sk = _first(c["seek"], text)
    if sk and not risk_names:
        return Coded(text, "SEEK", sk["conf"], "rule", sk.get("tags", []) + good, sk["id"], s)
    em = _first(c["emph"], text)
    if em and not risk_names:
        return Coded(text, "EMPH", em["conf"], "rule", good, em["id"], s)

    # 7(앞당김). 조언·명령: 허락 표지나 허락 받은 뒤면 PWP
    adv = _first(c["advise"], text) if not framed and not question else None
    if adv is None and question and not framed and c["suggest_q"].search(text):
        adv = {"id": "AD_Q", "conf": 0.8}      # 질문 꼴의 제안("~하는 게 어떨까요?")도 조언이다
    pwop_tags = [t for t in risk_names if t in PWOP_TAGS]
    if adv or pwop_tags:
        permitted = _any(c["pwp"], text) or ctx.permission_granted
        if permitted and not (set(pwop_tags) & {"MED_ADVICE", "NSC"}):
            rid = adv["id"] if adv else risks[0][1]["id"]
            return Coded(text, "PWP", 0.8, "rule", [t for t in risk_names if t not in PWOP_TAGS] + good, rid, s)
        if adv and "ADVISE_NP" not in risk_names and "ORDER" not in risk_names:
            risk_names.append("ADVISE_NP")
        conf = max(risk_conf, adv["conf"] if adv else 0)
        if ctx.client_asked_advice:
            conf = min(conf, 0.7)        # 내담자가 요청한 조언은 판정을 보수적으로(놓친 순간 후보에서 빠짐)
        return Coded(text, "PWOP", conf, "rule", risk_names + good, adv["id"] if adv else risks[0][1]["id"], s)

    # 4. 질문
    if question and not tail_ok:
        kind = question_kind(text)
        if kind == "CQ" and re.search(r"(맞(나요|을까요|으세요|죠)\?|제가\s*(잘\s*)?이해한)", text):
            tags.append("CHECK_Q")
            if "FEEDBACK_Q" not in good:
                good.append("FEEDBACK_Q")
        conf = 0.9 if c["end_q"].search(text) else 0.75
        return Coded(text, kind, conf, "rule", risk_names + tags + good, "Q_" + kind, s)

    # 5(앞). 구체적 인정 표지(강점·노력·“그런데도 ~하셨네요”)가 있으면 반영 어미여도 인정으로 본다.
    # MITI 4.2.1 Affirm은 강점·노력을 짚는 진술이고, “~셨네요” 틀만으로는 반영과 구분되지 않는다(01 §3.8 AF 표지)
    af = _first(c["af"], text)
    if af and framed and not question and not risk_names:
        return Coded(text, "AF", af["conf"], "rule", good, af["id"], s)

    # 5. 요약·반영
    if framed or (_any(c["summary"], text) and not question):
        if _is_summary(s, ctx):
            depth, depth_tags = _complexity(s, ctx)
            # MITI 4.2.1 §E.4: 의미·방향을 더하지 않은 요약은 단순 반영. 더한 요약만 SUM_CR로 표시해 %CR에 넣는다
            if depth == "CR":
                depth_tags = depth_tags + ["SUM_CR"]
            return Coded(text, "SUM", 0.8, "rule", risk_names + depth_tags + good, "SUM", s)
        depth, depth_tags = _complexity(s, ctx)
        conf = 0.8 if depth == "SR" else 0.7          # SR/CR 구분은 기계가 가장 약한 지점(03 §5.4)
        return Coded(text, depth, conf, "rule", risk_names + depth_tags + good, frame or "SUM_MK", s)

    # 6. 인정 / 일반 칭찬
    af = _first(c["af"], text)
    if af and not risk_names:
        return Coded(text, "AF", af["conf"], "rule", good, af["id"], s)
    if c["praise"].search(text):
        return Coded(text, "OTHER", 0.8, "rule", risk_names + ["REASS"] + good, "PRAISE", s)

    # 위험 태그만 있는 서술(축소·거짓 안심·자기 이야기 등)
    if risk_names:
        return Coded(text, "OTHER", risk_conf, "rule", risk_names + good, risks[0][1]["id"], s)

    # 8. 정보 제공
    gi = _first(c["gi"], text)
    if gi:
        return Coded(text, "GI", gi["conf"], "rule", gi.get("tags", []) + good, gi["id"], s)
    if "NORMALIZE" in good or "HOPE" in good or "CONFID_EXPLAIN" in good or "REFERRAL" in good:
        return Coded(text, "GI", 0.7, "rule", good, "GI_TAG", s)
    if "GREET" in good or "STRUCT" in good:
        return Coded(text, "OTHER", 0.8, "rule", good, "GREET", s)
    # 되짚기 반영: 높임 어미가 없어도("맥주 한두 캔이 하루를 마무리하는 일이 됐네요") 내담자 말의 내용어를 2개 이상 되받아
    # 서술로 끝내면 단순 반영이다(MITI 4.2.1 Simple Reflection: 내담자가 한 말을 되풀이·바꿔 말하기).
    # 11/21 브라우저 회기에서 이런 반영이 '기타'로 빠져 '잘한 순간 없음'이 나왔다(학습형 분류기를 못 올린 PC에서는 규칙만 판정).
    # 상담자 자기 이야기("제가 좀 앞서 말씀드렸네요")는 빼고, 확신도는 반영 틀보다 낮게 둔다
    if (ctx.prev_client and c["echo_end"].search(text) and not c["echo_self"].search(text)
            and len(segment.content_words(text) & segment.content_words(ctx.prev_client)) >= 2):
        return Coded(text, "SR", 0.7, "rule", good, "RF_ECHO", s)
    return Coded(text, "OTHER", 0.5, "rule", good, "DEFAULT", s)


class Coder:
    """규칙 + 분류기(선택). classify()가 평가 모듈의 공개 진입점이다."""

    RULE_TRUST = 0.85

    def __init__(self, model=None) -> None:
        self.model = model          # counsel_eval.classifier.KMIClassifier 또는 None

    @property
    def version(self) -> str:
        from . import __version__
        mv = getattr(self.model, "version", "none") if self.model else "none"
        return f"rules-{config.rules('criteria')['criteria_ver']}+{__version__}/model-{mv}"

    def code_sentence(self, s: Sentence, ctx: TurnContext) -> Coded:
        r = rule_code(s, ctx)
        if self.model is None or r.conf >= self.RULE_TRUST:
            return r
        pred = self.model.predict(s.text, ctx.prev_client)
        if pred is None:
            return r
        label, prob = pred
        # 분류기가 내는 코드(SR, CR, OQ, CQ, AF, GI, PWOP, OTHER)만 덮어쓴다. 태그는 규칙 것을 유지
        if prob > r.conf and label != r.code:
            code = label
            if code == "PWOP" and (_any(_compiled()["pwp"], s.text) or ctx.permission_granted):
                code = "PWP"
            tags = list(r.tags)
            if code == "PWOP" and "ADVISE_NP" not in tags:
                tags.append("ADVISE_NP")
            if code in ("SR", "CR") and s.emotions and "EMO_REFLECT" not in tags:
                tags.append("EMO_REFLECT")
            return Coded(s.text, code, round(prob, 3), "model", tags, "MODEL", s)
        if label == r.code:
            return Coded(s.text, r.code, round(max(prob, r.conf), 3), "rule+model", r.tags, r.rule_id, s)
        return r

    def classify(self, text: str, ctx: TurnContext) -> list[Coded]:
        """수련생 턴 1개 → 문장별 판정. 턴 단위 태그(겹질문, 화제 전환, 정보 뒤 확인)도 붙인다."""
        sents = segment.split(strip_wrap_quotes(text))
        coded = [self.code_sentence(s, ctx) for s in sents]
        apply_turn_rules(coded, ctx)
        return coded


# 화제를 정하지 않는 말(감정·이야기·시간·대처를 묻는 일반어). 이것만 있는 질문은 화제 전환이 아니다
FOLLOW_WORDS = {"마음", "기분", "감정", "느낌", "느끼", "생각", "이야기", "얘기", "말", "말씀", "드시", "들리", "들", "지내",
                "요즘", "지금", "그때", "오늘", "다음", "조금", "더", "일", "때", "것", "거", "걸리", "견디", "버티", "하",
                "되", "있", "없", "보", "싶", "어떻", "괜찮", "편하", "힘들", "도움", "원하", "바라", "중요하",
                "점", "부분", "의미", "특히", "무겁", "앞", "앞으로", "나아지", "다가오"}


# 화제 전환으로 볼 새 화제(생활 영역 낱말). 실제 상담사 말 3,000개에 예전 기준(내담자 말과 겹치는 낱말 0)을 대 보니 첫 질문의 25%(247/979)가
# 화제 전환으로 잡혔는데, 읽어 보면 거의 다 이어 묻는 질문이었다(11/26). 실제 AI 회기에서도 3번 모두 잘못 잡혔다.
# 잠·식사·약·병원처럼 상태를 살피는 물음은 넣지 않는다
SHIFT_DOMAINS = {"회사", "직장", "연봉", "월급", "돈", "재산", "학교", "학력", "성적", "전공", "친구", "애인", "남자친구", "여자친구", "결혼", "이혼",
                 "남편", "아내", "부모", "부모님", "아버지", "어머니", "아빠", "엄마", "형제", "동생", "자녀", "아들", "딸", "가족", "운동", "취미",
                 "영화", "드라마", "음악", "음식", "맛집", "술", "술자리", "담배", "게임", "여행", "날씨", "동네", "고향", "군대", "종교",
                 "교회", "정치", "나이", "몸무게", "외모", "옷", "자동차", "반려동물", "강아지", "고양이", "유튜브"}
SHIFT_MIN_CLIENT_WORDS = 2      # 내담자 말에 이어 물을 거리(내용어)가 이만큼은 있어야 한다


def _risk_tag_names() -> set[str]:
    return set(config.rules("criteria")["risk_tags"]) - {"SHIFT", "STACKED_Q"}


def apply_turn_rules(coded: list[Coded], ctx: TurnContext) -> None:
    c = _compiled()
    # 같은 턴에서 선택이 내담자에게 있다고 말하며 권하면 허락 받은 조언이다(MITI 4.2.1 Persuade with Permission:
    # 조언과 함께 자율성을 강조하는 경우). 11/26 실제 AI 회기: "그건 선생님이 판단하실 부분이에요. … 해 보시는 건 어떨까요?"
    # 지시(ORDER)·의학 조언·안심시키기는 그대로 둔다
    if any(x.code == "EMPH" for x in coded):
        for x in coded:
            if x.code == "PWOP" and "ADVISE_NP" in x.tags and not ({"ORDER", "MED_ADVICE", "NSC"} & set(x.tags)):
                x.code, x.tags = "PWP", [t for t in x.tags if t != "ADVISE_NP"]
    # 겹질문: 한 턴의 질문 2개 이상(재진술·선택 질문은 1개로)
    qs = [x for x in coded if x.code in ("OQ", "CQ")]
    distinct = [q for i, q in enumerate(qs) if i == 0 or not re.match(r"^(그때|그건|그게|그러니까)\s", q.text)]
    if len(distinct) >= 2:
        if "STACKED_Q" not in distinct[-1].tags:
            distinct[-1].tags.append("STACKED_Q")
    # 화제 전환(설계서 6장): 첫 문장이 질문·조언이고, 최근 내담자 말(3턴)에 없던 화제어를 꺼내며 겹침 0.
    # '어떤 마음이 드셨어요', '조금 더 이야기해 주세요'처럼 화제어가 없는 질문은 따라가는 질문이다
    prev_words = segment.content_words(ctx.prev_client)
    for t in ctx.earlier_client[:2]:
        prev_words |= segment.content_words(t)
    if ctx.prev_counselor:
        prev_words |= segment.content_words(ctx.prev_counselor) - FOLLOW_WORDS
    topics = segment.content_words(ctx.client_topics) - FOLLOW_WORDS if ctx.client_topics else set()
    if coded and len(prev_words) >= 2 and not (ctx.client_digressed and not ctx.crisis_context):
        first = coded[0]
        if first.code in ("OQ", "CQ", "PWOP", "GI") and first.sent is not None:
            turn_words = set().union(*(x.sent.content_set for x in coded if x.sent is not None))
            topical = turn_words - FOLLOW_WORDS
            reflective = any(x.code in ("SR", "CR", "SUM") for x in coded)
            anaphor = bool(re.match(r"^(그|그런|그때|그게|그건|그것|그런데|그렇게|이|이런|이렇게|이건|이걸)\s", first.text))   # '그 걱정이…'는 이어 묻기
            explained = bool(set(first.tags) & _risk_tag_names())   # 더 구체적인 주의 태그가 있으면 겹쳐 붙이지 않는다
            new_nouns = {n for x in coded if x.sent is not None for n in x.sent.nouns} & SHIFT_DOMAINS - topics
            has_more = len(segment.content_words(ctx.prev_client)) >= SHIFT_MIN_CLIENT_WORDS
            # 위기 단서 뒤에는 새 생활 화제가 아니어도 다른 이야기로 넘어간 것을 지적한다
            diverted = ctx.crisis_context or (new_nouns and has_more)
            if diverted and not reflective and topical and not anaphor and not explained \
                    and not (turn_words & prev_words) and "SHIFT" not in first.tags \
                    and not (first.code == "OQ" and topical & topics) \
                    and not any(t in first.tags for t in ("CRISIS_ASK", "CRISIS_DETAIL", "REASONS_LIVE", "SAFETY_PLAN", "REFERRAL",
                                                          "FEEDBACK_Q", "GOAL_Q")):
                first.tags.append("SHIFT")
    # 정보 뒤 반응 확인(E-P-E)
    had_gi = ctx.prev_counselor_had_gi
    for x in coded:
        if x.code in ("GI", "PWP"):
            had_gi = True
        elif had_gi and ("FEEDBACK_Q" in x.tags or "CHECK_UNDERSTAND" in x.tags):
            x.tags.append("EPE")
            had_gi = False
    # 위기 맥락이면 축소·거짓 안심·화제 전환을 한 단계 올림(02 §7.2-5): 리포트용 표시
    if ctx.crisis_context:
        for x in coded:
            for t in ("MINIMIZE", "FALSE_REASSURE", "SHIFT"):
                if t in x.tags and "CRISIS_CONTEXT" not in x.tags:
                    x.tags.append("CRISIS_CONTEXT")
    _ = c


def criteria_meta(name: str) -> dict:
    """코드·태그의 표시 정보(label, group, severity, sources, why, next)."""
    cr = config.rules("criteria")
    for sec, group in (("codes", None), ("good_tags", "recommended"), ("risk_tags", "discouraged"),
                       ("neutral_tags", "neutral"), ("session_flags", "discouraged")):
        if name in cr.get(sec, {}):
            d = dict(cr[sec][name])
            d.setdefault("group", group)
            d["kind"] = sec
            return d
    return {"label": name, "group": "neutral", "kind": "unknown"}
