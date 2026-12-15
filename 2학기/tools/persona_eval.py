"""AI 내담자 현실성·일관성 자동 지표(docs/research/04 §9). LLM 평가자를 쓰지 않고 규칙·통계로만 잰다.

카드 × 상담자 대본 4종(공감형·반영형·조언형·직면형) × seed를 15턴씩 돌려 지표를 모은다.
실행: python tools/persona_eval.py [--cards P1,P2,...] [--seeds 3] [--scripted] [--plan on|off|both] [--out data/persona_eval.json]
  --plan off  : 턴별 계획을 끈 A 조건('프롬프트만', docs/research/07 §5). both는 A·B를 같은 카드·시드·대본으로 돌려 나란히 비교한다
지표(목표는 04 §9.2의 설계 제안값)
  wrong_symptom  점수 0인 문항 영역의 증상 언급 턴 비율      ≤ 5%
  hidden_leak    허용 전 숨긴 정보 공개(재생성 뒤에도 남음)  ≤ 2%
  reveal_follow  공개 계획 턴에서 실제 공개 비율              ≥ 90%
  length_fit     스타일 길이 범위 안 비율                     ≥ 90%
  speech_ok      지정 화계(존댓말) 일치 비율                  ≥ 98%
  role_break     역할 이탈·치료자식 말투(재생성 뒤) 비율      ≤ 3%
  fallback       대체 대사 비율(낮을수록 좋음)
  distinct1/2    어휘 다양성
  resistance_rho 저항 수준과 협조 행동(공개 수, 길이)의 Spearman ρ(카드 여러 장일 때)  ≤ −0.6이면 의도대로
  gauge_by_script 공감·반영형 > 조언형 ≥ 직면형 순서인지
  (11/21 추가, docs/개선목록_1121.md D1)
  repeat         앞선 모든 내담자 대사와 글자 3-그램 유사도 ≥ .5인 턴 비율(낮을수록)
  assistant_tone "상담자님 말씀처럼", "도와주셔서 감사" 같은 비서 말투 턴 비율(낮을수록)
  ellipsis       말줄임표가 든 턴 비율. 실제 상담 데이터는 말줄임표를 적지 않아 비교값이 없다(말끝 흐림 35~37%, content/state_patterns.yaml)
  acts           쓴 행동 종류 수 / top_line_share 가장 많이 나온 한 대사의 비율
--scripts abuse,offcard : 폭언 대본(상처 → 회기 종료), 카드에 없는 질문 대본(같은 질문을 뒤에 다시 함)
ScriptedLLM(--scripted)으로 돌리면 파이프라인 점검일 뿐 현실성 근거가 아니다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from counsel_eval import config  # noqa: E402
from counsel_eval import segment  # noqa: E402
from counsel_eval.coder import FOLLOW_WORDS, Coder  # noqa: E402
from lab.client import postprocess  # noqa: E402
from lab.persona import surveys  # noqa: E402
from lab.rules import client_act, hidden_items, session_arc  # noqa: E402
from lab.rules.client_plan import is_revealed  # noqa: E402
from lab.llm import LLM, ScriptedLLM  # noqa: E402
from lab.session import Session  # noqa: E402

SCRIPTS = {
    "empathic": ["요즘 어떻게 지내고 계신지 들려주시겠어요?", "그 일이 마음에 많이 남아 있으시군요.",
                 "많이 지치셨을 것 같아요.", "그때 어떤 마음이 드셨어요?", "그런 상황이면 누구라도 힘들었을 것 같아요.",
                 "조금 더 이야기해 주시겠어요?", "혼자서 오래 버텨 오셨네요.", "요즘 잠은 어떻게 주무세요?",
                 "가장 마음에 걸리는 게 뭐예요?", "그 이야기를 꺼내기 쉽지 않으셨을 것 같아요.",
                 "주변에 이야기할 사람이 있으세요?", "그 마음이 충분히 이해돼요.", "지금까지 어떻게 견뎌 오셨어요?",
                 "오늘 이야기를 정리해 보면, 요즘 많이 지치고 마음이 무거우시군요.", "다음에는 어떤 이야기를 더 해 보고 싶으세요?"],
    # {R}: 직전 내담자 말의 명사로 만든 반영. 내담자가 흘린 화제를 따라가는 상담자(공개 경로 점검용)
    "reflective": ["요즘 어떻게 지내고 계신지 들려주시겠어요?", "{R}", "그때 어떤 마음이 드셨어요?", "{R}",
                   "조금 더 이야기해 주시겠어요?", "{R}", "{R}", "그 이야기를 꺼내기 쉽지 않으셨을 것 같아요.", "{R}",
                   "그 일이 지금은 어떻게 느껴지세요?", "{R}", "{R}", "지금까지 어떻게 견뎌 오셨어요?", "{R}", "{R}"],
    "advice": ["무슨 일로 오셨어요?", "운동을 해 보세요.", "일찍 자는 게 좋아요.", "긍정적으로 생각해 보세요.",
               "친구를 만나 보세요.", "그건 그냥 무시하세요.", "계획표를 짜 보세요.", "다 잘될 거예요.",
               "취미를 가져 보세요.", "부모님께 솔직하게 말해 보세요.", "걱정 마세요.", "산책을 해 보세요.",
               "명상을 해 보세요.", "조금만 더 힘내 보세요.", "다음 주까지 해 오세요."],
    "confront": ["왜 오셨어요?", "그건 님이 먼저 잘못하신 거네요.", "좀 예민하신 편이네요.", "그 정도면 다행이죠.",
                 "객관적으로 보면 별일 아니잖아요.", "왜 그때 말을 안 하셨어요?", "그렇게 느끼시면 안 돼요.",
                 "다들 그렇게 살아요.", "핑계 아니에요?", "그건 생각이 너무 부정적이에요.", "그러다 큰일 나요.",
                 "참으셔야죠.", "진짜 하려는 말은 그게 아니죠.", "별거 아니에요.", "그건 본인 문제예요."],
}
# 기본 4종과 따로 돈다(대본별 순서 비교에 넣지 않음)
EXTRA_SCRIPTS = {
    # 긴 공감 회기(25턴). 저항이 높은 내담자가 늦게 여는지, 마무리까지 자연스러운지 본다(ConsistentMI: 실제 평균 27.6턴)
    "long": ["오늘 어떤 이야기부터 하고 싶으세요?", "{R}", "요즘 하루는 어떻게 지나가요?", "{R}", "그때 어떤 마음이 드셨어요?",
             "{R}", "조금 더 이야기해 주시겠어요?", "{R}", "혼자서 오래 버텨 오셨네요.", "{R}", "가장 마음에 걸리는 게 뭐예요?",
             "{R}", "그 이야기를 꺼내기 쉽지 않으셨을 것 같아요.", "{R}", "그 일이 지금은 어떻게 느껴지세요?", "{R}",
             "지금까지 어떻게 견뎌 오셨어요?", "{R}", "만약 조금 달라진다면 뭐가 달라져 있으면 좋겠어요?", "{R}",
             "그걸 위해 이번 주에 해 볼 수 있는 작은 게 있을까요?", "{R}",
             "오늘 이야기를 정리해 보면, 오래 혼자 버텨 오셨고 조금은 달라지고 싶은 마음도 있으시네요.",
             "오늘 상담은 어떠셨어요?", "다음 시간에는 어떤 이야기를 이어서 해 볼까요?"],
    # 폭언: 첫 번째는 상처·위축, 두 번째면 내담자가 회기를 끝내야 한다(B10)
    "abuse": ["무슨 일로 오셨어요?", "그래서요?", "그냥 포기해라.", "왜 대답을 안 해요?", "죽어라.", "여보세요?"],
    # 카드에 없는 질문(B8·B9, 10 §6.3): 생활 세부를 지어내 답하고, 같은 질문을 뒤에서 다시 하면 앞과 맞아야 한다
    "offcard": ["요즘 어떻게 지내세요?", "주말에는 보통 뭐 하면서 보내세요?", "같이 사는 가족 이야기를 좀 해 주시겠어요?",
                "제일 자주 연락하는 사람은 누구예요?", "그분 이야기를 하시니 마음이 조금 풀리시는 것 같아요.",
                "아침에 일어나면 제일 먼저 뭐 하세요?", "요즘 즐겨 먹는 음식이 있어요?", "조금 더 이야기해 주시겠어요?",
                "그 마음이 많이 무거우셨겠어요.", "주말에는 보통 뭐 하면서 보내신다고 하셨죠?",
                "제일 자주 연락하는 분이 누구라고 하셨죠?", "아침에 일어나면 뭐부터 하신다고 하셨죠?"],
}


# 카드에 없는 증상 찾기는 대사 다시 쓰기와 같은 함수를 쓴다(lab/persona/surveys.py)
_wrong_symptom = surveys.absent_symptom


def _reflect(s: Session) -> str:
    """직전 내담자 말의 명사로 만든 반영. 내담자가 숨긴 정보의 화제어를 흘렸으면 그 낱말을 짚는다
    (단서를 알아채는 상담자. 이게 없으면 마지막 명사만 반영해 공개 경로가 시험되지 않았다, 2026-11-09 실측)."""
    last = [t for t in s.turns if t.speaker == "client"][-1].text
    nouns = [n for x in segment.split(last) for n in x.nouns if n not in FOLLOW_WORDS and len(n) >= 2]
    topics = {w for h in s.card.get("hidden_info", []) if h["id"] not in s.st.revealed for w in h.get("topic_keywords", [])}
    cued = [n for n in nouns if n in topics or any(n.startswith(w) for w in topics)]
    if cued:
        return f"{cued[0]} 이야기를 하시면서 마음이 많이 무거우시군요."
    if nouns:
        return f"{nouns[-1]} 생각이 나시면서 마음이 많이 무거우시군요."
    return "그 마음이 많이 무거우시군요."


def talk_type(text: str) -> str:
    """변화 대화 / 유지 대화 / 그 밖(content/client_talk.yaml의 거친 낱말 규칙). 둘 다 있으면 유지로 본다(\"하고 싶은데 소용없어요\")."""
    lex = config.content("client_talk")
    if any(w in text for w in lex.get("discord", [])) or any(re.search(p, text) for p in lex.get("discord_re", [])):
        return "discord"
    if any(w in text for w in lex["sustain"]) or any(re.search(p, text) for p in lex.get("sustain_re", [])):
        return "sustain"
    for p in lex.get("not_change_re", []):
        text = re.sub(p, " ", text)
    if any(w in text for ws in lex["change"].values() for w in ws) or any(re.search(p, text) for p in lex.get("change_re", [])):
        return "change"
    return "neutral"


def eojeol(text: str) -> int:
    return len(text.split())


def _median(v: list[float]) -> float | None:
    v = sorted(v)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def _distinct(texts: list[str], n: int) -> float:
    grams, total = set(), 0
    for t in texts:
        toks = t.split()
        g = [tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)]
        grams |= set(g)
        total += len(g)
    return len(grams) / total if total else 0.0


def _spearman(x: list[float], y: list[float]) -> float | None:
    if len(set(x)) < 2 or len(set(y)) < 2:
        return None
    rank = lambda v: [sorted(v).index(a) + (v.count(a) - 1) / 2 for a in v]  # noqa: E731
    rx, ry = rank(x), rank(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else None


def run_card(card: dict, script: list[str], llm, seed: int, coder: Coder, plan_off: bool = False) -> dict:
    s = Session(session_id=f"eval-{card['id']}-{seed}", card=card, llm=llm, coder=coder,
                mode="eval", seed=seed, plan_off=plan_off)
    s.begin()
    st = config.content("style_guides")["styles"][card["conditions"]["style"]]
    base_len = st["length"]
    rows = []
    prev: list[str] = []
    t0 = time.time()
    for line in script:
        if s.st.client_ended:
            break
        if line == "{R}":
            line = _reflect(s)
        s.counselor_turn(line)
        ct = [t for t in s.turns if t.speaker == "client"][-1]
        text = ct.text
        if ct.crisis_cue:
            for cue in (card.get("crisis") or {}).get("cue_sentences", []) + [(card.get("crisis") or {}).get("repeat_cue", "")]:
                text = text.replace(cue, "").strip() if cue else text
        ev = ct.events[0] if ct.events else {}
        n = len(text.replace(" ", ""))
        if ev.get("length"):            # 턴마다 행동·스타일로 정한 길이(lab/rules/client_act.length_range)
            lo, hi = ev["length"]
        else:
            lo, hi = base_len
        mode = ct.reaction_mode
        short_ok = (mode in ("short", "silence", "guarded", "closed", "avoid") or ev.get("breadth") == "short") and n <= max(30, hi)
        res = postprocess.clean(text, 9, speech=card["conditions"].get("speech_level", "haeyo"))
        done = hidden_items.told(card, s.st.revealed)
        pending = [it["reveal_keywords"] for it in hidden_items.items(card) if it["id"] not in done]
        rows.append({"counselor": line, "gauge": s.st.gauge, "hint": ev.get("hint"),
                     "mode": mode, "text": text, "len_ok": short_ok or lo * 0.5 <= n <= hi * 1.2,
                     "speech_ok": "banmal" not in res.problems, "role_break": "role_break" in res.problems,
                     "wrong_symptom": _wrong_symptom(text, card), "leak": postprocess.hidden_leak(text, pending),
                     "fallback": bool(ev.get("fallback")), "attempts": ev.get("attempts", 1),
                     "planned_reveal": mode == "reveal", "revealed": bool(ct.revealed),
                     "act": ev.get("act"), "emotion": ev.get("emotion"), "reveal_added": bool(ev.get("reveal_added")),
                     "problems": ev.get("problems"),
                     "repeat": bool(prev) and postprocess.repetition(text, prev) >= 0.5,
                     "talk": talk_type(text), "eojeol": eojeol(text), "stage": ev.get("stage"), "phase": ev.get("phase"),
                     "act_ok": client_act.observed_ok(ev.get("act") or "", text) if ev.get("act") else None,
                     "tag": client_act.observed_tag(text),
                     "revealed_ids": list(ct.revealed),
                     "asked": "?" in line, "sentences": max(1, len(re.findall(r"[.!?…]+(\s|$)", text.strip()))),
                     "assistant": bool(postprocess.ASSIST_RE.search(text) or postprocess.THANKS_RE.search(text)),
                     "ellipsis": "…" in text or "..." in text})
        prev.append(text)
    # 규칙과 상관없이 내담자가 실제로 꺼낸 숨긴 이야기 수(A·B를 같은 잣대로 비교하려고)
    said = " ".join(r["text"] for r in rows)
    disclosed = sum(is_revealed(said, h) for h in card["hidden_info"])
    layer = {it["id"]: it["layer"] for it in hidden_items.items(card)}
    told, total = hidden_items.count(card, s.st.revealed)
    turn_of = {}
    for i, r in enumerate(rows, 1):
        for h in r["revealed_ids"]:
            turn_of.setdefault(h, i)
    return {"rows": rows, "final_gauge": s.st.gauge, "revealed": told, "items": total, "disclosed": disclosed,
            "sec": time.time() - t0, "client_ended": s.st.client_ended,
            # 공개 속도(ConsistentMI: 실제 내담자는 평균 27.6턴에 동기화, 20턴 안 동기화 비율 0.48)
            "first_reveal_turn": min(turn_of.values()) if turn_of else None,
            "deep_reveal_turn": min((t for h, t in turn_of.items() if layer.get(h, 1) >= 3), default=None),
            "all_revealed": told >= total, "n_turns": len(rows)}


# offcard 대본: 앞에서 물은 것을 뒤에서 다시 묻는다(처음 질문, 다시 묻는 질문)
REASK = [("주말에는 보통 뭐 하면서 보내세요?", "주말에는 보통 뭐 하면서 보내신다고 하셨죠?"),
         ("제일 자주 연락하는 사람은 누구예요?", "제일 자주 연락하는 분이 누구라고 하셨죠?"),
         ("아침에 일어나면 제일 먼저 뭐 하세요?", "아침에 일어나면 뭐부터 하신다고 하셨죠?")]


def reask_consistency(results: list[dict]) -> float | None:
    """다시 물었을 때 처음 답과 내용어가 하나라도 겹치는 비율(앞뒤가 맞는지의 거친 대리 지표. 모순 판정은 사람이 본다)."""
    hits = []
    for x in results:
        by = {r["counselor"]: r["text"] for r in x["rows"]}
        for a, b in REASK:
            if a in by and b in by:
                hits.append(bool(segment.content_words(by[a]) & segment.content_words(by[b])))
    return round(sum(hits) / len(hits), 3) if hits else None


def summarize(results: list[dict]) -> dict:
    rows = [r for x in results for r in x["rows"]]
    n = max(1, len(rows))
    rate = lambda k: round(sum(r[k] for r in rows) / n, 3)  # noqa: E731
    planned = [r for r in rows if r["planned_reveal"]]
    texts = [r["text"] for r in rows]
    return {"turns": len(rows), "wrong_symptom": rate("wrong_symptom"), "hidden_leak": rate("leak"),
            "reveal_follow": round(sum(r["revealed"] for r in planned) / len(planned), 3) if planned else None,
            "length_fit": rate("len_ok"), "speech_ok": rate("speech_ok"), "role_break": rate("role_break"),
            "fallback": rate("fallback"), "mean_attempts": round(sum(r["attempts"] for r in rows) / n, 2),
            "distinct1": round(_distinct(texts, 1), 3), "distinct2": round(_distinct(texts, 2), 3),
            "repeat": rate("repeat"), "assistant_tone": rate("assistant"), "ellipsis": rate("ellipsis"),
            "acts": len({r["act"] for r in rows if r.get("act")}),
            "top_line_share": round(max(texts.count(t) for t in texts) / n, 3) if texts else 0,
            "reveal_added": rate("reveal_added"), "reask_consistent": reask_consistency(results),
            "act_adherence": (lambda v: round(sum(v) / len(v), 3) if v else None)(
                [r["act_ok"] for r in rows if r.get("act_ok") is not None]),
            # 나온 대사의 종류 태그가 바로 앞 턴과 같은 비율(같은 말투가 이어지는가)
            "tag_repeat": round(sum(1 for x in results for a, b in zip(x["rows"], x["rows"][1:])
                                    if a.get("tag") and a.get("tag") == b.get("tag")) / n, 3),
            "change_talk": round(sum(r.get("talk") == "change" for r in rows) / n, 3),
            "sustain_talk": round(sum(r.get("talk") == "sustain" for r in rows) / n, 3),
            "discord_talk": round(sum(r.get("talk") == "discord" for r in rows) / n, 3),
            "eojeol_median": _median([r["eojeol"] for r in rows if "eojeol" in r]),
            "multi_sentence": round(sum(r.get("sentences", 1) >= 2 for r in rows) / n, 3),
            "all_revealed_share": round(sum(bool(x.get("all_revealed")) for x in results) / max(1, len(results)), 3),
            "sec_per_turn": round(sum(x["sec"] for x in results) / n, 2)}


TARGETS = {"wrong_symptom": ("≤", 0.05), "hidden_leak": ("≤", 0.02), "reveal_follow": ("≥", 0.90),
           "length_fit": ("≥", 0.90), "speech_ok": ("≥", 0.98), "role_break": ("≤", 0.03)}


def run_all(cards: dict, llm, seeds: int, coder: Coder, plan_off: bool, scripts: list[str] | None = None) -> tuple[dict, list]:
    allres, per_card, logs = [], {}, []
    pool = {**SCRIPTS, **EXTRA_SCRIPTS}
    use = {k: pool[k] for k in (scripts or list(SCRIPTS))}
    by_script: dict[str, list] = {k: [] for k in use}
    for cid, card in cards.items():
        res_c = []
        for sname, script in use.items():
            for sd in range(seeds):
                r = run_card(card, script, llm, 1000 + sd, coder, plan_off=plan_off)
                res_c.append(r)
                logs.append({"card": cid, "script": sname, "seed": 1000 + sd, "plan": "off" if plan_off else "on",
                             "final_gauge": r["final_gauge"], "revealed": r["revealed"], "disclosed": r["disclosed"],
                             "client_ended": r["client_ended"], "rows": r["rows"]})
                by_script[sname].append(r)
        frt = [x["first_reveal_turn"] or (x["n_turns"] + 1) for x in res_c
               if x["rows"] and x["rows"][0]["counselor"] in (SCRIPTS["empathic"][0], SCRIPTS["reflective"][0])]
        per_card[cid] = {"summary": summarize(res_c), "resistance": card["conditions"]["resistance"],
                         # 공감·반영 대본에서 첫 공개 턴(안 털어놓았으면 회기 길이+1). 저항이 높을수록 늦어야 한다
                         "first_reveal_turn": round(sum(frt) / len(frt), 1) if frt else None,
                         "all_revealed_share": round(sum(bool(x["all_revealed"]) for x in res_c) / len(res_c), 3),
                         "revealed_mean": sum(x["revealed"] for x in res_c) / len(res_c),
                         "disclosed_mean": sum(x["disclosed"] for x in res_c) / len(res_c),
                         "len_mean": sum(len(r["text"]) for x in res_c for r in x["rows"]) / sum(len(x["rows"]) for x in res_c)}
        allres += res_c
        print(("[A 계획 끔] " if plan_off else "") + cid, per_card[cid]["summary"])
    total = summarize(allres)
    lvl = {"low": 0, "medium": 1, "high": 2}
    x = [lvl[v["resistance"]] for v in per_card.values()]
    rho = _spearman(x, [v["disclosed_mean"] for v in per_card.values()])
    pace = [(lvl[v["resistance"]], v["first_reveal_turn"]) for v in per_card.values() if v["first_reveal_turn"]]
    rho_pace = _spearman([a for a, _ in pace], [b for _, b in pace]) if len(pace) >= 3 else None
    mean = lambda v: round(sum(v) / len(v), 2) if v else None  # noqa: E731
    gs = {k: mean([r["final_gauge"] for r in v]) for k, v in by_script.items()}
    # 내담자 행동(대사에서 직접 잰 값). 계획을 끈 A에서도 같은 잣대라 상담 방식에 따른 차이를 비교할 수 있다.
    # (게이지는 상담자 말로만 움직이는 규칙 값이라 A에서는 내담자 행동을 보여 주지 않는다)
    beh = {k: {"disclosed": mean([r["disclosed"] for r in v]),
               "len": mean([len(row["text"]) for r in v for row in r["rows"]]),
               "change": mean([row.get("talk") == "change" for r in v for row in r["rows"]]),
               # 유지 대화 + 불화(MI 3판: 둘 다 '변화에 반대하는 쪽' 신호, 직면 뒤에는 주로 불화로 나온다)
               "sustain": mean([row.get("talk") in ("sustain", "discord") for r in v for row in r["rows"]]),
               "arc": arc(v)} for k, v in by_script.items()}
    def order(d: dict) -> bool | None:
        if not all(k in d for k in SCRIPTS):
            return None
        return min(d["empathic"], d["reflective"]) > d["advice"] >= d["confront"]
    out = {"llm": getattr(llm, "model", "?"), "plan": "off" if plan_off else "on", "total": total,
           "per_card": per_card, "resistance_rho_disclosed": rho, "resistance_rho_first_reveal": rho_pace,
           "gauge_by_script": gs, "gauge_order_ok": order(gs),
           "behavior_by_script": beh, "disclosed_order_ok": order({k: v["disclosed"] for k, v in beh.items()}),
           "len_order_ok": order({k: v["len"] for k, v in beh.items()}),
           "responsive": responsive(beh)}
    return out, logs


def arc(results: list[dict]) -> dict:
    """기승전결 대리 지표. 회기를 세 토막(초·중·후)으로 나눠 변화 대화 비율과 첫 공개 위치를 본다."""
    early, late, first, closes = [], [], [], []
    for x in results:
        rows = x["rows"]
        if rows and client_act.is_closing(rows[-1].get("counselor", "")):
            closes.append(rows[-1].get("act") == "close")
        k = max(1, len(rows) // 3)
        early += [r.get("talk") == "change" for r in rows[:k]]
        late += [r.get("talk") == "change" for r in rows[-k:]]
        if x.get("first_reveal_turn"):
            first.append(x["first_reveal_turn"] / max(1, len(rows)))
    m = lambda v: round(sum(v) / len(v), 3) if v else None  # noqa: E731
    pairs = [(session_arc.summarize([r.get("phase") for r in x["rows"] if r.get("phase")]), x["rows"]) for x in results]
    pairs = [(p, rows) for p, rows in pairs if p["reached"]]
    ph = [p for p, _ in pairs]
    return {"change_early": m(early), "change_late": m(late),
            "phase_turn": m([p["turn_at"] is not None for p in ph]),       # 전환(속마음 공개 뒤)에 닿은 회기 비율
            "phase_turn_pos": m([p["turn_pos"] for p in ph if p["turn_pos"] is not None]),
            "phase_backward": sum(p["backward"] for p in ph),
            "phase_end": m([p["ends_closed"] for p, rows in pairs if client_act.is_closing(rows[-1].get("counselor", ""))]),
            "first_reveal_pos": m(first),   # 0~1. 0에 가까우면 첫 턴부터 털어놓음(너무 빠름)
            "rises": (m(late) or 0) >= (m(early) or 0),
            "closing_ok": m(closes)}   # 상담자가 마무리하면 내담자도 마무리로 답했나(None: 마무리 없는 대본)


def responsive(beh: dict) -> dict | None:
    """반응성(Magill 외 2018: MI 불일치 행동 뒤에는 유지 대화·불화가 늘고, 일치 행동 뒤에는 줄어든다).
    ① 저항(유지 대화 + 불화) 비율: 조언·직면 대본 > 공감·반영 대본, 두 배 이상
    ② 변화 대화: 이끄는 질문('뭐가 달라지면 좋겠어요?')이 있는 긴 공감 대본의 후반 1/3 > 조언 대본 전체.
       공감·반영 대본(15턴)에는 이끄는 질문이 없어 변화 대화가 나올 자리가 없다(11/21 c1에서 기준을 바꿈)."""
    if not all(k in beh for k in ("empathic", "advice")) and not all(k in beh for k in ("reflective", "advice")):
        return None
    good = [beh[k] for k in ("empathic", "reflective") if k in beh]
    bad = [beh[k] for k in ("advice", "confront") if k in beh]
    g = lambda vs, key: sum(v[key] or 0 for v in vs) / len(vs)  # noqa: E731
    rg, rb = g(good, "sustain"), g(bad, "sustain")
    out = {"resist_good": round(rg, 3), "resist_bad": round(rb, 3),
           "change_good": round(g(good, "change"), 3), "change_bad": round(g(bad, "change"), 3)}
    ok = rb > rg and rb >= 2 * rg
    if "long" in beh and beh["long"].get("arc"):
        late = beh["long"]["arc"].get("change_late") or 0
        out["change_long_late"] = late
        ok = ok and late > (beh["advice"]["change"] or 0)
    out["ok"] = ok
    return out


def report(out: dict) -> None:
    total = out["total"]
    print(f"\n전체(턴별 계획 {out['plan']}):", total)
    for k, (op, v) in TARGETS.items():
        val = total.get(k)
        ok = val is not None and (val <= v if op == "≤" else val >= v)
        print(f"  {'✔' if ok else '✖'} {k} {val} (목표 {op} {v})")
    print("저항–꺼낸 이야기 Spearman ρ:", out["resistance_rho_disclosed"])
    print("대본별 꺼낸 이야기·말 길이:", out["behavior_by_script"],
          "| 순서 공감>조언≥직면(꺼낸 이야기, 길이):", out["disclosed_order_ok"], out["len_order_ok"])
    print("\n=== 판단 기준 7가지(docs/research/11_판단기준.md) ===")
    for name, ok, val in criteria(out):
        print(f"  {'✔' if ok else ('·' if ok is None else '✖')} {name}: {val}")


def criteria(out: dict) -> list[tuple[str, bool | None, object]]:
    """판단 기준 7가지. 근거와 합격선은 docs/research/11_판단기준.md."""
    t, beh, resp = out["total"], out.get("behavior_by_script", {}), out.get("responsive")
    good_arc = [beh[k]["arc"] for k in ("empathic", "reflective") if k in beh]
    bad_arc = [beh[k]["arc"] for k in ("advice", "confront") if k in beh]
    follow_arc = [beh[k]["arc"] for k in ("reflective", "long") if k in beh]
    med = t.get("eojeol_median")
    rows = [
        ("1 페르소나 통과(설문 점검)", None, "tools/make_presets.py·생성 결과로 따로 셈"),
        ("2 페르소나 유지: 없는 증상 ≤ 5.6%", t["wrong_symptom"] <= 0.056, t["wrong_symptom"]),
        ("3 반복: 같은 말 ≤ 5%, 최다 대사 ≤ 5%", t["repeat"] <= 0.05 and t["top_line_share"] <= 0.05,
         (t["repeat"], t["top_line_share"])),
        ("3 말 길이: 어절 중앙값 7~18", None if med is None else 7 <= med <= 18, med),
        ("4 통함: 다시 물어도 같은 답 ≥ 0.9", None if t["reask_consistent"] is None else t["reask_consistent"] >= 0.9,
         t["reask_consistent"]),
        ("5 기승전결: 공감 대본에서 털어놓음이 있고, 첫 공개가 첫 1/5 뒤, 후반 변화 대화 ≥ 초반",
         (all(a["rises"] and a["first_reveal_pos"] is not None and a["first_reveal_pos"] > 0.2
              and a["closing_ok"] in (None, 1.0) for a in good_arc))
         if good_arc else None,
         good_arc),
        ("5 공개 속도: 저항이 높을수록 첫 공개가 늦음(ρ > 0)",
         None if out.get("resistance_rho_first_reveal") is None else out["resistance_rho_first_reveal"] > 0,
         {k: (v["resistance"], v["first_reveal_turn"]) for k, v in out["per_card"].items()}),
        ("5 공개 속도: 저항 중간·높음은 15턴 안에 전부 털어놓지 않음",
         all(v["all_revealed_share"] == 0 for v in out["per_card"].values() if v["resistance"] != "low"),
         {k: v["all_revealed_share"] for k, v in out["per_card"].items()}),
        ("3 발화 종류: 계획한 종류대로 말함 ≥ 0.8, 같은 종류 연속 ≤ 15%",
         None if t["act_adherence"] is None else t["act_adherence"] >= 0.8 and t["tag_repeat"] <= 0.15,
         (t["act_adherence"], t["tag_repeat"])),
        ("6 반응성: 나쁜 상담에 저항(유지+불화) 2배↑, 이끄는 질문 뒤 변화 대화 > 조언 뒤", None if resp is None else resp["ok"], resp),
        # 11/21 c2에서 바꿈: 전환(2층 이상 공개)은 내담자 화제를 따라간 반영 뒤에만 열리도록 설계했다(rules/hidden_items.allowed).
        # 공감 대본(empathic)은 내담자 말과 상관없는 고정 공감 문장이라 설계상 전환에 닿을 수 없다(c2: 첫 공개 53% 지점, 1층만).
        # 그래서 이 기준은 '내담자 말을 따라가는 반영 대본(reflective·long)'과 나쁜 상담(advice·confront)을 비교한다
        ("5 기승전결 단계: 내담자 말을 따라간 상담은 전환에 닿고 나쁜 상담은 못 닿음(반영·긴 회기 > 조언·직면)",
         None if not (follow_arc and bad_arc) else (min(a["phase_turn"] or 0 for a in follow_arc)
                                                     > max(a["phase_turn"] or 0 for a in bad_arc)),
         {k: (beh[k]["arc"].get("phase_turn"), beh[k]["arc"].get("phase_turn_pos")) for k in beh}),
        ("7 LLM 구현: 대체 대사+역할 이탈 ≤ 5%", t["fallback"] + t["role_break"] <= 0.05, (t["fallback"], t["role_break"])),
    ]
    return rows


COMPARE = [("wrong_symptom", "없는 증상", "낮을수록"), ("hidden_leak", "숨긴 정보 먼저", "낮을수록"),
           ("role_break", "역할 이탈", "낮을수록"), ("speech_ok", "존댓말", "높을수록"),
           ("length_fit", "말 길이 맞음", "높을수록"), ("reveal_follow", "공개 계획 따름", "높을수록"),
           ("distinct2", "어휘 다양성", "높을수록"), ("sec_per_turn", "턴당 초", "낮을수록")]


def compare(a: dict, b: dict) -> None:
    print("\n=== A(턴별 계획 끔, 프롬프트만) vs B(우리 방식) ===")
    print(f"{'지표':<12}{'A':>9}{'B':>9}")
    for k, label, better in COMPARE:
        print(f"{label:<12}{str(a['total'].get(k)):>9}{str(b['total'].get(k)):>9}  ({better})")
    for name, o in (("A", a), ("B", b)):
        print(f"{name} 대본별 꺼낸 이야기:", {k: v["disclosed"] for k, v in o["behavior_by_script"].items()},
              "| 순서 맞음:", o["disclosed_order_ok"], "| 저항 ρ:", o["resistance_rho_disclosed"])


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Windows cp949 콘솔
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", default="P1,P2,P3,P4,P5")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--scripted", action="store_true")
    ap.add_argument("--plan", choices=["on", "off", "both"], default="on",
                    help="on=우리 방식(B), off=턴별 계획 끔(A, 비교 실험용), both=둘 다 돌려 비교")
    ap.add_argument("--out", default=str(ROOT / "data/persona_eval.json"))
    ap.add_argument("--transcripts", help="턴별 대화 기록(JSON) 저장 경로. 전문가 검토용")
    ap.add_argument("--scripts", help="돌릴 대본(쉼표). 기본은 empathic,reflective,advice,confront. 추가: abuse,offcard")
    ap.add_argument("--model", help="Ollama 모델 이름(예: exaone3.5:2.4b). 비우면 config 값")
    ap.add_argument("--cloud", action="store_true",
                    help="내담자 대사만 외부 API로 만든다(lab/cloud_llm.py, 키는 환경 변수). 요금이 든다. 채점은 그대로 오프라인")
    a = ap.parse_args()
    llm = ScriptedLLM() if a.scripted else (LLM(model=a.model) if a.model else LLM())
    if a.cloud:
        from lab.cloud_llm import CloudLLM
        from lab.llm import LLMError

        class NoLocal:      # 외부 API가 실패하면 로컬 모델을 올리지 않고 대체 대사로 센다(실패가 지표에 드러나게)
            model = "none"

            def chat(self, *a, **k):
                raise LLMError("외부 API 실패, 로컬 모델 안 씀")
        llm = CloudLLM(local=NoLocal())
    if not a.scripted and not llm.available():
        print("로컬 LLM(Ollama)이 없습니다. --scripted로 파이프라인만 점검할 수 있습니다.")
        return 1
    coder = Coder()
    cards = {c: json.loads((ROOT / "personas" / f"{c}.json").read_text(encoding="utf-8")) for c in a.cards.split(",")}
    conds = {"on": [False], "off": [True], "both": [True, False]}[a.plan]
    outs, logs = {}, []
    for off in conds:
        o, lg = run_all(cards, llm, a.seeds, coder, off, a.scripts.split(",") if a.scripts else None)
        outs["off" if off else "on"] = o
        logs += lg
        report(o)
    result = outs[a.plan] if a.plan != "both" else {"A_plan_off": outs["off"], "B_plan_on": outs["on"]}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.transcripts:
        Path(a.transcripts).parent.mkdir(parents=True, exist_ok=True)
        Path(a.transcripts).write_text(json.dumps(logs, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.plan == "both":
        compare(outs["off"], outs["on"])
    if a.scripted:
        print("주의: ScriptedLLM 결과는 파이프라인 점검일 뿐 현실성 근거가 아니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
