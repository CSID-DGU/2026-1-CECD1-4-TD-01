// 공통: 도우미 함수($, api, show, esc, el, notice, bubble), 보기 설정(글씨 크기·밝기·움직임·교감도), 화면 상태 S, 1. 시작하기.
// 파트 파일(home.js · persona.js · dialogue.js · feedback.js)보다 먼저 읽힌다. 고칠 때는 팀에 먼저 알린다.

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const S = { user: null, options: null, persona: null, session: null, ws: null, typingSent: false, wish: null, goal: null };

async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (!r.ok) {
    const t = await r.text(); let m = t;
    try { const d = JSON.parse(t).detail; m = typeof d === "string" ? d : m; } catch (e) { /* 글 그대로 */ }
    throw new Error(m || r.statusText);
  }
  return r.json();
}
const STEP = { login: "login", setup: "setup", brief: "brief", chat: "chat", wrap: "report", report: "report" };
const ORDER = ["login", "setup", "brief", "chat", "report"];
function show(id) {
  const name = id.replace("#v-", "");
  $$(".view").forEach((v) => v.classList.add("hidden")); $(id).classList.remove("hidden");
  document.body.dataset.view = name; notice("");
  const at = ORDER.indexOf(STEP[name]);
  $$("#steps li").forEach((li) => {
    const i = ORDER.indexOf(li.dataset.step), on = i === at;
    li.classList.toggle("on", on); li.classList.toggle("done", i < at); on ? li.setAttribute("aria-current", "step") : li.removeAttribute("aria-current");
  });
  $("#b-records").classList.toggle("hidden", !(S.user && ["home", "setup", "report"].includes(name)));
  $("#b-home").disabled = name === "wrap";
  layout(); window.scrollTo(0, 0);
}
function esc(s) { return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function el(tag, attrs = {}, html = "") { const e = document.createElement(tag); Object.assign(e, attrs); if (html) e.innerHTML = html; return e; }
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
// 알림창 대신 머리글 아래 한 줄로 알린다
function notice(text) { $("#notice").textContent = text; $("#notice").classList.toggle("hidden", !text); if (text) window.scrollTo(0, 0); }
async function attempt(fn) { try { return await fn(); } catch (e) { notice(e.message || "서버에 연결하지 못했습니다. 서버가 켜져 있는지 확인해 주세요."); return null; } }

// ---------- 얼굴과 말풍선 ----------
function hueOf(name) { let n = 0; for (const c of name || "") n = (n * 31 + c.codePointAt(0)) % 9973; return n % 6; }
function avatar(name, cls = "") { return `<span class="av ${cls}" data-hue="${hueOf(name)}" aria-hidden="true">${esc((name || "").slice(-2))}</span>`; }
// 말풍선 하나. who: client · counselor · system, "client typing"이면 점 세 개. words: 낱말이 차례로 나타난다
function bubble(box, who, text, o = {}) {
  const m = el("div", { className: "msg new " + who + (o.cont ? " cont" : "") });
  if (who.startsWith("system")) m.textContent = text;
  else {
    const b = el("span", { className: "bub" });
    if (who.includes("typing")) b.innerHTML = `<span class="dots" role="img" aria-label="${esc(o.name || "내담자")} 님이 말하는 중"><i></i><i></i><i></i></span>`;
    else if (o.words) text.split(/(\s+)/).forEach((w, i) => b.append(/^\s*$/.test(w) ? w : el("span", { className: "w", textContent: w, style: `--i:${Math.min(i, 24)}` })));
    else b.textContent = text;
    // o.face(상자): 프로필 자리에 캐릭터 얼굴을 그린다(js/face.js). 없으면 이름 두 글자
    if (who.startsWith("client")) m.innerHTML = (o.face ? `<span class="av face-av" aria-hidden="true"></span>` : `<span class="av" data-hue="${o.hue ?? hueOf(o.name)}" aria-hidden="true">${esc((o.name || "").slice(-2))}</span>`) + `<span class="sr">${esc(o.name || "내담자")}: </span>`;
    else m.innerHTML = `<span class="sr">나: </span>`;
    m.append(b);
    if (o.time) m.append(el("time", { textContent: o.time }));
    if (o.face && who.startsWith("client") && !o.cont) o.face(m.querySelector(".face-av"));
  }
  box.appendChild(m); return m;
}

// ---------- 보기 설정 ----------
// 이 컴퓨터에만 기억한다. 모든 크기가 rem이라 글자·여백·표가 함께 커진다
const FS = [85, 100, 115, 130, 150, 175, 200];
const VIEW = { theme: "auto", motion: "on", resist: "off", reveal: "on" };
let fsNow = 100;
function moving() { return VIEW.motion !== "off" && !matchMedia("(prefers-reduced-motion: reduce)").matches; }
function setFont(p) {
  fsNow = p; document.documentElement.style.fontSize = p + "%"; $("#fs-now").textContent = p + "%"; $("#fs-range").value = FS.indexOf(p); $("#fs-range").setAttribute("aria-valuetext", p + "%");
  $("#fs-down").disabled = p <= FS[0]; $("#fs-up").disabled = p >= FS[FS.length - 1];
  try { localStorage.setItem("fs", String(p)); } catch (e) { /* 저장이 막혀도 이번 화면에는 적용 */ }
  layout();
}
function setView(k, v) {
  VIEW[k] = v;
  if (k === "theme") { if (v === "auto") delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = v; }
  if (k === "motion") { if (v === "off") document.documentElement.dataset.motion = "off"; else delete document.documentElement.dataset.motion; }
  $$(`.seg[data-set="${k}"] button`).forEach((b) => { const on = b.dataset.v === v; b.setAttribute("aria-checked", on); b.tabIndex = on ? 0 : -1; });
  if (k === "resist" && window.applyResist) window.applyResist();
  try { localStorage.setItem("view", JSON.stringify(VIEW)); } catch (e) { /* 이번 화면에만 */ }
}
// 글자 크기에 견줘 폭이 좁으면 한 줄로 쌓는다(글씨를 키워도 잘리지 않게)
function layout() {
  const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
  document.body.dataset.narrow = innerWidth < 56 * rem ? "1" : "";
  if (document.body.dataset.view === "chat") $("#log").scrollTop = 1e9;      // 크기가 바뀌어도 마지막 말이 보이게
  if (window.placeIntake) window.placeIntake();
}
$("#fs-down").onclick = () => setFont([...FS].reverse().find((x) => x < fsNow) || FS[0]);
$("#fs-up").onclick = () => setFont(FS.find((x) => x > fsNow) || FS[FS.length - 1]);
$("#fs-range").oninput = (e) => setFont(FS[Number(e.target.value)]);
$("#fs-reset").onclick = () => setFont(100);
$$(".seg button").forEach((b) => {
  const k = b.parentElement.dataset.set;
  b.onclick = () => setView(k, b.dataset.v);
  b.onkeydown = (e) => {      // 화살표로 옮기기(라디오 묶음의 관습)
    const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!d) return;
    const all = Array.from(b.parentElement.children), n = all[(all.indexOf(b) + d + all.length) % all.length];
    e.preventDefault(); setView(k, n.dataset.v); n.focus();
  };
});
$$(".open-view").forEach((b) => b.onclick = () => $("#view-dlg").showModal());
$("#view-dlg").onclick = (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); };      // 바깥을 누르면 닫힌다
addEventListener("resize", layout);
// 상담 중에 새로고침·창 닫기를 하면 대화가 끊긴다(새로고침은 첫 화면에서 이어서 할 수 있다). 먼저 묻는다
addEventListener("beforeunload", (e) => {
  const live = ["chat", "wrap"].includes(document.body.dataset.view) && S.ws && S.ws.readyState === 1;
  if (live) { e.preventDefault(); e.returnValue = ""; }
});
(() => {
  let p = 100, id = "", v = {};
  try { p = Number(localStorage.getItem("fs")) || 100; id = localStorage.getItem("uid") || ""; v = JSON.parse(localStorage.getItem("view") || "{}") || {}; } catch (e) { /* 기본값 */ }
  Object.keys(VIEW).forEach((k) => setView(k, $(`.seg[data-set="${k}"] [data-v="${v[k]}"]`) ? v[k] : VIEW[k]));
  setFont(FS.includes(p) ? p : 100); $("#uid").value = id;
})();

// ---------- 1. 시작하기 ----------
const idOk = () => {
  if (/^[A-Za-z0-9_-]{2,20}$/.test($("#uid").value.trim())) { notice(""); return true; }
  notice("가명 ID는 영문·숫자 2~20자로 써 주세요."); obStep(1); $("#uid").focus(); return false;
};
function obStep(n) {
  $$(".onb-step").forEach((d) => d.classList.toggle("hidden", d.dataset.ob !== String(n)));
  $$(".onb-bar i").forEach((x, i) => x.classList.toggle("on", i < n));
}
$("#b-ob-next").onclick = () => { if (idOk()) { obStep(2); $("#b-login").focus(); window.scrollTo(0, 0); } };
$("#b-ob-back").onclick = () => { obStep(1); $("#uid").focus(); };
$("#uid").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("#b-ob-next").click(); } });
$("#f-login").onsubmit = async (e) => {
  e.preventDefault();
  if (!idOk()) return;
  const uid = $("#uid").value.trim();
  await attempt(async () => {
    S.user = await api("/api/users", { method: "POST", body: { user_id: uid, consent_share: $("#c-share").checked } });
    try { localStorage.setItem("uid", uid); } catch (err) { /* 기억하지 않음 */ }
    $("#who").textContent = `${uid} · 난이도 ${S.user.level}단계`;
    await loadSetup();
  });
};

// 공유 크레딧 장부: 같은 API 키를 쓰는 모든 PC가 쓴 돈을 합쳐 남은 크레딧을 어림한다(장부가 없으면 숨김). 2분마다 새로 읽는다
async function showCredit() {
  let c;
  try { c = await api("/api/credit"); } catch (e) { return; }
  const b = $("#credit");
  if (!c.enabled) { b.classList.add("hidden"); return; }
  b.classList.remove("hidden");
  b.classList.toggle("low", !!c.low);
  b.textContent = c.remaining == null ? "크레딧 확인 중" : "크레딧 약 $" + c.remaining.toFixed(2);
  b.title = (c.text || "") + (c.base_at ? " · 기준 $" + c.base_usd + " (" + c.base_at + ")" : "") + " · PC " + c.pcs + "대 합산 어림" +
    (c.error ? " · " + c.error : "") + " · 정확한 값은 API 결제 화면(Console)";
}
showCredit(); setInterval(showCredit, 120000);
