"""대화 API: 회기 만들기·되감기·지우기, 실시간 대화 WebSocket(/ws/{sid}).

회기가 끝나면 feedback.finish(lab, s)로 리포트를 넘긴다(파트 사이 약속).
"""
from __future__ import annotations

import asyncio
import logging
import uuid

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from counsel_eval import config

from ..persona import card as cardmod
from ..persona import generator, intake
from ..display import session_look, voice_session
from ..llm import CloudDown
from ..rules import lamp
from ..session import Session, now_ms
from . import feedback

log = logging.getLogger("lab")


class SessionIn(BaseModel):
    user_id: str
    persona_id: str
    mode: str = "practice"
    lamp_on: bool | None = None     # 저항 전등. 비우면 회기 종류별 기본값(config/constants/iot.yaml state_lamp)


class RewindIn(BaseModel):
    turn_idx: int


def router(lab) -> APIRouter:
    r = APIRouter()

    async def submit_voice(sid: str, job: str, text: str) -> str:
        s = voice_session(lab)
        if s is None or s.id != sid:
            return "unavailable"
        if job in s.voice_jobs:
            return s.voice_jobs[job]
        if s.face_thinking or s.voice_pending:
            return "busy"
        if len(s.voice_jobs) >= 200:
            return "unavailable"
        s.voice_pending = job
        s.voice_jobs[job] = "processing"

        async def run():
            try:
                ok = await handle(s, lab.sockets[sid], {"type": "counselor_msg", "text": text}, voice=True)
                s.voice_jobs[job] = "done" if ok else "failed"
            except (RuntimeError, KeyError):
                s.voice_jobs[job] = "failed"
            finally:
                s.voice_pending = None

        task = asyncio.create_task(run())
        lab.tasks.add(task)
        task.add_done_callback(lab.tasks.discard)
        return "processing"

    lab.voice_submit = submit_voice

    async def client_message(s, websocket, text, *, voice=False, opening=False):
        if s.mode != "eval":
            s.voice_reply = {"seq": s.st.client_turn_no, "text": text, "at": now_ms()}
        await websocket.send_json({"type": "client_msg", "text": text, "voice": voice})

    def new_session(user_id: str, card: dict, mode: str, branch: dict | None = None,
                    seed: int | None = None, lamp_on: bool | None = None) -> Session:
        sid = uuid.uuid4().hex[:12]
        s = Session(session_id=sid, card=card, llm=lab.llm, coder=lab.coder, user_id=user_id, mode=mode,
                    desk=lab.desk, seed=seed, store=lab.store, publish=lab.publish,
                    branch_from=branch, lamp_on=lamp_on)
        lab.sessions[sid] = s
        lab.store.insert("sessions", {"session_id": sid, "user_id": user_id, "persona_id": card["id"], "desk": lab.desk,
                                      "mode": mode,
                                      "started_at": now_ms(), "llm_model": lab.llm_model(), "prompt_ver": "04-7.1",
                                      "classifier_ver": lab.coder.version,
                                      "rules_ver": config.constants()["rules_ver"],
                                      "criteria_ver": config.rules("criteria")["criteria_ver"], "seed": s.seed,
                                      "parent_session": (branch or {}).get("parent_session"),
                                      "parent_turn": (branch or {}).get("parent_turn")})
        return s

    def session_out(s: Session) -> dict:
        v = cardmod.public_view(s.card)
        # look: 채팅 옆 캐릭터(11/27). 성별·나이대·마음 상태로 모습을, 지금 단계로 첫 표정을 정한다
        look = dict(session_look(s), stage=lamp.state(s.st.gauge)["stage"], gauge=s.st.gauge)
        return {"session_id": s.id, "desk": s.desk, "client_alias": s.card["profile"]["alias"],
                "client_tag": " · ".join(v["tags"]), "mode": s.mode, "intake": intake.build(s.card), "look": look,
                "jetson_voice": lab.jetson_voice and s.mode != "eval"}

    async def say(s: Session, msg: dict) -> None:
        """지금 붙어 있는 화면으로 보낸다(다시 붙은 화면 포함). 끊겨 있으면 넘어간다."""
        ws = lab.sockets.get(s.id)
        if ws is None:
            return
        try:
            await ws.send_json(msg)
        except Exception:       # noqa: BLE001  보내는 사이에 끊긴 화면
            log.info("화면이 끊겨 보내지 못함: %s", msg.get("type"))

    def get_session(sid: str) -> Session:
        s = lab.sessions.get(sid)
        if not s:
            raise HTTPException(404, "회기를 찾을 수 없습니다(서버가 다시 시작되었을 수 있습니다)")
        return s

    @r.post("/api/sessions")
    def sessions(b: SessionIn):
        card = lab.card(b.persona_id)
        ok, why = generator.usable(card)
        if not ok:
            raise HTTPException(400, why)
        if card.get("eval_only") and b.mode != "eval":
            raise HTTPException(400, "평가 전용 카드입니다")
        if b.mode not in ("practice", "mini", "eval"):
            raise HTTPException(400, "회기 종류 오류")
        s = new_session(b.user_id, card, b.mode, lamp_on=b.lamp_on)
        lab.publish("session", {"state": "check"})
        return session_out(s)

    @r.get("/api/sessions/{sid}/resume")
    def resume(sid: str):
        """새로고침·연결 끊김 뒤 하던 회기를 이어서 열기 위한 정보. 대화 기록은 WebSocket begin(resume)이 준다."""
        s = get_session(sid)
        return dict(session_out(s), status=s.status, report=s.report is not None)

    @r.post("/api/sessions/{sid}/rewind")
    def rewind(sid: str, b: RewindIn):
        s = get_session(sid)
        try:
            br = s.branch_state(b.turn_idx)
        except KeyError as e:
            raise HTTPException(400, str(e)) from e
        ns = new_session(s.user_id, s.card, s.mode, branch=br, seed=s.seed, lamp_on=s.lamp_on)
        out = session_out(ns)
        out["history"] = ns.history()
        out["parent_session"] = sid
        return out

    @r.delete("/api/sessions/{sid}")
    def delete(sid: str):
        lab.store.delete_session(sid)
        lab.sessions.pop(sid, None)
        return {"deleted": sid}

    # ---------------- WebSocket
    @r.websocket("/ws/{sid}")
    async def ws(websocket: WebSocket, sid: str):
        await websocket.accept()
        s = lab.sessions.get(sid)
        if not s:
            await websocket.send_json({"type": "gone", "message": "회기를 찾을 수 없습니다. 서버가 다시 켜졌으면 새 회기를 시작해 주세요."})
            await websocket.close()
            return
        lab.sockets[sid] = websocket
        lab.loop = asyncio.get_running_loop()
        s.on_lamp = lambda st: lab.push(sid, {"type": "lamp", "state": st, "early": True})
        ticker = asyncio.create_task(tick(s, websocket))
        try:
            while True:
                m = await websocket.receive_json()
                await handle(s, websocket, m)
        except WebSocketDisconnect:
            pass
        except RuntimeError:      # 말을 처리하는 사이에 화면이 끊김. 처리한 말은 남아 있고 이어하기로 다시 볼 수 있다
            log.info("화면이 끊김: %s", sid)
        finally:
            ticker.cancel()
            if lab.sockets.get(sid) is websocket:
                lab.sockets.pop(sid, None)

    async def tick(s: Session, websocket: WebSocket) -> None:
        told = False
        while True:
            await asyncio.sleep(1)
            if s.status == "running":
                for m in s.tick():
                    await websocket.send_json({"type": "nudge", "kind": m["type"], "on": m["on"]})
                rem = s.remaining_sec()
                await websocket.send_json({"type": "state", "remaining_sec": rem})
                if rem <= 0 and not told:
                    told = True
                    c = config.constants()["session"]
                    if s.overtime():
                        msg = (f"정해진 {s.duration_limit_sec() // 60}분이 지났습니다. 이어서 상담해도 됩니다. 마칠 때는 오늘 이야기를 정리하고 "
                               f"'회기 끝내기'를 눌러 주세요. 시작부터 {c['max_minutes']}분이 되면 저절로 끝납니다.")
                    else:
                        msg = (f"시간이 다 됐습니다. 마무리 인사를 하고 '회기 끝내기'를 눌러 주세요. "
                               f"누르지 않으면 {c['wrap_grace_sec']}초 뒤에 저절로 끝납니다.")
                    await websocket.send_json({"type": "time_up", "message": msg})
                if s.over():
                    end(s)
                    return

    def end(s: Session) -> None:
        """회기를 한 번만 닫는다. 시간 끝·끝내기 단추·내담자 종료가 겹쳐도 리포트(소감 만들기 포함)는 한 번만 만든다.
        화면이 끊겨도 리포트는 끝까지 만들고, 다시 붙은 화면에 알린다."""
        if s.finishing:
            return
        s.finishing = True
        task = asyncio.create_task(finish(s))
        lab.tasks.add(task)
        task.add_done_callback(lab.tasks.discard)

    async def after_end(s: Session, websocket: WebSocket) -> None:
        """닫힌 회기의 화면: 리포트가 있으면 열고, 만드는 중이면 기다리게 한다."""
        if s.report is not None:
            await websocket.send_json({"type": "report_ready", "session_id": s.id})
        else:
            await websocket.send_json({"type": "wrapping"})
            end(s)

    async def finish(s: Session) -> None:
        await say(s, {"type": "wrapping"})
        try:
            if s.report is None:
                await asyncio.to_thread(feedback.finish, lab, s)
        except Exception:       # noqa: BLE001
            log.exception("리포트 만들기 실패")
            s.finishing = False
            await say(s, {"type": "error", "message": "리포트를 만들지 못했습니다. '회기 끝내기'를 다시 눌러 주세요.", "stay": True})
            return
        await say(s, {"type": "report_ready", "session_id": s.id})

    async def handle(s: Session, websocket: WebSocket, m: dict, *, voice: bool = False):
        kind = m.get("type")
        if kind == "test_signal":
            lab.publish("nudge", {"type": "test", "on": True, "ts": now_ms()})
            for k in ("crisis", "question"):
                await websocket.send_json({"type": "nudge", "kind": k, "on": True})
                await asyncio.sleep(0.8)
                await websocket.send_json({"type": "nudge", "kind": k, "on": False})
        elif kind == "begin":
            if m.get("resume"):      # 새로고침·연결 끊김 뒤 이어하기
                turns = await asyncio.to_thread(s.wait_idle)
                await websocket.send_json({"type": "history", "turns": turns})
                if s.status == "ended" or s.finishing:
                    await after_end(s, websocket)
                    return
            first = s.begin()
            if first:
                s.face_thinking = True
                try:
                    await websocket.send_json({"type": "client_typing"})
                    await asyncio.sleep(0.8)
                    await client_message(s, websocket, first["text"], opening=True)
                finally:
                    s.face_thinking = False
            await websocket.send_json({"type": "state", "remaining_sec": s.remaining_sec()})
            await websocket.send_json({"type": "llm_note", "message": lab.llm_note()})
            await websocket.send_json({"type": "lamp", "state": s.lamp_state()})
        elif kind == "typing_started":
            s.set_typing(True)
        elif kind == "counselor_msg":
            text = str(m.get("text", "")).strip()
            if not text:
                return
            if s.status != "running":      # 회기가 이미 닫혔다(시간 끝과 겹침)
                await after_end(s, websocket)
                return
            if s.face_thinking or (s.voice_pending and not voice):
                await websocket.send_json({"type": "error", "message": "내담자 답변이 끝난 뒤 다시 보내 주세요."})
                return
            s.face_thinking = True
            try:
                if voice:
                    await websocket.send_json({"type": "counselor_voice", "text": text})
                await websocket.send_json({"type": "client_typing"})
                res = await asyncio.to_thread(s.counselor_turn, text, None, int(m.get("ts") or now_ms()))
            except Exception as e:      # noqa: BLE001
                log.exception("턴 처리 실패")
                if s.status != "running":
                    await after_end(s, websocket)
                    return
                # 처리하던 말은 되돌렸다(session.counselor_turn). AI 내담자 연결이 끊겼으면 까닭을 알린다(대체 대사로 잇지 않는다)
                msg = (f"AI 내담자에 연결되지 않아 이 말은 보내지지 않았습니다. {e.reason}" if isinstance(e, CloudDown)
                       else "내담자의 답을 만들지 못했습니다. 한 번 더 보내 주세요.")
                await websocket.send_json({"type": "lamp", "state": s.lamp_state()})
                await websocket.send_json({"type": "error", "message": msg, "voice": voice})
                return
            else:
                await asyncio.sleep(res["client"]["delay"])
            finally:
                s.face_thinking = False
            await client_message(s, websocket, res["client"]["text"], voice=voice)
            # AI 모델 상태 안내(작은 모델로 바뀜, 못 올림, 이번 대사만 실패). 문제가 없으면 빈 문자열로 지운다
            note = lab.llm_note() or ("이번 대사는 AI가 만들지 못해 미리 정한 대사를 냈습니다"
                                      if res["client"].get("llm_failed") else "")
            await websocket.send_json({"type": "llm_note", "message": note})
            await websocket.send_json({"type": "lamp", "state": res.get("lamp")})
            for n in res["nudges"]:
                await websocket.send_json({"type": "nudge", "kind": n["type"], "on": n["on"]})
            if res.get("client_ended"):     # 폭언이 두 번 이어져 내담자가 회기를 끝냄(docs/개선목록_1121.md B10)
                await websocket.send_json({"type": "client_left",
                                           "message": "연습 중단: 내담자가 상담을 끝냈습니다. 피드백에서 이유를 확인하세요."})
                await asyncio.sleep(1.5)
            if res["ended"]:
                end(s)
            return True
        elif kind == "hint":
            h = await asyncio.to_thread(s.hint)
            await websocket.send_json({"type": "hint", "hint": h, "message": "" if h else "지금은 힌트를 볼 수 없습니다."})
        elif kind == "end_session":
            end(s)

    return r
