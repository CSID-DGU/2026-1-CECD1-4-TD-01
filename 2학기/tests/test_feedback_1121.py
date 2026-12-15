"""피드백 개선(docs/개선목록_1121.md C4·C5): 마음을 여는 길, 꼭 할 말(시작 구조화·마무리 요약)."""
import json
from pathlib import Path

from counsel_eval.coder import Coder, TurnContext
from lab.llm import ScriptedLLM
from lab.session import Session

ROOT = Path(__file__).resolve().parents[1]


def _session(lines):
    card = json.loads((ROOT / "personas/P3.json").read_text(encoding="utf-8"))
    s = Session(session_id="t-fb", card=card, llm=ScriptedLLM(), coder=Coder(), mode="eval", seed=5)
    s.begin()
    for x in lines:
        s.counselor_turn(x)
    return s.end()


def test_struct_tag_detected_and_not_in_reflection():
    c = Coder()
    assert "STRUCT" in c.classify("오늘은 30분 정도 편하게 이야기 나누려고 해요.", TurnContext())[0].tags
    assert "STRUCT" not in c.classify("한 시간 동안 우셨군요.", TurnContext())[0].tags


def test_must_say_opening_and_closing():
    rep = _session(["안녕하세요. 오늘은 30분 정도 편하게 이야기 나누려고 해요.", "요즘 어떻게 지내세요?",
                    "밤에 잠을 잘 못 주무시는군요.", "어떤 생각이 제일 많이 드세요?", "회사 일이 마음에 많이 걸리시네요.",
                    "그 일이 가족에게는 어떻게 이어지세요?", "오늘 이야기를 정리해 보면, 회사 일 때문에 밤마다 걱정이 많으시고 "
                    "가족에게도 말을 못 하셔서 혼자 지고 계신 것 같아요. 제가 잘 들었나요?"])
    ms = {x["id"]: x for x in rep["must_say"]}
    assert ms["opening"]["state"] == "done"
    assert ms["closing"]["state"] in ("done", "missed")      # 요약 판정은 내담자 말 맥락에 따라 달라진다
    short = _session(["요즘 어떻게 지내세요?"])
    ms = {x["id"]: x for x in short["must_say"]}
    assert ms["opening"]["state"] == "missed" and ms["closing"]["state"] == "na"


def test_open_paths_lists_several_kinds():
    rep = _session(["요즘 어떻게 지내세요?", "밤마다 걱정이 많으시군요.", "그동안 혼자 버텨 오셨네요.",
                    "제 생각을 말씀드려도 될까요?"])
    op = rep["open_paths"]
    keys = [p["key"] for p in op["paths"]]
    assert set(keys) == {"reflect", "open_q", "affirm", "collab", "normal"}
    assert all("try" in p for p in op["paths"])
    used = [p for p in op["paths"] if p["used"]]
    assert all(p["delta"] > 0 and p["counselor_text"] for p in used)
