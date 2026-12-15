// 대화 파트: 회기 시작, 4. 상담 채팅(WebSocket), 실시간 신호 아이콘(빨강 위기·노랑 질문). 서버 주소: /api/sessions, /ws/{sid}
// 회기 중에는 코드를 보여 주지 않는다(설계서 2장). 심박 측정·장치 점검 화면은 11/26에 뺐다. 교감도(11/27 전 이름 '저항값', 교감도 = 100 − 저항)는 보기 설정에서 켠 사람에게만 보인다(처음에는 꺼져 있다). 평가 회기는 서버가 보내지 않는다.
// 서버는 저항값으로 보내고, 화면에서 100 − 값으로 바꿔 보인다. 오른쪽 캐릭터(face.js)는 같은 상태로 표정만 바꾼다.

$("#b-enter").onclick = async () => {
  $("#b-enter").disabled = true;
  const s = await attempt(() => api("/api/sessions", { method: "POST", body: { user_id: S.user.user_id, persona_id: S.persona.id,
    mode: $("#mode").value } }));
  $("#b-enter").disabled = false;
  if (!s) return;
  S.session = s; S.gone = false; retry = 0; openSocket(); startChat();
};

// ---------- 4. 상담 ----------
function openSocket() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const old = S.ws;
  const ws = S.ws = new WebSocket(`${proto}://${location.host}/ws/${S.session.session_id}`);
  if (old) old.close();      // 앞 회기 값이 새 회기 화면에 섞이지 않게
  ws.onmessage = (e) => { if (S.ws === ws) onServer(JSON.parse(e.data)); };
  ws.onclose = () => { if (S.ws === ws) reconnect(); };
}
// 연결이 끊기면 저절로 다시 붙는다. 하던 말과 대화 기록은 서버에 있어 이어진다
let retry = 0;
function reconnect() {
  if (S.gone || !["chat", "wrap"].includes(document.body.dataset.view)) return;
  if (retry >= 20) { $("#device-warn").textContent = "서버에 다시 연결하지 못했습니다. 서버가 켜져 있는지 확인한 뒤 새로고침해 주세요."; return; }
  retry += 1; $("#device-warn").textContent = "서버 연결이 끊겨 다시 연결하고 있습니다."; $("#msg").disabled = true;
  const sid = S.session.session_id;
  setTimeout(() => { if (S.session.session_id !== sid || S.ws.readyState === 1) return; openSocket(); S.ws.addEventListener("open", () => send({ type: "begin", resume: true })); }, Math.min(5000, 500 * retry));
}
function send(obj) { if (S.ws && S.ws.readyState === 1) S.ws.send(JSON.stringify(obj)); else setTimeout(() => send(obj), 300); }

// 이 탭에서 새로고침해도 하던 상담을 이어서 할 수 있게 회기 번호만 기억한다
function remember(on) {
  try { on ? sessionStorage.setItem("live", JSON.stringify({ session: S.session, user: S.user, goal: S.goal })) : sessionStorage.removeItem("live"); } catch (e) { /* 기억하지 않음 */ }
}
function remembered() { try { return JSON.parse(sessionStorage.getItem("live") || "null"); } catch (e) { return null; } }
$("#b-resume").onclick = () => attempt(async () => {
  const old = remembered(); if (!old) return;
  try { S.session = await api(`/api/sessions/${old.session.session_id}/resume`); }
  catch (e) { remember(false); $("#resume").classList.add("hidden"); throw e; }
  S.user = old.user; S.goal = old.goal || null; $("#who").textContent = `${S.user.user_id} · 난이도 ${S.user.level}단계`;
  if (S.session.report) { remember(false); $("#resume").classList.add("hidden"); return loadReport(S.session.session_id); }
  openSocket(); startChat(true);
});
(() => { const old = remembered(); if (!old) return; $("#resume-name").textContent = old.session.client_alias; $("#resume").classList.remove("hidden"); })();

function startChat(resume) {
  const name = S.session.client_alias;
  $("#client-name").textContent = name; $("#client-tag").textContent = S.session.client_tag;
  Face.build(S.session.look || {}, name);
  $("#log").innerHTML = ""; $("#chat-intake").innerHTML = intakeHtml(S.session.intake || []);
  $("#goal-now").textContent = S.goal ? `오늘 연습할 것: ${S.goal}` : "";
  $("#jetson-voice-tip").classList.toggle("hidden", !S.session.jetson_voice);
  $("#remain").textContent = "--:--"; markSoon(false); $("#time-arc").style.strokeDashoffset = 0; Clock.full = 0; $("#llm-warn").textContent = "";
  // 앞 회기에서 꺼 둔 입력칸·끝내기 단추와 교감도 표시를 처음 상태로
  $("#msg").disabled = false; $("#msg").value = ""; grow(); $("#b-end").disabled = false; delete $("#b-end").dataset.armed; $("#b-end").textContent = "회기 끝내기";
  $("#device-warn").textContent = ""; resetLamp(); clearHint(); $("#b-hint").classList.toggle("hidden", S.session.mode === "eval");
  S.pending = null; S.gone = false; retry = 0; dropTyping(); Talk.voiceBubble = null; Talk.run += 1; Talk.line = Promise.resolve(); remember(true);
  openSide(""); show("#v-chat"); applyResist();
  send(resume ? { type: "begin", resume: true } : { type: "begin" });
}
// 다시 붙었을 때: 서버에 있는 기록으로 다시 그리고, 가지 못한 말이 있으면 다시 보낸다
function drawHistory(turns) {
  retry = 0; $("#device-warn").textContent = ""; $("#log").innerHTML = ""; dropTyping(); Talk.run += 1; Talk.line = Promise.resolve();
  turns.forEach((h) => (h.speaker === "client" ? pieces(h.text) : [h.text]).forEach((t) => addMsg(h.speaker, t)));
  const n = turns.filter((h) => h.speaker === "counselor").length, p = S.pending;
  S.pending = null; $("#msg").disabled = false;
  if (p && n <= p.n) sendSay(p.text); else $("#msg").focus();
}
function sendSay(text) {
  clearHint();
  $("#llm-warn").textContent = "";      // 시작 안내는 첫 말을 보내면 걷는다
  const n = $$("#log .msg.counselor").length;
  S.pending = { text, n, bubble: addMsg("counselor", text, true) };
  $("#msg").disabled = true;
  if (S.ws && S.ws.readyState === 1) send({ type: "counselor_msg", text, ts: Date.now() });      // 끊겨 있으면 다시 붙은 뒤 drawHistory가 보낸다
}
const clock = () => new Date().toLocaleTimeString("ko-KR", { hour: "numeric", minute: "2-digit" });
function addMsg(who, text, live, o = {}) {
  const prev = $("#log").lastElementChild, cont = who === "client" && prev && prev.matches(".msg.client");
  // 이어지는 말풍선에서는 시각을 마지막 것에만 남긴다
  if (cont && live) { const t = prev.querySelector("time"); if (t) t.remove(); }
  const m = bubble($("#log"), who, text, { name: S.session.client_alias, cont, time: live && !who.startsWith("system") && !who.includes("typing") ? clock() : "", face: Face.chip, ...o });
  $("#log").scrollTop = 1e9; return m;
}

// ---------- 말하는 중: 점 세 개 → 한 마디씩 ----------
// 문장마다 말풍선을 나눠 차례로 보여 준다. 다 나오기까지 길어도 4초 안쪽이고, 화면을 누르면 바로 다 나온다
const Talk = { run: 0, line: Promise.resolve(), skip: null, el: null, late: 0 };
function dropTyping() { clearTimeout(Talk.late); Face.think(false); if (Talk.el) { Talk.el.remove(); Talk.el = null; } }
function showTyping(slow) {
  if (Talk.el) return;
  Face.think(true);
  Talk.el = addMsg("client typing", "", true);
  if (slow) Talk.late = setTimeout(() => { if (Talk.el) { Talk.el.append(el("span", { className: "typing-note", textContent: "말을 고르고 있어요" })); $("#log").scrollTop = 1e9; } }, 7000);
}
function pieces(text) {
  const out = [];
  text.split(/(?<=[.?!…])\s+/).map((x) => x.trim()).filter(Boolean).forEach((s) => {
    const last = out[out.length - 1];
    if (last && (last.length < 8 || s.length < 5) && last.length + s.length < 46) out[out.length - 1] = last + " " + s; else out.push(s);
  });
  while (out.length > 4) { const k = out.slice(1).reduce((m, x, i) => (x.length + out[i].length < out[m].length + out[m + 1].length ? i : m), 0); out.splice(k, 2, out[k] + " " + out[k + 1]); }
  return out;
}
const nap = (ms) => new Promise((r) => { const t = setTimeout(r, ms); Talk.skip = () => { clearTimeout(t); r(); }; });
async function speak(text) {
  const run = Talk.run, all = VIEW.reveal !== "off" ? pieces(text) : [text];
  let fast = VIEW.reveal === "off" || document.hidden;
  const skipAll = () => { fast = true; if (Talk.skip) Talk.skip(); };
  $("#log").addEventListener("click", skipAll);
  for (let i = 0; i < all.length && run === Talk.run; i++) {
    if (i && !fast) { showTyping(); await nap(Math.min(1100, 320 + all[i].length * 22)); }
    if (run !== Talk.run) break;
    dropTyping();
    addMsg("client", all[i], true, { words: moving() && !fast });
    if (i < all.length - 1 && !fast) await nap(Math.min(900, 200 + all[i].length * 14));
  }
  $("#log").removeEventListener("click", skipAll); Talk.skip = null;
  if (run !== Talk.run) return;
  S.typingSent = false; $("#msg").disabled = false; $("#msg").focus();
}
function after(fn) { const run = Talk.run; Talk.line = Talk.line.then(() => { if (run === Talk.run) return fn(); }); }

const Clock = { full: 0 };
function markSoon(on) { $("#remain").classList.toggle("soon", on); $(".chat-time").classList.toggle("soon", on); }
function drawClock(sec) {
  const s = Math.max(0, sec), over = Math.max(0, -sec), mmss = (x) => `${String(Math.floor(x / 60)).padStart(2, "0")}:${String(x % 60).padStart(2, "0")}`;
  Clock.full = Math.max(Clock.full, S.session && S.session.mode === "mini" ? 300 : 3600, s);
  // 정해진 시간이 지나면 넘긴 시간을 +로 보여 준다(이어서 상담할 수 있다, 11/26)
  markSoon(s <= 120); $("#remain").textContent = over ? `+${mmss(over)}` : mmss(s);
  $("#time-arc").style.strokeDashoffset = 100 - 100 * s / Clock.full;
}
function onServer(m) {
  switch (m.type) {
    case "counselor_voice":
      clearHint();
      Talk.voiceBubble = addMsg("counselor", m.text, true);
      $("#msg").disabled = true;
      break;
    case "client_typing": after(() => showTyping(true)); break;
    case "history": drawHistory(m.turns); break;
    case "time_up": after(() => addMsg("system", m.message)); break;
    case "gone": S.gone = true; remember(false); notice(m.message); $("#device-warn").textContent = ""; $("#msg").disabled = true; break;
    case "client_msg":
      if (m.voice) Talk.voiceBubble = null;
      else S.pending = null;
      clearHint(); after(() => speak(m.text)); break;
    case "nudge": showNudge(m); break;
    case "hint": showHint(m); break;
    case "lamp": showLamp(m.state, m.early); break;
    case "state": if (m.remaining_sec != null) drawClock(m.remaining_sec); break;
    case "wrapping": after(() => show("#v-wrap")); break;
    case "report_ready": remember(false); after(() => loadReport(m.session_id)); break;
    case "error":
      if (m.stay) { show("#v-chat"); $("#b-end").disabled = false; }
      dropTyping();
      if (m.voice) { Talk.voiceBubble?.remove(); Talk.voiceBubble = null; }
      if (!m.voice && S.pending) {      // 처리하지 못한 말은 입력칸에 되돌려 놓는다(다시 보내면 된다)
        S.pending.bubble.remove();
        $("#msg").value = S.pending.text; S.pending = null; grow();
      }
      $("#device-warn").textContent = m.message; $("#msg").disabled = false; $("#msg").focus(); break;
    case "client_left": after(() => { addMsg("system", m.message); $("#msg").disabled = true; }); break;
    case "llm_note":      // 시작 안내는 처음 한 번만. 중간에 달라지면(AI가 못 만든 대사 등) 다시 보인다
      if (!$("#log .msg.counselor")) S.note = m.message;
      else if (m.message === S.note) { $("#llm-warn").textContent = ""; break; }
      $("#llm-warn").textContent = m.message || ""; break;
  }
}

// ---------- 옆 화면: 상담 신청서 · 교감도 ----------
function openSide(what) {
  const lamp = what === "lamp", form = what === "form";
  $("#side").classList.toggle("hidden", !what); $(".chat").classList.toggle("open", !!what);
  $("#side-title").textContent = lamp ? "교감도" : form ? "상담 신청서" : "";
  $("#chat-intake").classList.toggle("hidden", !form); $("#chat-guide").classList.toggle("hidden", !form); $("#lamp").classList.toggle("hidden", !lamp || !Lamp.state);
  $("#b-form").setAttribute("aria-expanded", form); $("#side").dataset.what = what;
  if (document.body.dataset.view === "chat") $("#log").scrollTop = 1e9;
}
$("#b-form").onclick = () => openSide($("#side").dataset.what === "form" ? "" : "form");
$("#b-side-x").onclick = () => { if ($("#side").dataset.what === "lamp") setView("resist", "off"); else openSide(""); };
// 교감도는 처음에 안 보인다. 단추나 보기 설정에서 켠 사람에게만 보인다
$("#b-resist").onclick = () => setView("resist", VIEW.resist === "off" || $("#side").dataset.what === "form" ? (VIEW.resist === "off" ? "side" : VIEW.resist) : "off");
function applyResist() {
  const on = VIEW.resist !== "off", can = !S.session || S.session.mode !== "eval";
  $("#b-resist").classList.toggle("hidden", !can); $("#b-resist").setAttribute("aria-pressed", on && can);
  $$("#log .lamp-tag").forEach((t) => t.classList.toggle("hidden", VIEW.resist !== "turn"));
  if (on && can && Lamp.state) openSide("lamp"); else if ($("#side").dataset.what === "lamp") openSide("");
}
window.applyResist = applyResist;

// 교감도 실시간 표시. 값은 서버 규칙이 정하고(lab/rules/gauge.py, lamp.py) 화면은 그리기만 한다.
// early: 내 말이 판정되자마자 온 값. 내담자 대사 뒤에 오는 값은 같은 턴의 단계 이름·깜빡임만 맞춘다
const Lamp = { shown: null, turn: -1, raf: 0, state: null };
function resetLamp() {
  cancelAnimationFrame(Lamp.raf); Lamp.shown = null; Lamp.turn = -1; Lamp.state = null; $("#lamp").className = "lamp hidden";
  $("#lamp-d").textContent = ""; $("#lamp-d").className = "lamp-d";
  $("#lamp-why").textContent = "말을 보내면 교감도가 바뀌었는지, 왜 그런지 여기에 나옵니다.";
}
function drawRing(st) {
  const svg = $("#lamp .lamp-ring"), n = st.ring, color = Face.tint(st.gauge)[1];      // 캐릭터 몸 색과 같은 빨강→초록
  if (svg.children.length !== n) {
    let h = "";
    for (let i = 0; i < n; i++) {
      const a0 = (i / n) * 2 * Math.PI - Math.PI / 2 + 0.15, a1 = ((i + 1) / n) * 2 * Math.PI - Math.PI / 2 - 0.15;
      const q = (a) => `${(32 + 26 * Math.cos(a)).toFixed(2)} ${(32 + 26 * Math.sin(a)).toFixed(2)}`;
      h += `<path d="M ${q(a0)} A 26 26 0 0 1 ${q(a1)}"/>`;
    }
    svg.innerHTML = h;
  }
  const lit = Math.max(1, Math.round(st.gauge / 100 * n));
  Array.from(svg.children).forEach((p, i) => { const on = i < lit; p.classList.toggle("on", on); p.style.stroke = on ? color : ""; });
}
function drawLampLine(hist) {
  const W = 180, H = 56, x = (i) => 4 + (hist.length < 2 ? 0 : i * (W - 12) / (hist.length - 1)), y = (v) => 4 + (100 - v) * (H - 8) / 100;
  hist = hist.map((v) => 100 - v);      // 서버는 저항값 기록을 준다 → 교감도
  const pts = hist.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
  const last = hist.length - 1;
  $("#lamp .lamp-line").innerHTML = `<line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}"/><line x1="0" x2="${W}" y1="${y(50)}" y2="${y(50)}" stroke-dasharray="2 4"/>` +
    `<line x1="0" x2="${W}" y1="${y(100)}" y2="${y(100)}"/><polyline points="${pts.join(" ")}"/><circle cx="${x(last)}" cy="${y(hist[last])}" r="3.5"/>`;
}
function countTo(v) {
  const from = Lamp.shown ?? v, t0 = performance.now(); Lamp.shown = v; cancelAnimationFrame(Lamp.raf);
  if (from === v || document.hidden || !moving()) { $("#lamp-v").textContent = v; return; }
  const step = (t) => { const k = Math.max(0, Math.min(1, (t - t0) / 700)); $("#lamp-v").textContent = Math.round(from + (v - from) * k); if (k < 1) Lamp.raf = requestAnimationFrame(step); };
  Lamp.raf = requestAnimationFrame(step);
}
// 서버의 change는 저항값 기준(delta > 0 = 저항이 오름). 화면은 교감도로 뒤집는다
function deltaText(c) {
  return c.delta > 0 ? `▼ ${c.delta} 내려감` : c.delta < 0 ? `▲ ${-c.delta} 올라감` : "그대로";
}
function showLamp(st, early) {
  const box = $("#lamp"), first = !Lamp.state; Lamp.state = st || null;
  if (!st) { box.className = "lamp hidden"; applyResist(); return; }
  const c0 = st.change, fresh = early && c0 && c0.turn !== Lamp.turn;
  Face.set(st.stage, st.blink, fresh ? Math.sign(-c0.delta) : 0, st.gauge);
  box.className = "lamp" + (st.blink ? " blink" : "") + ($("#side").dataset.what === "lamp" ? "" : " hidden");
  countTo(st.gauge); drawRing(st); $("#lamp-l").textContent = st.label;
  if (st.history) drawLampLine(st.history);
  if (first) applyResist();
  const c = st.change;
  if (!early || !c || c.turn === Lamp.turn) return;
  Lamp.turn = c.turn;
  const dir = c.delta < 0 ? "good" : c.delta > 0 ? "bad" : "same", why = c.why.join(" · ");
  $("#lamp-d").className = "lamp-d " + dir; $("#lamp-d").textContent = deltaText(c);
  $("#lamp-why").textContent = why;
  // 말 아래 꼬리표는 '말마다 보기'를 고른 사람에게만 보인다
  const mine = $$("#log .msg.counselor").pop();
  if (mine) mine.after(el("div", { className: "lamp-tag " + dir + (VIEW.resist === "turn" ? "" : " hidden"), textContent: (c.delta ? `교감도 ${100 - c.from} → ${100 - c.to}` : `교감도 ${100 - c.to} 그대로`) + (why ? ` · ${why}` : "") }));
  $("#log").scrollTop = 1e9;
}
// 힌트: 방향만 보여 준다. 할 말은 스스로 만든다(예문 없음)
function clearHint() { const h = $("#hint"); h.className = "hint hidden"; h.innerHTML = ""; $("#b-hint").setAttribute("aria-expanded", "false"); }
$("#b-hint").onclick = () => {
  if (!$("#hint").classList.contains("hidden")) { clearHint(); return; }
  if (!$("#msg").disabled) send({ type: "hint" });
};
function showHint(m) {
  const box = $("#hint"), h = m.hint;
  if (!h) { if (m.message) $("#device-warn").textContent = m.message; return; }
  box.className = "hint"; $("#b-hint").setAttribute("aria-expanded", "true");
  box.innerHTML = `<b class="hint-t">${esc(h.title)}</b><button type="button" class="quiet icon only hint-x" aria-label="힌트 닫기"><svg class="ic"><use href="#i-x"/></svg></button>
    <p>${esc(h.why)}</p><dl><dt>눈여겨볼 것</dt><dd>${esc(h.look)}</dd><dt>써 볼 기술</dt><dd>${h.skill.map((x) => `<span class="tag">${esc(x)}</span>`).join("")}</dd><dt>피할 것</dt><dd>${esc(h.avoid)}</dd></dl>
    ${h.also ? `<p class="also">아직 남은 것: ${esc(h.also)}</p>` : ""}<p class="src">근거: ${esc(h.source)}</p>`;
  box.querySelector(".hint-x").onclick = () => { clearHint(); $("#msg").focus(); };
  $("#log").scrollTop = 1e9; $("#msg").focus();
}
function showNudge(m) {
  const i = $("#nudge-icon");
  const off = () => { if (i.classList.contains(m.kind)) { i.className = "nudge hidden"; $("#nudge-text").textContent = ""; } };
  if (!m.on) { off(); return; }
  i.className = "nudge " + m.kind; $("#nudge-text").textContent = { crisis: "위기 단서: 직접 물어보세요", question: "열린 질문이나 반영을 해 보세요" }[m.kind] || "";
  if (m.kind !== "crisis" && m.kind !== "question") setTimeout(off, 3000);
}
function grow() { const t = $("#msg"); t.style.height = "auto"; t.style.height = t.scrollHeight + "px"; t.style.overflowY = t.scrollHeight > t.clientHeight + 2 ? "auto" : "hidden"; }      // 글이 길어지면 칸도 커진다
$("#msg").addEventListener("input", () => { grow(); if (!S.typingSent) { S.typingSent = true; send({ type: "typing_started", ts: Date.now() }); } });
$("#msg").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#f-send").requestSubmit(); } });
$("#f-send").onsubmit = (e) => {
  e.preventDefault();
  const text = $("#msg").value.trim(); if (!text || $("#msg").disabled) return;
  $("#msg").value = ""; grow(); $("#device-warn").textContent = ""; sendSay(text);
};
// 끝내기는 두 번 눌러 확인한다(네이티브 confirm 창은 회기 화면을 막는다)
$("#b-end").onclick = (e) => {
  const b = e.currentTarget;
  if (b.dataset.armed) { send({ type: "end_session" }); b.disabled = true; return; }
  b.dataset.armed = "1"; b.textContent = "한 번 더 누르면 끝냅니다";
  setTimeout(() => { delete b.dataset.armed; b.textContent = "회기 끝내기"; }, 3000);
};
