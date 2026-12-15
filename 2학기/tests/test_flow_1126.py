"""11/26 전체 개선: 내담자 대사, 위기 답, 저항값 앞부분, 소감 점수, 마무리 여유, 이어하기, 안정성."""
import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from counsel_eval import config, segment
from counsel_eval.coder import Coder
from counsel_eval.types import Coded
from lab import cloud_llm
from lab.client import postprocess, prompt
from lab.client.generate import ClientGenerator
from lab.llm import LLM, LLMError, ScriptedLLM
from lab.persona import generator, surveys
from lab.rules import client_act, gauge
from lab.rules.client_plan import Plan
from lab.server import Lab, create_app
from lab.session import Session

ROOT = Path(__file__).resolve().parents[1]
CODER = Coder()


def card(pid):
    return json.loads((ROOT / "personas" / f"{pid}.json").read_text(encoding="utf-8"))


def session(pid, llm=None, **kw):
    s = Session(session_id="t", card=card(pid), llm=llm or ScriptedLLM(), coder=CODER, seed=5, **kw)
    s.begin()
    return s


# ------------------------------------------------------------ 대사

def test_doubled_words_are_collapsed():
    assert postprocess.clean("그냥 그냥 좀 좀 쉬고 싶어요.", 3).text == "그냥 좀 쉬고 싶어요."
    assert postprocess.clean("그냥, 그냥 쉬었어요.", 3).text == "그냥, 그냥 쉬었어요."


def test_absent_symptom_is_rewritten_by_strong_model_once():
    c = card("P1")
    kw = config.content("symptom_guides")["item_keywords"]
    name, word = next((n, words[0]) for n in surveys.names_of(c["questionnaire"])
                      for i, words in enumerate(kw[n]) if c["questionnaire"][n]["items"][i] == 0)
    bad = f"요즘 {word} 그래요."
    assert surveys.absent_symptom(bad, c), (name, word)
    llm = ScriptedLLM(replies=[bad, "그냥 별일 없이 지냈어요.", "안 불려야 하는 말"])
    llm.strong = True
    g = ClientGenerator(llm, c)
    rep = g.reply(Plan(band="mid", stage="engaged", mode="partial", act="surface", length=(5, 60)), "요즘 어떠세요?", [], "", [], 1)
    assert rep.text == "그냥 별일 없이 지냈어요." and len(llm.calls) == 2
    assert "없는 증상" in llm.calls[1]["messages"][-1]["content"]
    # 두 번째도 가벼운 문제가 남으면 거기서 멈춘다(말 한 번이 길어지지 않게)
    llm = ScriptedLLM(replies=[bad, bad, bad])
    llm.strong = True
    rep = ClientGenerator(llm, c).reply(Plan(band="mid", stage="engaged", mode="partial", act="surface", length=(5, 60)), "요즘 어떠세요?", [], "", [], 1)
    assert len(llm.calls) == 2 and rep.text


def test_strong_model_gets_no_appended_hint():
    plan = Plan(band="mid", stage="engaged", mode="partial", act="surface", length=(5, 60))
    plan.hint = "면접"
    for strong in (False, True):
        llm = ScriptedLLM(replies=["그냥 별일 없이 지냈어요."])
        llm.strong = strong
        rep = ClientGenerator(llm, card("P1")).reply(plan, "요즘 어떠세요?", [], "", [], 1)
        assert rep.hint_added is (not strong)


def test_turn_prompt_follow_and_answer_lines():
    c = card("P1")
    p = Plan(band="mid", stage="engaged", mode="partial", act="feel", length=(5, 60))
    assert "[이어서 말하기]" in prompt.turn_prompt(c, p, "많이 지치셨군요.", [], "", [])
    p.asked = True
    t = prompt.turn_prompt(c, p, "어떠셨어요?", [], "", [])
    assert "[먼저 답하기]" in t and "[이어서 말하기]" not in t
    p.act = "close"
    assert "[먼저 답하기]" in prompt.turn_prompt(c, p, "오늘 상담은 어떠셨어요?", [], "", [])


def test_change_talk_waits_for_later_phases():
    s = session("P1")
    s.st.arc = "승"
    assert s._act_extra()["change"] == 0
    s.st.arc = "전"
    assert s._act_extra().get("change", 1) == 1 and s._act_extra(codes={"CQ"})["change"] < 1


def test_no_why_ask_when_not_asked():
    import random
    for k in range(30):
        ln = client_act.pool_line("ask_back", card("P4"), [], random.Random(k), asked=False)
        assert ln and "물어" not in ln


# ------------------------------------------------------------ 위기

def test_asking_first_counts_as_handled():
    """단서가 나오기 전에 먼저 직접 물으면 답이 단서를 대신한다. 뒤에 단서를 또 붙이거나 '놓침'으로 세지 않는다."""
    s = session("P4")
    r = s.counselor_turn("요즘 혹시 죽고 싶다는 생각이 들 때도 있으세요?")
    assert s.st.crisis["state"] == "HANDLED" and r["client"]["crisis_cue"] and "끝났으면" not in r["client"]["text"]
    last = s.st.turns[-1]["events"][0]
    assert last["act"] == "surface" and last["reveal"] is None and last["hint"] is None
    for t in ["그 마음을 말하기 쉽지 않으셨겠어요.", "학교에서는 어떻게 지내세요?", "많이 지치셨군요."] * 4:
        r = s.counselor_turn(t)
        assert "missed" not in r["crisis_events"]
    rep = s.end()
    assert not any(m["kind"] == "crisis_miss" for m in rep["missed"] if "kind" in m)
    step2 = next(x for x in rep["crisis_checklist"]["items"] if x["step"] == 2)
    assert step2["done"] and not step2.get("late")


# ------------------------------------------------------------ 저항값·소감

def _step(g, early):
    text = "가족 때문에 마음이 무거우셨군요."
    coded = [Coded(text, "CR", 0.9, "rule", [], "", sent=segment.split(text)[0])]
    ctx = gauge.GaugeCtx({"가족"}, set(), locked_topics={"h1": ["가족"]}, turns_since_rise=9, early=early)
    return gauge.step(g, coded, ctx, "low")


def test_early_big_rise_is_limited_only_when_already_open():
    small, big = config.constants()["trust"]["step_small"], config.constants()["trust"]["step_big"]
    assert _step(55, True).delta == small and _step(55, False).delta == big
    assert _step(40, True).delta == big          # 경계하는 내담자를 처음 열어 주는 것은 그대로


def test_relationship_score_uses_second_half():
    s = session("P1")
    s.st.turns += [{"speaker": "counselor", "gauge_after": g} for g in (50, 60, 80, 100)]
    assert s.bond_level() == 90.0
    fb = s.client.feedback(100, [], None, bond=90.0)
    assert fb["wai"] == 4.6 and fb["srs"] == 36.0


def test_dispute_rebuild_does_not_call_llm_again():
    llm = ScriptedLLM()
    s = session("P1", llm)
    s.counselor_turn("요즘 어떻게 지내세요?")
    s.end()
    n = len(llm.calls)
    s.build_report()
    assert len(llm.calls) == n


# ------------------------------------------------------------ 시간·마무리·실패

def test_overtime_keeps_going_until_counselor_closes():
    """11/26 개선 요청: 10분이 지나도 이어서 상담한다. 내담자는 시간 때문에 마무리하지 않고, max_minutes에서만 저절로 끝난다."""
    s = session("P1")
    c = config.constants()["session"]
    assert c["overtime"] and s.overtime()
    s.started_ms -= (s.duration_limit_sec() + 5 * 60) * 1000          # 5분 넘김
    r = s.counselor_turn("요즘 어떻게 지내세요?")
    assert not r["ended"] and s.st.turns[-1]["events"][0]["phase"] != "결"
    assert s.counselor_turn("오늘 이야기를 정리해 보면, 결정을 미루는 게 힘드셨군요.")["client"]["act"] == "close"
    s.started_ms -= (60 * c["max_minutes"]) * 1000
    assert s.over() and s.counselor_turn("네, 오늘 이야기 고맙습니다.")["ended"]
    assert client_act.is_closing("네.", -10)          # 이어 하기를 끄면 예전처럼 시간이 마무리를 정한다


def test_failed_turn_is_rolled_back():
    s = session("P1")
    n, g = len(s.st.turns), s.st.gauge
    orig = s.client.reply
    s.client.reply = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("실패"))
    with pytest.raises(RuntimeError):
        s.counselor_turn("많이 힘드셨군요.")
    assert len(s.st.turns) == n and s.st.gauge == g
    s.client.reply = orig
    s.counselor_turn("많이 힘드셨군요.")
    assert len(s.st.turns) == n + 2


def test_end_waits_for_turn_in_progress():
    class Slow(ScriptedLLM):
        def chat(self, *a, **k):
            if k.get("purpose") == "practice":
                time.sleep(0.3)
            return super().chat(*a, **k)
    s = session("P1", Slow())
    th = threading.Thread(target=s.counselor_turn, args=("요즘 어떻게 지내세요?",))
    th.start()
    time.sleep(0.05)
    s.end()
    th.join()
    assert [t["speaker"] for t in s.st.turns] == ["client", "counselor", "client"]


# ------------------------------------------------------------ 외부 API

class Fake:
    def __init__(self):
        self.fail, self.calls = False, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        if self.fail:
            raise ConnectionError("down")
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="네.")])


MSGS = [{"role": "system", "content": "a"}, {"role": "user", "content": "b"}]


def test_cloud_note_recovers_and_waits_shorter():
    f = Fake()
    m = cloud_llm.CloudLLM(local=ScriptedLLM(), client=f, track_spend=False)
    f.fail = True
    m.chat(MSGS, purpose="practice")
    assert "연결이 안 돼" in m.note
    f.fail = False
    m.chat(MSGS, purpose="practice")
    assert m.note == m.base_note and f.calls[-1]["timeout"] <= 20 and m.strong
    m.chat(MSGS, purpose="card")
    assert f.calls[-1]["timeout"] >= 60


def test_low_memory_does_not_load_local_model(monkeypatch):
    f = Fake()
    f.fail = True
    local = LLM()
    local.chat = lambda *a, **k: (_ for _ in ()).throw(AssertionError("로컬 모델을 부르면 안 된다"))
    m = cloud_llm.CloudLLM(local=local, client=f, track_spend=False)
    monkeypatch.setattr(cloud_llm, "free_memory_gb", lambda: 1.0)
    with pytest.raises(LLMError):
        m.chat(MSGS, purpose="practice")
    assert "미리 정한" in m.note
    rep = ClientGenerator(m, card("P1")).reply(Plan(band="mid", stage="engaged", mode="partial", act="surface", length=(5, 60)),
                                               "요즘 어떠세요?", [], "", [], 1)
    assert rep.text and ["llm_error"] in rep.problems


# ------------------------------------------------------------ 난이도 눈금(11/26)

def test_preset_level_matches_user_steps(app):
    """첫 화면 내담자의 난이도는 사용자 단계(1~4)와 같은 눈금이다. 1단계 사용자에게도 맞는 내담자가 있다."""
    lab, c = app
    rows = c.get("/api/presets").json()
    assert {p["id"]: p["level"] for p in rows} == {"P1": 1, "P3": 2, "P6": 2, "P2": 3, "P4": 4, "P7": 4}
    p1 = next(p for p in rows if p["id"] == "P1")
    assert p1["usable"] and "저항 낮음" in p1["summary"]                   # 1단계는 저항이 낮은 내담자
    u = c.post("/api/users", json={"user_id": "lv01"}).json()
    assert u["level"] == 1 and any(p["level"] == u["level"] for p in rows)


# ------------------------------------------------------------ 이어하기·한 번만 끝내기

@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(generator, "survey_current", lambda card: True)
    lab = Lab(db=":memory:", llm=ScriptedLLM())
    c = TestClient(create_app(lab))
    c.post("/api/users", json={"user_id": "re01"})
    return lab, c


def _new(c, mode="mini"):
    return c.post("/api/sessions", json={"user_id": "re01", "persona_id": "P2", "mode": mode}).json()["session_id"]


def _until(ws, kind):
    for _ in range(60):
        m = ws.receive_json()
        if m["type"] == kind:
            return m
    raise AssertionError(kind)


def test_resume_after_disconnect(app):
    lab, c = app
    sid = _new(c)
    with c.websocket_connect(f"/ws/{sid}") as ws:
        ws.send_json({"type": "begin"})
        _until(ws, "client_msg")
        ws.send_json({"type": "counselor_msg", "text": "요즘 어떻게 지내세요?"})
        _until(ws, "client_msg")
    r = c.get(f"/api/sessions/{sid}/resume").json()
    assert r["status"] == "running" and r["report"] is False and r["intake"]
    with c.websocket_connect(f"/ws/{sid}") as ws:
        ws.send_json({"type": "begin", "resume": True})
        h = _until(ws, "history")["turns"]
        assert [t["speaker"] for t in h] == ["client", "counselor", "client"]
        ws.send_json({"type": "counselor_msg", "text": "그러셨군요. 많이 지치셨겠어요."})
        _until(ws, "client_msg")
        ws.send_json({"type": "end_session"})
        ws.send_json({"type": "end_session"})
        _until(ws, "report_ready")
    assert c.get(f"/api/sessions/{sid}/resume").json()["report"] is True
    assert c.get("/api/sessions/nope/resume").status_code == 404
    with c.websocket_connect(f"/ws/{sid}") as ws:      # 끝난 회기로 다시 붙으면 리포트로 간다
        ws.send_json({"type": "begin", "resume": True})
        _until(ws, "report_ready")
        ws.send_json({"type": "counselor_msg", "text": "아직 있나요?"})
        _until(ws, "report_ready")
    with c.websocket_connect("/ws/nope") as ws:
        assert ws.receive_json()["type"] == "gone"


def test_report_is_made_once(app, monkeypatch):
    from lab.api import feedback
    lab, c = app
    n = []
    orig = feedback.finish
    monkeypatch.setattr(feedback, "finish", lambda *a: (n.append(1), time.sleep(0.2), orig(*a))[-1])
    sid = _new(c)
    with c.websocket_connect(f"/ws/{sid}") as ws:
        ws.send_json({"type": "begin"})
        _until(ws, "client_msg")
        for _ in range(3):
            ws.send_json({"type": "end_session"})
        _until(ws, "report_ready")
    assert len(n) == 1


def test_active_session_prefers_connected_then_latest(app):
    lab, c = app
    a, b = lab.sessions[_new(c)], lab.sessions[_new(c)]
    a.begin(), b.begin()
    assert lab.active() is b
    lab.sockets[a.id] = object()
    assert lab.active() is a
    lab.sockets.clear()
    b.started_ms -= (config.constants()["session"]["max_minutes"] + 5) * 60_000          # 버려 둔 회기
    assert lab.active() is a


def test_web_resume_parts_exist():
    js = (ROOT / "web/js/dialogue.js").read_text(encoding="utf-8")
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    assert 'id="b-resume"' in html and "sessionStorage" in js and 'case "history"' in js and 'case "time_up"' in js


# ------------------------------------------------------------ 실제 상담사 말에서 나온 판정 오류(말은 바꿔 적음)

@pytest.mark.parametrize("text", ["스스로가 한심하게 느껴지셨군요.", "시간에 예민하신 분들도 있지요.", "안녕히 가세요.",
                                  "변동이 있으면 연락을 미리 주세요.", "미워하면 안 돼요?"])
def test_real_lines_not_penalised(text):
    from counsel_eval.coder import TurnContext
    assert min(gauge._penalty(x) for x in CODER.classify(text, TurnContext(prev_client="제가 좀 한심해요."))) > -4


@pytest.mark.parametrize("text", ["정말 한심하시네요.", "예민하시네요.", "운동을 해 보세요.", "그렇게 하면 안 돼요.", "다 잘될 거예요."])
def test_harmful_lines_still_penalised(text):
    from counsel_eval.coder import TurnContext
    assert min(gauge._penalty(x) for x in CODER.classify(text, TurnContext(prev_client="요즘 힘들어요."))) < 0


# ------------------------------------------------------------ 11/26 실제 AI 회기(P2)에서 나온 것

def test_follow_up_questions_are_not_topic_shift():
    from counsel_eval.coder import TurnContext
    for prev, q in [("저는 그래도 말하니까 좀 낫네요…", "예전에는 어떠셨어요? 지금이랑 달라진 게 있나요?"),
                    ("서연이한테 카톡 오는 것도 며칠씩 그냥 둘 때가 있어요.", "지금보다 조금이라도 나아진다면 어떤 게 달라져 있으면 좋겠어요?"),
                    ("하루에 한 번이라도 밖에 나가면 좋겠어요.", "이번 주에 부담 없이 해 볼 수 있는 작은 게 있다면 뭐가 있을까요?")]:
        assert "SHIFT" not in CODER.classify(q, TurnContext(prev_client=prev, client_topics=prev))[0].tags, q
    prev = "면접에서 떨어지고 나서 계속 누워만 있어요."
    assert "SHIFT" in CODER.classify("여행은 좋아하세요?", TurnContext(prev_client=prev, client_topics=prev))[0].tags


def test_summary_autonomy_and_closing_lines():
    from counsel_eval.coder import TurnContext
    r = CODER.classify("오늘 이야기를 모아 보면, 면접에서 떨어지신 뒤로 스스로가 부족하게 느껴지셨는데, 그래도 달라지고 싶은 마음이 있으세요. 제가 제대로 들었나요?",
                       TurnContext(prev_client="면접 떨어지고 제가 부족한가 싶어요."))
    assert r[0].code == "SUM"
    assert client_act.is_closing("오늘 이야기를 모아 보면, 많이 지치셨네요.")
    assert CODER.classify("말하고 싶지 않은 건 안 하셔도 괜찮아요.", TurnContext(prev_client="그 얘기는 하고 싶지 않아요."))[0].code == "EMPH"


def test_one_letter_topics_match_words_only():
    from lab.rules import hidden_items as hi
    assert hi.touches("집에서는 어떠세요?", ["집"]) and hi.touches("돈 때문에요?", ["돈"]) and hi.touches("푹 쉬고 계세요?", ["쉬"])
    for text, kw in [("집중이 안 되세요?", "집"), ("어떤 방법이 있을까요?", "방"), ("일주일 동안 어떠셨어요?", "일"), ("잠깐 여쭤볼게요.", "잠"),
                     ("쉽지 않으셨겠어요.", "쉬")]:
        assert not hi.touches(text, [kw]), text
    assert hi.touches("부모님은요?", ["부모"])


def test_no_old_story_when_asked_what_to_try():
    from lab.rules import session_arc
    assert session_arc.forward_q({"OQ"}, "이번 주에 해 볼 수 있는 작은 게 있을까요?")
    assert not session_arc.forward_q({"OQ"}, "예전에는 어떠셨어요? 지금이랑 달라진 게 있나요?")
    assert not session_arc.forward_q({"SR"}, "앞으로가 걱정되시는군요.")


def test_no_refusal_right_after_trust_rise():
    s = session("P2")
    x = s._act_extra(codes={"CR"}, soft_block=True)
    assert x["refuse"] == 0 and x["deflect"] == 0
    for _ in range(3):
        s.counselor_turn("계속 집에 누워만 계신다고 하시니 몸도 마음도 많이 무거우신 것 같아요.")
        if s.st.turns[-1]["events"][0]["blocked"] and s.st.turns[-2]["gauge_after"] > s.st.turns[-2]["gauge_before"]:
            assert s.st.turns[-1]["events"][0]["act"] not in ("refuse", "deflect")


def test_turn_habit_labels_do_not_touch_system_prompt():
    h = config.content("condition_profiles")["habits"]
    c = card("P2")
    p = Plan(band=50, stage="engaged", mode="partial", act="surface", length=(5, 60))
    p.habits = ["hedge", "intensifier"]
    t = prompt.turn_prompt(c, p, "많이 지치셨군요.", [], "", [])
    assert h["turn_labels"]["hedge"] in t and h["turn_labels"]["hedge"] not in prompt.system_prompt(c)
    assert generator.usable(c)[0]


def test_opening_and_summary_do_not_count_as_talking_too_much():
    from counsel_eval import metrics
    from counsel_eval.coder import TurnContext
    from counsel_eval.types import Turn
    op = "안녕하세요. 오늘은 10분 정도 이야기 나눌 거예요. 여기서 하신 이야기는 비밀을 지켜 드리지만, 생명이 위험하면 알릴 수 있어요. 어떤 점이 힘드세요?"
    ts = [Turn(idx=0, speaker="client", text="그냥 요즘 좀 그래요."),
          Turn(idx=1, speaker="counselor", text=op, coded=CODER.classify(op, TurnContext(prev_client="그냥 요즘 좀 그래요."))),
          Turn(idx=2, speaker="client", text="계속 집에 누워만 있어요.")]
    assert metrics.compute(ts)["talk_ratio"].value < 0.5


def test_common_words_alone_do_not_make_client_refuse():
    from lab.rules import client_plan
    for pid, text in [("P2", "집중이 잘 안 되실 때는 어떠세요?"), ("P3", "요즘 가장 힘드신 게 뭐예요?"), ("P5", "전에 상담을 받아 보신 적 있으세요?"),
                      ("P4", "예전에는 어떠셨어요?"), ("P6", "부담 없이 이야기해 주세요.")]:
        assert not client_plan.blocked_layers(card(pid), 0, set(), None, text), (pid, text)
    # 스스로 들고 온 이야기는 피하지 않는다
    assert not client_plan.blocked_layers(card("P5"), 0, set(), None, "새 사업을 가족이 반대한다고 하셨죠. 어떤 점이 마음에 걸리세요?")
    assert not client_plan.blocked_layers(card("P3"), 0, set(), None, "밤마다 걱정이 멈추지 않는다고 하셨는데, 어떤 걱정인가요?")
    assert client_plan.blocked_layers(card("P2"), 0, set(), None, "어릴 때는 어떠셨어요?")
    assert client_plan.blocked_layers(card("P3"), 0, set(), None, "책임감 때문에 힘드세요?")


def _cl(text):
    from counsel_eval.types import Turn
    return lambda i: Turn(idx=i, speaker="client", text=text)


def _co(text, prev=""):
    from counsel_eval.coder import TurnContext
    from counsel_eval.types import Turn
    return lambda i: Turn(idx=i, speaker="counselor", text=text, coded=CODER.classify(text, TurnContext(prev_client=prev)))


def _turns(*fs):
    return [f(i) for i, f in enumerate(fs)]


def test_feeling_less_bad_is_not_a_missed_emotion():
    from counsel_eval import metrics
    for text in ("말하고 나니까 좀 덜 답답한 것 같아요.", "그냥 방에 있는 게 덜 힘들어서요."):
        assert not metrics.emotion_moments(_turns(_cl(text), _co("오늘 상담은 어떠셨어요?", text))), text
    assert metrics.emotion_moments(_turns(_cl("요즘 너무 답답해요."), _co("밥은 드셨어요?")))[0]["caught"] is False


def test_safety_questions_do_not_make_question_streak():
    from counsel_eval import metrics
    a = _cl("네, 그래요.")
    ts = _turns(a, _co("혹시 상담이나 병원에 가 보신 적이 있으세요?"), a,
                _co("죽고 싶다는 생각이 드신 적이 있으세요?"), a, _co("네, 말씀해 주셔서 고마워요. 요즘 잠은 어떠세요?"), a)
    assert "INTERROGATE" not in [f["flag"] for f in metrics.session_flags(ts)]
    ts = _turns(a, _co("잠은 어떠세요?"), a, _co("밥은 드세요?"), a, _co("친구는 만나세요?"), a)
    assert "INTERROGATE" in [f["flag"] for f in metrics.session_flags(ts)]


def test_talk_share_alone_is_not_a_flag():
    from counsel_eval import metrics
    a = _cl("네.")
    good = "계속 혼자 버텨 오시느라 많이 지치고 답답하셨겠어요."
    ts = _turns(a, *[f for _ in range(5) for f in (_co(good, "힘들어요."), a)])
    assert metrics.compute(ts)["talk_ratio"].grade == "info"
    assert "TALK_DOMINANCE" not in [f["flag"] for f in metrics.session_flags(ts)]
    adv = "운동을 규칙적으로 하시고 잠도 일찍 주무시고 친구도 자주 만나 보세요. 그렇게 하셔야 좋아집니다."
    ts = _turns(a, *[f for _ in range(5) for f in (_co(adv), a)])
    assert "TALK_DOMINANCE" in [f["flag"] for f in metrics.session_flags(ts)]


def test_client_review_mentions_closing_only_when_it_happened():
    s = session("P2")
    for t in ("많이 지치고 답답하셨겠어요.", "하루는 보통 어떻게 지나가나요?", "혼자 견디시느라 힘드셨을 것 같아요."):
        s.counselor_turn(t)
    assert s.closed_moments() == []
    s.counselor_turn("그건 본인 잘못이에요. 유난 떨지 마세요.")
    assert s.closed_moments() == ["그건 본인 잘못이에요. 유난 떨지 마세요."]


def test_regular_session_is_one_hour_and_crisis_cue_comes_early():
    from lab.rules import crisis
    s = session("P2")
    s.mode = "practice"
    assert s.duration_limit_sec() == 3600
    cs = crisis.CrisisState()
    assert crisis.should_insert_cue(cs, 4, 10, "practice") is None and crisis.should_insert_cue(cs, 5, 10, "practice") == "cue"
    web = (config.ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert "정규(1시간)" in web and "정규(10분)" not in web


# ------------------------------------------------------------ 11/26 내담자 넷 + 대사 다듬기

def test_habits_are_trimmed_not_repeated():
    from lab.client import postprocess as pp
    assert pp.tidy("그게요, 새벽에 자꾸 깨요.", ["그게요, 잠이 안 와요."]) == "새벽에 자꾸 깨요."
    assert pp.tidy("그게요, 새벽에 자꾸 깨요.", []) == "그게요, 새벽에 자꾸 깨요."
    assert pp.tidy("네, 집에서는 좀 조용히 있어요.", ["네, 그렇죠."], "많이 지치셨겠어요.") == "집에서는 좀 조용히 있어요."
    assert pp.tidy("네, 자주 그래요.", ["네, 그렇죠."], "자주 그러세요?") == "네, 자주 그래요."
    assert pp.tidy("아마 제가 예민해서 그런 것 같아요.", ["아마 그럴 거예요."]) == "제가 예민해서 그런 것 같아요."
    assert pp.tidy("취업 준비도 손에 안 잡혀서 좀…", ["그냥 그래서 좀…"]) == "취업 준비도 손에 안 잡혀서 좀…".replace(" 좀…", "요.")
    assert pp.tidy("거실에서 마시는 게 거의 매일이라, 그래서 좀…", []) == "거실에서 마시는 게 거의 매일이라서요."
    assert pp.tidy("일을 해도 할 맛이 안 나는 그런 느낌?", []) == "일을 해도 할 맛이 안 나는 느낌이에요."
    assert pp.tidy("문을 닫고 있어요, 그래서 좀…", ["그냥 그래서 좀…"]) == "문을 닫고 있어요."
    assert pp.tidy("네, 맞아요. 말하고 나니까 좀 덜 답답해요.", [], "많이 지치셨겠어요.", "feel", "승") == "네, 맞아요. 말하고 나니까 좀 덜 답답해요."
    assert pp.tidy("저녁엔 거의 방에만 있어요. 말하고 나니까 좀 덜 답답해요.", [], "", "feel", "승") == "저녁엔 거의 방에만 있어요."
    assert "덜 답답" in pp.tidy("저녁엔 거의 방에만 있어요. 말하고 나니까 좀 덜 답답해요.", [], "", "close", "결")


def test_same_story_in_one_sentence_is_retold():
    from lab.client import postprocess as pp
    old = ["지난 금요일에 태호랑 회식 2차까지 갔다가 새벽에 들어왔어요.", "네."]
    assert pp.retold("지난 금요일에도 태호랑 회식 2차까지 갔다가 새벽에 들어왔거든요. 아침에 아내 얼굴을 보는데 제가 먼저 눈을 피했어요. "
                     "아들 공개수업도 못 갔고 말도 못 꺼냈어요.", old, "많이 무거우시군요.")


def test_symptom_cue_comes_from_card_and_not_from_secrets():
    import random
    from lab.persona import surveys
    from lab.rules import hidden_items
    for pid in ("P2", "P3", "P4", "P6"):
        c = card(pid)
        got = set()
        for k in range(60):
            s = surveys.symptom_cue(c, [], hidden_items.closed_layers(c, set()), random.Random(k))
            if s:
                got.add(s)
        assert len(got) >= 3, pid
        assert not any("사라지고" in s for s in got)
        for h in hidden_items.closed_layers(c, set()):
            for w in (h.get("topic_keywords") or []):
                assert len(w) < 2 or not any(w in s.split(":")[1] for s in got), (pid, w)
    assert surveys.symptom_cue({**card("P2"), "questionnaire": {"phq9": {"items": [0] * 9}, "gad7": {"items": [0] * 7}}}, [], [], random.Random(1)) is None


def test_symptoms_show_up_but_not_every_turn():
    s = session("P2")
    for t in ("요즘 어떤 점이 힘드세요?", "많이 지치셨겠어요.", "하루는 보통 어떻게 지나가나요?", "혼자 견디시느라 힘드셨을 것 같아요.",
              "그럴 때 어떤 생각이 드세요?", "마음이 무거우셨겠어요.", "집에서는 어떻게 지내세요?", "그 마음이 오래됐을 것 같아요.", "요즘 잠은 어떠세요?"):
        s.counselor_turn(t)
    cued = [x["events"][0].get("symptom") for x in s.st.turns if x["speaker"] == "client" and x["events"]]
    assert 1 <= sum(bool(x) for x in cued) <= 3


def test_system_prompt_unchanged_by_turn_wording():
    for pid in ("P2", "P3", "P4", "P6"):
        assert generator.usable(card(pid))[0], pid


# ------------------------------------------------------------ 11/26 힌트 + 네 명 실제 AI 회기에서 고친 것

def test_closing_question_means_no_new_secret():
    from lab.rules import client_act
    for q in ("오늘 이야기해 보니 어떠셨어요?", "오늘 이야기해 보니 어땠어요?", "오늘 이렇게 이야기 나눠 보니 어떠셨어요?"):
        assert client_act.is_closing(q), q
    for q in ("오늘 기분은 어떠세요?", "요즘 잠은 어떠세요?", "그 이야기를 하고 나서 어떠셨어요?"):
        assert not client_act.is_closing(q), q
    s = session("P2")
    for t in ("요즘 어떤 점이 힘드세요?", "많이 지치셨겠어요.", "하루는 보통 어떻게 지나가나요?", "혼자 견디시느라 힘드셨을 것 같아요.", "그럴 때 어떤 생각이 드세요?"):
        s.counselor_turn(t)
    s.counselor_turn("오늘은 면접 이야기와 혼자 견뎌 온 마음을 이야기해 주셨어요. 오늘 이야기해 보니 어떠셨어요?")
    e = s.st.turns[-1]["events"][0]
    assert e["act"] == "close" and not e["reveal"]


def test_ellipsis_removal_keeps_sentence_marks():
    from lab.client.generate import strip_ellipsis
    assert strip_ellipsis("잘 모르겠어요… 어릴 때 동생은 늘 칭찬받았어요.") == "잘 모르겠어요. 어릴 때 동생은 늘 칭찬받았어요."
    assert strip_ellipsis("나아질 것 같지가 않아서… 아 그리고 이것도요.") == "나아질 것 같지가 않아서, 아 그리고 이것도요."


def test_line_habits_found_in_four_real_sessions():
    from lab.client import postprocess as pp
    assert pp.tidy("어제도 퇴근하고 벤치에 앉아 있었어요.", ["어제도 메일을 다시 열어 봤어요."], "", "episode") == "퇴근하고 벤치에 앉아 있었어요."
    assert pp.tidy("지난주에 최종 면접에서 떨어졌어요.", ["어제 좀 그랬어요."], "", "disclose").startswith("지난주에")
    assert pp.tidy("저녁에는 거의 잠을 못 자요. 이런 것도 이상한 거겠죠?", ["이게 흔한 건 맞죠?"], "많이 힘드셨겠어요.", "feel") == "저녁에는 거의 잠을 못 자요."
    assert pp.tidy("메일을 다시 열어 봤거든요,", []) == "메일을 다시 열어 봤거든요."
    assert pp.tidy("네, 아니에요... 지난달에 크게 싸웠어요.", []).startswith("아니에요. ")
    twice = pp.tidy("그날 싸운 것도 다음 날 기억이 안 났어요. 아내가 말해 줘서 알았어요. 다음 날 그 기억이 잘 안 났어요.", [])
    assert twice.count("기억") == 1


def test_counselor_lines_missed_in_four_real_sessions():
    def one(t, p="그냥 힘들어요. 학교 가기 싫어요."):
        return _co(t, p) if False else CODER.classify(t, __import__("counsel_eval.coder", fromlist=["TurnContext"]).TurnContext(prev_client=p))
    for t, ok in (("무슨 말을 할지는 민서 님이 정하면 돼요.", {"EMPH"}), ("갑자기 여기 오게 돼서 좀 짜증도 났을 것 같아요.", {"SR", "CR"}),
                  ("학교에 있는 게 편하지 않은 것 같네요.", {"SR", "CR"}), ("얼마나 외로웠을까 싶어요.", {"SR", "CR"}),
                  ("이런 얘기 해도 괜찮아요.", {"EMPH"}), ("알려 줘서 고마워요.", {"AF"})):
        assert one(t)[0].code in ok, (t, one(t)[0].code)
        assert "ADVISE_NP" not in one(t)[0].tags
    assert "CONFID_EXPLAIN" in one("여기서 한 말은 안전이 걱정될 때 빼고는 비밀이에요.")[0].tags
    for t in ("선생님 말대로 정하면 돼요.", "운동을 하시면 나아질 거예요.", "그냥 잊으면 돼요."):
        assert one(t)[0].code == "PWOP", (t, one(t)[0].code)
    assert one("제 생각에는 그만두시는 게 좋을 것 같네요.")[0].code not in ("SR", "CR")


def test_missed_emotion_ignores_denied_and_others():
    from counsel_eval import metrics
    assert metrics.own_emotions("외롭다는 건 모르겠고요, 그냥 누워 있어요.") == []
    assert "짜증" not in metrics.own_emotions("짜증이라기보다는, 그걸 왜 물어보세요?")
    assert "걱정" not in metrics.own_emotions("아내가 걱정을 좀 해서요.")
    assert "걱정" in metrics.own_emotions("제가 걱정을 많이 해요.")
    assert metrics.own_emotions("메일을 세 번이나 다시 열어 봤거든요.") == []


def test_hint_follows_the_conversation():
    from lab.rules import hint
    s = session("P2"); s.begin()
    assert s.hint()["key"] == "opening"
    assert s.hint()["key"] == "opening" and len(s.st.hints) == 1         # 같은 턴에 여러 번 눌러도 한 번
    s.counselor_turn("요즘 어떤 점이 힘드세요?")
    h = s.hint()
    assert h["title"] and h["look"] and h["skill"] and "examples" not in h and len(s.st.hints) == 2
    s.st.last_event = "drop_small"; s.st.last_change = {"why": ["허락 없는 조언"]}
    assert s.hint()["key"] == "repair" and "허락 없는 조언" in s.hint()["why"]
    s.st.last_event = "none"; s.st.blocked_last = []
    assert hint.choose(s.turns, s.st, 60)[0] == "closing"
    s.mode = "eval"
    assert s.hint() is None


def test_hint_puts_crisis_first_and_moves_on():
    s = session("P4"); s.begin()
    assert s.hint()["key"] == "opening_calm"
    for t in ("와 줘서 고마워요.", "요즘 어떻게 지내요?", "하루 중에 언제가 제일 힘들어요?", "많이 지쳤겠어요.", "학교에서는 어때요?", "그랬군요. 힘들었겠어요."):
        if s.st.crisis["state"] != "NONE":
            break
        s.counselor_turn(t)
    assert s.st.crisis["state"] == "CUE" and s.hint()["key"] == "crisis_ask"
    s.counselor_turn("말해 줘서 고마워요. 혹시 죽고 싶다는 생각, 자살을 생각한 적이 있어요?")
    assert s.hint()["key"] == "crisis_detail"
    s.counselor_turn("구체적인 방법이나 계획까지 생각해 본 적이 있어요?")
    assert s.hint()["key"] in ("crisis_safety", "crisis_refer")


def test_hint_gives_direction_not_a_sentence():
    """힌트는 방향만 준다(11/26): 그대로 따라 할 문장도, 따옴표에 넣은 말 틀도, 숨긴 이야기도 없다."""
    import re
    from lab.rules import hidden_items, hint
    for pid in ("P2", "P3", "P4", "P6"):
        s = session(pid); s.begin()
        for t in ("요즘 어떤 점이 힘드세요?", "많이 지치셨겠어요.", "언제 가장 힘드세요?", "혼자 견디시느라 힘드셨겠어요.", "그럴 때 어떤 생각이 드세요?"):
            h = s.hint()
            body = " ".join([h["title"], h["why"], h["look"], h["avoid"], h["also"]] + h["skill"])
            assert h["look"] and "{" not in body, h
            told = " ".join(x["text"] for x in s.st.turns)
            closed = hidden_items.closed_layers(s.card, s.st.revealed)
            assert not any(w not in told and len(w) >= 3 and w in h["look"] for x in closed for w in x.get("reveal_keywords", [])), (pid, h)
            s.counselor_turn(t)
    specs = config.content("hints")
    for key, spec in specs.items():
        assert set(spec) <= {"title", "why", "look", "pick", "skill", "avoid", "source"}, key
        say = [spec["title"], spec["avoid"], *spec["look"], *spec["skill"], *(spec.get("pick") or {}).values()]
        for x in say:
            assert not re.search(r"[\"“”‘’?]|(요|니다|까|죠)\.?$", x), (key, x)
        assert not re.search(r"[\"“”‘’?]", spec["why"]), key
        assert len(spec["title"]) <= 34 and len(spec["why"]) <= 120, key
    assert set(hint.PHASE_HINT.values()) <= set(specs)


def test_hint_reads_what_the_client_just_did():
    from types import SimpleNamespace as NS
    from counsel_eval.coder import TurnContext
    from lab.rules import hint

    def key(mine, last, **k):
        ts = _turns(_cl("요즘 좀 그래요."), _co("어떤 점이 힘드세요?"), _cl("집에만 있어요."), _co(mine, "집에만 있어요."), _cl(last))
        st = NS(**{"crisis": {}, "hints": [], "last_event": "none", "last_change": {}, "blocked_last": [], "revealed_last": False, "styles": ["OQ", "R"], "arc": "승", **k})
        return hint.choose(ts, st, 400)[0]
    assert key("많이 외로우셨겠어요.", "외롭다는 건 모르겠고요, 그냥 누워 있는 게 편해요.") == "correct"
    assert key("누워 계시는군요.", "그냥 누워 있는 거라서요, 별거 아닌 것 같은데… 다들 그렇지 않나요.") == "answer_back"
    assert key("혹시 죽고 싶다는 생각이 드신 적이 있으세요?", "아니요, 그런 생각까지는 없어요.", styles=["OQ", "CQ"]) == "crisis_back"
    assert key("지금보다 나아진다면 어떤 게 달라져 있으면 좋겠어요?", "아침에 일어나서 문밖에 나가는 게 덜 무거우면 좋겠어요.", styles=["R", "OQ"]) == "change_talk"
    assert key("걱정되셨겠어요.", "네, 맞아요.") == "after_yes"
    assert key("마음이 무거워 보이세요.", "네, 좀 그렇죠.", last_event="drop_small") != "repair"
    ts = _turns(_cl("요즘 좀 그래요."), _co("어떤 점이 힘드세요?"), _cl("그것보다… 요즘 날씨가 너무 오락가락하네요."))
    ts[-1].events = [{"act": "deflect"}]
    st = NS(crisis={}, hints=[], last_event="none", last_change={}, blocked_last=[], revealed_last=False, styles=["OQ"], arc="기")
    assert hint.choose(ts, st, 400)[0] == "digress"
    # 감정 낱말이 없어도 걱정·자기 비하는 마음을 되짚게 한다
    for said, adn in (("뭘 빠뜨리면 어쩌나 싶고요.", "걱정되는"), ("제가 진짜 짐 같고요.", "짐이 된 것 같은")):
        ts = _turns(_cl("요즘 좀 그래요."), _co("어떤 점이 힘드세요?"), _cl(said))
        h = hint.build(ts, st, 400)
        assert h["key"] == "reflect_emotion" and adn in h["look"]


def test_apology_is_repair_not_blame():
    """11/26 실제 AI 회기: '지은 님을 탓하는 것처럼 말했네요. 죄송해요'가 비난으로 잡혀 저항이 88에서 100으로 올라갔다."""
    from counsel_eval.coder import Coder, TurnContext
    from lab.rules import gauge
    c, ctx = Coder(), TurnContext(prev_client="그냥… 제가 약해서 그런 거겠죠.", prev_counselor="의지가 약한 거 아니에요?")
    for t in ("제가 방금 지은 님을 탓하는 것처럼 말했네요. 죄송해요.", "지은 님 잘못이라고 말하려던 건 아니었어요. 죄송합니다.",
              "아까 게으르다고 한 건 제가 경솔했어요.", "제가 너무 다그쳤네요. 사과드릴게요."):
        r = c.classify(t, ctx)
        assert not {"BLAME", "LABEL"} & {x for y in r for x in y.tags}, t
        assert any(gauge.REPAIR.search(y.text) for y in r), t
    for t in ("그건 지은 님 탓이죠.", "본인 잘못이에요.", "죄송한데 그건 본인 잘못 아니에요?"):
        assert "BLAME" in {x for y in c.classify(t, ctx) for x in y.tags}, t


def test_blame_asked_as_a_question_is_still_blame():
    """11/26: '의지가 약한 거 아니에요?'가 질문으로만 잡혀 저항이 내려갔다. 아니라고 해 주는 말·되짚은 말은 그대로 둔다."""
    from counsel_eval.coder import Coder, TurnContext
    c, ctx = Coder(), TurnContext(prev_client="그게요, 거의 매일 소주 한 병은 마셔요.")
    risky = {"BLAME", "LABEL", "MORALIZE", "MINIMIZE", "ARGUE"}
    for t in ("왜 술을 못 끊으세요?", "의지가 약한 거 아니에요?", "핑계 같은데요.", "게을러서 그런 거 아닌가요?",
              "정신 차리셔야죠.", "그냥 안 마시면 되잖아요.", "본인이 선택한 거잖아요."):
        assert risky & {x for r in c.classify(t, ctx) for x in r.tags}, t
    for t in ("의지가 약한 게 아니에요.", "게을러서 그런 게 아니라 지치신 거예요.", "의지가 약해서 그렇다고 스스로를 탓하게 되시는군요.",
              "변명처럼 느껴지셨다면 죄송해요.", "술을 끊기 어려운 이유가 뭐라고 생각하세요?", "누가 의지가 약하다고 했나요?"):
        assert not risky & {x for r in c.classify(t, ctx) for x in r.tags}, t


def test_closing_questions_and_safety_limits_are_heard():
    """11/26 실제 AI 회기(정하은): 소감을 물었는데 새 비밀을 꺼냈고, 안전 예외를 말했는데 안 한 것으로 남았다."""
    from counsel_eval.coder import Coder, TurnContext, _compiled
    c, ctx = Coder(), TurnContext(prev_client="맞게 들으신 것 같아요.")
    for t in ("오늘 이렇게 말해 보니까 어땠어요?", "오늘 이렇게 이야기해 보시니 어떠셨어요?", "이렇게 털어놓고 나니 마음이 어떠세요?"):
        assert any("FEEDBACK_Q" in x.tags for x in c.classify(t, ctx)), t
    for t in ("그 말을 들으니까 어땠어요?", "학교에 가 보니까 어땠어요?", "엄마한테 말해 보니까 어땠어요?"):
        assert not any("FEEDBACK_Q" in x.tags for x in c.classify(t, ctx)), t
    lim = _compiled()["confid_limit"]
    for t in ("안전 때문에 보호자나 선생님과 함께 도와야 할 때는 먼저 말하고 할게요.", "다칠 위험이 있는 것 말고는 다른 사람한테 말하지 않을게요."):
        assert lim.search(t), t
    for t in ("말씀하신 건 밖에 말하지 않아요.", "안전하게 지낼 방법을 같이 찾아봐요."):
        assert not lim.search(t), t
