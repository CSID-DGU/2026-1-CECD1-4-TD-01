// 페르소나 파트: 2. 내담자 고르기(상담 신청서 먼저 보기), 새 내담자 만들기, 들어가기 전 화면. 서버 주소: /api/options, /api/presets, /api/personas/generate

// ---------- 2. 내담자 고르기 ----------
async function loadSetup() {
  S.options = await api("/api/options");
  const presets = await api("/api/presets");
  $("#level-hint").textContent = (S.user.recommendation || "") + (S.options.llm && S.options.llm.note ? ` (${S.options.llm.note})` : "");
  S.persona = null; $("#intake-home").appendChild($("#intake"));
  const box = $("#tab-preset"); box.innerHTML = "";
  const list = presets.filter((p) => !p.eval_only).sort((a, b) => a.level - b.level);
  list.forEach((p) => {
    const r = p.row, mine = p.level === S.user.level;
    const c = el("button", { className: "cl-row" + (p.usable === false ? " off" : ""), type: "button" },
      `${p.look ? '<span class="av face-card" aria-hidden="true"></span>' : avatar(p.alias)}<span class="nm">${esc(p.alias)}<span>${esc(r.age)}세 ${esc(r.sex)} · ${esc(r.job)}</span></span>
       <span class="lv">난이도 ${p.level}${mine ? "<b>추천</b>" : ""}</span>
       <span class="cp">${esc(r.complaint)}</span>
       <span class="tg">${esc(r.tags.join(" · "))}${r.note ? " · " + esc(r.note.split(/[:(]/)[0]) : ""}</span>`);
    c.dataset.id = p.id; c.onclick = () => pickPersona(p);
    box.appendChild(c);
    if (p.look) Face.mount(c.querySelector(".face-card"), p.look, p.alias, p.look.gauge, "pl-" + p.id);
  });
  const axes = $("#axes"); axes.innerHTML = "";
  for (const [key, ax] of Object.entries(S.options.axes)) {
    const sel = el("select", { id: "ax-" + key });
    ax.values.forEach((v) => sel.appendChild(el("option", { value: v.id, textContent: v.label })));
    const lab = el("label", {}, `${esc(ax.label)} `); lab.appendChild(sel); axes.appendChild(lab);
  }
  show("#v-setup");
  const first = list.find((p) => p.id === S.wish) || list.find((p) => p.level === S.user.level && p.usable !== false) || list[0];
  S.wish = null;
  if (first) pickPersona(first);
}
$$(".tabs button").forEach((b) => b.onclick = () => {
  $$(".tabs button").forEach((x) => x.classList.remove("on")); b.classList.add("on");
  $("#tab-preset").classList.toggle("hidden", b.dataset.tab !== "preset");
  $("#tab-custom").classList.toggle("hidden", b.dataset.tab !== "custom");
  placeIntake();
});
function intakeHtml(form) {
  return form.map((s) => `<section><h4>${esc(s.title)}</h4><dl>${s.rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl></section>`).join("");
}
// 난이도 변수 7개(1 쉬움~5 어려움). 굵은 셋이 핵심 변수다
function diffHtml(d) {
  if (!d || !d.length) return "";
  return `<section><h4>이 내담자의 난이도</h4><div class="diff">${d.map((x) => `<span class="${x.core ? "core" : ""}" title="${esc(x.low)} ↔ ${esc(x.high)}">${esc(x.label)}</span>
    <span class="bar" role="img" aria-label="${esc(x.label)} ${x.value} / 5"><i style="width:${x.value * 20}%"></i></span><span class="v">${x.value} / 5</span>`).join("")}</div>
    <p class="fine">1 쉬움 ~ 5 어려움. 굵은 것이 핵심 변수(저항도·정보 공개·변화 의지)입니다.</p></section>`;
}
function pickPersona(p) {
  S.persona = p;
  $$(".cl-row").forEach((x) => { const on = x.dataset.id === p.id; x.classList.toggle("on", on); x.setAttribute("aria-pressed", on); });
  $("#intake").innerHTML = `<h3>상담 신청서</h3><p class="sub">${esc(p.alias)} 님이 상담 전에 적은 내용입니다. 적지 않은 이야기는 상담에서 들을 수 있습니다.</p>` +
    diffHtml(p.difficulty) + intakeHtml(p.intake || []) + (p.validation ? `<p class="fine">연습용 가상 인물 · 설문 점검: ${esc(p.validation)}</p>` : "");
  $("#picked").innerHTML = p.usable === false ? `<b>${esc(p.alias)}</b> <span class="muted">설문을 다시 점검해야 쓸 수 있습니다</span>` : `<b>${esc(p.alias)}</b> 님을 만납니다`;
  placeIntake(); refreshStart(); $("#intake-home").scrollTop = 0;
}
// 넓으면 오른쪽, 좁으면 고른 이름 바로 아래에 신청서를 둔다
function placeIntake() {
  const row = $(".cl-row.on"), inList = document.body.dataset.narrow && row && row.offsetParent;
  if (inList) { if (row.nextElementSibling !== $("#intake")) row.after($("#intake")); }
  else if ($("#intake").parentElement !== $("#intake-home")) $("#intake-home").appendChild($("#intake"));
}
window.placeIntake = placeIntake;
function refreshStart() { $("#b-start").disabled = !(S.persona && S.persona.usable !== false); }

$("#b-generate").onclick = async () => {
  const conditions = {}; Object.keys(S.options.axes).forEach((k) => conditions[k] = $("#ax-" + k).value);
  const done = (msg) => { $("#b-generate").disabled = false; if (msg) $("#gen-progress").textContent = msg; };
  $("#b-generate").disabled = true; $("#gen-progress").textContent = "시작";
  try {
    const job = await api("/api/personas/generate", { method: "POST", body: { conditions } });
    const poll = async () => {
      try {
        const j = await api("/api/jobs/" + job.job_id);
        $("#gen-progress").textContent = j.message;
        if (j.status === "running") return setTimeout(poll, 1500);
        done();
        if (j.status === "done") pickPersona(j.result);
      } catch (e) { done(e.message); }
    };
    poll();
  } catch (e) { done(e.message); }
};

// ---------- 들어가기 전: 오늘 연습할 것 하나 ----------
// 화면에만 쓰는 목표다. 점수와 내담자 반응에는 쓰지 않는다
const GOALS = [["감정 되짚기", "내담자가 말한 마음을 내 말로 다시 들려줍니다."], ["열린 질문", "예·아니오로 끝나지 않게 묻습니다."], ["먼저 알아주기", "털어놓은 말에는 다음 질문보다 알아주는 말이 먼저입니다."],
  ["서두르지 않기", "피하는 이야기는 기다리고, 조언은 참아 봅니다."], ["모아서 마치기", "끝나기 전에 오늘 이야기를 묶어 되돌려 주고 소감을 듣습니다."]];
function drawGoals() {
  $("#goals").innerHTML = "";
  GOALS.forEach(([name, why]) => {
    const b = el("button", { type: "button", textContent: name });
    b.setAttribute("aria-pressed", S.goal === name);
    b.onclick = () => { S.goal = S.goal === name ? null : name; drawGoals(); $$("#goals button").find((x) => x.textContent === name).focus(); };
    $("#goals").appendChild(b);
    if (S.goal === name) $("#goal-note").textContent = why;
  });
  if (!S.goal) $("#goal-note").textContent = "고르지 않아도 됩니다.";
}
$("#b-start").onclick = () => {
  const p = S.persona, r = p.row || {}; if (!p) return;
  $("#brief-av").textContent = p.alias.slice(-2); $("#brief-av").dataset.hue = hueOf(p.alias);
  $("#brief-title").textContent = `${p.alias} 님이 곧 들어옵니다`;
  $("#brief-sub").textContent = [r.age ? `${r.age}세` : "", r.job || "", r.complaint ? `“${r.complaint}”` : ""].filter(Boolean).join(" · ");
  $("#brief-time").textContent = $("#mode").value === "mini" ? "회기는 5분입니다." : "회기는 1시간(60분)입니다.";
  drawGoals(); show("#v-brief"); $("#b-enter").focus();
};
$("#b-brief-back").onclick = () => show("#v-setup");
