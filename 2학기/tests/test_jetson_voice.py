import array
import json
from threading import Event
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4
import wave

from fastapi.testclient import TestClient
import pytest

from iot.jetson import voice
from lab import display
from lab.llm import ScriptedLLM
from lab.persona import generator
from lab.server import Lab, create_app


def until(websocket, kind):
    while (message := websocket.receive_json())["type"] != kind:
        pass
    return message


def test_signed_voice_turn_keeps_read_only_display_and_deduplicates(monkeypatch):
    monkeypatch.setattr(generator, "survey_current", lambda _: True)
    lab = Lab(db=":memory:", llm=ScriptedLLM())
    client = TestClient(create_app(lab))
    client.post("/api/users", json={"user_id": "voice-test"}).raise_for_status()
    sid = client.post("/api/sessions", json={
        "user_id": "voice-test", "persona_id": "P4", "mode": "mini",
    }).raise_for_status().json()["session_id"]
    token = "only-for-the-test-please-do-not-use"
    http = build_opener(ProxyHandler({}))
    with display.serve(lab, "127.0.0.1", 0, voice_token=token) as port:
        root = f"http://127.0.0.1:{port}"
        with pytest.raises(HTTPError, match="403"):
            http.open(root + "/voice")
        with pytest.raises(HTTPError, match="403"):
            voice.exchange(http, root, "another-key", "/voice")
        assert voice.exchange(http, root, token, "/voice") == {"status": "idle"}
        with client.websocket_connect(f"/ws/{sid}") as websocket:
            websocket.send_json({"type": "begin"})
            first = until(websocket, "client_msg")
            assert first["voice"] is False
            until(websocket, "lamp")
            assert "reply" not in json.load(http.open(root + "/state"))
            opening = voice.exchange(http, root, token, "/voice")
            assert opening["reply"]["seq"] == 1 and opening["reply"]["text"] == first["text"]
            assert opening["busy"] is False
            assert opening["speaker"] == {"name": "정하은", "gender": "F"}
            typed = "만나서 반가워요."
            websocket.send_json({"type": "counselor_msg", "text": typed})
            typed_reply = until(websocket, "client_msg")
            assert typed_reply["voice"] is False
            assert voice.exchange(http, root, token, "/voice")["reply"]["text"] == typed_reply["text"]
            text = "오늘은 어떤 이야기를 하고 싶으세요?"
            job = {"session": sid, "job": str(uuid4()), "text": text}
            assert voice.exchange(http, root, token, "/voice", {**job, "session": "previous"})["status"] == "unavailable"
            assert voice.exchange(http, root, token, "/voice", job)["status"] == "processing"
            assert voice.exchange(http, root, token, "/voice", job)["status"] == "processing"
            assert until(websocket, "counselor_voice")["text"] == text
            spoken = until(websocket, "client_msg")
            assert spoken["voice"] is True
            until(websocket, "lamp")
            assert voice.exchange(http, root, token, "/voice", job)["status"] == "done"
            assert voice.exchange(http, root, token, "/voice")["reply"]["text"] == spoken["text"]
            followup = "그 이야기를 더 듣고 싶어요."
            websocket.send_json({"type": "counselor_msg", "text": followup})
            followup_reply = until(websocket, "client_msg")
            assert followup_reply["voice"] is False
            assert voice.exchange(http, root, token, "/voice")["reply"]["text"] == followup_reply["text"]
            assert [turn["text"] for turn in lab.sessions[sid].history() if turn["speaker"] == "counselor"] == [
                typed, text, followup,
            ]
            assert lab.sessions[sid].history().count({"speaker": "counselor", "text": text}) == 1


def test_reply_closes_mic_before_playback_and_reconnect_does_not_repeat(monkeypatch, tmp_path):
    token_file = tmp_path / "key"
    token_file.write_text("test-key", encoding="ascii")
    config = tmp_path / "settings.json"
    config.write_text(json.dumps(dict(token_file="key", whisper="key", model="key", tts="key")))
    gate = voice.Voice(config, None)
    frame = {"id": "session"}
    monkeypatch.setattr(voice, "exchange", lambda *args: frame)
    played = Event()
    release = Event()
    closed = Event()
    speech = []

    class Mic:
        def poll(self):
            return None

        def send_signal(self, _signal):
            closed.set()

        def wait(self, **kwargs):
            return 0

    def play(text, speaker):
        speech.append((text, speaker))
        if closed.is_set():
            played.set()
        release.wait(2)
        with gate.lock:
            gate.playing = False

    monkeypatch.setattr(voice.subprocess, "Popen", lambda *args, **kwargs: Mic())
    monkeypatch.setattr(gate, "_speak", play)
    old_display = {"id": "session", "name": "정하은", "look": {"gender": "F"}}
    gate.sync("http://windows", old_display)
    assert gate.command("start")
    assert not gate.command("test")
    frame["reply"] = {"seq": 1, "text": "안녕하세요", "at": int(time.time() * 1000)}
    gate.sync("http://windows", old_display)
    assert played.wait(2) and gate.recording is None
    assert speech == [("안녕하세요", "F4")]
    assert gate.snapshot()["phase"] == "speaking"
    assert not gate.command("start")
    release.set()
    deadline = time.monotonic() + 2
    while gate.playing and time.monotonic() < deadline:
        time.sleep(.01)
    gate.disconnect()
    played.clear()
    gate.sync("http://windows")
    assert gate.snapshot()["phase"] == "ready" and not played.is_set()


def test_local_speaker_test_uses_the_persona_without_sending_a_turn(monkeypatch, tmp_path):
    token_file = tmp_path / "key"
    token_file.write_text("test-key", encoding="ascii")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps(dict(token_file="key", whisper="key", model="key", tts="key")))
    gate = voice.Voice(settings, None)
    played = Event()
    speech = []

    def play(text, speaker):
        speech.append((text, speaker))
        played.set()

    monkeypatch.setattr(gate, "_speak", play)
    assert gate.command("test")
    assert played.wait(2)
    assert speech == [(voice.SPEAKER_TEST_LINE, "M1")]
    assert not gate.command("test")

    gate.playing = False
    played.clear()
    frame = {"id": "session", "speaker": {"name": "정하은", "gender": "F"}}
    monkeypatch.setattr(voice, "exchange", lambda *_: frame)
    gate.sync("http://windows")
    assert gate.command("test")
    assert played.wait(2)
    assert speech[-1] == (voice.SPEAKER_TEST_LINE, "F4")
    assert gate.recording is None and gate.job is None and gate.draft is None


def test_mic_sensitivity_accepts_quiet_bursts_without_accepting_steady_noise(tmp_path):
    source = tmp_path / "input.wav"
    output = tmp_path / "normalized.wav"

    def write(samples):
        with wave.open(str(source), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            f.writeframes(array.array("h", samples).tobytes())

    write([12, -12] * 2400 + [42, -42] * 2400 + [12, -12] * 2400)
    with pytest.raises(ValueError, match="말소리가 너무 작습니다"):
        voice.normalize_speech(source, output)
    voice.normalize_speech(source, output, sensitivity=2.0)
    with wave.open(str(output), "rb") as f:
        assert max(array.array("h", f.readframes(f.getnframes()))) == 42 * 32

    write([42, -42] * 7200)
    with pytest.raises(ValueError, match="말소리가 너무 작습니다"):
        voice.normalize_speech(source, output, sensitivity=2.0)


def test_tts_levels_match_across_replies_and_leave_headroom(tmp_path):
    source = tmp_path / "tts.wav"
    output = tmp_path / "stereo.wav"
    for level in (2200, 1300):
        samples = array.array("h", [0] * 800 + [level, -level] * 800)
        with wave.open(str(source), "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(samples.tobytes())
        voice.stereo(source, output, .85, match_level=True)
        with wave.open(str(output), "rb") as wav:
            assert wav.getnchannels() == 2 and wav.getnframes() == len(samples)
            paired = array.array("h", wav.readframes(wav.getnframes()))
        assert paired[:1600] == array.array("h", [0] * 1600)
        assert paired[1600:1604] == array.array("h", [round(1700 * .85)] * 2 + [-round(1700 * .85)] * 2)

    samples[-1] = 32767
    with wave.open(str(source), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(samples.tobytes())
    voice.stereo(source, output, .85, match_level=True)
    with wave.open(str(output), "rb") as wav:
        pcm = array.array("h", wav.readframes(wav.getnframes()))
    assert max(map(abs, pcm)) == round(26000 * .85)


def test_leveling_gently_lifts_sustained_quiet_speech(tmp_path):
    source = tmp_path / "falling-tts.wav"
    output = tmp_path / "leveled.wav"
    rate = 16000
    samples = array.array("h", [2100, -2100] * 12000 + [1050, -1050] * 4000 + [0] * 8000)
    with wave.open(str(source), "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(samples.tobytes())
    voice.stereo(source, output, .60, match_level=True)
    with wave.open(str(output), "rb") as wav:
        actual = array.array("h", wav.readframes(wav.getnframes()))[::2]
    assert len(actual) == len(samples)
    assert actual[4000] == 1020
    assert 680 < actual[28000] <= 720
    assert max(actual[32000:]) == 0


def test_voice_ui_false_hides_ui_and_blocks_recording_but_keeps_tts(monkeypatch, tmp_path):
    token_file = tmp_path / "key"
    token_file.write_text("test-key", encoding="ascii")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps(dict(token_file="key", whisper="key", model="key", tts="key", voice_ui=False)))
    gate = voice.Voice(settings, None)
    played = Event()
    speech = []

    def play(text, speaker):
        speech.append((text, speaker))
        played.set()

    monkeypatch.setattr(gate, "_speak", play)
    frame = {"id": "session", "reply": {"seq": 1, "text": "안녕하세요", "at": int(time.time() * 1000)}}
    monkeypatch.setattr(voice, "exchange", lambda *_: frame)
    assert gate.snapshot()["ui"] == "off"
    gate.sync("http://windows")
    assert played.wait(2)
    assert speech == [("안녕하세요", "M1")]
    gate.playing = False
    assert not gate.command("start")


def test_minimal_mode_auto_sends_and_surfaces_fatal_errors(monkeypatch, tmp_path):
    token_file = tmp_path / "key"
    token_file.write_text("test-key", encoding="ascii")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps(dict(token_file="key", whisper="key", model="key", tts="key")))
    gate = voice.Voice(settings, None)
    assert gate.snapshot()["ui"] == "minimal"
    assert gate.auto_send is True

    # 1. Missing key (HTTP 404 while display is active) sets fatal error once without spamming error_seq
    def raise_404(*_args, **_kwargs):
        raise HTTPError("http://windows/voice", 404, "Not Found", {}, None)

    monkeypatch.setattr(voice, "exchange", raise_404)
    gate.sync("http://windows", {"status": "active", "id": "s1"})
    snap1 = gate.snapshot()
    assert snap1["phase"] == "offline" and "연결 키" in snap1["error"] and snap1["error_seq"] == 1
    gate.sync("http://windows", {"status": "active", "id": "s1"})
    assert gate.snapshot()["error_seq"] == 1

    # 2. Recovery clears error and auto-sends recognized text directly on stop (no review step)
    sent = []
    sent_ev = Event()

    def fake_exchange(_http, _root, _token, _path, payload=None):
        if payload is not None:
            sent.append(payload["text"])
            sent_ev.set()
            return {"status": "processing"}
        return {"id": "s1", "busy": False}

    monkeypatch.setattr(voice, "exchange", fake_exchange)
    gate.sync("http://windows", {"status": "active", "id": "s1"})
    assert gate.snapshot()["phase"] == "ready" and gate.snapshot()["error"] == ""

    def fake_popen(cmd, **_kwargs):
        wav_path = cmd[-1]
        with wave.open(wav_path, "wb") as wf:
            wf.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wf.writeframes(array.array("h", [12, -12] * 2400 + [2000, -2000] * 4800).tobytes())

        class DoneMic:
            def poll(self):
                return None

            def send_signal(self, _sig):
                pass

            def wait(self, **_kw):
                return 0

        return DoneMic()

    monkeypatch.setattr(voice.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(gate, "_recognize", lambda *_args: "요즘 잠을 잘 못 자요")
    assert gate.command("start")
    assert gate.snapshot()["phase"] == "recording"
    assert gate.command("stop")
    assert sent_ev.wait(2)
    assert sent == ["요즘 잠을 잘 못 자요"]
    assert gate.snapshot()["phase"] != "review"

    # 3. Send failure in minimal mode does not stick in review and raises fatal error
    fail_ev = Event()

    def fail_exchange(_http, _root, _token, _path, payload=None):
        if payload is not None:
            fail_ev.set()
            return {"status": "unavailable"}
        return {"id": "s1", "busy": False}

    monkeypatch.setattr(voice, "exchange", fail_exchange)
    with gate.lock:
        gate.job = None
        gate.draft = None
        gate.sending = False
        gate._start_send_locked("테스트 문장")
    assert fail_ev.wait(2)
    deadline = time.monotonic() + 2
    while gate.sending and time.monotonic() < deadline:
        time.sleep(0.01)
    snap_err = gate.snapshot()
    assert snap_err["phase"] == "ready" and snap_err["draft"] is None and snap_err["error"]
