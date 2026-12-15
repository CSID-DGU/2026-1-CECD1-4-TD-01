"""전문가 의견 조사 API: 회기가 끝난 뒤 리포트 화면에서 답하는 10문항 설문(content/expert_survey.yaml).

저장은 두 곳이다.
- 데이터베이스(서버의 --db, 기본 data/lab.sqlite3)의 expert_surveys 표
- 엑셀로 바로 여는 CSV: 데이터베이스와 같은 폴더의 설문응답/히어설_설문응답.csv(기본 data/설문응답/히어설_설문응답.csv)
이름·연락처는 받지 않는다. 가명 ID와 어느 회기 뒤에 답했는지만 함께 남긴다.
"""
from __future__ import annotations

import csv
import json
import threading
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from counsel_eval import config

from ..session import now_ms
from .shared import ROOT

_csv_lock = threading.Lock()


class SurveyIn(BaseModel):
    user_id: str = ""
    session_id: str = ""
    consent: bool = False
    roles: list[str] = Field(default_factory=list)
    role_other: str = ""
    career_years: str = ""
    answers: list[int] = Field(default_factory=list)       # 문항 1~9: 1~5, 0은 모름
    comment: str = ""


def questions() -> dict:
    return config.content("expert_survey")


def _cell(x) -> str:
    """CSV를 엑셀로 열 때 =, +, -, @로 시작하는 글이 수식으로 돌지 않게 앞에 '를 붙인다."""
    s = str(x if x is not None else "")
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def csv_header(q: dict) -> list[str]:
    return (["제출 시각", "가명 ID", "회기", "내담자", "설문 버전", "동의", "응답자", "기타", "상담 경력(년)"]
            + [f"{i}. {t}" for i, t in enumerate(q["items"], 1)] + [f"{len(q['items']) + 1}. {q['comment']}"])


def append_csv(path, q: dict, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with _csv_lock:
        new = not path.exists() or path.stat().st_size == 0
        with open(path, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:     # 엑셀이 한글을 읽게 처음에만 BOM
            w = csv.writer(f)
            if new:
                w.writerow(csv_header(q))
            ans = ["모름" if a == 0 else a for a in row["answers"]]
            w.writerow([_cell(x) for x in [row["when"], row["user_id"], row["session_id"], row["persona_id"], q["version"],
                                            "예" if row["consent"] else "아니요", " · ".join(row["roles"]), row["role_other"],
                                            row["career_years"], *ans, row["comment"]]])


def router(lab) -> APIRouter:
    r = APIRouter()

    @r.get("/api/expert-survey")
    def get_survey(user_id: str = ""):
        done = lab.store.query("SELECT COUNT(*) AS n FROM expert_surveys WHERE user_id=?", (user_id,))[0]["n"] if user_id else 0
        return dict(questions(), answered=done)

    @r.post("/api/expert-survey")
    def post_survey(b: SurveyIn):
        q = questions()
        n = len(q["items"])
        if not b.consent:
            raise HTTPException(400, "동의 칸에 표시해 주세요")
        if len(b.answers) != n or any(a not in (0, 1, 2, 3, 4, 5) for a in b.answers):
            raise HTTPException(400, f"1~{n}번 문항에 모두 답해 주세요(모르면 '모름')")
        roles = [x for x in b.roles if x in q["roles"]]
        other = b.role_other.strip()[:60]
        years = b.career_years.strip()[:10]
        if years and not years.replace(".", "", 1).isdigit():
            raise HTTPException(400, "상담 경력은 숫자로 써 주세요(예: 3, 0.5)")
        persona = ""
        if b.session_id:
            row = lab.store.query("SELECT persona_id FROM sessions WHERE session_id=?", (b.session_id,))
            persona = row[0]["persona_id"] if row else ""
        rec = {"user_id": b.user_id.strip()[:20], "session_id": b.session_id[:20], "persona_id": persona,
               "consent": True, "roles": roles, "role_other": other, "career_years": years,
               "answers": list(b.answers), "comment": b.comment.strip()[:2000],
               "when": time.strftime("%Y-%m-%d %H:%M:%S")}
        lab.store.insert("expert_surveys", {"ts": now_ms(), "version": q["version"], "user_id": rec["user_id"],
                                            "session_id": rec["session_id"], "persona_id": persona, "consent": 1,
                                            "roles_json": roles, "role_other": other, "career_years": years,
                                            "answers_json": rec["answers"], "comment": rec["comment"]})
        saved = {"db": str(lab.store.path)}
        if lab.survey_csv is not None:
            append_csv(lab.survey_csv, q, rec)
            saved["csv"] = str(lab.survey_csv)
            try:      # 화면에 보여 줄 위치: 프로그램 폴더 안이면 그 안의 경로
                saved["where"] = lab.survey_csv.resolve().relative_to(ROOT.resolve()).as_posix()
            except ValueError:
                saved["where"] = str(lab.survey_csv)
        return {"ok": True, "saved": saved}

    return r


def rows(lab) -> list[dict]:
    """저장된 응답 전부(분석용). answers는 1~5, 0은 모름."""
    out = lab.store.query("SELECT * FROM expert_surveys ORDER BY ts")
    for x in out:
        x["roles"] = json.loads(x.pop("roles_json") or "[]")
        x["answers"] = json.loads(x.pop("answers_json") or "[]")
    return out
