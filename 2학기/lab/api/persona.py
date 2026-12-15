"""페르소나 생성 API: 미리 만든 내담자 목록, 새 내담자 만들기(백그라운드 작업), 작업 진행 확인."""
from __future__ import annotations

import logging
import threading
import time
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from counsel_eval import config

from ..persona import card as cardmod
from ..persona import generator, intake
from ..rules import difficulty, gauge
from .shared import ROOT

log = logging.getLogger("lab")


class GenIn(BaseModel):
    conditions: dict


def preset_row(c: dict) -> dict:
    """카드 → 화면 목록 한 줄(숨긴 정보·성향은 public_view가 뺀다)."""
    v = cardmod.public_view(c)
    val = c.get("validation", {})
    cond, p = c["conditions"], c["profile"]
    v["row"] = {"age": p.get("age"), "sex": cardmod.AXIS_LABELS["gender"][cond["gender"]], "job": p.get("job", ""),
                "complaint": c.get("chief_complaint", ""), "tags": v["tags"], "note": c.get("summary", "")}
    v["intake"] = intake.build(c)
    v["difficulty"] = difficulty.summary(c)      # 난이도 변수 7개(rules/difficulty.py)
    v["summary"] = v["summary"] + " · " + " · ".join(v.pop("tags"))
    ok, _ = generator.usable(c)
    state = ("규칙·설문 검증 통과" if ok else "재점검 필요(점검 뒤 카드가 바뀜)" if val.get("passed") else "검증 실패")
    v["validation"] = f"PHQ-9 {val.get('phq9')} · GAD-7 {val.get('gad7')} · {state} · {c.get('review_status', 'draft')}"
    v["usable"] = ok
    # 화면 캐릭터(web/js/face.js)의 모습과 처음 만날 때의 교감도(회기 시작값과 같은 계산, lab/session.py)
    v["look"] = {"gender": cond.get("gender"), "age_band": cond.get("age_band"), "state": cond.get("state"),
                 "gauge": gauge.start_value(cond["resistance"], demo=bool(c.get("demo")), trait=c.get("trait"),
                                            shift=difficulty.gauge_mods(c)["start"])}
    return v


def router(lab) -> APIRouter:
    r = APIRouter()

    @r.get("/api/presets")
    def presets():
        shown = config.constants()["session"]["presets_shown"]
        steps = config.constants()["session"]["level_presets"]
        cards = lab.cards()
        rows = [preset_row(cards[p]) for p in shown if p in cards and cards[p].get("preset")]
        for v in rows:      # 난이도 = 처음 추천되는 단계(사용자 단계와 같은 1~4 눈금)
            v["level"] = min((int(k) for k, ids in steps.items() if v["id"] in ids), default=v["level"])
        return rows

    @r.post("/api/personas/generate")
    def generate(g: GenIn):
        cond = dict(g.conditions)
        cond["crisis_level"] = int(cond.get("crisis_level", 0))
        why = cardmod.forbidden_combo(cond)
        if why:
            raise HTTPException(400, f"만들 수 없는 조합입니다: {why}")
        jid = uuid.uuid4().hex[:10]
        lab.jobs[jid] = {"status": "running", "message": "시작", "result": None}

        def run() -> None:
            try:
                seed = int(time.time()) % 1_000_000
                llm = None if lab.llm_status == "scripted" else lab.llm
                card = generator.generate(cond, seed, llm=llm,
                                          progress=lambda m: lab.jobs[jid].update(message=m), card_id=f"G{seed}")
                generator.save(card, ROOT / "personas" / "generated" / f"{card['id']}.json")
                if card["validation"]["passed"]:
                    lab.jobs[jid].update(status="done", message="완료", result=preset_row(card))
                else:
                    lab.jobs[jid].update(status="failed", message="검증 실패: " +
                                         "; ".join((card["validation"]["rule_errors"]
                                                   + card["validation"].get("survey_errors", []))[:2]))
            except Exception as e:     # noqa: BLE001
                log.exception("카드 생성 실패")
                lab.jobs[jid].update(status="failed", message=f"생성 실패: {e}")

        threading.Thread(target=run, daemon=True).start()
        return {"job_id": jid}

    @r.get("/api/jobs/{jid}")
    def job(jid: str):
        if jid not in lab.jobs:
            raise HTTPException(404)
        return lab.jobs[jid]

    return r
