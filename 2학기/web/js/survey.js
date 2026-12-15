// 전문가 의견 조사: 리포트를 본 뒤 답하는 10문항(content/expert_survey.yaml, 종이 설문지와 같은 문항). 서버 주소: /api/expert-survey
// 응답은 서버의 데이터베이스(expert_surveys 표)와 data/설문응답/히어설_설문응답.csv에 함께 저장된다.

const SV = { q: null, sid: null };

async function surveyQuestions() {
  const q = await api("/api/expert-survey?user_id=" + encodeURIComponent((S.user && S.user.user_id) || ""));
  SV.q = q; return q;
}

// 리포트 위와 아래에 설문 안내를 붙인다(loadReport가 부른다)
async function surveyCta(sid) {
  SV.sid = sid;
  let q; try { q = await surveyQuestions(); } catch (e) { return; }
  const done = q.answered > 0;
  const top = el("div", { className: "sv-cta" + (done ? " done" : "") },
    done ? `<p>전문가 의견 조사에 답해 주셨습니다. 고맙습니다.</p><button type="button" class="quiet sv-go">다시 답하기</button>`
      : `<p><b>체험을 마쳤습니다.</b> 리포트를 본 뒤 전문가 의견 조사에 답해 주세요. 10문항, 약 3분.</p><button type="button" class="primary sv-go">설문 답하기</button>`);
  const hero = $("#report .rep-hero"); if (hero) hero.after(top); else $("#report").prepend(top);
  if (!done) {
    const end = el("div", { className: "rep-sec sv-end", id: "rep-survey" }, `<h3>전문가 의견 조사</h3><p>리포트까지 보셨다면, 히어설에 대한 의견을 들려주세요. 10문항이고 약 3분 걸립니다.</p><button type="button" class="primary big sv-go">설문 답하기</button>`);
    $("#report").appendChild(end);
  }
  $$("#report .sv-go").forEach((b) => b.onclick = openSurvey);
}

async function openSurvey() {
  const q = SV.q || await attempt(surveyQuestions); if (!q) return;
  const f = $("#f-survey"), n = q.items.length;
  const scale = (i) => `<div class="lk" role="radiogroup" aria-labelledby="sv-q${i}">${q.scale.map((s) =>
    `<label><input type="radio" name="q${i}" value="${s.v}"><span>${s.v ? `<b>${s.v}</b>` : ""}${esc(s.label)}</span></label>`).join("")}</div>`;
  f.innerHTML = `<h2>${esc(q.title)}</h2><p class="lead">${esc(q.intro)}</p><p class="note">${esc(q.notice)}</p>
    <label class="switch"><input type="checkbox" id="sv-consent"><i aria-hidden="true"></i><span><b>동의합니다</b>${esc(q.consent)}</span></label>
    <h3>응답자 정보</h3><p class="note">해당하는 것을 모두 고르세요.</p>
    <div class="sv-roles">${q.roles.map((r) => `<label><input type="checkbox" name="role" value="${esc(r)}"><span>${esc(r)}</span></label>`).join("")}</div>
    <div class="sv-two"><label>기타 <input id="sv-other" maxlength="60" placeholder="예: 학교 상담 교사"></label>
      <label>상담 경력 <span class="yrs"><input id="sv-years" inputmode="decimal" maxlength="5" placeholder="0"> 년</span></label></div>
    <h3>1~${n}. 해당하는 칸을 골라 주세요</h3>
    ${q.items.map((t, i) => `<div class="sv-item" data-i="${i}"><p id="sv-q${i}"><b>${i + 1}.</b> ${esc(t)}</p>${scale(i)}</div>`).join("")}
    <h3><label for="sv-comment">${n + 1}. ${esc(q.comment)}</label></h3>
    <textarea id="sv-comment" rows="4" maxlength="2000"></textarea>
    <div class="row end"><button type="button" id="b-sv-back" class="quiet big">리포트로 돌아가기</button><button class="primary big">제출하기</button></div>`;
  $("#b-sv-back").onclick = backToReport;
  $("#sv-done").classList.add("hidden"); f.classList.remove("hidden");
  show("#v-survey"); $("#sv-consent").focus();
}

function backToReport() { show("#v-report"); const x = $("#report .sv-cta"); if (x) x.scrollIntoView({ block: "center" }); }

$("#f-survey").onsubmit = async (e) => {
  e.preventDefault();
  const q = SV.q, n = q.items.length;
  $$(".sv-item").forEach((x) => x.classList.remove("miss"));
  if (!$("#sv-consent").checked) { notice("맨 위 동의 칸을 켜 주세요."); $("#sv-consent").focus(); return; }
  const answers = q.items.map((_, i) => { const c = $(`#f-survey input[name="q${i}"]:checked`); return c ? Number(c.value) : null; });
  const miss = answers.findIndex((a) => a === null);
  if (miss >= 0) {
    answers.forEach((a, i) => { if (a === null) $(`.sv-item[data-i="${i}"]`).classList.add("miss"); });
    notice(`${miss + 1}번 문항에 답해 주세요. 모르면 '모름'을 고르면 됩니다.`);
    $(`#f-survey input[name="q${miss}"]`).focus(); return;
  }
  const body = { user_id: (S.user && S.user.user_id) || "", session_id: SV.sid || "", consent: true,
    roles: $$('#f-survey input[name="role"]:checked').map((x) => x.value), role_other: $("#sv-other").value,
    career_years: $("#sv-years").value, answers, comment: $("#sv-comment").value };
  const btn = $("#f-survey button.primary"); btn.disabled = true;
  const r = await attempt(() => api("/api/expert-survey", { method: "POST", body }));
  btn.disabled = false; if (!r) return;
  SV.q = null;
  $("#f-survey").classList.add("hidden"); $("#sv-done").classList.remove("hidden");
  $("#sv-where").textContent = r.saved.where ? `응답은 이 컴퓨터의 ${r.saved.where} 파일과 데이터베이스에 저장되었습니다.` : "응답이 저장되었습니다.";
  window.scrollTo(0, 0); $("#sv-done h2").focus();
};
$("#b-sv-report").onclick = () => { if (SV.sid) loadReport(SV.sid); else show("#v-report"); };
