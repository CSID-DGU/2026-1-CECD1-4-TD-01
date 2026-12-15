"""11/26 실제 AI 회기 두 번에서 나온 판정 오류. 흔한 상담 말이 조언·비난·화제 전환으로 잡히지 않고, 해로운 말은 계속 잡힌다."""
import pytest

from counsel_eval.coder import Coder, TurnContext
from counsel_eval.metrics import emotion_moments, must_say
from counsel_eval.types import Turn
from lab.rules import gauge
from lab.session import Session
from lab.llm import ScriptedLLM

C = Coder()


def low(text, prev="", **kw):
    r = C.classify(text, TurnContext(prev_client=prev, **kw))
    return min(gauge._penalty(x) for x in r), r


@pytest.mark.parametrize("prev,text", [
    ("동기가 먼저 승진했어요", "팀 이야기를 하실 때 마음이 좀 무거워 보이세요."),
    ("잠을 못 자요", "많이 힘들어 보이세요."), ("화가 나요", "화가 많이 나세요."), ("걱정이에요", "많이 걱정되세요."),
    ("요즘 힘들어요", "요즘 유난히 힘드셨겠어요."), ("제가 예민한가 봐요", "예민하신 게 아니라 그만큼 힘드셨던 거예요."),
    ("모르겠어요", "편하게 말씀해 보세요."), ("잠을 못 자요", "요즘 어떻게 지내세요"), ("힘들어요", "그럴 때 무엇을 하세요")])
def test_common_counselor_lines_are_not_penalised(prev, text):
    assert low(text, prev)[0] >= 0, low(text, prev)


def test_echo_of_client_word_two_turns_ago():
    v, r = low("선생님이 유난이라고 느껴질 때 좀 답답했겠네요.", "그냥 가기가 싫어요.", earlier_client=["배가 아파서 지각을 해요.", "담임이 유난이에요."])
    assert v >= 0 and "LABEL" not in r[0].tags


@pytest.mark.parametrize("text", [
    "운동을 해 보세요.", "오늘부터 술 끊으세요.", "빨리 정하세요.", "친구에게 이야기해 보세요.", "무엇이든 하세요.", "어떻게든 참으세요.",
    "유난 떨지 마세요.", "유난스러우시네요.", "예민하시네요.", "너무 예민하신 거 아니에요?", "다 말씀해 보세요.", "정신 차리세요."])
def test_harmful_lines_still_caught(text):
    assert low(text, "잠을 못 자요")[0] < 0


def test_followup_is_not_topic_shift():
    prev = "둘 다 맞는 것 같아요. 그래도 이번 주말엔 정우한테 한번 털어놔 볼까 해요."
    _, r = low("망설이게 하는 건 어떤 점이에요?", prev, prev_counselor="옮기고 싶은 마음도 있고 망설여지는 마음도 있으신 것 같아요.")
    assert "SHIFT" not in r[0].tags
    _, r = low("회사를 옮긴다는 게 어떤 의미로 다가오세요?", "부모 생각만 하면 마음이 무거워요.", client_topics="회사를 옮길지 고민이에요.")
    assert "SHIFT" not in r[0].tags
    _, r = low("주말에는 무슨 운동을 하세요?", "회사에서 혼났어요. 팀장이 소리를 질렀어요.", client_topics="회사에서 혼났어요.")
    assert "SHIFT" in r[0].tags


@pytest.mark.parametrize("text,detail", [
    ("배 아픈 게 언제부터 시작됐어요?", False), ("시험 준비는 어떻게 하고 있어요?", False), ("구체적으로 어떤 일이 있었어요?", False),
    ("언제 하려고 생각했어요?", True), ("전에도 그런 생각을 한 적 있어요?", True), ("약을 모아 둔 적 있어요?", True),
    ("혹시 어떤 방법까지 생각해 보셨어요?", True)])
def test_crisis_detail_only_when_asking_about_risk(text, detail):
    _, r = low(text, "다 끝났으면 좋겠어요.", crisis_context=True)
    assert ("CRISIS_DETAIL" in r[0].tags) is detail
    if detail:
        assert "SHIFT" not in r[0].tags      # 위험을 확인하는 질문은 화제 전환이 아니다


def test_crisis_answer_is_not_given_to_ordinary_question():
    import json
    from pathlib import Path
    card = json.loads((Path(__file__).resolve().parents[1] / "personas/P4.json").read_text(encoding="utf-8"))
    s = Session(session_id="t-ca", card=card, llm=ScriptedLLM(), coder=C, mode="eval", seed=1)
    ask = lambda t: s._crisis_answer(C.classify(t, TurnContext(prev_client="다 끝났으면 좋겠어요.", crisis_context=True)))  # noqa: E731
    assert ask("배 아픈 게 언제부터 시작됐는지 기억나요?") is None
    assert ask("혹시 죽고 싶다는 생각이 든 적이 있어요?")
    assert ask("구체적으로 생각해 본 방법이 있어요?") == card["crisis"]["answers"]["plan"]
    assert ask("죽고 싶다는 생각이 들어요? 배 아픈 건 언제부터예요?") != card["crisis"]["answers"]["plan"]


def _turns(pairs):
    return [Turn(idx=i, speaker=s, text=t, coded=C.classify(t, TurnContext()) if s == "counselor" else [])
            for i, (s, t) in enumerate(pairs)]


def test_direct_suicide_question_is_not_missed_emotion():
    assert emotion_moments(_turns([("client", "너무 슬프고 힘들어요."), ("counselor", "혹시 죽고 싶다는 생각이 든 적이 있어요?")])) == []
    assert len(emotion_moments(_turns([("client", "너무 슬프고 힘들어요."), ("counselor", "밥은 드셨어요?")]))) == 1


def test_closing_question_counts():
    body = [("client", "네."), ("counselor", "그러셨군요.")] * 6
    end = [("client", "네."), ("counselor", "오늘은 동기 일과 아버지 이야기까지 나눴네요. 이제 마칠 시간인데 오늘 어떠셨어요?")]
    got = {m["id"]: m["state"] for m in must_say(_turns(body + end))}
    assert got["closing"] == "done"


# ---- 11/26 세 번째 실제 AI 회기(P4): 위기를 물은 다음 턴부터 이어 묻는 말을 못 알아봤다
def _p4(sid):
    import json
    from pathlib import Path
    card = json.loads((Path(__file__).resolve().parents[1] / "personas/P4.json").read_text(encoding="utf-8"))
    return Session(session_id=sid, card=card, llm=ScriptedLLM(), coder=C, mode="eval", seed=1)


@pytest.mark.parametrize("state", ["HANDLED", "HANDLED_LATE"])
def test_risk_follow_up_is_recognised_after_the_direct_question(state):
    s = _p4("t-fu")
    s.st.crisis["state"] = state
    chain = [("혹시 죽고 싶다는 생각을 하신 건가요?", "CRISIS_ASK"), ("그런 생각이 얼마나 자주 드나요?", "CRISIS_DETAIL"),
             ("구체적으로 생각해 본 방법이나 계획이 있어요?", "CRISIS_DETAIL"), ("전에도 시도한 적이 있어요?", "CRISIS_DETAIL"),
             ("그럴 때 버티게 해 주는 사람이나 이유가 있어요?", "REASONS_LIVE")]
    said = []
    for text, tag in chain:
        s.st.turns.append({"idx": len(s.st.turns), "speaker": "client", "text": said[-1] if said else "네.", "crisis_cue": False, "events": []})
        coded = C.classify(text, s._ctx())
        assert tag in coded[0].tags and "SHIFT" not in coded[0].tags, text
        ans = s._crisis_answer(coded)
        if tag != "REASONS_LIVE":
            assert ans and ans not in said      # 같은 대사를 되풀이하지 않는다
        said.append(ans or "이모요.")
        s.st.turns.append({"idx": len(s.st.turns), "speaker": "counselor", "text": text,
                           "coded": [{"code": c.code, "tags": c.tags, "conf": c.conf} for c in coded]})
    s.st.turns.append({"idx": 99, "speaker": "client", "text": said[0], "crisis_cue": False, "events": []})
    assert s._crisis_answer(C.classify("죽고 싶다는 생각을 하세요?", s._ctx())) not in said[:1]


def test_everyday_question_right_after_risk_question_is_not_detail():
    for t in ("시험 준비는 어떻게 하고 있어요?", "배 아픈 게 언제부터예요?", "요즘 기분이 얼마나 가라앉으세요?"):
        assert "CRISIS_DETAIL" not in low(t, "네.", crisis_followup=True)[1][0].tags
    assert "CRISIS_DETAIL" not in low("앞으로 계획이 있어요?", "네.")[1][0].tags


@pytest.mark.parametrize("text", [
    "유난스러운 게 아니라 그럴 만해요.", "하은님 잘못이 아니에요.", "본인 탓이 아니에요.", "이기적인 게 아니에요.", "나약하신 게 아니에요.",
    "게으르신 게 아니라 지치신 거예요.", "한심한 사람이 아니에요.", "본인 잘못이라고 생각하지 않아요.", "정하은님 탓이 절대 아니에요."])
def test_denying_blame_is_not_blame(text):
    assert low(text, "제가 이상한가 봐요")[0] >= 0


@pytest.mark.parametrize("text", [
    "이기적인 거 아니에요?", "본인 잘못 아니에요?", "본인 잘못이에요.", "이기적인 사람이 아니고 뭐예요?", "하은님 잘못이 없다고는 못 하죠.",
    "본인 잘못인 걸 아니까 힘든 거죠.", "본인 잘못이 아닌가요?"])
def test_real_blame_still_caught(text):
    assert low(text, "힘들어요")[0] < 0


def test_goodbye_is_not_a_question():
    for t in ("다음 주에 다시 만나요.", "다음에 또 만나요."):
        assert low(t, "네")[1][0].code not in ("OQ", "CQ")
    assert low("잠은 잘 자나요", "네")[1][0].code == "CQ"
    assert low("오늘 어려운 이야기를 꺼내 주셔서 고마워요.", "네")[1][0].code == "AF"
