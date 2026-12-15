// 첫 화면: 예시 대화 한 번 보여 주기, 준비된 내담자 얼굴, 시작 단추. 서버 주소: /api/presets

// 예시 대화. 실제 회기가 아니라 화면 설명용으로 쓴 말이다(화면에도 '예시 대화'라고 적는다).
// 셋째 값: 그 말 뒤의 교감도(예시로 정한 값). 카드 위로 빼꼼 보이는 지우의 얼굴이 이 값을 따라 빨강에서 초록 쪽으로, 굳은 얼굴에서 편한 얼굴로 바뀐다(11/27)
const DEMO = [
  ["client", 28, "요즘은 아침에 일어나는 것부터 좀 버거워요."],
  ["counselor", 40, "하루를 시작하는 것부터 힘이 드시는군요."],
  ["client", 44, "네… 별일 아닌데 왜 이러나 싶고요.", "아무한테도 말은 못 했어요."],
  ["counselor", 58, "혼자 안고 계시느라 더 무거우셨겠어요."],
  ["client", 72, "그렇게 말해 주시니까, 좀 놓이네요."],
];
const DEMO_LOOK = { gender: "F", age_band: "young_adult" };
let demoRun = 0, peek = null, demoG = 22;
const demoFace = (box) => Face.mount(box, DEMO_LOOK, "지우", demoG);      // 말풍선 옆 프로필도 그 순간의 얼굴
async function playDemo() {
  const run = ++demoRun, box = $("#demo-log"), live = () => run === demoRun && document.body.dataset.view === "home";
  box.innerHTML = "";
  const quiet = !moving();
  demoG = 22;
  peek = Face.mount($("#demo-peek"), DEMO_LOOK, "지우", quiet ? DEMO[DEMO.length - 1][1] : demoG, "peek");
  const head = Face.mount($("#demo-av"), DEMO_LOOK, "지우", quiet ? DEMO[DEMO.length - 1][1] : demoG, "dhead");
  if (quiet) { DEMO.forEach(([who, after, ...parts]) => { parts.forEach((p, k) => bubble(box, who, p, { name: "지우", cont: k > 0, face: demoFace })); demoG = after; }); return; }
  let g = demoG;
  for (const [who, after, ...parts] of DEMO) {
    for (let k = 0; k < parts.length; k++) {
      await wait(who === "client" ? 500 : 900); if (!live()) return;
      if (who === "client") {
        peek.think(true); const t = bubble(box, "client typing", "", { name: "지우", cont: k > 0, face: demoFace }); await wait(900); t.remove(); peek.think(false); if (!live()) return;
      }
      bubble(box, who, parts[k], { name: "지우", cont: k > 0, words: true, face: demoFace });
    }
    await wait(who === "counselor" ? 700 : 200); if (!live()) return;     // 상담사 말을 듣고 나서 얼굴이 풀린다
    peek.update(after, null, Math.sign(after - g)); head.update(after); g = demoG = after;
  }
}
$("#b-demo").onclick = playDemo;

async function homeClients() {
  const box = $("#home-clients");
  try {
    const list = (await api("/api/presets")).filter((p) => !p.eval_only && p.usable !== false).sort((a, b) => a.level - b.level);
    box.innerHTML = "";
    list.forEach((p) => {
      const b = el("button", { type: "button" }, `${p.look ? '<span class="av face-card" aria-hidden="true"></span>' : avatar(p.alias)}<b>${esc(p.alias)}</b><small>${esc(p.row.age)}세 · ${esc(p.row.job)} · 난이도 ${p.level}</small><span>“${esc(p.row.complaint)}”</span>`);
      b.onclick = () => { S.wish = p.id; start(); };
      box.appendChild(b);
      if (p.look) Face.mount(b.querySelector(".face-card"), p.look, p.alias, p.look.gauge, "hc-" + p.id);      // 처음 만날 때의 교감도 색과 표정
    });
  } catch (e) { $("#meet").classList.add("hidden"); }
}
function start() { if (S.user) attempt(loadSetup); else { obStep(1); show("#v-login"); $("#uid").focus(); } }
$$(".go-start").forEach((b) => b.onclick = start);
$("#b-home").onclick = () => {
  if (document.body.dataset.view === "wrap") return;      // 리포트를 만드는 중에는 나가지 않는다
  show("#v-home"); playDemo();
};
// 화면에 들어올 때 한 번만 살짝 떠오른다
if ("IntersectionObserver" in window) {
  const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("seen"); io.unobserve(e.target); } }), { threshold: .15 });
  $$("#v-home .flow li, #v-home .rows article, .mini-line").forEach((x) => { if (!x.matches(".mini-line")) x.classList.add("reveal"); io.observe(x); });
}
homeClients(); playDemo();
