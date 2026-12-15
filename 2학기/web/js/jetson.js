const moving = () => !matchMedia("(prefers-reduced-motion: reduce)").matches;

(() => {
  const box = document.querySelector("#character");
  const status = document.querySelector("#status");
  const sizeHint = document.querySelector("#face-size");
  const params = new URLSearchParams(location.search);
  const demo = params.has("demo");
  if (params.has("kiosk")) document.body.dataset.kiosk = "";
  document.querySelector("#fullscreen").onclick = () => document.body.requestFullscreen();
  let face;
  let previous;
  let voicePhase;
  let uiMode = "minimal";
  let recordingStartedAt = 0;
  const defaultFaceSize = 100;
  const minFaceSize = 50;
  const maxFaceSize = 400;
  let faceMode = "fill";
  let faceSize = readFaceSize();
  let sizeHintTimer;
  let sizeDelta = 0;
  let lastResizeAt = 0;
  let swipe;

  function sizeStorageKey() {
    return faceMode === "white" ? "hearsal-face-size-white" : "hearsal-face-size";
  }

  function readFaceSize() {
    try {
      const value = Number(sessionStorage.getItem(sizeStorageKey()));
      if (Number.isInteger(value) && value >= minFaceSize && value <= maxFaceSize) return value;
    } catch { /* Use the default if browser storage is unavailable. */ }
    return defaultFaceSize;
  }

  function applyFaceScale() {
    const scale = faceSize / 100;
    box.style.setProperty("--face-scale", scale);
    document.body.style.setProperty("--face-scale", scale);
  }

  applyFaceScale();

  function updateFaceMode(mode) {
    const next = mode === "white" ? "white" : "fill";
    if (faceMode === next) return;
    faceMode = next;
    document.body.toggleAttribute("data-face-white", next === "white");
    faceSize = readFaceSize();
    applyFaceScale();
    sizeDelta = 0;
    sizeHint.hidden = true;
  }

  function resizeFace(delta, at) {
    if (at - lastResizeAt > 250 || sizeDelta * delta < 0) sizeDelta = 0;
    lastResizeAt = at;
    sizeDelta += delta;
    const step = Math.trunc(sizeDelta / 40);
    if (!step) return;
    sizeDelta -= step * 40;
    faceSize = Math.min(maxFaceSize, Math.max(minFaceSize, faceSize - step * 2));
    applyFaceScale();
    try { sessionStorage.setItem(sizeStorageKey(), faceSize); } catch { /* Temporary adjustments still work. */ }
    sizeHint.textContent = `얼굴 크기 ${faceSize}%`;
    sizeHint.hidden = false;
    clearTimeout(sizeHintTimer);
    sizeHintTimer = setTimeout(() => { sizeHint.hidden = true; }, 3000);
  }

  document.addEventListener("wheel", (event) => {
    if (box.hidden || event.ctrlKey || !event.deltaY || event.target.closest?.("#voice-review")) return;
    event.preventDefault();
    const units = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? innerHeight : 1;
    resizeFace(Math.sign(event.deltaY) * Math.min(40, Math.abs(event.deltaY * units)), event.timeStamp);
  }, { passive: false });

  document.addEventListener("touchstart", (event) => {
    swipe = null;
    if (box.hidden || event.touches.length !== 1 || event.target.closest?.("#voice-review, button")) return;
    const { clientX: x, clientY: y } = event.touches[0];
    sizeDelta = 0;
    swipe = { x, y, lastY: y, resizing: false };
  }, { passive: true });

  document.addEventListener("touchmove", (event) => {
    if (!swipe || event.touches.length !== 1) return;
    const { clientX: x, clientY: y } = event.touches[0];
    if (!swipe.resizing && Math.abs(y - swipe.y) <= Math.max(12, Math.abs(x - swipe.x))) return;
    swipe.resizing = true;
    if (event.cancelable) event.preventDefault();
    resizeFace(y - swipe.lastY, event.timeStamp);
    swipe.lastY = y;
  }, { passive: false });

  document.addEventListener("touchend", (event) => {
    if (swipe?.resizing && event.cancelable) event.preventDefault();
    swipe = null;
  }, { passive: false });
  document.addEventListener("touchcancel", () => { swipe = null; });

  function render(frame) {
    if (frame.status !== "active") {
      box.hidden = true;
      sizeHint.hidden = true;
      delete document.body.dataset.faceActive;
      status.hidden = false;
      status.textContent = {
        idle: "상담이 시작되면 내담자가 나타납니다",
        multiple: "상담 서버가 여러 대입니다. 사용할 서버 주소를 지정해 주세요.",
      }[frame.status] || "상담 서버를 찾는 중…";
      previous = null;
      return;
    }
    if (!previous || previous.gauge !== frame.gauge) {
      document.body.style.setProperty("--face-color", Face.tint(frame.gauge)[0]);
      document.body.dataset.faceActive = "";
    }
    const stage = frame.blink ? "closed" : frame.stage;
    if (previous?.id !== frame.id) {
      face = Face.mount(box, frame.look, frame.name, frame.gauge, undefined, stage);
    } else if (previous.stage !== frame.stage || previous.blink !== frame.blink || previous.gauge !== frame.gauge) {
      face.update(frame.gauge, stage, Math.sign(frame.gauge - previous.gauge));
    }
    face.think(frame.thinking);
    previous = frame;
    box.hidden = false;
    status.hidden = true;
  }

  if (demo) {
    const samples = [
      { gauge: 24, stage: "guarded" },
      { gauge: 74, stage: "open" },
      { gauge: 33, stage: "hesitant", blink: true },
    ];
    let index = 0;
    const advance = () => render({ status: "active", id: "demo", name: "지우", look: { age_band: "teen" },
      blink: false, ...samples[index++ % samples.length] });
    advance();
    setInterval(advance, 2800);
  }

  async function poll() {
    try {
      const response = await fetch("/state", { cache: "no-store", signal: AbortSignal.timeout(2000) });
      if (!response.ok) throw new Error(response.status);
      const frame = await response.json();
      updateFaceMode(frame.face_mode);
      if (!demo) render(frame);
    } catch {
      if (!demo) render({ status: "searching" });
    } finally {
      setTimeout(poll, 200);
    }
  }
  poll();
  if (demo) return;

  const panel = document.querySelector("#voice-panel");
  const hint = document.querySelector("#voice-status");
  const tap = document.querySelector("#voice-tap");
  const dot = document.querySelector("#voice-dot");
  const recording = document.querySelector("#voice-recording");
  const review = document.querySelector("#voice-review");
  const draft = document.querySelector("#voice-draft");
  const send = document.querySelector("#voice-send");
  const cancel = document.querySelector("#voice-cancel");
  const voiceHints = {
    ready: "화면을 누르면 녹음합니다.",
    recording: "녹음 중 · 한 번 더 누르면 끝나요.",
    recognizing: "방금 한 말을 글로 옮기고 있어요.",
    review: "인식된 문장을 확인한 뒤 보내세요.",
    waiting: "내담자가 답을 준비하고 있어요.",
    speaking: "내담자 음성 준비·재생 중 · 마이크 꺼짐",
    offline: "윈도우에서 연습 회기를 열고 젯슨 음성 연결을 확인해 주세요.",
  };
  let lastDraft;
  let lastError = "";
  let lastErrorSeq = 0;
  let posting = false;
  let notice = "";
  let tapTimer;
  let hintTimer;

  function normalizeUiMode(raw) {
    if (raw === "off" || raw === false) return "off";
    if (raw === "full" || raw === true) return "full";
    return "minimal";
  }

  function revealVoiceHint(duration = 3500) {
    hint.dataset.visible = "";
    clearTimeout(hintTimer);
    hintTimer = setTimeout(() => { delete hint.dataset.visible; }, duration);
  }

  function showVoice(state) {
    if (voicePhase !== state.phase) notice = "";
    if (voicePhase !== "recording" && state.phase === "recording") recordingStartedAt = performance.now();
    voicePhase = state.phase;
    uiMode = normalizeUiMode(state.ui);
    document.body.dataset.voiceUi = uiMode;
    panel.hidden = false;
    if (state.error) {
      lastError = state.error;
      if (state.error_seq && state.error_seq !== lastErrorSeq) {
        lastErrorSeq = state.error_seq;
        hint.textContent = state.error;
        revealVoiceHint(4500);
      }
    } else {
      lastError = "";
    }
    if (uiMode === "off") {
      delete document.body.dataset.voicePhase;
      dot.hidden = true;
      recording.hidden = true;
      tap.hidden = true;
      review.hidden = true;
      return;
    }
    document.body.dataset.voicePhase = voicePhase;
    if (uiMode === "minimal") {
      dot.hidden = true;
      recording.hidden = true;
      tap.hidden = true;
      review.hidden = true;
      if (voicePhase === "recording") delete hint.dataset.visible;
      return;
    }
    dot.hidden = true;
    recording.hidden = voicePhase !== "recording";
    if (voicePhase === "recording" || voicePhase === "review") delete hint.dataset.visible;
    if (voicePhase !== "recording") tap.hidden = true;
    const edit = voicePhase === "review";
    const message = notice || state.note || voiceHints[voicePhase];
    if (hint.textContent !== message) hint.textContent = message;
    review.hidden = !edit;
    if (state.draft !== lastDraft) { lastDraft = state.draft; draft.value = state.draft || ""; }
    send.disabled = cancel.disabled = posting;
  }

  async function voiceCommand(action, text) {
    if (posting) return;
    posting = true;
    notice = "";
    send.disabled = cancel.disabled = true;
    try {
      const response = await fetch("/voice", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, text }), signal: AbortSignal.timeout(3500) });
      if (!response.ok) throw new Error(response.status);
      const state = await response.json();
      showVoice(state);
      return state;
    } catch {
      notice = "지금은 이 동작을 할 수 없어요. 잠시 뒤 다시 시도해 주세요.";
      hint.textContent = notice;
      revealVoiceHint(4000);
    } finally {
      posting = false;
    }
  }

  async function toggleRecording(x, y) {
    if (uiMode === "off" || posting || !voicePhase) return;
    if (voicePhase === "offline") {
      hint.textContent = lastError || voiceHints.offline;
      revealVoiceHint(4500);
      return;
    }
    if (!["ready", "recording"].includes(voicePhase)) {
      if (uiMode === "full" && voicePhase !== "review") revealVoiceHint();
      return;
    }
    const action = voicePhase === "ready" ? "start" : "stop";
    if (action === "stop" && performance.now() - recordingStartedAt < 400) return;
    const state = await voiceCommand(action);
    if (uiMode === "full" && action === "start" && state?.note && state.phase !== "recording") revealVoiceHint();
    if (uiMode !== "full" || action !== "start" || state?.phase !== "recording") return;
    tap.style.left = `${x}px`;
    tap.style.top = `${y}px`;
    tap.hidden = false;
    clearTimeout(tapTimer);
    tapTimer = setTimeout(() => { tap.hidden = true; }, 850);
  }

  const interactive = "button, textarea, input, select, a, [contenteditable]";
  document.addEventListener("click", (event) => {
    if (event.button !== 0) return;
    if (event.target.closest?.(interactive)) return;
    toggleRecording(event.clientX, event.clientY);
  });
  document.addEventListener("mousedown", (event) => {
    if (event.button === 1 && voicePhase) event.preventDefault();
  });
  document.addEventListener("auxclick", async (event) => {
    if (event.button !== 1 || !voicePhase) return;
    event.preventDefault();
    if (!["ready", "offline"].includes(voicePhase)) return;
    const state = await voiceCommand("test");
    if (uiMode === "full" && state?.phase === "speaking") revealVoiceHint();
  });
  document.addEventListener("keydown", (event) => {
    if (!["Enter", " "].includes(event.key) || event.repeat || event.ctrlKey || event.altKey || event.metaKey || event.target.closest?.(interactive)) return;
    if (!voicePhase || voicePhase === "review") return;
    event.preventDefault();
    toggleRecording(innerWidth / 2, innerHeight / 2);
  });
  send.onclick = () => voiceCommand("send", draft.value);
  cancel.onclick = () => voiceCommand("cancel");

  async function pollVoice() {
    try {
      const response = await fetch("/voice", { cache: "no-store", signal: AbortSignal.timeout(2000) });
      if (response.status === 404 && !document.body.hasAttribute("data-voice")) return;
      if (!response.ok) throw new Error(response.status);
      document.body.dataset.voice = "";
      if (!posting) showVoice(await response.json());
    } catch {
      if (document.body.hasAttribute("data-voice")) showVoice({ phase: "offline", ui: uiMode });
    }
    setTimeout(pollVoice, 200);
  }
  pollVoice();
})();
