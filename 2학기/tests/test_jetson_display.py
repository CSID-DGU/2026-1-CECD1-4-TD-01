from urllib.error import HTTPError
from urllib.request import urlopen
import json

from fastapi.testclient import TestClient
import pytest

from iot.jetson import viewer
from lab import display
from lab.llm import ScriptedLLM
from lab.persona import generator
from lab.server import Lab, create_app


def receive(ws, kind):
    while (message := ws.receive_json())["type"] != kind:
        pass
    return message


def test_display_discovers_server_and_mirrors_session(monkeypatch):
    monkeypatch.setattr(viewer, "broadcast_addresses", lambda: {"127.0.0.1"})
    monkeypatch.setattr(generator, "survey_current", lambda _: True)
    lab = Lab(db=":memory:", llm=ScriptedLLM())
    client = TestClient(create_app(lab))
    client.post("/api/users", json={"user_id": "display-test"}).raise_for_status()
    session = client.post("/api/sessions", json={
        "user_id": "display-test", "persona_id": "P4", "mode": "mini",
    }).raise_for_status().json()

    with display.serve(lab, "127.0.0.1", 0) as port:
        def frame():
            with urlopen(f"http://127.0.0.1:{port}/state", timeout=3) as response:
                return json.load(response)

        assert viewer.discover(port) == ["127.0.0.1"]
        assert frame() == {"status": "idle"}
        with pytest.raises(HTTPError, match="404"):
            urlopen(f"http://127.0.0.1:{port}/api/users", timeout=3)
        with client.websocket_connect(f"/ws/{session['session_id']}") as ws:
            ws.send_json({"type": "begin"})
            receive(ws, "lamp")
            first = frame()
            assert first["name"] == session["client_alias"]
            assert set(first) == {"status", "id", "name", "look", "stage", "gauge", "blink", "thinking"}
            ws.send_json({"type": "counselor_msg", "text": "당장 그만두세요. 그렇게 하면 안 됩니다."})
            early = receive(ws, "lamp")["state"]
            assert frame()["gauge"] == early["gauge"]
            receive(ws, "client_msg")
            end_of_turn = receive(ws, "lamp")["state"]
            after = frame()
            assert {key: after[key] for key in ("stage", "gauge", "blink")} == {
                key: end_of_turn[key] for key in ("stage", "gauge", "blink")
            }
            assert not after["thinking"]
            ws.send_json({"type": "end_session"})
            receive(ws, "report_ready")
        assert frame() == {"status": "idle"}
