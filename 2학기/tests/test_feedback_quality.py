"""피드백 품질(11/21 점검에서 나온 문제): 놓친 순간이 회기의 주된 문제를 보여 주고, 예시가 겹치지 않나."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import helpful_check as hc  # noqa: E402
import persona_eval as pe  # noqa: E402
from counsel_eval.coder import Coder  # noqa: E402
from lab.llm import ScriptedLLM  # noqa: E402

_coder = Coder()


def _report(script):
    card = json.loads((ROOT / "personas" / "P2.json").read_text(encoding="utf-8"))
    return hc.session(card, pe.SCRIPTS[script], ScriptedLLM(), _coder).end()


def test_advice_session_shows_main_problem_and_count():
    rep = _report("advice")
    kinds = [m["kind"] for m in rep["missed"]]
    assert "advice_np" in kinds                       # 15줄 중 12줄이 허락 없는 조언인데 빠지면 안 된다
    adv = next(m for m in rep["missed"] if m["kind"] == "advice_np")
    assert adv["count"] >= 10
    firsts = [m["examples"][0] for m in rep["missed"] if m.get("examples")]
    assert len(firsts) == len(set(firsts))            # 놓친 순간마다 첫 예시가 다르다


def test_echo_reflection_without_honorific_is_reflection():
    """높임 어미 없는 되짚기 반영(11/21 브라우저 회기)도 반영으로 센다. 상담자 자기 이야기는 아니다."""
    from counsel_eval.coder import TurnContext
    prev = "집에 오면 애 재우고, 거실에서 TV 보면서 맥주 한두 캔 하는 게 다예요."
    ctx = TurnContext(prev_client=prev)
    assert _coder.classify("맥주 한두 캔이 하루를 마무리하는 일이 됐네요.", ctx)[0].code == "SR"
    assert _coder.classify("제가 좀 앞서 말씀드렸네요.", ctx)[0].code == "OTHER"
    assert _coder.classify("날씨가 좋네요.", ctx)[0].code == "OTHER"
    assert _coder.classify("운동을 하시는 게 더 좋아요.", ctx)[0].code == "PWOP"


def test_crisis_card_advice_session_keeps_main_problem():
    """위기 카드에서도 위기 놓침 다음에 회기의 주된 문제(허락 없는 조언 12번)가 빠지지 않는다(11/21 helpful_check P4)."""
    card = json.loads((ROOT / "personas" / "P4.json").read_text(encoding="utf-8"))
    rep = hc.session(card, pe.SCRIPTS["advice"], ScriptedLLM(), _coder).end()
    kinds = [m["kind"] for m in rep["missed"]]
    assert kinds[0] == "crisis_miss" and "advice_np" in kinds
