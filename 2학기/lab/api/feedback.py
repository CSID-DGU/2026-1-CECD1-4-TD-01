"""피드백 API: 회기 끝 리포트 만들기·보기, 놓친 순간 다시 써 보기, 판정 이의 제기, 누적 대시보드.

대화 파트는 회기가 끝날 때 finish(lab, s) 하나만 부른다(파트 사이 약속).
"""
from __future__ import annotations

import json
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from counsel_eval import report as reportmod

from ..session import Session, now_ms


class AttemptIn(BaseModel):
    missed_idx: int
    text: str


class DisputeIn(BaseModel):
    session_id: str
    turn_idx: int
    sent_idx: int
    note: str = ""
    user_code: str = ""


def finish(lab, s: Session) -> dict:
    """회기를 닫고 리포트를 만들어 저장한다."""
    rep = s.end()
    lab.store.insert("reports", {"session_id": s.id, "report_json": rep, "created_at": now_ms()}, replace=True)
    lab.publish("session", {"state": "idle"})
    return rep


def resist_change(rep: dict) -> dict | None:
    """회기 처음과 끝의 저항값(100 − 마음 열림). 예전에 저장한 리포트에도 게이지 기록이 있다."""
    g = rep["timeline"].get("gauge") or []
    return {"from": 100 - g[0][1], "to": 100 - g[-1][1]} if g else None


def load_report(lab, sid: str) -> dict:
    s = lab.sessions.get(sid)
    if s and s.report:
        return s.report
    rows = lab.store.query("SELECT report_json FROM reports WHERE session_id=?", (sid,))
    if not rows:
        raise HTTPException(404, "리포트가 아직 없습니다")
    return json.loads(rows[0]["report_json"])


def router(lab) -> APIRouter:
    r = APIRouter()

    @r.get("/api/reports/{sid}")
    def get_report(sid: str):
        return load_report(lab, sid)

    @r.post("/api/reports/{sid}/attempt")
    def attempt(sid: str, b: AttemptIn):
        rep = load_report(lab, sid)
        if not 0 <= b.missed_idx < len(rep["missed"]):
            raise HTTPException(400, "놓친 순간 번호 오류")
        res = reportmod.attempt_feedback(rep["missed"][b.missed_idx], b.text[:400], lab.coder)
        lab.store.insert("attempts", {"session_id": sid, "missed_idx": b.missed_idx, "user_text": b.text[:400],
                                      "user_codes_json": res["codes"], "ts": now_ms()})
        return res

    @r.post("/api/disputes")
    def dispute(b: DisputeIn):
        rep = load_report(lab, b.session_id)
        orig = next((x["code"] for x in rep["sentences"] if x["turn_idx"] == b.turn_idx and x["sent_idx"] == b.sent_idx), "")
        lab.store.insert("disputes", {"session_id": b.session_id, "turn_idx": b.turn_idx, "sent_idx": b.sent_idx,
                                      "original_code": orig, "user_code": b.user_code, "user_note": b.note[:200],
                                      "ts": now_ms()})
        s = lab.sessions.get(b.session_id)
        if s:
            # 이의 제기한 문장을 빼고 다시 계산한다(사람 검토용으로 disputes에 남는다)
            rep = s.build_report()
        return {"ok": True, "excluded": sum(1 for x in rep.get("sentences", []) if x.get("excluded"))}

    @r.get("/api/users/{uid}/dashboard")
    def dashboard(uid: str):
        level, rec = lab.level_and_recommendation(uid)
        out, missed = [], {}
        for row in lab.user_sessions(uid):
            rep = row["report"]
            if not rep:
                continue
            out.append({"date": time.strftime("%m-%d %H:%M", time.localtime((row["started_at"] or 0) / 1000)),
                        "persona": rep["session"]["alias"], "resist": resist_change(rep),
                        "look": rep["session"].get("look"),         # 프로필 얼굴(web/js/face.js). 11/27 전 리포트에는 없다
                        "branch": bool(row.get("parent_session"))})
            for m in rep["missed"]:
                key = m["label"].replace("확인해 볼 순간: ", "")
                missed[key] = missed.get(key, 0) + 1
        rank = sorted(({"label": k, "count": v} for k, v in missed.items()), key=lambda x: -x["count"])[:5]
        return {"level": level, "recommendation": rec, "sessions": out, "missed_rank": rank}

    return r
