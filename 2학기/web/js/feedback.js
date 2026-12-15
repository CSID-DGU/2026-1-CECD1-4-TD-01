// 피드백 파트: 5. 리포트(맨 위에 내담자가 보낸 편지), 타임라인 그림, 6. 대시보드. 서버 주소: /api/reports, /api/users/{uid}/dashboard
// 서버의 값은 저항값(100 − 마음 열림)이다. 화면은 11/27부터 교감도(= 마음 열림 = 100 − 저항)로 보여 준다.

// ---------- 5. 리포트 ----------
function chip(c) { return `<span class="codechip ${c.group === "recommended" ? "rec" : c.group === "discouraged" ? "dis" : ""} ${c.low_conf ? "low" : ""}" title="${esc(c.desc || "")}">${esc(c.label)}</span>`; }
function chips(list) { return list.filter((c, i) => list.findIndex((x) => x.label === c.label) === i).map(chip).join(""); }      // 같은 이름은 한 번만

async function loadReport(sid) {
  const r = await api("/api/reports/" + sid);
  S.report = r;
  const R = $("#report"); R.innerHTML = "";
  const name = (r.session && r.session.alias) || (S.session && S.session.client_alias) || "내담자";
  const g = r.timeline.gauge.map((x) => x[1]), first = g[0], last = g[g.length - 1], mine = r.timeline.turns.length;
  const sec = (title, html) => {
    const d = el("div", { className: "rep-sec", id: "rep-" + (R.querySelectorAll(".rep-sec").length + 1) }, `<h3>${title}</h3>`), b = el("div", {}, html);
    d.appendChild(b); R.appendChild(d); nav.appendChild(el("a", { href: "#" + d.id, textContent: title })); return b;
  };
  const look0 = r.session && r.session.look, fin = r.session && r.session.final_gauge;
  const face = look0 ? (b) => Face.mount(b, look0, name, fin) : undefined;      // 프로필은 회기를 마칠 때의 얼굴
  const talk = (rows) => { const box = el("div"); rows.forEach(([who, text]) => bubble(box, who, text, { name, face })); box.querySelectorAll(".new").forEach((x) => x.classList.remove("new")); return box.innerHTML; };

  // 맨 위: 한눈에 보기
  const look = r.session && r.session.look;
  R.appendChild(el("div", { className: "rep-hero" }, `${look ? '<span class="rep-face"></span>' : avatar(name, "xl")}<div><h2>${esc(name)} 님과의 대화</h2><p>${S.goal ? `오늘 연습하기로 한 것: ${esc(S.goal)}` : "수고하셨습니다. 오늘 대화를 함께 되짚어 봅니다."}</p></div>`));
  if (look) Face.portrait(R.querySelector(".rep-face"), look, name, r.session.final_gauge);
  const reply = r.code_summary.recommended.reduce((n, c) => n + c.count, 0), care = r.code_summary.discouraged.reduce((n, c) => n + c.count, 0);
  R.appendChild(el("div", { className: "rep-nums" }, (g.length > 1 ? `<div><b>${first} → ${last}</b><span>교감도</span></div>` : "") + `<div><b>${mine}번</b><span>내가 한 말</span></div><div><b>${reply}번</b><span>권장 반응</span></div><div><b>${care}번</b><span>주의할 반응</span></div>`));
  const nav = el("nav", { className: "rep-nav", ariaLabel: "리포트 차례" }); R.appendChild(nav);

  if (r.letter && r.letter.text) sec(`${esc(name)} 님이 보낸 편지`, letterHtml(r.letter, name));
  const tl = sec("마음의 변화", timelineSvg(r.timeline)); wireTimeline(tl);

  const b = r.best_moment;
  sec("잘한 순간", (b ? `<div class="moment">${talk([["client", b.client_text], ["counselor", b.counselor_text], ["client", b.client_reply]])}
     <p class="why">${chips(b.codes)}<span class="muted">교감도 +${b.delta}</span></p></div>`
     : `<p class="muted">교감도가 올라간 말이 없었습니다. 다음 회기에는 내담자의 말을 그대로 되짚어 주는 것부터 해 보세요.</p>`) +
     pathList(r.open_paths));

  const ms = sec("놓친 순간", r.missed.length ? "" : `<p class="muted">기준에 맞는 놓친 순간이 없습니다.</p>`);
  r.missed.forEach((m, i) => {
    const d = el("div", { className: "moment" }, `<h4>${esc(m.label)}${m.count > 1 ? ` <span class="note">이 회기에 ${m.count}번</span>` : ""} <span class="note">${esc(m.source)}</span></h4>
      ${talk([["client", m.client_text], ["counselor", m.counselor_text]])}<p class="why">${esc(m.why)}</p>
      <div class="alt"><textarea rows="2" aria-label="다시 쓰는 답" placeholder="나라면 어떻게 답할지 먼저 써 보세요"></textarea>
      <div class="acts"><button class="try soft">써 보고 예시 보기</button><button class="rewind quiet">이 순간 다시 해 보기</button></div><span class="res"></span></div>
      <div class="ex hidden"></div>`);
    d.querySelector(".try").onclick = async () => {
      const text = d.querySelector("textarea").value.trim(); if (!text) { d.querySelector("textarea").focus(); return; }
      const a = await api(`/api/reports/${sid}/attempt`, { method: "POST", body: { missed_idx: i, text } });
      d.querySelector(".res").innerHTML = chips(a.codes) + ` <span class="note">${esc(a.comment)}</span>`;
      d.querySelector(".ex").innerHTML = "<b>예시</b><br>" + m.examples.map((x) => "· " + esc(x)).join("<br>");
      d.querySelector(".ex").classList.remove("hidden");
    };
    d.querySelector(".rewind").onclick = async () => {
      const s = await attempt(() => api(`/api/sessions/${sid}/rewind`, { method: "POST", body: { turn_idx: m.turn_idx } }));
      if (!s) return;
      S.session = s; openSocket(); startChat();
      s.history.forEach((h) => addMsg(h.speaker, h.text));
    };
    ms.appendChild(d);
  });

  const mark = (ok) => `<span class="mk ${ok ? "ok" : ""}">${ok ? "✓" : "·"}</span>`;
  if (r.crisis_checklist) sec("위기 대응", `<ul class="plain">${r.crisis_checklist.items.map((x) => `<li>${mark(x.done)}${esc(x.label)}</li>`).join("")}</ul><p class="note">${esc(r.crisis_checklist.note)}</p>`);

  const cs = r.code_summary, pick = ["rq_ratio", "mina", "emo_missed"];
  const counts = (list) => list.map((c) => `<span class="cc">${chip(c)} ${c.count}번</span>`).join("") || `<span class="muted">없음</span>`;
  if (r.change) {      // 상담 전후 내담자 변화(규칙 기록)
    const c = r.change, arrow = (x) => `${x[0]} → ${x[1]}`;
    sec("상담 전후 내담자 변화", `<dl class="chg">
      <dt>교감도</dt><dd>${arrow(c.resist.map((v) => 100 - v))}</dd>
      <dt>털어놓은 이야기</dt><dd>${c.told[0]} / ${c.told[1]}</dd>
      <dt>방어·회피 반응</dt><dd>앞 절반 ${c.negative[0]}번 → 뒤 절반 ${c.negative[1]}번</dd>
      <dt>달라지고 싶다·해 보겠다는 말</dt><dd>${c.change_talk}번</dd>
      <dt>변화 의지 <small>(1 좋음~5 어려움)</small></dt><dd>${arrow(c.will)}</dd>
      <dt>자기 인식 <small>(1 좋음~5 어려움)</small></dt><dd>${arrow(c.insight)}</dd>
      <dt>함께 정한 실천</dt><dd>${c.plan ? esc(c.plan) : '<span class="muted">없음. 마무리 전에 해 볼 작은 일을 내담자가 고르게 해 보세요.</span>'}</dd></dl>
      <p class="note">${esc(c.note)}</p>`);
  }
  if (r.techniques) sec("쓴 상담 기법", r.techniques.map((f) => `<div class="tech"><p><b>${esc(f.label)}</b></p>${f.used.length
      ? `<ul class="plain">${f.used.map((u) => `<li>${esc(u.label)} ${u.count}번 <span class="muted">— “${esc(u.example)}”</span></li>`).join("")}</ul>`
      : `<p class="muted">쓰지 않았습니다. ${esc(f.tip)}</p>`}</div>`).join(""));
  if (r.clinical) {      // 이 인물의 임상 설정(회기 뒤에만 공개, 진단 도구 아님)
    const k = r.clinical, st = k.status;
    const hid = (k.hidden || []).map((h) => `${esc(h.kind)} ${h.told}/${h.total}`).join(" · ");
    const crit = Object.fromEntries(((st && st.met) || []).map((m) => [m.id, m.text]));      // DSM-5-TR 기준(팀 요약)
    sec("증상과 숨긴 속마음, 얼마나 확인했나", `<p>신청서의 증상 중 대화로 확인한 것 <b>${k.found} / ${k.total}</b>${hid ? ` · 털어놓은 속마음: ${hid}` : ""}
      <span class="muted">· 시작: ${esc(k.onset)} · 빈도: ${esc(k.frequency)}${k.amount ? ` · 양: ${esc(k.amount)}` : ""}</span></p>
      <p class="note">증상은 신청서에 다 나와 있습니다. 대화에서 직접 물어 내담자의 말로 확인했는지, 그 뒤의 생각·사연까지 들었는지를 봅니다.</p>
      <ul class="plain sym">${k.symptoms.map((s) => `<li>${mark(s.asked)}<span class="kind">${esc(s.kind)}</span><b>${esc(s.name)}</b> <span class="muted">시작: ${esc(s.since)} · ${esc(s.often)}</span>
        <div class="small in muted">${s.says ? `내담자는 “${esc(s.says)}”처럼 줄여 말함` : ""}${s.inner ? ` · 뒤의 생각·사연: ${s.inner_found ? "들음" : "아직"}` : ""}${crit[s.criterion] ? ` · 기준: ${esc(crit[s.criterion])}` : ""}</div></li>`).join("")}</ul>
      ${k.function.length ? `<p><b>생활에서 생긴 문제</b></p><ul>${k.function.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${st && st.condition !== "none" ? `<details class="small"><summary>이 연습 인물의 설정: ${esc(st.label)}${st.severity ? ` (${esc(st.severity)})` : ""}</summary>
        <p>기준 ${st.count}가지 해당(필요 ${st.need}가지) · 기간: ${esc(st.duration)}</p><ul>${st.met.map((m) => `<li>${esc(m.text)}</li>`).join("")}</ul>
        <p class="note">${esc(k.source)} ${esc(k.note)}</p></details>` : `<p class="note">${esc(k.note)}</p>`}`);
  }
  sec("상담 기술", `<p><b>권장 반응</b></p><p>${counts(cs.recommended)}</p><p><b>주의할 반응</b></p><p>${counts(cs.discouraged)}</p>
     <div class="score two">${r.scorecard.filter((s) => pick.includes(s.key)).map((s) => `<span>${esc(s.label)}</span><span>${esc(s.display)}</span>`).join("")}</div>
     <details class="small"><summary>기준과 한계</summary><ul>${r.scorecard.filter((s) => pick.includes(s.key)).map((s) => `<li>${esc(s.label)}: ${esc(s.basis)}</li>`).join("")}
     ${cs.low_conf ? `<li>확신이 낮아 세지 않은 문장 ${cs.low_conf}개</li>` : ""}${r.disclaimers.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>`);

  const say = (r.must_say || []).filter((x) => x.state !== "na");
  if (say.length) sec("꼭 할 말", `<ul class="plain">${say.map((x) => `<li>${mark(x.state === "done")}<b>${esc(x.label)}</b>
      ${x.state === "done" ? `<div class="small in muted">“${esc(x.text)}”</div>` : `<div class="small in muted">${esc(x.why)}<br>예: ${esc(x.example)}</div>`}</li>`).join("")}</ul>`);
  if (r.session && r.session.hints) sec("힌트", `<p>이번 회기에 힌트를 ${r.session.hints}번 봤습니다. 점수에는 들어가지 않습니다. 다음에는 한 번 더 스스로 말을 만들어 본 뒤 눌러 보세요.</p>`);
  if (r.flags && r.flags.length) sec("회기 전체", `<ul>${r.flags.map((f) => `<li><b>${esc(f.label)}</b>: ${esc(f.why)}</li>`).join("")}</ul>`);
  const cf = r.client_feedback;
  sec("내담자 소감", `<blockquote class="said">${esc(cf.text)}</blockquote><p class="note">AI 내담자가 매긴 관계 점수: WAI-SR ${esc(cf.wai_display)}, SRS ${esc(cf.srs_display)} (참고용)</p>`);
  show("#v-report");
  if (window.surveyCta) surveyCta(sid);      // 전문가 의견 조사 안내(survey.js)
}

// 회기가 끝나면 내담자가 보내는 편지(11/27). 문단은 빈 줄로 나눈다. 외부 API가 안 돼 짧은 편지로 대신했으면 알린다
function letterHtml(l, name) {
  const paras = l.text.split(/\n\s*\n/).map((p) => `<p>${esc(p.trim()).replace(/\n/g, "<br>")}</p>`).join("");
  return `<article class="letter" aria-label="${esc(name)} 님이 보낸 편지">${paras}</article>` +
    (l.made_by === "rule" ? `<p class="note">AI 내담자에 연결되지 않아 짧은 편지로 대신했습니다.</p>` : `<p class="note">AI 내담자가 오늘 대화만 보고 쓴 편지입니다. 점수에는 들어가지 않습니다.</p>`);
}

// 교감도를 높인 반응 갈래: 해 본 것은 몇 번에 얼마나 올라갔는지, 안 해 본 것은 어떻게 하는지
function pathList(o) {
  if (!o) return "";
  return `<table class="simple"><tr><th>교감도를 높인 반응</th><th>이번 회기</th></tr>${o.paths.map((p) => `<tr><td>${esc(p.label)}</td>
    <td>${p.used ? `<b>${p.count}번</b> · 교감도 +${p.total ?? p.delta}` : `<span class="muted">아직 안 써 봄: ${esc(p.try)}</span>`}</td></tr>`).join("")}</table><p class="note">${esc(o.note)}</p>`;
}

// 교감도(마음 열림)의 변화. 점을 누르거나 가리키면 그때 한 말이 아래에 나온다. 심박·긴장은 그리지 않는다(11/24)
function timelineSvg(t) {
  const W = 860, H = 230, L = 40, R = 16, T = 14, B = 40, maxT = Math.max(1, t.duration_sec);
  const x = (s) => L + (W - L - R) * (s / maxT), y = (v) => T + (H - T - B) * (1 - v / 100);
  const pts = t.gauge.map(([a, g]) => [a, g]);
  if (!pts.length) return `<p class="muted">이번 회기에는 한 말이 없습니다.</p>`;
  const first = pts[0][1], last = pts[pts.length - 1][1], d = last - first, xy = pts.map(([a, v]) => `${x(a).toFixed(1)},${y(v).toFixed(1)}`);
  let s = `<svg class="tl" viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="교감도가 ${first}에서 ${last}로 바뀐 그림">`;
  [0, 50, 100].forEach((v) => s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`);
  s += `<polygon class="area" points="${x(pts[0][0]).toFixed(1)},${y(0)} ${xy.join(" ")} ${x(pts[pts.length - 1][0]).toFixed(1)},${y(0)}"/><polyline points="${xy.join(" ")}"/>`;
  t.turns.forEach((tu, i) => {
    const p = pts[i + 1], q = pts[i]; if (!p) return;
    const k = p[1] > q[1] ? "good" : p[1] < q[1] ? "bad" : "", at = `cx="${x(p[0]).toFixed(1)}" cy="${y(p[1]).toFixed(1)}"`;
    s += `<circle class="${k}" ${at} r="5"/><circle class="hit" ${at} r="13" tabindex="0" role="button" aria-label="교감도 ${q[1]}에서 ${p[1]}, ${esc(tu.text)}" data-k="${k}" data-c="${q[1]} → ${p[1]}" data-t="${esc(tu.text)}"/>`;
  });
  s += `<text x="${L}" y="${H - 10}">시작</text><text x="${W - R}" y="${H - 10}" text-anchor="end">${maxT < 60 ? `${Math.round(maxT)}초` : `${Math.round(maxT / 60)}분`}</text></svg>`;
  const big = t.turns.map((tu, i) => ({ text: tu.text, d: pts[i + 1] ? pts[i + 1][1] - pts[i][1] : 0 }));
  const dn = big.reduce((m, o) => (o.d < m.d ? o : m), { d: 0 });      // 교감도가 가장 크게 내려간 말
  return `<p>교감도 <b>${first} → ${last}</b> <span class="muted">(${d < 0 ? `${-d} 내려감` : d > 0 ? `${d} 올라감` : "그대로"})</span></p>` + s +
    `<p class="tl-say muted" aria-live="polite">점을 누르면 그때 한 말이 나옵니다. <span class="tl-k good">●</span> 올라감 <span class="tl-k bad">●</span> 내려감 <span class="tl-k">●</span> 그대로</p>` +
    (dn.d ? `<p class="small">가장 크게 내려간 말(▼${-dn.d}): “${esc(dn.text)}”</p>` : "");
}
function wireTimeline(box) {
  const say = box.querySelector(".tl-say");
  box.querySelectorAll(".hit").forEach((c) => {
    const on = () => { say.className = "tl-say"; say.innerHTML = `<b class="tl-k ${c.dataset.k}">교감도 ${esc(c.dataset.c)}</b>${esc(c.dataset.t)}`; };
    c.onmouseenter = c.onfocus = c.onclick = on;
  });
}

// ---------- 6. 대시보드 ----------
$("#b-dashboard").onclick = $("#b-records").onclick = () => attempt(async () => {
  const d = await api(`/api/users/${S.user.user_id}/dashboard`);
  const rp = (r) => ({ from: 100 - r.from, to: 100 - r.to });      // 저항값 → 교감도
  const bar = (r) => { const a = Math.min(r.from, r.to), w = Math.max(2, Math.abs(r.from - r.to)); return `<div class="bar" aria-hidden="true"><i class="${r.to < r.from ? "bad" : ""}" style="left:${a}%;width:${w}%"></i></div>`; };
  $("#dash").innerHTML = `<p class="lead">${esc(d.recommendation)}</p>` + (d.sessions.length ? `<ul class="dash-list">${d.sessions.map((s) => `<li>${s.look ? `<span class="av face-av" data-g="${s.resist ? 100 - s.resist.to : 50}" aria-hidden="true"></span>` : avatar(s.persona)}<span><b>${esc(s.persona)}</b><small>${esc(s.date)}${s.branch ? " · 다시 해 보기" : ""}</small></span>
      ${s.resist ? bar(rp(s.resist)) : "<span></span>"}<span class="num">${s.resist ? `<small>교감도</small>${rp(s.resist).from} → ${rp(s.resist).to}` : `<small>교감도</small>-`}</span></li>`).join("")}</ul>
    <h3>자주 놓치는 순간</h3><ul>${d.missed_rank.map((m) => `<li>${esc(m.label)} ${m.count}회</li>`).join("") || "<li class='muted'>아직 없습니다.</li>"}</ul>`
    : `<div class="empty"><h3>아직 나눈 대화가 없습니다</h3><p>첫 회기를 마치면 교감도가 어떻게 바뀌었는지 여기에 쌓입니다.</p></div>`);
  const withFace = d.sessions.filter((x) => x.look);
  $$("#dash .face-av").forEach((b, i) => Face.mount(b, withFace[i].look, withFace[i].persona, +b.dataset.g));
  show("#v-dash");
});
$("#b-again").onclick = $("#b-back-setup").onclick = () => attempt(loadSetup);
