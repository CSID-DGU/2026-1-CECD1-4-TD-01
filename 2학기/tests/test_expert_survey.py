"""전문가 의견 조사: 문항이 종이 설문지와 같고, 응답이 DB와 CSV 두 곳에 남는다(11/26)."""
import csv

from fastapi.testclient import TestClient

from lab.llm import ScriptedLLM
from lab.server import Lab, create_app

PDF_ITEMS = [      # docs/전문가설문/히어설_전문가_의견조사_설문지.pdf 1~9번
    "상담 수련생에게 이런 연습 도구가 필요하다.",
    "미리 읽는 신청서가 상담 준비에 도움이 되었다.",
    "내담자의 말투, 성격, 사연이 자연스럽고 일관되었다.",
    "시작부터 마무리까지 실제 상담처럼 진행되었다.",
    "저항값이 오르내린 것이 내 판단과 맞았다.",
    "힌트가 답을 주지 않고도 막힐 때 도움이 되었다.",
    "리포트가 잘한 순간과 놓친 순간을 타당하게 짚었다.",
    "놓친 순간을 다시 해 보며 상담 기술을 익힐 수 있다.",
    "상담 교육에 쓰거나 수련생에게 추천하고 싶다.",
]


def _app(tmp_path):
    lab = Lab(db=str(tmp_path / "lab.sqlite3"), llm=ScriptedLLM())
    return lab, TestClient(create_app(lab))


def test_questions_match_paper_survey(tmp_path):
    lab, c = _app(tmp_path)
    q = c.get("/api/expert-survey").json()
    assert q["items"] == PDF_ITEMS and len(q["items"]) + 1 == 10
    assert "심리상담 관련 전공자" in q["roles"] and [s["v"] for s in q["scale"]] == [1, 2, 3, 4, 5, 0]
    assert q["answered"] == 0


def test_answer_saved_to_db_and_csv(tmp_path):
    lab, c = _app(tmp_path)
    good = {"user_id": "ex01", "consent": True, "roles": ["상담사", "없는 값"], "career_years": "3",
            "answers": [5, 4, 3, 0, 4, 5, 4, 4, 5], "comment": "=SUM(A1) 마무리가 급했다"}
    assert c.post("/api/expert-survey", json=dict(good, consent=False)).status_code == 400       # 동의 없음
    assert c.post("/api/expert-survey", json=dict(good, answers=[5] * 8)).status_code == 400     # 문항 빠짐
    assert c.post("/api/expert-survey", json=dict(good, career_years="삼")).status_code == 400
    r = c.post("/api/expert-survey", json=good).json()
    assert r["ok"] and r["saved"]["csv"].endswith("히어설_설문응답.csv") and "설문응답" in r["saved"]["where"]
    row = lab.store.query("SELECT * FROM expert_surveys")[0]
    assert row["user_id"] == "ex01" and '"상담사"' in row["roles_json"] and "없는 값" not in row["roles_json"]
    path = tmp_path / "설문응답" / "히어설_설문응답.csv"
    c.post("/api/expert-survey", json=dict(good, user_id="ex02"))
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert len(rows) == 3 and rows[0][9].startswith("1. 상담 수련생")
    assert rows[1][12] == "모름" and rows[1][-1].startswith("'=")                    # 엑셀 수식으로 돌지 않게
    assert c.get("/api/expert-survey", params={"user_id": "ex01"}).json()["answered"] == 1


def test_memory_db_writes_no_csv():
    lab = Lab(db=":memory:", llm=ScriptedLLM())
    assert lab.survey_csv is None
