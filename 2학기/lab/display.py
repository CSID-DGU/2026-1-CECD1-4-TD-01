"""젯슨에 얼굴 상태만 제공하는 별도 HTTP·UDP 포트."""

from contextlib import ExitStack, contextmanager
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from socketserver import BaseRequestHandler, UDPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from iot.jetson.viewer import AVAILABLE, DISCOVER, STATE_PATH, send
from iot.jetson.voice_wire import check, signature, valid_nonce

from .rules import lamp

log = logging.getLogger("lab.display")


def voice_session(lab):
    session = lab.active()
    if session is None or session.finishing or session.mode == "eval" or session.id not in lab.sockets:
        return None
    return session


def session_look(session) -> dict:
    return {key: session.card["conditions"].get(key) for key in ("gender", "age_band", "state")}


def frame(lab) -> dict:
    session = lab.active()
    if session is None or not session.lamp_on or session.finishing:
        return {"status": "idle"}
    cue = session.face_cue or lamp.state(session.st.gauge)
    return {
        "status": "active",
        "id": session.id,
        "name": session.card["profile"]["alias"],
        "look": session_look(session),
        "stage": cue["stage"],
        "gauge": cue["gauge"],
        "blink": cue["blink"],
        "thinking": session.face_thinking,
    }


@contextmanager
def serve(lab, host: str, port: int, *, voice_token: str | None = None):
    class HttpHandler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def voice_allowed(self, body=b""):
            if not voice_token:
                self.send_error(404)
                return False
            nonce = self.headers.get("X-Hearsal-Nonce", "")
            supplied = self.headers.get("X-Hearsal-Signature", "")
            expected = signature(voice_token, "request", self.command, self.path, nonce, body)
            if not valid_nonce(nonce) or not check(supplied, expected):
                self.send_error(403)
                return False
            return True

        def json(self, data, *, signed=False):
            body = json.dumps(data).encode()
            headers = {}
            if signed:
                nonce = self.headers["X-Hearsal-Nonce"]
                headers["X-Hearsal-Signature"] = signature(voice_token, "response", self.command, self.path, nonce, body)
            send(self, body, "application/json", headers=headers)

        def do_GET(self):
            url = urlsplit(self.path)
            if self.path == STATE_PATH:
                self.json(frame(lab))
            elif url.path != "/voice":
                self.send_error(404)
            elif self.voice_allowed():
                session = voice_session(lab)
                job = parse_qs(url.query).get("job", [""])[0]
                self.json({"status": "idle"} if session is None else {
                    "status": "active", "id": session.id, "reply": session.voice_reply,
                    "speaker": {"name": session.card["profile"]["alias"], "gender": session.card["conditions"]["gender"]},
                    "busy": not session.st.client_turn_no or session.face_thinking or bool(session.voice_pending),
                    "job": session.voice_jobs.get(job),
                }, signed=True)

        def do_POST(self):
            if self.path != "/voice":
                self.send_error(404)
                return
            if not voice_token:
                self.send_error(404)
                return
            self.connection.settimeout(2)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8192:
                    raise ValueError
                body = self.rfile.read(size)
                if not self.voice_allowed(body):
                    return
                data = json.loads(body)
                sid, job, text = data["session"], str(UUID(data["job"])), data["text"].strip()
                if not text or len(text) > 600 or not isinstance(sid, str):
                    raise ValueError
            except (ValueError, OSError, KeyError, TypeError, AttributeError):
                self.send_error(400)
                return
            if lab.loop is None or lab.loop.is_closed() or lab.voice_submit is None:
                self.json({"status": "unavailable"}, signed=True)
                return
            future = asyncio.run_coroutine_threadsafe(lab.voice_submit(sid, job, text), lab.loop)
            try:
                result = future.result(timeout=2)
            except TimeoutError:
                future.cancel()
                self.send_error(503)
                return
            self.json({"status": result}, signed=True)

    class DiscoveryHandler(BaseRequestHandler):
        def handle(self):
            packet, sock = self.request
            if packet == DISCOVER:
                sock.sendto(AVAILABLE, self.client_address)

    with ExitStack() as stack:
        try:
            http = stack.enter_context(ThreadingHTTPServer((host, port), HttpHandler))
        except OSError as exc:
            log.warning("젯슨 화면 포트 %s를 열지 못했습니다: %s", port, exc)
            yield
            return
        port = http.server_port
        servers = [http]
        try:
            servers.append(stack.enter_context(UDPServer((host, port), DiscoveryHandler)))
        except OSError as exc:
            log.warning("젯슨 서버 자동 찾기 포트 %s를 열지 못했습니다: %s", port, exc)
        for server in servers:
            Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
            stack.callback(server.shutdown)
        log.info("젯슨 캐릭터 상태 포트: %s", port)
        yield port
