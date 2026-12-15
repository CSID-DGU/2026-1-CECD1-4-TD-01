"""대화 개선(docs/개선목록_1121.md B·A): 행동 먼저 고르기, 폭언 반응, 비서 말투, 말줄임표, 데이터 패턴·생활 세부."""
import json
import random
from pathlib import Path

from counsel_eval.coder import Coder
from lab.client import postprocess, prompt
from lab.client.generate import strip_ellipsis
from lab.llm import ScriptedLLM
from lab.persona import card as cardmod
from lab.persona import generator
from lab.rules import client_act
from lab.session import Session

ROOT = Path(__file__).resolve().parents[1]


def _card(cid="P4"):
    return json.loads((ROOT / f"personas/{cid}.json").read_text(encoding="utf-8"))


def test_act_not_repeated_back_to_back():
    """직전 2턴에 쓴 행동은 다시 고르지 않는다(PatientAct)."""
    rng = random.Random(1)
    recent: list[str] = []
    for _ in range(40):
        a = client_act.choose("engaged", "plain", "medium", set(), recent, rng)
        assert a not in recent[-2:]
        recent.append(a)
    assert len(set(recent)) >= 5


def test_forced_acts():
    rng = random.Random(0)
    assert client_act.choose("open", "plain", "low", set(), [], rng, reveal=True) == "disclose"
    assert client_act.choose("open", "plain", "low", set(), [], rng, abuse_count=1) == "hurt"
    assert client_act.choose("open", "plain", "low", set(), [], rng, abuse_count=2) == "end"


def test_advice_raises_yes_but():
    """허락 없는 조언 뒤에는 '네, 근데'가 늘어난다."""
    n = sum(client_act.choose("engaged", "plain", "medium", {"PWOP"}, [], random.Random(i)) == "yes_but"
            for i in range(300))
    m = sum(client_act.choose("engaged", "plain", "medium", set(), [], random.Random(i)) == "yes_but"
            for i in range(300))
    assert n > 2 * m


def test_emotion_moves_one_step():
    e = client_act.emotion_step("easing", "abuse")          # 조금 편함 → 서운함은 두 칸 이상 떨어져 있다
    assert e != "hurt" and e in client_act._acts()["emotions"]["easing"]["next"]
    assert client_act.emotion_step("tired", None) == "tired"


def test_length_alternates_bucket():
    rng = random.Random(3)
    lo, hi = client_act.length_range("episode", [30, 80], "mid", rng)
    assert client_act.bucket(lo) != "mid" or client_act.bucket(hi) != "mid"


def test_abuse_hurt_then_end():
    """폭언 1회 → 상처·위축(LLM 안 부름), 2회 → 내담자가 회기를 끝낸다(B10)."""
    llm = ScriptedLLM()
    s = Session(session_id="t-abuse", card=_card(), llm=llm, coder=Coder(), mode="eval", seed=3)
    s.begin()
    s.counselor_turn("무슨 일로 오셨어요?")
    r1 = s.counselor_turn("그냥 포기해라.")
    assert s.st.gauge == 0 and r1["client"]["act"] == "hurt" and not r1["ended"]
    assert r1["client"]["text"] in client_act.act_info("hurt")["pool"]
    r2 = s.counselor_turn("죽어라.")
    assert r2["ended"] and r2["client_ended"] and r2["client"]["act"] == "end"
    rep = s.end()
    flags = {f["flag"] for f in rep["flags"]}
    assert flags & {"ABUSE_SESSION", "CRISIS_ABUSE"}
    assert rep["missed"][0].get("tag") == "ABUSE" or rep["missed"][0]["kind"] == "crisis_miss"


def test_assistant_tone_blocked():
    for t in ["상담자님 말씀처럼 좀 쉬어 볼게요.", "말씀대로 해 볼게요.", "좋은 말씀 감사해요."]:
        assert "assistant_tone" in postprocess.clean(t, 3).problems
    assert "assistant_tone" in postprocess.clean("도와주셔서 감사해요.", 3, allow_thanks=False).problems
    assert not postprocess.clean("그냥 좀 피곤해요.", 3).problems
    # '상담자님,'으로 여는 말이 잦으면 부르는 말만 뗀다
    r = postprocess.clean("상담자님, 그게 잘 안 돼요.", 3, recent=["상담자님, 네."])
    assert r.text == "그게 잘 안 돼요."


def test_strip_ellipsis():
    assert strip_ellipsis("…그냥 좀 그래요...") == "그냥 좀 그래요."
    assert "…" not in strip_ellipsis("그게… 잘 모르겠어요.")


def test_history_drops_repeated_client_line():
    hist = [{"speaker": "counselor", "text": "어때요?"}, {"speaker": "client", "text": "잘 모르겠어요. 그냥 그래요."},
            {"speaker": "counselor", "text": "그렇군요."}, {"speaker": "client", "text": "잘 모르겠어요. 그냥 그래요."}]
    block = prompt.history_block(hist, 8, "")
    assert block.count("잘 모르겠어요. 그냥 그래요.") == 1


def test_turn_prompt_has_act_and_emotion():
    from lab.rules.client_plan import Plan
    p = Plan(mode="engaged", band=50, stage="engaged", act="episode", emotion="tired", length=(30, 60))
    t = prompt.turn_prompt(_card(), p, "주말엔 뭐 하세요?", [], "", [])
    assert "[이번 행동] 구체 일화" in t and "[지금 기분] 지침" in t and "30~60자" in t


def test_patterns_and_life_in_prompt():
    c = _card("P2")
    c["patterns"] = ["DEP01", "DEP02"]
    c["life"] = {"routine": "11시에 일어난다", "people": [{"name": "서연", "relation": "친구", "recent": "카톡"}],
                 "places": ["편의점"], "likes": [], "recent": [], "habits": []}
    sp = prompt.system_prompt(c)
    # DEP01(기운 없음을 생활 장면으로)·말끝 흐림 습관은 실제 상담 데이터(content/state_patterns.yaml)에서 온다
    assert "꼭 해야 하는 것만" in sp and "# 이 사람의 대화 특징" in sp and "# 생활 세부" in sp and "서연(친구)" in sp and "# 말하는 습관" in sp and "말끝을 맺지 않고" in sp
    assert not cardmod.validate(c) or all("생활 세부" not in e for e in cardmod.validate(c))
    bad = dict(c, life=dict(c["life"], recent=["지난주 면접에서 다섯 번째로 떨어짐"]))
    assert any("생활 세부" in e for e in cardmod.validate(bad))


def test_generated_card_gets_patterns_and_life():
    cond = {"state": "anxiety", "age_band": "middle", "gender": "M", "style": "plain", "resistance": "low",
            "crisis_level": 0}
    card = generator.generate(cond, seed=7, llm=None)
    assert card["patterns"] and all(p.startswith("ANX") for p in card["patterns"])
    assert card["life"]["routine"] and card["life"]["people"]


def test_ledger_keeps_details_and_selects_by_topic():
    from lab.client import ledger
    c = _card("P2")
    led = ledger.update([], "주말에는 거의 집에만 있었어요. 그냥요.", c, 2)
    led = ledger.update(led, "어제 서연이랑 편의점에서 잠깐 봤어요.", c, 3)
    assert [x["fact"] for x in led] == ["주말에는 거의 집에만 있었어요.", "어제 서연이랑 편의점에서 잠깐 봤어요."]
    assert ledger.select(led, "주말에는 보통 뭐 하세요?", k=1) == ["주말에는 거의 집에만 있었어요."]
    led = ledger.update(led, "주말에는 거의 집에만 있었어요!", c, 5)      # 거의 같은 문장은 새것으로 바꾼다
    assert len(led) == 2


def test_markdown_echo_and_narration():
    """작은 모델(2.4B)이 상담자 말을 따라 쓰거나 **…**로 감싸거나 해설을 쓰는 경우(2026-11-21 실측)."""
    r = postprocess.clean("상담자: 요즘 어떻게 지내세요?\n\n**내담자:** 아침마다 배가 아파요.", 3)
    assert r.text == "아침마다 배가 아파요." and not r.problems
    assert postprocess.clean("**그냥요, 힘들어요.**", 3).text == "그냥요, 힘들어요."
    assert "narration" in postprocess.clean("상담자가 산책 제안을 하자, 내담자의 반응은 다음과 같습니다: 그냥요.", 3).problems
    assert "assistant_tone" in postprocess.clean("선생님 말씀에 공감해요.", 3).problems


def test_eval_stop_does_not_block_echoed_counselor_line():
    from counsel_eval import config
    for purpose in ("practice", "eval"):
        stop = config.constants()["llm"]["options"][purpose]["stop"]
        assert all(s.startswith("\n") for s in stop), stop


def test_alcohol_card_generated():
    cond = {"state": "alcohol", "age_band": "middle", "gender": "M", "style": "pleasing", "resistance": "medium",
            "crisis_level": 0}
    card = generator.generate(cond, seed=11, llm=None)
    assert card["questionnaire"]["audit"]["band"] == "hazardous"
    assert card["patterns"] and all(p.startswith("ALC") for p in card["patterns"])
    assert not cardmod.validate(card)
    sp = prompt.system_prompt(card)
    assert "지난 1년" in sp and "알코올 중독" not in sp.split("# 금지")[0]


def test_closing_turn_gets_close_act():
    """상담자가 마무리하면 내담자도 새 이야기 없이 마무리로 답한다(기승전결의 '결')."""
    assert client_act.is_closing("오늘 이야기를 정리해 보면, 요즘 많이 지치셨군요.")
    assert client_act.is_closing("다음에는 어떤 이야기를 더 해 보고 싶으세요?")
    assert not client_act.is_closing("요즘 잠은 어떻게 주무세요?")
    assert client_act.choose("open", "plain", "low", set(), [], random.Random(0), reveal=True, closing=True) == "close"
    s = Session(session_id="t-close", card=_card(), llm=ScriptedLLM(), coder=Coder(), mode="eval", seed=4)
    s.begin()
    s.counselor_turn("요즘 어떻게 지내세요?")
    r = s.counselor_turn("오늘 이야기를 정리해 보면, 많이 지치셨던 것 같아요.")
    assert r["client"]["act"] == "close"


def test_question_asks_for_answer_first():
    """질문을 받으면 되묻기·화제 돌리기가 줄고, 답하는 행동이면 '먼저 답하기' 지시가 붙는다."""
    from lab.rules.client_plan import Plan
    q = sum(client_act.choose("hesitant", "plain", "medium", {"OQ"}, [], random.Random(i)) in ("ask_back", "deflect")
            for i in range(400))
    n = sum(client_act.choose("hesitant", "plain", "medium", set(), [], random.Random(i)) in ("ask_back", "deflect")
            for i in range(400))
    assert q < n
    p = Plan(mode="engaged", band=50, stage="engaged", act="surface", asked=True)
    assert "[먼저 답하기]" in prompt.turn_prompt(_card(), p, "주말엔 뭐 하세요?", [], "", [])
    p = Plan(mode="engaged", band=50, stage="engaged", act="refuse", asked=True)
    assert "[먼저 답하기]" not in prompt.turn_prompt(_card(), p, "주말엔 뭐 하세요?", [], "", [])


def test_ledger_keeps_answers_to_questions():
    from lab.client import ledger
    c = _card("P2")
    led = ledger.update([], "그냥 늦잠 자고 드라마 봐요.", c, 2, question="주말에는 보통 뭐 하면서 보내세요?")
    for i in range(20):
        led = ledger.update(led, f"어제 친구랑 {i}번 카페 갔어요.", c, 3 + i)
    assert "그냥 늦잠 자고 드라마 봐요." in ledger.select(led, "주말에는 보통 뭐 하신다고 하셨죠?")


def test_naturalness_checks():
    from lab.client import generate, postprocess
    used = ["그냥요. 오늘도 점심 지나서 일어났어요.", "그냥요, 계속 그래요.", "네, 말하고 나니까 좀 덜 답답하네요."]
    assert "same_opener" in generate.naturalness_problems("그냥요. 며칠째 집에만 있어요.", used, "요즘 어때요?")
    assert "stock_repeat" in generate.naturalness_problems("말하고 나니 좀 낫네요.", used, "어땠어요?")
    old = ["지난 금요일엔 태호랑 회식 2차까지 갔다가 새벽에 들어왔어요.", "네."]
    assert "retell" in generate.naturalness_problems("지난 금요일에 태호랑 회식 2차 갔다가 새벽에 들어왔거든요.", old + ["음"], "오늘 어떠셨어요?")
    # 상담자가 그 일을 다시 물으면 같은 답은 일관성이다
    assert "retell" not in generate.naturalness_problems("지난 금요일에 태호랑 회식 2차 갔다가 새벽에 들어왔거든요.", old + ["음"],
                                                          "금요일 회식 이야기 다시 해 주실래요?")
    assert postprocess.strip_opener("네, 근데요 사실 한두 캔은 아니에요.") == "근데요 사실 한두 캔은 아니에요."
    assert "(" not in postprocess.clean("스터디카페(이용권 끊어 놓고 2주째 안 감) 가다 돌아왔어요.", 3).text


def test_recall_question_brings_back_first_answer():
    """'~라고 하셨죠?'로 앞의 답을 확인하면 그 답을 앞세운다(11/21 c2 다시 묻기 0.83)."""
    from lab.client import ledger
    card = {"life": {"people": [{"name": "서연"}], "places": []}}
    led = ledger.update([], "연락은 거의 안 해요. 엄마가 저녁에 밥 먹으라고 문 두드리는 정도고요.", card, 3,
                        question="제일 자주 연락하는 사람은 누구예요?")
    assert ledger.recall(led, "제일 자주 연락하는 분이 누구라고 하셨죠?")[0].startswith("연락은 거의")
    assert ledger.recall(led, "제일 자주 연락하는 사람은 누구예요?") == []
