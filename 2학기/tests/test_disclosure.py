"""항목별 공개(저항이 내려간 만큼 하나씩 털어놓기) 규칙.

확인하는 것
- 한 번에 하나, 다음 항목까지 2턴, 카드 순서대로, 항목마다 문턱이 조금씩 높다
- 상담사가 묻거나 되짚은 턴에만 나오고, 질문만 되풀이하면 나오지 않는다. 깊은 층은 '깊어짐' 단계에서만
- 피한 화제를 다시 캐물으면 신뢰가 떨어지고, 경계할 때 받아 주면 오른다
- 잠긴 층의 내용은 LLM 프롬프트에 들어가지 않는다
"""
from counsel_eval.coder import Coder, TurnContext
from lab.client import prompt
import json
from pathlib import Path

from lab.rules import client_plan, gauge, hidden_items
from lab.rules.client_plan import Plan

CARD = {
    "id": "T1",
    "conditions": {"state": "depression", "style": "plain", "resistance": "medium", "speech_level": "haeyo"},
    "hidden_info": [
        {"id": "h1", "layer": 1, "p5": "precipitating", "threshold": 33,
         "content": "지난달 회사에서 팀장에게 사람들 앞에서 크게 혼났어요.", "topic_keywords": ["회사", "팀장"],
         "reveal_keywords": ["팀장", "혼났"]},
        {"id": "h2", "layer": 2, "p5": "perpetuating", "threshold": 67,
         "content": "그 뒤로 퇴근하면 방에만 있고 친구 연락도 안 받아요.", "topic_keywords": ["친구", "퇴근"],
         "reveal_keywords": ["연락", "방에만"]},
        {"id": "h3", "layer": 3, "p5": "predisposing", "threshold": 83,
         "content": "어릴 때 아버지가 성적 때문에 저를 자주 무시했어요.", "topic_keywords": ["아버지", "어릴"],
         "reveal_keywords": ["아버지", "무시"]},
        {"id": "h4", "layer": 4, "p5": "core", "threshold": 100,
         "content": "사실 저는 쓸모없는 사람이라고 생각해요.", "topic_keywords": ["쓸모", "가치"],
         "reveal_keywords": ["쓸모없는"]},
    ],
}


THR = [it["threshold"] for it in hidden_items.items(CARD)]
H1 = ["h1-1"]


def test_items_split_presets_and_generated():
    """프리셋은 모두 나눠 둔 표를 쓰고, 새로 만든 카드는 문장·절로 나눈다. 문턱은 시작값에서 조금씩 높아진다."""
    for cid in ("P1", "P2", "P2a", "P2b", "P3", "P4", "P5", "P6", "P7"):
        card = json.loads((Path(__file__).resolve().parents[1] / f"personas/{cid}.json").read_text(encoding="utf-8"))
        its = hidden_items.items(card)
        assert 3 <= len(its) <= 9, cid          # 11/26: 증상 항목은 숨기지 않아 숨긴 항목 수가 줄었다(P7 4개)
        thr = [it["threshold"] for it in its]
        assert thr == sorted(set(thr)) and thr[0] > hidden_items.start_gauge(card) and thr[-1] == 92
        assert max(b - a for a, b in zip(thr, thr[1:])) <= 16          # 한 항목 사이가 넓지 않다(11/26 숨긴 항목이 4~5개인 카드는 12~14)
        for it in its:
            assert any(k in it["content"] for k in it["reveal_keywords"]), it
        assert len({it["content"] for it in its}) == len(its)
    assert hidden_items.split("팀장에게 혼났어요. 그 뒤로 잠을 못 자요") == ["팀장에게 혼났어요", "그 뒤로 잠을 못 자요"]
    assert hidden_items.split("회사에서 크게 혼이 났고, 그 뒤로 잠을 못 자요") == ["회사에서 크게 혼이 났어요", "그 뒤로 잠을 못 자요"]
    assert len(hidden_items.split("친구가 많지만 마음을 털어놓을 곳은 없다")) == 1


def test_needs_resistance_to_go_down_one_by_one():
    say = dict(counselor_text="회사에서 무슨 일이 있으셨어요?", counselor_codes={"OQ"})
    assert client_plan.plan(CARD, THR[0] - 1, 1, 5, set(), [], **say).reveal is None
    p = client_plan.plan(CARD, THR[0], 1, 5, set(), [], **say)
    assert p.reveal["id"] == "h1-1"
    # 저항이 아주 낮아도 한 번에 하나이고, 바로 다음 턴에는 나오지 않는다
    p = client_plan.plan(CARD, 100, 1, 6, {"h1-1", "h1"}, [], since_reveal=1, **say)
    assert p.reveal is None
    p = client_plan.plan(CARD, 100, 1, 7, {"h1-1", "h1"}, [], since_reveal=2, **say)
    assert p.reveal["id"] == "h2-1"
    # 저항이 다시 올라가면 남은 항목은 닫힌다
    assert client_plan.plan(CARD, THR[1] - 1, 1, 8, {"h1-1", "h1"}, [], **say).reveal is None


def test_counselor_must_lead():
    """맞장구·정보만 하거나 질문만 되풀이하면 새 이야기가 나오지 않는다."""
    for codes in (set(), {"GI"}, {"OTHER"}):
        assert client_plan.plan(CARD, 100, 1, 5, set(), [], counselor_codes=codes).reveal is None
    assert client_plan.plan(CARD, 100, 1, 5, set(), [], counselor_codes={"OQ"}, repeating=True).reveal is None
    # 닫힌 질문은 얕은 층의 그 화제를 직접 물을 때만
    assert client_plan.plan(CARD, 100, 1, 5, set(), [], counselor_codes={"CQ"}, counselor_text="잠은 주무세요?").reveal is None
    assert client_plan.plan(CARD, 100, 1, 5, set(), [], counselor_codes={"CQ"}, counselor_text="회사 일인가요?").reveal
    # 그 화제를 짚지 않았으면 조금 기다린 뒤에
    say = dict(counselor_codes={"SR"}, counselor_text="많이 지치셨군요.")
    assert client_plan.plan(CARD, 100, 1, 5, set(), [], waited=0, **say).reveal is None
    assert client_plan.plan(CARD, 100, 1, 5, set(), [], waited=2, **say).reveal


def test_deep_items_only_in_deep_phase():
    done = {"h1", "h2"}
    say = dict(counselor_codes={"SR"}, counselor_text="아버지 이야기가 마음에 걸리시는군요.")
    for ph in ("승", "승2"):
        assert client_plan.plan(CARD, 100, 1, 12, done, [], phase=ph, **say).reveal is None
    for ph in ("전", "전2"):
        assert client_plan.plan(CARD, 100, 1, 12, done, [], phase=ph, **say).reveal["id"] == "h3-1"
    assert client_plan.plan(CARD, 100, 1, 12, done, [], phase="전", counselor_codes={"AF"},
                            counselor_text="아버지 이야기를 해 주셨네요.").reveal is None
    for ph in ("기", "결"):
        assert client_plan.plan(CARD, 100, 1, 12, set(), [], phase=ph, counselor_codes={"OQ"}).reveal is None


def test_blocked_only_before_threshold():
    p = client_plan.plan(CARD, 20, 1, 2, set(), [], counselor_text="회사에서 무슨 일 있으셨어요?", counselor_codes={"OQ"})
    assert p.reveal is None and p.blocked == ["h1"]
    # 한 항목이라도 꺼낸 층을 다시 물으면 피하지 않는다
    card = dict(CARD, hidden_info=[dict(CARD["hidden_info"][0], content="팀장에게 혼났어요. 사람들 앞이라 더 창피했어요")]
                + CARD["hidden_info"][1:])
    p = client_plan.plan(card, 20, 1, 2, {"h1-1"}, [], counselor_text="팀장은 왜 그랬대요?", counselor_codes={"OQ"})
    assert p.blocked == []


def test_closed_and_pullback_block_reveal():
    say = dict(counselor_text="친구가 그립군요.", counselor_codes={"SR"})
    p = client_plan.plan(CARD, 70, 1, 4, {"h1"}, [{"친구"}], closed=True, **say)
    assert p.reveal is None and p.short
    p = client_plan.plan(CARD, 70, 1, 4, {"h1"}, [{"친구"}], pullback=True, **say)
    assert p.reveal is None                           # 깊은 이야기 직후에는 한 턴 물러선다


def test_mark_layer_when_all_items_told():
    card = json.loads((Path(__file__).resolve().parents[1] / "personas/P2.json").read_text(encoding="utf-8"))
    r = hidden_items.mark(card, [], "h1-1")
    assert r == ["h1-1"] and hidden_items.count(card, r) == (1, 7)       # 11/26: '방에서 거의 안 나가요'는 증상이라 숨긴 항목에서 빠짐
    r = hidden_items.mark(card, r, "h1-2")
    assert "h1" in r and hidden_items.count(card, r) == (2, 7)
    assert hidden_items.told(card, ["h1"]) == {"h1-1", "h1-2"}      # 층 id만 있는 옛 기록


def test_breadth_follows_counselor_skill():
    p1 = client_plan.plan(CARD, 50, 1, 3, set(), [], counselor_codes={"CQ"})
    p2 = client_plan.plan(CARD, 50, 1, 3, set(), [], counselor_codes={"CR"})
    assert p1.short and not p2.short and p2.breadth == "expand"


def _step(text, client, ctx_kw, g=50, res="medium", trait=None):
    coded = Coder().classify(text, TurnContext(prev_client=client))
    from counsel_eval import segment
    ctx = gauge.GaugeCtx(segment.content_words(client), set(segment.emotion_words(client)), [], {}, 0, **ctx_kw)
    return gauge.step(g, coded, ctx, res, trait)


def test_pressing_blocked_topic_drops_trust():
    locked = {"h2": ["친구", "퇴근"]}
    r = _step("그래서 친구들은 왜 안 만나세요?", "그건… 그냥요.", {"locked_topics": locked, "blocked": {"h2"}})
    assert r.delta < 0 and r.event in ("drop_small", "drop_big")


def test_respecting_guarded_client_raises_trust():
    r = _step("지금은 그 얘기를 하기가 많이 부담스러우신 것 같아요.", "그건… 별로 말하고 싶지 않아요.",
              {"client_guarded_last": True, "turns_since_rise": 9}, g=33)
    assert r.event == "rise_big" and r.delta > 0


def test_listening_counts_even_when_classifier_is_unsure():
    """실제 상담사 말의 29%가 '판정 불확실'이라 그대로였다. 마음을 헤아리거나 실수를 바로잡은 말은 내려간다(11/24)."""
    felt = _step("굉장히 기분이 많이 상하셨을 것 같은데요.", "길이 막혀서 한참 서 있었어요.", {})
    repair = _step("제가 너무 서둘렀네요.", "별거 아니에요.", {})
    assert felt.delta > 0 and repair.delta > 0
    for say in ("학교가 좀 부담스러운가 봐요.", "요즘 학교는 어때요?"):
        assert _step(say, "그냥 하루하루 비슷하게 지내요.", {}).delta > 0, say
    assert _step("네.", "요즘 좀 그래요.", {}).delta == 0


def test_advice_drop_is_bigger_with_high_resistance():
    lo = _step("운동을 해 보세요.", "요즘 좀 그래요.", {}, res="low")
    hi = _step("운동을 해 보세요.", "요즘 좀 그래요.", {}, res="high")
    assert hi.delta < lo.delta < 0


def test_trait_changes_what_opens_and_what_hurts():
    """같은 말에도 사람(성향)마다 반응이 다르고, 같은 사람이면 늘 같다."""
    say, client, kw = "지금은 그 얘기를 하기가 많이 부담스러우신 것 같아요.", "그건… 별로 말하고 싶지 않아요.",         {"client_guarded_last": True, "turns_since_rise": 9}
    fits = _step(say, client, kw, g=33, trait={"opens_to": "guarded", "sore": "press", "start_shift": 0})
    other = _step(say, client, kw, g=33, trait={"opens_to": "locked", "sore": "press", "start_shift": 0})
    assert fits.delta == 17 and other.delta == 8
    soft = _step("운동을 해 보세요.", "요즘 좀 그래요.", {}, trait={"opens_to": "locked", "sore": "press", "start_shift": 0})
    sore = _step("운동을 해 보세요.", "요즘 좀 그래요.", {}, trait={"opens_to": "locked", "sore": "advice", "start_shift": 0})
    assert sore.delta < soft.delta < 0
    import random
    assert gauge.make_trait(random.Random("trait-G1")) == gauge.make_trait(random.Random("trait-G1"))
    assert gauge.start_value("high", trait={"start_shift": 5}) == gauge.start_value("high") + 5


def test_no_trait_keeps_old_rule():
    r = _step("지금은 그 얘기를 하기가 많이 부담스러우신 것 같아요.", "그건… 별로 말하고 싶지 않아요.",
              {"client_guarded_last": True, "turns_since_rise": 9}, g=33)
    assert r.delta == 17


def test_locked_layers_not_in_prompt():
    card = {
        "conditions": CARD["conditions"] | {"age_band": "young_adult", "gender": "F"},
        "profile": {"alias": "가나", "age": 27, "job": "회사원", "family": "혼자 삼"},
        "chief_complaint": "요즘 아무것도 하기 싫어요.", "recent_event": "팀장에게 혼남", "backstory": "팀장에게 혼났다.",
        "questionnaire": {}, "fact_sheet": {"F1": "나이 27세", "F2": "지난달 팀장에게 혼났다"},
        "formulation": {"presenting": "출근만 겨우 한다", "protective": ["고양이를 돌본다"]},
        "cognitive_model": {"core_belief": "나는 쓸모없는 사람이다"},
        "hidden_info": CARD["hidden_info"],
    }
    import lab.persona.surveys as sv
    orig = (sv.symptom_lines, sv.absent_lines, sv.function_line)
    sv.symptom_lines, sv.absent_lines, sv.function_line = (lambda q: []), (lambda q: []), (lambda q: "출근은 한다")
    try:
        s0 = prompt.system_prompt(card)
        s1 = prompt.system_prompt(card, frozenset({"h1"}))
    finally:
        sv.symptom_lines, sv.absent_lines, sv.function_line = orig
    for h in CARD["hidden_info"]:
        assert h["content"] not in s0
    assert "쓸모없는" not in s0 and "팀장" not in s0      # 핵심 믿음·촉발 사건은 처음에 넣지 않는다
    assert "고양이" in s0 and "팀장에게 혼났다" in s1       # 보호 요인은 있고, 털어놓은 뒤에는 사실이 돌아온다
    tp = prompt.turn_prompt(card, Plan(mode="engaged", band=50), "어떠세요?", [], "", ["h1"])
    assert "지난달 회사에서 팀장에게" in tp and "어릴 때 아버지" not in tp


def test_reveal_detected_when_paraphrased():
    """털어놓을 차례에 LLM이 낱말 일부만 써도(바꿔 말해도) 공개로 본다. 하나도 없으면 아니다."""
    from lab.rules.client_plan import is_revealed
    h = {"reveal_keywords": ["다섯", "면접"]}
    assert is_revealed("그냥… 또 면접에서 떨어졌네요.", h)
    assert not is_revealed("그냥 요즘 좀 힘들어요.", h)


def test_lead_back_after_digression_is_not_topic_shift():
    """내담자가 딴 얘기를 한 뒤 상담사가 주제로 되돌리는 질문은 화제 전환으로 지적하지 않는다(위기 맥락은 그대로 지적)."""
    q, prev = "술자리가 있을 때는 보통 어떻게 되세요?", "아, 근데 오늘 오는 길에 차가 엄청 막혔어요."
    tags = lambda **k: Coder().classify(q, TurnContext(prev_client=prev, **k))[0].tags  # noqa: E731
    assert "SHIFT" in tags()
    assert "SHIFT" not in tags(client_digressed=True)
    assert "SHIFT" in tags(client_digressed=True, crisis_context=True)
