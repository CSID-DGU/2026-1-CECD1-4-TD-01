"""공통 API: 첫 화면, 상태 확인, 사용자 등록, 선택지 목록, 장치(피드백 장치·저항 전등) 상태."""
from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from counsel_eval import config

from .. import credit
from ..persona import card as cardmod
from ..session import now_ms


class UserIn(BaseModel):
    user_id: str
    consent_share: bool = False


def router(lab) -> APIRouter:
    r = APIRouter()

    @r.get("/")
    def index():
        return RedirectResponse("/static/index.html")

    @r.get("/api/health")
    def health():
        return {"llm": lab.llm_model(), "coder": lab.coder.version, "bus": type(lab.bus).__name__,
                "criteria_ver": config.rules("criteria")["criteria_ver"]}

    @r.post("/api/users")
    def users(u: UserIn):
        if not re.fullmatch(r"[A-Za-z0-9_-]{2,20}", u.user_id):
            raise HTTPException(400, "가명 ID는 영문·숫자 2~20자")
        if lab.store.query("SELECT 1 FROM users WHERE user_id=?", (u.user_id,)):
            lab.store.update("users", {"user_id": u.user_id},
                             {"consent_share": int(u.consent_share)})
        else:
            lab.store.insert("users", {"user_id": u.user_id, "created_at": now_ms(),
                                       "consent_share": int(u.consent_share), "level": 1})
        level, rec = lab.level_and_recommendation(u.user_id)
        return {"user_id": u.user_id, "level": level, "recommendation": rec}

    @r.get("/api/options")
    def options():
        L = cardmod.AXIS_LABELS
        axes = {
            "state": {"label": "심리 상태", "values": [{"id": k, "label": v} for k, v in L["state"].items()]},
            "severity": {"label": "심한 정도(공식 설문 구간)",
                         "values": [{"id": k, "label": v} for k, v in L["severity"].items()]},
            "age_band": {"label": "나이대", "values": [{"id": k, "label": v} for k, v in L["age_band"].items()]},
            "gender": {"label": "성별", "values": [{"id": k, "label": v} for k, v in L["gender"].items()]},
            "style": {"label": "대화 스타일", "values": [{"id": k, "label": v} for k, v in L["style"].items()]},
            "resistance": {"label": "저항", "values": [{"id": k, "label": v} for k, v in L["resistance"].items()]},
            "crisis_level": {"label": "위기 신호", "values": [{"id": str(k), "label": v} for k, v in L["crisis_level"].items()]},
        }
        return {"axes": axes, "llm": {"status": lab.llm_model(), "note": lab.llm_note()}}

    @r.get("/api/credit")
    def credit_status():
        """공유 크레딧 장부의 어림 잔액(장부.json이 없으면 enabled=false). 장부는 서버가 1분마다 뒤에서 고친다."""
        st = credit.status()
        return {**st, "text": credit.text(st)}

    @r.get("/api/devices/{desk}")
    def devices(desk: str):
        d = lab.devices
        lux = d["lux"]
        return {"feedback": d["feedback"], "lamp": d["lamp"], "lux": lux,
                "lux_ok": lux is not None and lux >= config.constants()["iot"]["lux_min"]}

    return r
