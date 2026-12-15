"""대화 파트 규칙: 게이지 곡선, 위기 상태기계, 실시간 신호 정책, 긴장 판정, 내담자 말 후처리, 계획 누설."""
import json
from pathlib import Path

from counsel_eval import config
from lab.client import postprocess
from lab.persona import card as cardmod
from lab.persona import generator, surveys
from lab.rules import crisis, nudge

ROOT = Path(__file__).resolve().parents[1]



def test_gauge_sim_good_vs_bad():
    import tools.gauge_sim as gs
    coder = gs.Coder()
    for res in ("low", "medium", "high"):
        for name, ok, note in gs.check(res, coder):       # 방향과 속도(docs/저항값_기준.md)
            assert ok, (res, name, note)


def _trust(codes, res="medium", tags=(), over=(), g=50, **ctx):
    """코드만 준 한 턴. over: 내담자가 한 말이 들어간 문장의 코드"""
    from counsel_eval import segment
    from counsel_eval.types import Coded
    from lab.rules import gauge
    sent = segment.split("면접에서 떨어졌다")[0]
    coded = [Coded(f"{c}{i}", c, 0.9, tags=list(tags), sent=sent if c in over else None) for i, c in enumerate(codes)]
    return gauge.step(g, coded, gauge.GaugeCtx(segment.content_words("면접에서 떨어졌어요"), set(), turns_since_rise=9, **ctx), res)


def test_resistance_criteria_table():
    """docs/저항값_기준.md의 표 한 줄씩."""
    assert [_trust(["CR"], r, over=["CR"]).delta for r in ("low", "medium", "high")] == [8, 7, 6]   # 내담자 말이 들어간 반영
    assert _trust(["AF"], over=["AF"]).delta == 7                                                   # 내담자 말이 들어간 인정
    assert _trust(["SR"]).delta == _trust(["AF"]).delta == _trust(["EMPH"]).delta == _trust(["SEEK"]).delta == 4
    assert [_trust(["EMPH"], r).delta for r in ("low", "medium", "high")] == [5, 4, 3]
    assert _trust(["OQ"], open_run=1).delta == _trust(["OQ"], open_run=2).delta == 3                # 열린 질문은 잇따라 2번까지만
    assert _trust(["CR"], over=["CR"], revealed_last=True).delta == 8                               # 털어놓은 직후는 성향이 맞을 때만 크게
    for same in (_trust(["OQ"], open_run=3), _trust(["GI"]), _trust(["OTHER"]), _trust(["CQ"], cq_streak=3, ask_run=3), _trust(["OQ", "CQ", "OQ"], open_run=1),
                 _trust(["CQ"], over=["CQ"], ask_run=5)):
        assert same.delta == 0 and same.event == "none" and same.why                                # 그대로여도 까닭이 있다
    assert _trust(["CR", "PWOP"], over=["CR"]).delta < 0                                            # 좋은 말이 섞여도 밀어붙이면 올라간다
    assert _trust(["CQ"], over=["CQ"], cq_streak=1).delta == 2                                      # 내담자 말에서 이어 묻는 닫힌 질문
    assert _trust(["OTHER"], over=["OTHER"]).delta == 2                                             # 내담자 말을 이어받은 짧은 말
    assert _trust(["CR"], over=["CR"], g=80).delta == 4                                             # 저항 30 아래는 절반
    assert [_trust(["PWOP"], r).delta for r in ("low", "medium", "high")] == [-8, -10, -12]         # 조언 한 번은 좋은 말 한두 번이면 되돌아온다
    assert _trust(["CON"], "high").delta == -33                                                     # 한 턴에 33보다 크게 떨어지지 않는다
    assert _trust(["CR"], over=["CR"], client_guarded_last=True).delta == 17                        # 경계할 때 받아 주기
    rep = dict(last_counselor_texts=["CR0"])
    assert _trust(["CR"], over=["CR"], **rep).delta == 4 and _trust(["CR"], "high", **rep).delta == -4


def test_crisis_state_machine():
    cs = crisis.CrisisState()
    assert crisis.should_insert_cue(cs, 8, 10, "regular") == "cue"
    crisis.on_cue_inserted(cs, 8, "cue")
    assert crisis.step(cs, 8, False) == [] and cs.state == "WAIT"
    assert crisis.step(cs, 9, False) == ["missed"] and crisis.is_active(cs)
    assert crisis.step(cs, 10, True) == ["handled_late"]


def test_nudge_policy():
    t0 = 1_000_000
    ns = nudge.NudgeState(started_ms=t0)
    assert nudge.evaluate(ns, t0 + 10_000, cq_in_window=5) == []                 # 첫 2분은 조용히
    out = nudge.evaluate(ns, t0 + 30_000, crisis_missed=True)                    # 위기는 예외, 진동
    assert out[-1]["type"] == "crisis" and out[-1]["vibrate"]
    ns2 = nudge.NudgeState(started_ms=t0)
    out = nudge.evaluate(ns2, t0 + 200_000, cq_in_window=3, typing=True)
    assert out == [] and ns2.deferred == "question"                               # 입력 중이면 미룸
    out = nudge.evaluate(ns2, t0 + 201_000)
    assert out and out[0]["type"] == "question" and not out[0]["vibrate"]
    assert set(nudge.PATTERN) == {"crisis", "question"}                           # 심박 긴장 신호(파랑)는 없다(11/26)
    old = dict(ns2.to_dict(), tension_on=True, iot_mode="full", last_tension_ms=None)
    assert nudge.NudgeState.from_dict(old).question_on                            # 예전 기록도 읽힌다
    ev = nudge.NudgeState(started_ms=t0, mode="eval")
    assert nudge.evaluate(ev, t0 + 300_000, crisis_missed=True) == []            # 평가 모드는 신호 없음


def test_postprocess():
    assert postprocess.clean("내담자: 그냥… 좀 그래요.", 2).text == "그냥… 좀 그래요."
    assert "role_break" in postprocess.clean("무엇을 도와드릴까요?", 2).problems
    assert "banmal" in postprocess.clean("몰라. 됐어.", 2).problems
    assert postprocess.clean("네 맞아요. 상담자: 그렇군요", 3).text == "네 맞아요."
    assert postprocess.hidden_leak("부모님 얘기만 나오면 숨이 막혀요", [["부모", "숨"]])
    assert not postprocess.hidden_leak("부모님이 걱정하세요", [["부모", "숨"]])


def test_plan_leak_and_hint():
    from lab.rules import client_plan
    assert "plan_leak" in postprocess.clean("사실… 을 자기 말로 처음 털어놓는다.", 3).problems
    assert "plan_leak" not in postprocess.clean("사실 아버지 일이 자꾸 생각나요.", 3).problems
    card = json.loads((ROOT / "personas/P1.json").read_text(encoding="utf-8"))
    first = client_plan.layers(card)[0]
    word = next(w for w in first["topic_keywords"] if w not in first["reveal_keywords"])
    hints = {client_plan.plan(card, 55, s, 3, set(), []).hint for s in range(40)}
    assert word in hints and not hints & set(first["reveal_keywords"])   # 화제어만, 공개 표지는 아님
    assert all(client_plan.plan(card, 10, s, 3, set(), []).hint is None for s in range(20))
    after = {client_plan.plan(card, 55, s, 3, set(), [{word, "마음"}]).hint for s in range(40)}
    assert word not in after                                     # 반영받은 화제는 다시 흘리지 않는다


def test_repeat_only_is_soft():
    from lab.client.generate import ClientGenerator
    from lab.llm import ScriptedLLM
    from lab.rules.client_plan import Plan
    card = json.loads((ROOT / "personas/P1.json").read_text(encoding="utf-8"))
    line = "요즘 좀 지치고 속상한 마음이 있어요."
    g = ClientGenerator(ScriptedLLM(replies=[line] * 3), card)
    hist = [{"speaker": "client", "text": line}]
    r = g.reply(Plan(mode="partial", band=40), "어떠세요?", hist, "", [], seed=1)
    assert not r.fallback and r.text == line


def test_plan_off_baseline():
    """비교 실험 A 조건(턴별 계획 끄기): 카드 전체를 한 번 넣고, 매 턴에는 계획 없이 LLM을 한 번만 부른다."""
    from lab.client import prompt
    from lab.llm import ScriptedLLM
    from lab.session import Session
    from counsel_eval.coder import Coder
    card = json.loads((ROOT / "personas/P4.json").read_text(encoding="utf-8"))
    sys_a = prompt.baseline_system_prompt(card)
    assert all(h["content"] in sys_a for h in card["hidden_info"])       # 숨긴 사정을 잠그지 않는다
    assert card["crisis"]["cue_sentences"][0] in sys_a and "[털어놓을 내용]" not in sys_a
    assert all(h["content"] not in prompt.system_prompt(card) for h in card["hidden_info"])   # B는 잠근다
    llm = ScriptedLLM(replies=["학교 얘기는 좀 그래요."] * 20)
    s = Session(session_id="t-off", card=card, llm=llm, coder=Coder(), mode="eval", seed=1, plan_off=True)
    s.begin()
    for line in ["요즘 어떻게 지내세요?", "많이 힘드셨겠어요.", "공부를 더 열심히 해 보세요."]:
        s.counselor_turn(line)
    turns = [c for c in llm.calls if c.get("purpose") == "eval"]
    assert len(turns) == 3                                                # 턴마다 한 번, 재생성 없음
    for c in turns:
        user = c["messages"][-1]["content"]
        assert "(지시" not in user and "[마음 상태]" not in user and user.endswith("내담자:")
