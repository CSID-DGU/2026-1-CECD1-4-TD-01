"""젯슨 로컬 음성 처리. 녹음과 재생은 동시에 실행하지 않는다."""

from __future__ import annotations

import array
from functools import partial
from itertools import pairwise
import json
import math
from pathlib import Path
from queue import Queue
import re
import shutil
import signal
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from threading import RLock, Thread
import time
from urllib.error import HTTPError
from urllib.request import Request
from uuid import uuid4
import wave
from zlib import crc32

if __package__:
    from .voice_wire import check, signature
else:
    from voice_wire import check, signature


DEFAULT_SPEAKER = "M1"
SPEAKER_TEST_LINE = "안녕하세요. 지금 제 목소리가 잘 들리나요?"
PRESET_SPEAKERS = {
    "박준호": "M1", "이성민": "M2", "김정훈": "M3", "한동석": "M4", "최상철": "M5",
    "김지은": "F1", "윤수진": "F2", "한민지": "F3", "정하은": "F4",
}


def speaker_style(profile):
    gender = profile.get("gender")
    if gender not in ("M", "F"):
        return DEFAULT_SPEAKER
    name = profile.get("name")
    name = name.strip() if isinstance(name, str) else ""
    preset = PRESET_SPEAKERS.get(name)
    if preset and preset.startswith(gender):
        return preset
    return f"{gender}{crc32(name.encode('utf-8')) % 5 + 1}"


def exchange(http, root, token, path, data=None):
    body = b"" if data is None else json.dumps(data).encode()
    method = "GET" if data is None else "POST"
    nonce = uuid4().hex
    request = Request(root + path, data=None if data is None else body, method=method, headers={
        "Content-Type": "application/json",
        "X-Hearsal-Nonce": nonce,
        "X-Hearsal-Signature": signature(token, "request", method, path, nonce, body),
    })
    with http.open(request, timeout=3) as response:
        body = response.read(16384)
        expected = signature(token, "response", method, path, nonce, body)
        if not check(response.headers.get("X-Hearsal-Signature", ""), expected):
            raise ValueError("음성 서버 서명이 일치하지 않습니다")
    return json.loads(body)


class Voice:
    def __init__(self, config_path, http):
        config_path = Path(config_path).expanduser().resolve()
        settings = json.loads(config_path.read_text(encoding="utf-8"))

        def local(name):
            return config_path.parent / Path(settings[name]).expanduser()

        self.token = local("token_file").read_text(encoding="utf-8").strip()
        self.whisper = local("whisper")
        self.model = local("model")
        self.tts = local("tts")
        if not all(p.is_file() for p in (self.whisper, self.model, self.tts)):
            raise ValueError("젯슨 STT/TTS 엔진 경로를 확인하세요")
        self.zipformer = None
        if settings.get("zipformer_model"):
            try:
                if __package__:
                    from . import asr_zipformer
                else:
                    import asr_zipformer
                self.zipformer = partial(asr_zipformer.decode, asr_zipformer.load(local("zipformer_model")))
            except (ImportError, OSError, RuntimeError, ValueError):
                print("한국어 Zipformer를 열지 못해 Whisper를 사용합니다.", flush=True)
        self.capture = settings.get("capture", "default")
        self.mic_sensitivity = float(settings.get("mic_sensitivity", 1.0))
        if not 1.0 <= self.mic_sensitivity <= 3.0:
            raise ValueError("마이크 소프트웨어 감도는 1.0~3.0 범위로 지정하세요")
        self.playback = settings.get("playback", "default")
        self.volume = float(settings.get("volume", 0.20))
        if not 0 < self.volume <= 1:
            raise ValueError("음성 출력 크기는 0보다 크고 1 이하로 지정하세요")
        self.tts_steps = int(settings.get("tts_steps", 4))
        if not 1 <= self.tts_steps <= 20:
            raise ValueError("TTS 추론 스텝은 1~20 범위로 지정하세요")
        self.tts_loudness = str(settings.get("tts_loudness", "default"))
        raw_ui = settings.get("voice_ui", "minimal")
        if raw_ui is False or raw_ui == "off":
            self.voice_ui = "off"
        elif raw_ui is True or raw_ui == "full":
            self.voice_ui = "full"
        else:
            self.voice_ui = "minimal"
        self.auto_send = bool(settings.get("auto_send", self.voice_ui == "minimal"))
        self.tts_engine = None
        self.tts_styles = {}
        try:
            from supertonic import TTS as SupertonicTTS
            self.tts_engine = SupertonicTTS(auto_download=False, intra_op_num_threads=4)
        except (ImportError, OSError, RuntimeError, ValueError):
            self.tts_engine = None
        self.http = http
        self.lock = RLock()
        self.sid = None
        self.root = None
        self.speaker = DEFAULT_SPEAKER
        self.busy = False
        self.playing = False
        self.processing = False
        self.recording = None
        self.recording_dir = None
        self.draft = None
        self.job = None
        self.sending = False
        self.sent_at = 0.0
        self.retry_job = None
        self.note = ""
        self.error = ""
        self.error_seq = 0
        self.seen = {}
        self.started = int(time.time() * 1000)

    def _set_error(self, message, *, repeat=True):
        self.note = message
        if repeat or self.error != message:
            self.error = message
            self.error_seq += 1

    def _start_send_locked(self, text):
        self.draft = text = text.strip()
        self.note = ""
        self.error = ""
        self.job = self.retry_job[1] if self.retry_job and text == self.retry_job[0] else str(uuid4())
        self.retry_job = None
        self.sending = True
        self.sent_at = time.monotonic()
        Thread(target=self._send, args=(self.root, self.sid, self.job, text), daemon=True).start()

    def snapshot(self):
        with self.lock:
            if self.playing:
                phase = "speaking"
            elif self.root is None:
                phase = "offline"
            elif self.recording is not None:
                phase = "recording"
            elif self.processing:
                phase = "recognizing"
            elif self.job or self.busy:
                phase = "waiting"
            elif self.draft is not None:
                phase = "review"
            else:
                phase = "ready"
            return {
                "phase": phase, "draft": self.draft, "note": self.note,
                "ui": self.voice_ui, "error": self.error, "error_seq": self.error_seq,
            }

    def sync(self, root, display=None):
        with self.lock:
            job = self.job
        if root is None:
            self.disconnect()
            return
        path = "/voice" + (f"?job={job}" if job else "")
        try:
            frame = exchange(self.http, root, self.token, path)
        except HTTPError as exc:
            if exc.code in (403, 404) and display and display.get("status") == "active":
                with self.lock:
                    self._discard_recording()
                    self.root = None
                    self._set_error("젯슨 음성 연결 키가 없거나 일치하지 않습니다.", repeat=False)
            else:
                self.disconnect()
            return
        except (OSError, ValueError):
            self.disconnect()
            return
        with self.lock:
            if self.error == "젯슨 음성 연결 키가 없거나 일치하지 않습니다.":
                self.error = ""
            sid = frame.get("id")
            if sid is None:
                if self.sid is not None:
                    self._reset()
                return
            if sid != self.sid:
                self._reset()
            self.sid, self.root, self.busy = sid, root, frame.get("busy", False)
            profile = frame.get("speaker")
            if profile is None and display and display.get("id") == sid:
                profile = {"name": display.get("name"), "gender": (display.get("look") or {}).get("gender")}
            self.speaker = speaker_style(profile or {})
            if self.job and self.job == job and not self.sending:
                result = frame.get("job")
                if result == "done":
                    self.draft = None
                elif result == "failed":
                    self._set_error("상담 응답을 받지 못했습니다. 다시 시도해 주세요.")
                    if self.auto_send:
                        self.draft = None
                if result in ("done", "failed"):
                    self.job = None
                elif result is None and time.monotonic() - self.sent_at > 6:
                    self.retry_job = None if self.auto_send else (self.draft, self.job)
                    if self.auto_send:
                        self.draft = None
                    self.job = None
                    self._set_error("음성 전송을 확인하지 못했습니다. 연결을 확인해 주세요.")
            reply = frame.get("reply")
            if reply and not self.playing and reply["seq"] > self.seen.get(sid, 0):
                self.seen[sid] = reply["seq"]
                if reply["at"] >= self.started - 3000:
                    self._discard_recording()
                    self.draft = None
                    self._play(reply["text"])
            elif self.recording is not None and self.recording.poll() is not None:
                self._finish_recording()

    def disconnect(self):
        with self.lock:
            self._discard_recording()
            self.root = None
            if self.error == "젯슨 음성 연결 키가 없거나 일치하지 않습니다.":
                self.error = ""

    def _reset(self):
        self._discard_recording()
        self.sid = self.root = self.draft = self.job = None
        self.sending = self.busy = False
        self.retry_job = None
        self.note = ""
        self.error = ""

    def command(self, operation, text=""):
        with self.lock:
            phase = self.snapshot()["phase"]
            if operation == "test" and phase in ("ready", "offline") and not self.processing:
                self._play(SPEAKER_TEST_LINE)
                return True
            if self.voice_ui == "off":
                return False
            if not self.root or self.playing:
                return False
            if operation == "start" and phase == "ready":
                self.note = ""
                self.error = ""
                self.recording_dir = TemporaryDirectory(prefix="hearsal-mic-")
                command = ["arecord", "-q", "-D", self.capture, "-f", "S16_LE", "-r", "16000",
                           "-c", "1", "-d", "60", str(Path(self.recording_dir.name) / "voice.wav")]
                try:
                    self.recording = subprocess.Popen(command, stdin=subprocess.DEVNULL)
                except OSError:
                    self.recording_dir.cleanup()
                    self.recording_dir = None
                    self._set_error("마이크를 열 수 없습니다.")
            elif operation == "stop" and phase == "recording":
                self._finish_recording()
            elif operation == "cancel" and phase in ("recording", "review"):
                self._discard_recording()
                self.draft = None
                self.note = ""
                self.error = ""
            elif operation == "send" and phase == "review" and 0 < len(text.strip()) <= 600:
                self._start_send_locked(text)
            else:
                return False
            return True

    def _send(self, root, sid, job, text):
        try:
            result = exchange(self.http, root, self.token, "/voice", {"session": sid, "job": job, "text": text})["status"]
        except (OSError, ValueError, KeyError):
            result = None
        with self.lock:
            if self.sid != sid or self.job != job:
                return
            self.sending = False
            if result in ("busy", "unavailable", "failed"):
                self.job = None
                if self.auto_send:
                    self.draft = None
                self._set_error("현재 회기에 음성을 보낼 수 없습니다. 연결을 확인해 주세요.")
            elif result is None and self.auto_send:
                self.job = None
                self.draft = None
                self._set_error("상담 서버와 연결이 끊어져 음성을 보내지 못했습니다.")

    def _stop_mic(self):
        process = self.recording
        if process is not None:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        self.recording = None

    def _discard_recording(self):
        self._stop_mic()
        if self.recording_dir is not None:
            self.recording_dir.cleanup()
            self.recording_dir = None

    def _finish_recording(self):
        self._stop_mic()
        folder, self.recording_dir = self.recording_dir, None
        self.processing = True
        Thread(target=self._transcribe, args=(folder, self.sid), daemon=True).start()

    def _transcribe(self, folder, sid):
        text = ""
        note = ""
        fatal = False
        try:
            with folder:
                source = Path(folder.name) / "voice.wav"
                with wave.open(str(source)) as audio:
                    frames = audio.getnframes()
                    if frames < 4800:
                        raise ValueError("녹음이 너무 짧습니다. 다시 말해 주세요.")
                normalized = Path(folder.name) / "normalized.wav"
                normalize_speech(source, normalized, self.mic_sensitivity)
                text = self._recognize(normalized, frames)
                if not text:
                    note = "인식된 말이 없습니다. 다시 말해 주세요."
        except ValueError as error:
            note = str(error)
        except (OSError, EOFError, wave.Error, subprocess.SubprocessError):
            note = "녹음 또는 음성 인식에 실패했습니다."
            fatal = True
        with self.lock:
            self.processing = False
            if self.sid == sid and self.root and not self.playing:
                if text and self.auto_send:
                    self._start_send_locked(text)
                else:
                    self.draft = text or None
                    if fatal:
                        self._set_error(note)
                    else:
                        self.note = note

    def _recognize(self, source, frames):
        def transcript(text):
            words = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", text).strip()
            return words[:600] if any(char.isalnum() for char in words) else ""

        if self.zipformer:
            try:
                text = transcript(self.zipformer(source))
                if text:
                    return text
            except (OSError, RuntimeError, ValueError):
                pass
        stem = source.with_suffix("")
        # Whisper의 인코더 문맥은 초당 약 50프레임이다. 현재 녹음과 여유분을 올림한다.
        context = min(1500, max(384, math.ceil((frames / 320 + 64) / 32) * 32))
        subprocess.run([str(self.whisper), "-m", str(self.model), "-f", str(source), "-l", "ko", "-t", "4",
                        "-ng", "-nt", "-np", "-ac", str(context), "-bs", "1", "-bo", "1", "-otxt", "-of", str(stem)],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, check=True, timeout=85)
        return transcript(stem.with_suffix(".txt").read_text(encoding="utf-8"))

    def _play(self, text):
        self.note = ""
        self.playing = True
        speaker = self.speaker if self.root else DEFAULT_SPEAKER
        Thread(target=self._speak, args=(text, speaker), daemon=True).start()

    def _synthesize_wav(self, text, speaker, output):
        if self.tts_engine is not None:
            style = self.tts_styles.get(speaker)
            if style is None:
                style = self.tts_engine.get_voice_style(speaker)
                self.tts_styles[speaker] = style
            wav, _dur = self.tts_engine.synthesize(
                text, voice_style=style, lang="ko", total_steps=self.tts_steps
            )
            self.tts_engine.save_audio(wav, str(output))
            return
        subprocess.run([str(self.tts), "tts", "--lang", "ko", "--voice", speaker,
                        "--steps", str(self.tts_steps), "-o", str(output), "--", text],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, check=True, timeout=90)

    def _speak(self, text, speaker):
        error = False
        try:
            sentences = split_tts_sentences(text)
            if not sentences:
                return
            with TemporaryDirectory(prefix="hearsal-tts-") as folder:
                ready = Queue(maxsize=2)
                cancelled = []

                def produce():
                    try:
                        for idx, sentence in enumerate(sentences):
                            if cancelled:
                                break
                            source = Path(folder) / f"tts-{idx}.wav"
                            leveled = Path(folder) / f"leveled-{idx}.wav"
                            output = Path(folder) / f"out-{idx}.wav"
                            self._synthesize_wav(sentence, speaker, source)
                            if self.tts_loudness == "broadcast" and broadcast_tts(source, output, self.volume):
                                ready.put(("wav", output))
                                continue
                            compressed = compress_tts(source, leveled)
                            stereo(leveled if compressed else source, output, self.volume, match_level=compressed)
                            ready.put(("wav", output))
                    except Exception as exc:
                        ready.put(("err", exc))
                    finally:
                        ready.put(("done", None))

                producer = Thread(target=produce, daemon=True)
                producer.start()
                try:
                    while True:
                        kind, payload = ready.get()
                        if kind == "done":
                            break
                        if kind == "err":
                            raise payload
                        subprocess.run(["aplay", "-q", "-D", self.playback, str(payload)],
                                       stdin=subprocess.DEVNULL, check=True, timeout=100)
                except Exception:
                    cancelled.append(True)
                    raise
                finally:
                    while producer.is_alive():
                        try:
                            ready.get_nowait()
                        except Exception:
                            pass
                        producer.join(timeout=0.1)
        except (OSError, EOFError, ValueError, RuntimeError, wave.Error, subprocess.SubprocessError):
            error = True
        finally:
            time.sleep(0.4)
            with self.lock:
                self.playing = False
                if error:
                    self._set_error("내담자 음성을 재생할 수 없습니다.")


def split_tts_sentences(text):
    parts = [part.strip() for part in re.split(r"(?<=[.!?…])\s+", text.strip()) if part.strip()]
    if len(parts) <= 1:
        return parts or ([text.strip()] if text.strip() else [])
    merged = []
    for part in parts:
        if merged and len(merged[-1]) < 12:
            merged[-1] = f"{merged[-1]} {part}"
        else:
            merged.append(part)
    if len(merged) > 1 and len(merged[-1]) < 10:
        merged[-2] = f"{merged[-2]} {merged.pop()}"
    return merged


def compress_tts(source, output):
    sox = shutil.which("sox")
    if not sox:
        return False
    try:
        subprocess.run([
            sox, str(source), str(output),
            "gain", "-n", "-4",
            "highpass", "140",
            "equalizer", "2800", "1.2q", "+2.5",
            "compand", "0.002,0.10", "6:-60,-60,-32,-20,-16,-10,-6,-7,0,-5", "0", "-90", "0.015",
            "compand", "0.0005,0.06", "6:-70,-70,-12,-12,-4,-8,0,-8", "0", "-90", "0.005",
            "gain", "-n", "-1",
        ], stdin=subprocess.DEVNULL, check=True, timeout=6)
    except (OSError, subprocess.SubprocessError):
        print("TTS 음량 보정을 건너뜁니다.", flush=True)
        return False
    return True


def broadcast_tts(source, output, volume=0.62, *, drive=1.85):
    """소형 스피커 발표용 음량·명료도 보정(저음 컷 + 중·고역 강조 + 부드러운 소프트 리미터)."""
    sox = shutil.which("sox")
    if not sox:
        return False
    pre = Path(output).with_name(Path(output).stem + "_pre.wav")
    try:
        subprocess.run([
            sox, str(source), str(pre),
            "gain", "-n", "-8",
            "highpass", "280",
            "equalizer", "1600", "1.1q", "+2.5",
            "equalizer", "3000", "1.1q", "+4.0",
            "compand", "0.002,0.08", "6:-60,-60,-34,-18,-18,-9,-6,-6,0,-5", "0", "-90", "0.01",
            "gain", "-n", "-1",
        ], stdin=subprocess.DEVNULL, check=True, timeout=6)
        with wave.open(str(pre), "rb") as src:
            params = src.getparams()
            if src.getsampwidth() != 2:
                raise ValueError("16비트 PCM TTS 출력을 지원합니다")
            raw = array.array("h", src.readframes(src.getnframes()))
            mono = raw[::src.getnchannels()]
        active = [x for x in mono if abs(x) > 500]
        cur_rms = math.sqrt(sum(x * x for x in active) / max(1, len(active))) / 32767.0
        norm_gain = min(4.0, 0.25 / max(0.03, cur_rms))
        scale = (norm_gain * drive) / 32767.0
        ceiling = 32767.0 * min(1.0, max(0.05, volume))
        limited = array.array(
            "h",
            (max(-32767, min(32767, round(math.tanh(x * scale) * ceiling))) for x in mono),
        )
        stereo_pcm = array.array("h", [0]) * (2 * len(limited))
        stereo_pcm[::2] = stereo_pcm[1::2] = limited
        with wave.open(str(output), "wb") as dst:
            dst.setparams(params)
            dst.setnchannels(2)
            dst.writeframes(stereo_pcm.tobytes())
        return True
    except (OSError, ValueError, wave.Error, subprocess.SubprocessError):
        print("방송용 TTS 음량 보정을 건너뜁니다.", flush=True)
        return False
    finally:
        pre.unlink(missing_ok=True)


def stereo(source, output, volume=1.0, *, match_level=False):
    """모노 TTS를 앰프의 어느 채널을 선택해도 들리도록 복제한다."""
    with wave.open(str(source), "rb") as src, wave.open(str(output), "wb") as dst:
        dst.setparams(src.getparams())
        if src.getsampwidth() != 2:
            raise ValueError("16비트 PCM TTS 출력을 지원합니다")
        samples = array.array("h", src.readframes(src.getnframes()))
        channels = src.getnchannels()
        if match_level:
            pcm = level_tts_samples(samples, src.getframerate(), channels, volume)
        else:
            pcm = array.array("h", (round(sample * volume) for sample in samples))
        if channels == 1:
            dst.setnchannels(2)
            mono = pcm
            pcm = array.array("h", [0]) * (2 * len(mono))
            pcm[::2] = pcm[1::2] = mono
        dst.writeframes(pcm.tobytes())


def level_tts_samples(samples, rate, channels, volume):
    frames = max(1, rate // 20) * channels
    levels = []
    for offset in range(0, len(samples), frames):
        frame = samples[offset:offset + frames]
        levels.append(math.sqrt(sum(sample * sample for sample in frame) / len(frame)))
    speech_floor = 460  # 약 -37dBFS. 무음과 작은 숨소리를 기준에서 제외한다.
    speech = [value for value in levels if value >= speech_floor]
    if not speech:
        return array.array("h", (round(sample * volume) for sample in samples))

    reference = median(speech)
    peak = max(abs(min(samples)), abs(max(samples)))
    peak_limit = 26000 / peak
    base_gain = min(1.41, max(.71, 1700 / reference), peak_limit)
    anchors = []
    for offset in range(0, len(levels), 10):
        spoken = [value for value in levels[offset:offset + 10] if value >= speech_floor]
        boost = min(1.41, max(1, reference / median(spoken))) if len(spoken) >= 4 else 1
        start = offset * frames
        end = min(start + 10 * frames, len(samples))
        center = ((start + end) // (2 * channels)) * channels
        anchors.append((center, volume * min(base_gain * boost, peak_limit)))

    if all(gain == anchors[0][1] for _, gain in anchors):
        return array.array("h", (round(sample * anchors[0][1]) for sample in samples))

    # 반초씩 구한 음량을 이어 말끝도 서서히 보정한다.
    anchors = [(0, anchors[0][1]), *anchors, (len(samples), anchors[-1][1])]
    pcm = array.array("h")
    for (start, low_gain), (end, high_gain) in pairwise(anchors):
        if end > start:
            step = (high_gain - low_gain) * channels / (end - start)
            pcm.extend(round(sample * (low_gain + (index // channels) * step))
                       for index, sample in enumerate(samples[start:end]))
    return pcm


def normalize_speech(source, output, sensitivity=1.0):
    """USB 마이크의 DC 오프셋과 작은 입력 레벨을 보정한다."""
    with wave.open(str(source), "rb") as src:
        params = src.getparams()
        raw = array.array("h", src.readframes(src.getnframes()))
    if not raw:
        raise ValueError("녹음된 소리가 없습니다. 다시 말해 주세요.")
    center = round(sum(raw) / len(raw))
    centered = array.array("i", (sample - center for sample in raw))
    frame_size = 320
    levels = []
    for offset in range(0, len(centered), frame_size):
        frame = centered[offset:offset + frame_size]
        levels.append(math.sqrt(sum(sample * sample for sample in frame) / len(frame)))
    levels.sort()
    speech = levels[-max(3, min(12, len(levels) // 10))]
    if speech < 60 and (speech < 60 / sensitivity or speech < 1.8 * levels[len(levels) // 4]):
        raise ValueError("말소리가 너무 작습니다. 마이크 가까이에서 다시 말해 주세요.")
    gain = min(16, max(1, 2400 / speech))
    if sensitivity > 1 and gain == 16:
        peak = max(abs(min(centered)), abs(max(centered)))
        gain = min(16 * sensitivity, 2400 / speech, max(16, 32000 / peak))
    normalized = array.array("h", (max(-32768, min(32767, round(sample * gain))) for sample in centered))
    with wave.open(str(output), "wb") as dst:
        dst.setparams(params)
        dst.writeframes(normalized.tobytes())
