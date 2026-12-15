"""회기 흐름 6단계(rules/session_arc.py), 상태별 대화 특징 프로필(content/condition_profiles.yaml), 진단명 규칙."""
import json
from pathlib import Path

from counsel_eval import config
from lab.client import prompt
from lab.persona import card as cardmod
from lab.rules import session_arc
from lab.rules.client_plan import Plan

ROOT = Path(__file__).resolve().parents[1]


def _card(cid):
    return json.loads((ROOT / "personas" / f"{cid}.json").read_text(encoding="utf-8"))


def test_every_state_has_profile():
    states = config.content("symptom_guides")["states"]
    prof = config.content("condition_profiles")["profiles"]
    srcs = config.content("condition_profiles")["sources"]
    for s in states:
        p = prof[s]
        for k in ("thinking", "answering", "emotion", "with_counselor", "change", "shape", "turn_words", "cue"):
            assert p.get(k), (s, k)
        assert all(b in srcs for b in p["basis"]), s
    # 데이터 영역이 있는 상태는 데이터 영역을 적는다
    dom = config.content("state_patterns")["state_domain"]
    for s, d in dom.items():
        assert prof[s].get("data") == d


def test_profile_in_prompt_without_source_tags():
    c = _card("P3")
    sp = prompt.system_prompt(c)
    assert "# 이 사람의 대화 특징" in sp and "혹시" in sp
    assert "[데이터" not in sp and "[문헌" not in sp
    tp = prompt.turn_prompt(c, Plan(mode="engaged", band=50, phase="승"), "요즘 어떠세요?", [], "", [])
    assert "[회기 흐름] 탐색" in tp and "[이 사람의 대화]" in tp


def test_arc_moves_with_counselor():
    """단계는 턴 수가 아니라 상담사 말이 넘긴다."""
    assert session_arc.advance("기", 0, 0, 0, "low") == "기"
    assert session_arc.advance("기", 1, 0, 0, "low") == "승"
    assert session_arc.advance("기", 2, 2, 0, "high") == "기"
    assert session_arc.advance("승", 9, 3, 2, "medium") == "승"           # 묻기만 하고 되짚지 않으면 탐색에 머묾
    assert session_arc.advance("승", 3, 3, 2, "medium", reflect=2) == "승"
    assert session_arc.advance("승", 4, 3, 2, "medium", reflect=2) == "승2"   # 한 번에 한 단계
    assert session_arc.advance("승2", 9, 1, 2, "medium", reflect=9) == "승2"  # 깊이 짚은 말이 모자람
    assert session_arc.advance("승2", 9, 5, 1, "medium", reflect=9) == "승2"  # 2층 이야기가 아직 안 나옴
    assert session_arc.advance("승2", 9, 3, 2, "medium", reflect=9) == "전"
    assert session_arc.advance("전", 9, 9, 2, "medium", reflect=9) == "전"    # 해 볼 것을 꺼내지 않음
    assert session_arc.advance("전", 9, 4, 2, "medium", work=1) == "전"
    assert session_arc.advance("전", 9, 5, 2, "medium", work=1) == "전2"
    assert session_arc.advance("전2", 9, 0, 0, "medium") == "전2"         # 되돌아가지 않음
    assert session_arc.phase("전2", True) == "결" and session_arc.phase("승", False) == "승"
    assert session_arc.deep("전") and session_arc.deep("전2") and not session_arc.deep("승2")
    assert session_arc.is_work({"OQ"}, "작게 해 볼 수 있는 일이 있다면 무엇일까요?")
    assert not session_arc.is_work({"OQ"}, "그때 어떤 마음이 드셨어요?")
    assert not session_arc.is_work({"PWOP"}, "운동을 다르게 해 보시면 되죠.")
    assert session_arc.move({"OTHER"}, {"FAC"}, "네.") == "other" and session_arc.move({"GI"}, set(), "…") == "other"
    assert session_arc.move({"OQ"}, set(), "주말에는 어떻게 지내세요?") == "explore"
    assert session_arc.move({"OQ"}, set(), "그때 어떤 마음이 드셨어요?") == "deepen"
    assert session_arc.move({"CR"}, set(), "…") == "deepen"
    assert not session_arc.repeating(["R", "OQ", "OQ"]) and session_arc.repeating(["OQ", "OQ", "OQ"])
    assert not session_arc.repeating(["CQ"] * 4) and session_arc.repeating(["CQ"] * 5)
    assert "겉으로 드러난" in session_arc.guide("승", "guarded")
    s = session_arc.summarize(["기", "기", "승", "승", "승2", "전", "전2", "결"])
    assert s["reached"] == list(session_arc.PHASES) and s["backward"] == 0 and s["turn_at"] == 6 and s["ends_closed"]
    assert set(session_arc.LABEL) == set(session_arc.PHASES)
    assert all(session_arc.guide(p, "engaged") for p in session_arc.PHASES)


def test_passive_client_follows_counselor():
    """상담사가 맞장구만 하면 기에서 멈추고 아무 비밀도 나오지 않으며, 모범이면 하나씩 나오고 전·결에 닿는다."""
    import sys
    sys.path.insert(0, str(ROOT))
    from tools import flow_check as fc
    for kind in ("맞장구만", "질문만", "모범"):
        assert not fc.judge(kind, fc.run(_card("P3"), kind)), kind


def test_turn_prompt_tells_passive_and_one_at_a_time():
    c = _card("P2")
    tp = prompt.turn_prompt(c, Plan(mode="engaged", band=50, lead=False), "네.", [], "", [])
    assert "상담자가 묻거나 되짚지 않았다" in tp
    it = {"id": "h1-1", "parent": "h1", "layer": 1, "content": "지난주에 최종 면접에서 떨어졌어요", "reveal_keywords": ["면접"]}
    tp = prompt.turn_prompt(c, Plan(mode="reveal", band=50, act="disclose", reveal=it), "어떤 일이 있으셨어요?", [], "", [])
    assert "[하나만]" in tp and "다섯 번째" not in tp


def test_diagnosis_rule_only_psychiatric():
    c = _card("P2")
    base = [e for e in cardmod.validate(c) if "진단명" in e]
    assert not base
    ok = dict(c, chief_complaint=c["chief_complaint"] + " 작년에 당뇨 진단을 받았어요.")
    assert not [e for e in cardmod.validate(ok) if "진단명" in e]
    bad = dict(c, chief_complaint=c["chief_complaint"] + " 병원에서 우울 쪽 진단을 받았어요.")
    assert [e for e in cardmod.validate(bad) if "진단명" in e]
