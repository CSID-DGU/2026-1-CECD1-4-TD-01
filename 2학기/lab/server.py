"""실습실 서버(FastAPI). web/의 화면과 REST·WebSocket 계약을 구현한다.

실행: python -m lab.server [--port 8000] [--scripted]
- 로컬 LLM(Ollama, localhost)이 없으면 ScriptedLLM으로 진행하고 /api/options의 llm.status에 'scripted'로 알린다
- 판정·점수는 counsel_eval(오프라인)만 낸다
- 선택: 환경 변수 LAB_DIALOGUE_LLM=cloud면 내담자 대사만 외부 API로 만든다(lab/cloud_llm.py). 실패하면 로컬로 넘긴다
- 이 파일은 서버 전역 상태(Lab)와 실행(main)만 둔다. 주소별 처리는 lab/api/의 파트별 파일에 있다
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import threading
from contextlib import nullcontext

import yaml
from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.staticfiles import StaticFiles

from counsel_eval import config, segment
from counsel_eval.classifier import default_model
from counsel_eval.coder import Coder

from .api import common as api_common
from .api import dialogue as api_dialogue
from .api import feedback as api_feedback
from .api import persona as api_persona
from .api import survey as api_survey
from .api.shared import ROOT  # noqa: F401  (예전 import 경로 유지)
from .bus import make_bus, topic
from . import cloud_llm, credit, display
from iot.jetson.viewer import DISPLAY_PORT
from .llm import LLM, ScriptedLLM
from .persona import generator
from .session import Session, now_ms
from .store import Store

log = logging.getLogger("lab")
LEVEL_PRESETS = {int(k): v for k, v in config.constants()["session"]["level_presets"].items()}


class Lab:
    """서버 전역 상태. 테스트에서는 Lab(...)을 직접 만들어 create_app(lab)에 넘긴다."""

    def __init__(self, db: str = "data/lab.sqlite3", llm=None, desk_cfg: dict | None = None,
                 scripted: bool = False) -> None:
        self.store = Store(db)
        # 전문가 설문 응답 CSV: 데이터베이스와 같은 폴더의 설문응답/ (메모리 DB로 도는 시험에서는 파일을 만들지 않는다)
        self.survey_csv = None if db == ":memory:" else self.store.path.parent / "설문응답" / "히어설_설문응답.csv"
        self.desk_cfg = desk_cfg or yaml.safe_load(open(ROOT / "config/desk.yaml", encoding="utf-8"))
        self.desk = self.desk_cfg["desk"]
        if llm is not None:
            self.llm, self.llm_status = llm, getattr(llm, "model", "custom")
        elif scripted:
            self.llm, self.llm_status = ScriptedLLM(), "scripted"
        else:
            fb_name = config.constants()["llm"]["fallback_model"]
            real, fb = LLM(), LLM(model=fb_name)
            if real.available():
                # 설치돼 있어도 메모리가 모자라면 못 올린다. 그때는 작은 모델로 자동으로 바꾼다(llm.LLM._post)
                real.fallback_model = fb_name if fb.available() else ""
                self.llm, self.llm_status = real, real.model
            else:
                self.llm, self.llm_status = (fb, fb.model) if fb.available() else (ScriptedLLM(), "scripted")
        if llm is None and cloud_llm.enabled():
            # 선택: 내담자 대사만 외부 API로 만든다(환경 변수 LAB_DIALOGUE_LLM=cloud). 카드·설문·채점은 그대로 로컬
            self.local_status = self.llm_status
            # 11/26 사용자 결정: API가 안 되면 로컬 모델·미리 정한 대사로 대신하지 않는다(strict). 그 턴을 되돌리고 까닭을 알린다
            self.llm = cloud_llm.CloudLLM(local=self.llm, strict=True)
            self.llm_status = self.llm.model
            log.info("내담자 대사: 외부 API %s (실패하면 대신하지 않고 그 말을 되돌림)", self.llm.model)
        if isinstance(self.llm, (LLM, cloud_llm.CloudLLM)) and llm is None:
            threading.Thread(target=self._warm_llm, daemon=True).start()
        self.coder = Coder(default_model())
        self.sessions: dict[str, Session] = {}
        self.sockets: dict[str, WebSocket] = {}
        self.jobs: dict[str, dict] = {}
        self.tasks: set = set()                  # 돌고 있는 마무리 작업(api/dialogue.finish)
        self.devices = {"feedback": False, "lamp": False, "lux": None}    # 피드백 장치·저항 전등(심박 측정은 11/26에 뺐다)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.voice_submit = None
        self.jetson_voice = False
        self.bus = make_bus(self.desk_cfg.get("broker"), client_id="lab-server")
        self.bus.subscribe(topic(self.desk, "mark"), self._on_mark)
        self.bus.subscribe(topic(self.desk, "lux"), self._on_lux)
        self.bus.subscribe(topic(self.desk, "status/#"), self._on_status)
        self.bus.publish(topic(self.desk, "session"), {"state": "idle"}, qos=1, retain=True)

    def _warm_llm(self) -> None:
        """서버 시작 직후 모델을 메모리에 올려 본다. 실패하면 화면에 알린다(대화는 대체 대사로 이어 간다)."""
        ok = self.llm.warm()
        log.info("LLM 준비: %s (%s)", self.llm.model, "성공" if ok else "실패")

    def llm_model(self) -> str:
        """지금 쓰는 모델 이름. 대화 중 작은 모델로 바뀌었으면 바뀐 이름."""
        return getattr(self.llm, "model", self.llm_status) if self.llm_status != "scripted" else "scripted"

    def llm_note(self) -> str:
        """화면에 보여 줄 AI 모델 상태 안내. 문제가 없으면 빈 문자열."""
        if self.llm_status == "scripted":
            return "로컬 LLM이 없어 미리 정한 대사로 진행합니다"
        if getattr(self.llm, "loaded", None) is False:
            return ("AI 모델을 메모리에 올리지 못해 미리 정한 대사가 나옵니다. "
                    "다른 프로그램을 닫고 서버를 다시 켜 주세요")
        return getattr(self.llm, "note", "")

    # ------------------------------------------------------------ 카드

    def cards(self) -> dict[str, dict]:
        out = {}
        for p in sorted((ROOT / "personas").glob("**/*.json")):
            try:
                c = json.loads(p.read_text(encoding="utf-8"))
                out[c["id"]] = c
            except Exception:
                continue
        return out

    def card(self, pid: str) -> dict:
        c = self.cards().get(pid)
        if not c:
            raise HTTPException(404, "카드를 찾을 수 없습니다")
        return c

    # ------------------------------------------------------------ 버스 처리(다른 스레드에서 불림)

    def active(self) -> Session | None:
        """장치 버튼 신호를 받을 회기. 화면이 붙어 있는 회기, 그다음 가장 나중에 만든 회기.
        창을 닫고 버려 둔 회기(시간이 지난 것)는 뺀다."""
        live = [s for s in list(self.sessions.values()) if s.desk == self.desk and s.status == "running"
                and not (s.status == "running" and s.over())]
        return max(enumerate(live), key=lambda x: (x[1].id in self.sockets, x[0]))[1] if live else None

    def _on_mark(self, t: str, p: dict) -> None:
        s = self.active()
        if s:
            s.on_mark(int(p.get("ts") or now_ms()))

    def _on_lux(self, t: str, p: dict) -> None:
        self.devices["lux"] = p.get("lux")

    def _on_status(self, t: str, p: dict) -> None:
        dev = t.rsplit("/", 1)[-1]
        if dev in ("feedback", "lamp"):
            self.devices[dev] = bool(p.get("online"))

    def push(self, sid: str, msg: dict) -> None:
        ws = self.sockets.get(sid)
        if ws is None or self.loop is None:
            return
        asyncio.run_coroutine_threadsafe(ws.send_json(msg), self.loop)

    def publish(self, kind: str, payload: dict) -> None:
        # session·state는 retained: 장치가 늦게 켜지거나 다시 붙어도 지금 상태를 바로 받는다
        self.bus.publish(topic(self.desk, kind), payload, qos=1, retain=kind in ("session", "state"))

    # ------------------------------------------------------------ 사용자·대시보드

    def user_sessions(self, uid: str) -> list[dict]:
        rows = self.store.query("SELECT s.*, r.report_json FROM sessions s LEFT JOIN reports r ON s.session_id=r.session_id "
                                "WHERE s.user_id=? ORDER BY s.started_at", (uid,))
        for r in rows:
            r["report"] = json.loads(r["report_json"]) if r.get("report_json") else None
        return rows

    def usable_presets(self, level: int) -> list[str]:
        """그 단계 추천 카드 중 연습에 쓸 수 있는 것. 없으면 가까운 위 단계, 그다음 아래 단계에서 찾는다
        (예: 설문 점검이 낡은 카드는 시작할 수 없다)."""
        cards = self.cards()
        order = list(range(level, 5)) + list(range(level - 1, 0, -1))
        for lv in order:
            ok = [p for p in LEVEL_PRESETS[lv] if p in cards and generator.usable(cards[p])[0]]
            if ok:
                return ok
        return LEVEL_PRESETS[level]

    def level_and_recommendation(self, uid: str) -> tuple[int, str]:
        rows = [r for r in self.user_sessions(uid) if r["report"] and not r.get("parent_session")]
        level = 1
        if rows:
            level = max(int(self.store.query("SELECT level FROM users WHERE user_id=?", (uid,))[0]["level"] or 1), 1)
            # 최근 2회기 모두 반영:질문 비율과 허락 없는 조언·직면이 MITI 참고 기준 안이면 한 단계 올린다
            last2 = [r["report"]["metrics"] for r in rows[-2:]]
            if len(last2) == 2 and level < 4 and all(m[k]["grade"] in ("basic", "proficient")
                                                     for m in last2 for k in ("rq_ratio", "mina")):
                level += 1
                self.store.update("users", {"user_id": uid}, {"level": level})
        cards = self.cards()
        rec = "추천: " + ", ".join(f"{cards[p]['profile']['alias']}" for p in self.usable_presets(level) if p in cards)
        return level, rec


class FreshStatic(StaticFiles):
    """화면 파일은 쓸 때마다 바뀌었는지 묻게 한다. 안 그러면 업데이트 뒤에도 브라우저가 예전 화면을 쓴다(11/24)."""

    def file_response(self, *args, **kwargs):
        r = super().file_response(*args, **kwargs)
        r.headers["Cache-Control"] = "no-cache"
        return r


def create_app(lab: Lab | None = None) -> FastAPI:
    """화면 파일(/static)과 파트별 API(lab/api/*.py)를 하나로 묶는다."""
    lab = lab or Lab()
    app = FastAPI(title="히어설(Hearsal)")
    app.state.lab = lab
    app.mount("/static", FreshStatic(directory=str(ROOT / "web")), name="static")
    for part in (api_common, api_persona, api_dialogue, api_feedback, api_survey):
        app.include_router(part.router(lab))
    return app


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--display", action=argparse.BooleanOptionalAction, default=os.name == "nt",
                    help="젯슨 캐릭터 상태 제공(윈도우 기본 켜짐)")
    ap.add_argument("--display-host", default="0.0.0.0")
    ap.add_argument("--display-port", type=int, default=DISPLAY_PORT)
    ap.add_argument("--voice-token-file", type=Path, help="젯슨 음성 입출력을 켜고 이 파일의 연결 토큰을 사용")
    ap.add_argument("--db", default=str(ROOT / "data/lab.sqlite3"))
    ap.add_argument("--scripted", action="store_true", help="로컬 LLM 없이 미리 정한 대사로")
    ap.add_argument("--cloud", action="store_true", help="내담자 대사를 외부 API로(LAB_DIALOGUE_LLM=cloud와 같음)")
    a, old = ap.parse_known_args()      # 예전 실행 파일의 --fake-speed·--camera(심박, 11/26에 뺌)는 무시한다
    if old:
        print("무시한 옵션:", " ".join(old))
    if a.cloud:
        os.environ[cloud_llm.ENV_SWITCH] = "cloud"
    logging.basicConfig(level=logging.INFO)
    voice_token = None
    if a.voice_token_file and not a.display:
        ap.error("젯슨 음성에는 --display가 필요합니다")
    if a.display:
        key_file = a.voice_token_file or ROOT / "data/.jetson-voice-key"
        if a.voice_token_file or key_file.is_file():
            try:
                token = key_file.read_text(encoding="utf-8").strip()
                if len(token) < 32 or not token.isascii():
                    raise ValueError("음성 연결 토큰에는 무작위 ASCII 32자 이상이 필요합니다")
                voice_token = token
            except (OSError, ValueError):
                if a.voice_token_file:
                    ap.error("젯슨 음성 연결 키를 읽지 못했습니다. 무작위 ASCII 32자 이상인지 확인해 주세요.")
                log.warning("젯슨 음성 연결 키를 읽지 못했습니다. 채팅으로 진행합니다.")
    if cloud_llm.enabled() and not a.scripted:
        # AI 내담자로 켤 때는 먼저 외부 API를 한 번 불러 본다. 안 되면 켜지 않는다(로컬로 대신하지 않음, 11/26 사용자 결정)
        why = cloud_llm.ping()
        if why:
            print(flush=True)
            print("[히어설을 켜지 않았습니다] AI 내담자(외부 API)에 연결되지 않습니다.", flush=True)
            print("  " + why, flush=True)
            print(flush=True)
            raise SystemExit(2)
        print("외부 API 연결 확인됨.", flush=True)
    if credit.enabled():    # 공유 크레딧 장부(장부.json이 있을 때만). 실패해도 켜는 데는 상관없다
        print(credit.text(credit.report(force=True)) + " (모든 PC 합산 어림, 정확한 값은 Console)", flush=True)
        threading.Thread(target=credit.keep_reporting, daemon=True).start()
    import uvicorn
    lab = Lab(db=a.db, scripted=a.scripted)
    log.info("LLM: %s, 판정기: %s", lab.llm_status, lab.coder.version)
    # 형태소 분석기를 미리 읽는다. 안 하면 첫 말의 저항값이 몇 초 늦게 나온다(11/24 실측 7.4초)
    threading.Thread(target=segment.split, args=("안녕하세요. 오늘 어떤 일로 오셨어요?",), daemon=True).start()
    app = create_app(lab)
    with display.serve(lab, a.display_host, a.display_port, voice_token=voice_token) if a.display else nullcontext() as display_port:
        lab.jetson_voice = bool(display_port and voice_token)
        uvicorn.run(app, host=a.host, port=a.port)


if __name__ == "__main__":
    main()
