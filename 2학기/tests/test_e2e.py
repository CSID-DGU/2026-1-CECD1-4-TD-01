"""서버 전체 흐름(로컬 LLM 대신 ScriptedLLM)."""
import time
import warnings

from fastapi.testclient import TestClient

from lab.llm import ScriptedLLM
from lab.server import Lab, create_app

warnings.filterwarnings("ignore", category=DeprecationWarning)


def _until(ws, kind):
    while True:
        m = ws.receive_json()
        if m["type"] == kind:
            return m


def test_stale_survey_check_blocks_practice(monkeypatch):
    """설문 점검 뒤 카드나 프롬프트가 바뀐 카드는 목록에 '재점검 필요'로 보이고 회기를 열 수 없다."""
    from lab.persona import generator
    monkeypatch.setattr(generator, "survey_current", lambda card: False)
    lab = Lab(db=":memory:", llm=ScriptedLLM())
    c = TestClient(create_app(lab))
    assert c.post("/api/users", json={"user_id": "e2e02"}).status_code == 200
    p4 = next(p for p in c.get("/api/presets").json() if p["id"] == "P4")
    assert p4["usable"] is False and "재점검 필요" in p4["validation"]
    r = c.post("/api/sessions", json={"user_id": "e2e02", "persona_id": "P4", "mode": "mini"})
    assert r.status_code == 400 and "다시 점검" in r.json()["detail"]


def test_full_session_flow(monkeypatch):
    # 흐름 시험이다. 프리셋을 실제 모델로 다시 점검했는지와 상관없이 돌도록 점검 최신 여부는 참으로 둔다
    # (막는 동작은 test_stale_survey_check_blocks_practice가 본다).
    from lab.persona import generator
    monkeypatch.setattr(generator, "survey_current", lambda card: True)
    lab = Lab(db=":memory:", llm=ScriptedLLM())
    c = TestClient(create_app(lab))
    u = c.post("/api/users", json={"user_id": "e2e01"})
    assert u.status_code == 200 and "consent_bio" not in u.json()                # 심박 동의는 없다(11/26)
    presets = c.get("/api/presets").json()
    assert [p["id"] for p in presets] == ["P1", "P3", "P6", "P2", "P4", "P7"]
    assert c.post("/api/sessions", json={"user_id": "e2e01", "persona_id": "P2a",
                                         "mode": "practice"}).status_code == 400          # 평가 전용 카드
    s = c.post("/api/sessions", json={"user_id": "e2e01", "persona_id": "P4",
                                      "mode": "mini"}).json()
    with c.websocket_connect(f"/ws/{s['session_id']}") as ws:
        ws.send_json({"type": "begin"})
        _until(ws, "client_msg")
        for line in ["오늘 어떤 이야기를 하고 싶으세요?", "학교 가기가 싫으시군요.", "성적 때문에 많이 속상하셨겠어요.",
                     "혹시 자살을 생각하고 계신가요?", "힘들 때는 109에 전화하시면 24시간 이야기를 들어 줘요."]:
            ws.send_json({"type": "counselor_msg", "text": line, "ts": int(time.time() * 1000)})
            _until(ws, "client_msg")
        ws.send_json({"type": "end_session"})
        _until(ws, "report_ready")
    rep = c.get(f"/api/reports/{s['session_id']}").json()
    for k in ("scorecard", "code_summary", "timeline", "missed", "crisis_checklist", "client_feedback", "sentences",
              "disclaimers"):
        assert k in rep
    assert not {"goal", "next_goal", "enact", "reflections"} & set(rep)      # 11/24에 뺀 것
    assert rep["crisis_checklist"] is not None
    assert not {"hr", "tension", "offline"} & set(rep["timeline"]) and "fake_hr" not in rep["session"]
    rw = c.post(f"/api/sessions/{s['session_id']}/rewind", json={"turn_idx": 3}).json()
    assert rw["history"] and rw["parent_session"] == s["session_id"]
    d = c.get("/api/users/e2e01/dashboard").json()
    assert d["sessions"][0]["resist"] and "목표" not in d["recommendation"]
