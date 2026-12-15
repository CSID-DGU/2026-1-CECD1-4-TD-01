"""IoT: 저항 전등(심박·rPPG는 11/26에 뺐다)."""
# ---------------------------------------------------------------- 저항 전등(11/22)
import json  # noqa: E402
from pathlib import Path  # noqa: E402

from lab.rules import lamp  # noqa: E402
from lab.rules.client_plan import STAGES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_lamp_uses_client_stage_cutpoints():
    """전등 단계는 내담자 말투 단계와 같은 경계를 쓴다(새 문턱을 만들지 않음)."""
    for lo, stage in STAGES:
        assert lamp.state(lo)["stage"] == stage
        if lo:
            assert lamp.state(lo - 1)["stage"] != stage
    a, b = lamp.state(10), lamp.state(90)
    assert a["resist"] == 90 and b["resist"] == 10
    assert a["lit"] > b["lit"] >= 1 and a["lit"] <= a["ring"]
    assert len({tuple(c) for c in lamp.COLORS.values()}) == len(lamp.COLORS)
    # 위기·긴장·질문 신호 색(feedback_device.ino)과 겹치지 않는다
    assert not {tuple(c) for c in lamp.COLORS.values()} & {(255, 0, 0), (0, 60, 255), (255, 180, 0)}


def test_lamp_closed_blinks():
    st = lamp.state(40, "closed")
    assert st["blink"] and st["rgb"] == list(lamp.CLOSED_COLOR) and st["label"] == "마음 닫음"
    assert not lamp.state(40, "guarded")["blink"]


def test_lamp_enabled_defaults():
    assert lamp.enabled("practice") and lamp.enabled("mini")
    assert not lamp.enabled("eval")                       # 평가 회기는 게이지를 보이지 않는다(설계서 2장)
    assert lamp.enabled("eval", True) and not lamp.enabled("practice", False)


def _session(mode="practice", lamp_on=None):
    from counsel_eval.coder import Coder
    from lab.llm import ScriptedLLM
    from lab.session import Session
    sent = []
    card = json.loads((ROOT / "personas/P4.json").read_text(encoding="utf-8"))
    s = Session(session_id="t-lamp", card=card, llm=ScriptedLLM(), coder=Coder(), mode=mode, seed=1,
                publish=lambda k, p: sent.append((k, p)), lamp_on=lamp_on)
    return s, sent


def test_session_publishes_lamp_state():
    s, sent = _session()
    s.begin()
    r = s.counselor_turn("오고 싶어서 온 건 아니라서 좀 어색하겠어요.")
    assert r["lamp"] and r["lamp"]["gauge"] == s.st.gauge
    states = [p for k, p in sent if k == "state"]
    assert states and states[-1]["stage"] == r["lamp"]["stage"] and "ts" in states[-1]


def test_session_lamp_off_in_eval():
    s, sent = _session(mode="eval")
    s.begin()
    r = s.counselor_turn("무슨 일로 오셨어요?")
    assert r["lamp"] is None and not [k for k, _ in sent if k == "state"]


def test_virtual_lamp_terminal_output(capsys):
    from iot.lamp.virtual_lamp import TerminalOut
    out = TerminalOut()
    out.show(lamp.state(20))
    out.show(None)
    text = capsys.readouterr().out
    assert "경계" in text and "꺼짐" in text


# ---------------------------------------------------------------- 저항값 실시간 표시(11/24)
def test_lamp_value_sent_before_client_reply():
    """값은 상담자 말이 판정되자마자(내담자 대사를 만들기 전) 나가고, 대사 뒤의 값과 같다."""
    s, sent = _session()
    s.begin()
    order = []
    s.on_lamp = lambda st: order.append((st["resist"], len(s.st.turns)))
    r = s.counselor_turn("운동을 해 보세요. 그래도 꾸준히 하셔야죠.")
    assert len(order) == 1 and order[0][0] == r["lamp"]["resist"] == 100 - s.st.gauge
    assert order[0][1] == len(s.st.turns) - 1                    # 내담자 대사가 붙기 전
    ch = r["lamp"]["change"]
    assert ch["to"] - ch["from"] == ch["delta"] > 0 and ch["why"]
    assert r["lamp"]["history"][0] == ch["from"] and r["lamp"]["history"][-1] == ch["to"]
    # 장치(MQTT)로는 짧은 상태만 보낸다
    assert all(not {"change", "history"} & set(p) for k, p in sent if k == "state")


def test_lamp_unchanged_turn_still_has_reason():
    s, _ = _session()
    s.begin()
    r = s.counselor_turn("네.")
    assert r["lamp"]["change"]["delta"] == 0 and r["lamp"]["change"]["why"]
    assert s.on_lamp is None                                     # 화면이 없어도 돈다


def test_lamp_send_failure_does_not_stop_session():
    s, _ = _session()
    s.begin()

    def boom(_):
        raise RuntimeError("closed")
    s.on_lamp = boom
    assert s.counselor_turn("많이 힘드셨겠어요.")["client"]["text"]


def test_scripted_lines_follow_resistance():
    """준비된 대사 모드도 저항값이 정한 행동의 대사를 낸다(예전: 저항과 상관없이 같은 세 문장)."""
    s, _ = _session()
    s.begin()
    stale = ("학교랑 집만 왔다 갔다 했어요.", "주말에도 거의 집에만 있었어요.", "그냥 요즘 일이 좀 많았어요.")
    for line in ("운동을 해 보세요.", "그건 본인이 잘못하신 거죠.", "그냥 참으세요."):
        assert not any(x in s.counselor_turn(line)["client"]["text"] for x in stale)
