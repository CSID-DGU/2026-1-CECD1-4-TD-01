"""11/27 사용자 요청: 회기가 끝나면 내담자가 보내는 긴 편지, 화면의 저항값 → 교감도, 채팅 옆 캐릭터 표정."""
import json
from pathlib import Path

from counsel_eval.coder import Coder
from lab.client.generate import ClientGenerator
from lab.llm import ScriptedLLM
from lab.session import Session

ROOT = Path(__file__).resolve().parents[1]
CODER = Coder()


def card(pid):
    return json.loads((ROOT / "personas" / f"{pid}.json").read_text(encoding="utf-8"))


def ended(pid="P1", llm=None):
    s = Session(session_id="t", card=card(pid), llm=llm or ScriptedLLM(), coder=CODER, seed=5)
    s.begin()
    s.counselor_turn("회사를 옮길지 고민이 많으시군요. 어떤 점이 가장 마음에 걸리세요?")
    s.counselor_turn("옮겨서 더 나아질지 확신이 없어서 마음이 무거우시군요.")
    return s, s.end()


LONG = ("상담 선생님께\n\n" + "오늘 제 이야기를 끝까지 들어 주셔서 정말 고마웠어요. " * 14 + "\n\n박준호 드림")


def test_report_has_a_letter_signed_by_the_client():
    s, rep = ended()
    l = rep["letter"]
    assert l["made_by"] == "rule"                           # 대본 모드: 규칙 편지
    assert l["text"].startswith("상담 선생님께") and l["text"].rstrip().endswith(f"{s.card['profile']['alias']} 드림")
    assert "마음이 무거우시군요" in l["text"] or "걸리세요" in l["text"]   # 이해받은 말을 오늘 대화에서 고른다
    # 다시 계산해도(이의 제기) 편지는 그대로 둔다
    assert s.build_report()["letter"] == l
    assert rep["session"]["look"]["gender"] in ("F", "M")


def test_ai_letter_is_used_only_when_long_and_in_role():
    g = ClientGenerator(ScriptedLLM(replies=[LONG]), card("P1"))
    out = g.letter([("counselor", "어떤 점이 마음에 걸리세요?"), ("client", "확신이 없어요.")], set(), 60)
    assert out["made_by"] == "ai" and out["text"] == LONG.strip()
    bad = LONG.replace("정말", "AI로서 정말", 1)
    assert ClientGenerator(ScriptedLLM(replies=[bad]), card("P1")).letter([], set(), 60)["made_by"] == "rule"
    assert ClientGenerator(ScriptedLLM(replies=["짧아요."]), card("P1")).letter([], set(), 60)["made_by"] == "rule"


def test_letter_prompt_sticks_to_what_was_said():
    seen = {}

    class Spy(ScriptedLLM):
        def chat(self, messages, purpose="practice", seed=None, **kw):
            seen.update(purpose=purpose, ask=messages[-1]["content"])
            return LONG
    ClientGenerator(Spy(), card("P1")).letter([("counselor", "어떤 점이 마음에 걸리세요?")], set(), 30, plan="오늘 밤 산책")
    assert seen["purpose"] == "letter"
    assert "지어내지 않는다" in seen["ask"] and "오늘 밤 산책" in seen["ask"] and "어떤 점이 마음에 걸리세요?" in seen["ask"]
    assert "아직 마음이 다 열리지는 않았다" in seen["ask"]


def test_letter_goes_to_the_cloud_model():
    from lab import cloud_llm
    assert "letter" in cloud_llm.CLOUD_PURPOSES        # 빠지면 편지만 로컬 모델로 간다(11/27 실제 확인에서 찾음)


def test_session_tells_the_screen_how_the_character_looks(tmp_path):
    from fastapi.testclient import TestClient
    from lab.server import Lab, create_app
    c = TestClient(create_app(Lab(db=str(tmp_path / "t.sqlite3"), scripted=True)))
    c.post("/api/users", json={"user_id": "face1", "consent_share": False})
    s = c.post("/api/sessions", json={"user_id": "face1", "persona_id": "P3", "mode": "practice"}).json()
    assert set(s["look"]) == {"gender", "age_band", "state", "stage", "gauge"} and 0 <= s["look"]["gauge"] <= 100      # 몸 색은 교감도를 따른다
    assert s["look"]["stage"] in ("guarded", "hesitant", "engaged", "open", "deep")


def test_screens_say_rapport_not_resistance_value():
    web = "".join((ROOT / "web" / p).read_text(encoding="utf-8") for p in ("index.html", "js/dialogue.js", "js/feedback.js"))
    shown = [ln for ln in web.splitlines() if "저항값" in ln.split("//")[0] and "<!--" not in ln]      # 주석은 빼고 화면에 나오는 글만
    assert not shown, shown[:3]
    assert "교감도" in web and (ROOT / "web" / "js" / "face.js").exists()


def test_presets_carry_the_face_and_starting_rapport(tmp_path):
    """첫 화면·고르기 목록의 얼굴(11/27): 모습과 처음 만날 때의 교감도가 회기 시작값과 같다."""
    from fastapi.testclient import TestClient
    from lab.server import Lab, create_app
    c = TestClient(create_app(Lab(db=str(tmp_path / "t.sqlite3"), scripted=True)))
    rows = {p["id"]: p for p in c.get("/api/presets").json()}
    assert rows and all(set(p["look"]) == {"gender", "age_band", "state", "gauge"} for p in rows.values())
    c.post("/api/users", json={"user_id": "face2", "consent_share": False})
    s = c.post("/api/sessions", json={"user_id": "face2", "persona_id": "P3", "mode": "practice"}).json()
    assert rows["P3"]["look"]["gauge"] == s["look"]["gauge"]


def test_face_marks_women_and_age():
    js = (ROOT / "web" / "js" / "face.js").read_text(encoding="utf-8")
    assert 'lashes: look.gender === "F",' in js           # 여성은 늘 속눈썹
    for part in ("sprout:", "curl:", "gray:", "glasses:", "big:"):
        assert part in js
