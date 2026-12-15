import asyncio
import logging
import json
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

from .action_tools import ActionExecutor, extract_action
from .audio import (
    AudioRecorder,
    AutomaticVoiceDetector,
    WhisperTranscriber,
    list_audio_devices,
)
from .config import settings
from .database import ConversationStore
from .health_proactive import HealthProactiveService
from .llm import LlamaClient
from .proactive_questions import FALLBACK_QUESTION, OpeningQuestion
from .proactive_inbox import ProactiveMessageInbox
from .schemas import (
    ChatRequest,
    DatasetSelectionRequest,
    ProactiveMessageAck,
    ProactiveMessageRequest,
    ProactiveTestRequest,
    SessionResponse,
    TranscriptionResponse,
    TtsRequest,
    TurnResponse,
    VoiceStartRequest,
    VoiceStartResponse,
    VoiceStopRequest,
)
from .tts import OnMomTts
from .vision_status import read_vision_status, write_session_marker
from .voice_emotion import (
    CounselingSignalsStore,
    VoiceEmotionAnalyzer,
    VoiceTurnProcessor,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("onmom.gateway")

store = ConversationStore(settings.database_path)
recorder = AudioRecorder(settings)
transcriber = WhisperTranscriber(settings)
voice_emotion = VoiceEmotionAnalyzer(settings)
signals = CounselingSignalsStore(
    settings.counseling_signals_log,
    settings.counseling_signals_latest,
    vision_reader=read_vision_status,
    prompt_min_confidence=settings.voice_emotion_prompt_min_confidence,
)
voice_turns = VoiceTurnProcessor(settings, transcriber, voice_emotion, signals)
automatic_voice = AutomaticVoiceDetector(settings, voice_turns)
llm = LlamaClient(settings, store)
tts = OnMomTts(settings)
actions = ActionExecutor(settings)
proactive_inbox = ProactiveMessageInbox(settings.proactive_messages_log)
health_proactive = HealthProactiveService(
    settings,
    llm,
    store,
    proactive_inbox,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.initialize()
    health_proactive.initialize()
    latest_session_id = store.latest_session_id()
    if latest_session_id:
        proactive_inbox.set_active_session(latest_session_id)
    settings.recordings_dir.mkdir(parents=True, exist_ok=True)
    try:
        settings.speech_priority_marker.unlink(missing_ok=True)
    except OSError:
        logger.exception("stale_speech_priority_marker_cleanup_failed")
    try:
        await tts.warmup()
    except Exception:
        logger.exception("tts_warmup_failed piper_fallback_remains_available")
    await health_proactive.start()
    yield
    await health_proactive.stop()
    voice_emotion.close()


app = FastAPI(title="OnMom Home Jetson Gateway", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    llm_ready = await llm.health()
    vision = read_vision_status()
    return {
        "status": "ready" if llm_ready else "degraded",
        "llm": llm_ready,
        "llm_runtime": llm.runtime_status(),
        "microphone_device": settings.alsa_device,
        "whisper_model": settings.whisper_model.exists(),
        "silero_vad": settings.silero_vad_model.exists(),
        "tts": tts.available,
        "tts_backend": tts.backend,
        "tts_model": tts.model_name,
        "tts_voice": settings.supertonic_voice,
        "tts_quality_steps": settings.supertonic_steps,
        "tts_threads": settings.supertonic_threads,
        "tts_sample_rate": 44_100,
        "stt_model": settings.whisper_model.name,
        "stt_fallback_model": (
            settings.whisper_fallback_model.name
            if settings.whisper_fallback_model.exists()
            else None
        ),
        "stt_last_model": transcriber.last_model,
        "stt_fallback_count": transcriber.fallback_count,
        "speech_priority": {
            "enabled": True,
            "active": settings.speech_priority_marker.exists(),
            "settle_ms": settings.speech_priority_settle_ms,
        },
        "voice_emotion": voice_emotion.health(),
        "counseling_vision": {
            "available": vision["available"],
            "stale": vision["stale"],
            "reason": vision["reason"],
        },
        "proactive_question": {
            "available": health_proactive.status()["latest"] is not None,
            "source": "health_monitor",
        },
        "health_proactive": health_proactive.status(),
    }


@app.get("/vision/latest")
async def vision_latest() -> dict:
    """Return derived face/emotion/rPPG values; never return frames or crops."""

    return read_vision_status()


@app.get("/counseling/signals/latest")
async def counseling_signals_latest(session_id: str | None = None) -> dict:
    event = signals.latest(session_id)
    return {
        "available": event is not None,
        "session_id": session_id,
        "event": event,
        "raw_media_stored": False,
    }


@app.get("/counseling/signals/timeline")
async def counseling_signals_timeline(
    session_id: str,
    limit: int = 200,
) -> dict:
    events = signals.timeline(session_id, limit)
    return {
        "session_id": session_id,
        "count": len(events),
        "events": events,
        "raw_media_stored": False,
    }


def _turn_system_prompt(request: ChatRequest) -> str | None:
    # Voice emotion, rPPG, face emotion, and gallery analysis are intentionally
    # excluded from the current counseling prompt. Only explicit request
    # instructions and the active lifestyle-health context are merged here.
    parts = []
    daily_policy = health_proactive.daily_system_prompt()
    if daily_policy:
        parts.append(daily_policy)
    if request.system_prompt and request.system_prompt.strip():
        parts.append(request.system_prompt.strip())
    health_context = store.active_session_context(request.session_id)
    if health_context:
        parts.append(health_context)
    if request.activation != "proactive":
        parts.append(
            "[현재 사용자 발화 우선 규칙]\n"
            "이번 턴은 사용자가 먼저 시작한 대화입니다. 가장 최근 사용자 질문이나 "
            "요청에 먼저 직접 답하세요. 일일 건강 지침은 답변 방식과 안전 범위에만 "
            "반영하고, 사용자가 묻지 않은 안부·수면·자세·건강 주제로 바꾸거나 "
            "테스트용 고정 문장을 말하지 마세요. 최근 발화가 질문이나 요청으로 "
            "명확하지 않으면 건강 주제를 추측하지 말고, 잘 이해하지 못했으니 다시 "
            "말씀해 달라고 짧게 한 번만 요청하세요. 음성 인식이 어색하게 끊긴 "
            "문장을 임의로 보완하거나 그것을 근거로 운동·호흡·수면 같은 건강 조언을 "
            "시작하지 마세요. 건강 조언은 사용자가 명확히 묻거나 능동 상담 턴일 때만 "
            "하세요. 다음 후속 응답 결정표는 다른 건강 지침보다 우선합니다. 최신 사용자 "
            "말에 싫다·원하지 않는다·하고 싶지 않다·안 할래·그만 같은 명확한 부정 "
            "의도가 있을 때만 거절로 판단하세요. ‘어떻게 하면 좋을까요’, ‘무엇부터 "
            "할까요’, ‘해볼게요’, ‘꺼주세요’처럼 방법을 묻거나 요청하는 문장은 거절이 "
            "아닙니다. 명확한 거절이면 대체 행동, "
            "호흡, 소리, 조명, 질문을 절대 추가하지 말고 정확히 ‘알겠습니다. 지금은 "
            "원하시는 대로 편안히 쉬세요.’라고만 답하세요. 최신 사용자 말에 통증·아프다·"
            "어지럽다·실신감·가슴 통증·호흡곤란·두근거림이 있으면 움직임이나 호흡 훈련을 "
            "권하지 말고 안전한 자세에서 쉬도록 안내하세요. 증상이 심하거나 지속되면 주변 "
            "사람 또는 의료 도움을 받도록 권하고 질문하지 마세요. 사용자가 조명이나 소리를 "
            "직접 요청한 경우에만 해당 실행 태그를 하나 만드세요. 통증·아프다·어지럽다·"
            "실신감·가슴 통증·호흡곤란·두근거림이 있으면 정확히 ‘지금은 움직이거나 호흡 "
            "훈련을 하지 말고 안전한 자세에서 쉬세요. 증상이 심하거나 지속되면 주변 사람이나 "
            "의료 도움을 받으세요.’라고만 답하세요. 의도 판정 우선순위는 안전 증상, 직접 "
            "IoT 요청, 명확한 거절, 일반 응답 순서입니다. ‘꺼주세요’, ‘켜주세요’, ‘틀어주세요’, "
            "‘멈춰주세요’는 거절이 아니라 직접 요청입니다. 침실 불을 꺼달라는 요청에는 ‘네, "
            "침실 불을 꺼 드리겠습니다.’라고 답하고 TURN_OFF_BEDROOM_LIGHT 실행 태그를 하나 "
            "만드세요."
        )
    return "\n\n".join(parts) if parts else None


@app.post("/sessions", response_model=SessionResponse)
async def create_session() -> SessionResponse:
    session_id = str(uuid.uuid4())
    store.create_session(session_id)
    proactive_inbox.set_active_session(session_id)
    try:
        write_session_marker(session_id)
    except OSError:
        logger.exception("counseling_session_marker_write_failed session=%s", session_id)
    return SessionResponse(
        session_id=session_id,
        opening_question="",
        opening_source="silent_start",
        opening_topic="NONE",
    )


@app.get("/health-monitor/status")
async def health_monitor_status() -> dict:
    return health_proactive.status()


@app.get("/health-monitor/datasets")
async def health_monitor_datasets() -> dict:
    return health_proactive.datasets()


@app.post("/health-monitor/datasets/select")
async def select_health_monitor_dataset(request: DatasetSelectionRequest) -> dict:
    try:
        return await health_proactive.select_dataset(request.dataset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/health-monitor/run")
async def run_health_monitor(deliver: bool = False) -> dict:
    try:
        return await health_proactive.run_once(deliver=deliver)
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/health-monitor/policy")
async def health_monitor_policy() -> dict:
    policy = health_proactive.current_daily_policy()
    if policy is None:
        try:
            policy = await health_proactive.refresh_daily_policy()
        except (OSError, RuntimeError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {
        **health_proactive.datasets(),
        "available": policy is not None,
        "policy": policy,
        "test_scenarios": health_proactive.test_scenarios(),
    }


@app.post("/health-monitor/policy/refresh")
async def refresh_health_monitor_policy() -> dict:
    try:
        policy = await health_proactive.refresh_daily_policy()
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"available": True, "policy": policy}


@app.get("/health-monitor/test-scenarios")
async def health_monitor_test_scenarios() -> dict:
    return {"scenarios": health_proactive.test_scenarios()}


@app.post("/health-monitor/test")
async def test_health_monitor(request: ProactiveTestRequest) -> dict:
    try:
        return await health_proactive.test_scenario(
            request.scenario,
            request.session_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/llm/status")
async def llm_status() -> dict:
    return {
        "available": await llm.health(),
        **llm.runtime_status(),
    }


@app.post("/llm/wake")
async def wake_llm() -> dict[str, int | bool]:
    try:
        wake_ms = await llm.wake()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"ready": True, "wake_ms": wake_ms}


@app.post("/llm/sleep")
async def sleep_llm() -> dict[str, int | bool | str]:
    try:
        sleep_ms = await llm.sleep()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"sleeping": True, "state": "sleeping", "sleep_ms": sleep_ms}


@app.post("/proactive/messages")
async def submit_proactive_message(
    request: ProactiveMessageRequest,
) -> dict:
    try:
        event, created = proactive_inbox.submit(request)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "accepted": True,
        "created": created,
        "event": event,
    }


@app.get("/proactive/messages/next")
async def next_proactive_message(
    session_id: str,
    after_event_id: str | None = None,
) -> dict:
    event = proactive_inbox.next_event(session_id, after_event_id)
    return {
        "available": event is not None,
        "event": event,
    }


@app.post("/proactive/messages/{event_id}/ack")
async def acknowledge_proactive_message(
    event_id: str,
    request: ProactiveMessageAck,
) -> dict:
    event, first_ack = proactive_inbox.acknowledge(
        request.session_id,
        event_id,
    )
    if event is None:
        raise HTTPException(status_code=404, detail="능동 메시지를 찾지 못했습니다.")
    if first_ack:
        store.add_message(
            request.session_id,
            "assistant",
            str(event["text"]),
            f"proactive:{event['source']}:{event['topic']}",
        )
    return {
        "acknowledged": True,
        "first_ack": first_ack,
        "event_id": event_id,
    }


@app.post("/chat", response_model=TurnResponse)
async def chat(request: ChatRequest) -> TurnResponse:
    try:
        proactive_inbox.set_active_session(request.session_id)
        answer, llm_ms = await llm.complete(
            request.session_id,
            request.text.strip(),
            "text",
            _turn_system_prompt(request),
        )
        answer, action = extract_action(answer)
        if action:
            answer = f"{answer} {await actions.execute(action, request.text.strip())}".strip()
        return TurnResponse(
            session_id=request.session_id,
            transcript=request.text.strip(),
            assistant=answer,
            llm_ms=llm_ms,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest) -> StreamingResponse:
    proactive_inbox.set_active_session(request.session_id)

    async def event_stream():
        try:
            async for event, payload in llm.stream_complete(
                request.session_id,
                request.text.strip(),
                request.source,
                _turn_system_prompt(request),
                request.request_id,
            ):
                data = json.dumps(payload, ensure_ascii=False)
                yield f"event: {event}\ndata: {data}\n\n"
        except RuntimeError as exc:
            data = json.dumps({"message": str(exc)}, ensure_ascii=False)
            yield f"event: error\ndata: {data}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/audio/devices")
async def audio_devices() -> dict[str, str]:
    return {"selected": settings.alsa_device, "arecord": await list_audio_devices()}


@app.get("/voice/auto/status")
async def automatic_voice_status() -> dict[str, object]:
    return automatic_voice.status()


@app.get("/voice/auto/events")
async def automatic_voice_events(
    request: Request,
    session_id: str,
    mode: str = "normal",
) -> StreamingResponse:
    store.create_session(session_id)
    proactive_inbox.set_active_session(session_id)
    barge_in = mode == "barge_in"

    def wake_word_only() -> bool:
        return mode == "wake" or (
            mode == "normal"
            and llm.runtime_status().get("state") == "sleeping"
        )

    async def event_stream():
        events: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

        async def produce_events() -> None:
            try:
                async for event, payload in automatic_voice.events(
                    session_id,
                    barge_in=barge_in,
                    wake_word_only=wake_word_only,
                ):
                    await events.put((event, payload))
            except RuntimeError as exc:
                await events.put(("error", {"message": str(exc)}))
            finally:
                events.put_nowait(None)

        producer = asyncio.create_task(produce_events())
        try:
            while True:
                if await request.is_disconnected():
                    logger.info(
                        "automatic_voice_client_disconnected session=%s mode=%s",
                        session_id,
                        mode,
                    )
                    break
                try:
                    item = await asyncio.wait_for(events.get(), timeout=0.25)
                except asyncio.TimeoutError:
                    continue
                if item is None:
                    break
                event, payload = item
                data = json.dumps(payload, ensure_ascii=False)
                yield f"event: {event}\ndata: {data}\n\n"
        finally:
            if not producer.done():
                producer.cancel()
            await asyncio.gather(producer, return_exceptions=True)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/voice/start", response_model=VoiceStartResponse)
async def voice_start(request: VoiceStartRequest) -> VoiceStartResponse:
    try:
        store.create_session(request.session_id)
        proactive_inbox.set_active_session(request.session_id)
        await recorder.start(request.session_id)
        return VoiceStartResponse(session_id=request.session_id, recording=True)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/voice/stop", response_model=TranscriptionResponse)
async def voice_stop(request: VoiceStopRequest) -> TranscriptionResponse:
    try:
        path = await recorder.stop(request.session_id)
        transcript, stt_ms, emotion, utterance_id = await voice_turns.process(
            request.session_id,
            path,
        )
        logger.info("voice_transcribed session=%s stt_ms=%d", request.session_id, stt_ms)
        return TranscriptionResponse(
            session_id=request.session_id,
            utterance_id=utterance_id,
            transcript=transcript,
            stt_ms=stt_ms,
            voice_emotion=emotion,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/tts")
async def synthesize_tts(request: TtsRequest) -> Response:
    try:
        audio = await tts.synthesize(
            request.text.strip(),
            speech_rate=request.speech_rate,
        )
        return Response(content=audio, media_type="audio/wav")
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
