// 채팅 옆 캐릭터(11/27 사용자 요청: 오른쪽에 캐릭터, 왼쪽에 채팅창, 표정 변화. 둥근 반구 몸에 큰 눈·굵은 눈썹, 내담자마다 다른 얼굴).
// 그림 파일 없이 SVG로 그린다.
// - 몸 색: 교감도(0~100)를 따른다. 0은 빨강, 50쯤 노랑, 100에 가까울수록 초록(11/27 사용자 요청). 점수가 바뀌면 천천히 물든다.
// - 모습: 이름으로 눈 모양(둥근 눈·작은 점 눈·세로로 긴 눈·졸린 눈)과 눈썹(굵은·가는·짧은)을 고르고,
//   성별·나이대가 더한다(11/27 사용자 요청). 여성은 늘 속눈썹. 청소년: 새싹, 조금 큰 눈, 주근깨가 잦음. 청년: 머리 한 가닥.
//   중년: 굵은 눈썹, 안경(이름에 따라). 노년: 숱 많은 흰 눈썹, 이마 주름, 흰 머리 몇 가닥, 안경(이름에 따라), 조금 작은 눈.
// - 표정: 서버가 보내는 마음 단계(lab/rules/lamp.py stage: guarded·hesitant·engaged·open·deep)와 '마음 닫음'(blink)으로 정하고,
//   마음 상태(우울·불안)가 조금 더한다. 내 말로 교감도가 오르면 끄덕(통통), 내려가면 움찔한다. 내담자가 말을 고를 때는 눈을 위로 굴린다.
// 표정은 실제 내담자 얼굴처럼 대화 중에 보이는 단서일 뿐 점수에는 쓰지 않는다.
// dialogue.js가 Face.build·Face.set·Face.think를, 첫 화면(home.js)·리포트(feedback.js)가 Face.mount·Face.portrait를 부른다.

const Face = (() => {
  // 교감도 → 몸 색(밝은 쪽, 어두운 쪽). 색상은 빨강(0°)에서 초록(125°)까지 점수에 비례
  function tint(g) {
    const h = Math.round(125 * Math.max(0, Math.min(100, g ?? 50)) / 100);
    return [`hsl(${h} 88% 64%)`, `hsl(${h} 78% 46%)`];
  }
  const EYES = ["round", "dot", "tall", "sleepy"], BROWS = ["thick", "thin", "short"];
  // 표정. 눈썹: 안쪽(bi)·바깥쪽(bo) 높이(음수가 위). 눈: open·half·narrow·happy, 눈동자 시선(dx, dy). 입: 양 끝(me, 양수가 위로)·가운데(mc, 양수가 아래로 = 웃음)·폭(mw)
  const EXPR = {
    guarded:  { bi: 3, bo: 0, eye: "narrow", dx: 6, dy: 0, me: 0, mc: 0, mw: 7, blush: 0, cue: "눈을 옆으로 돌리고 말을 아낀다" },
    hesitant: { bi: -7, bo: 2, eye: "open", dx: -2, dy: 4, me: -2, mc: -2, mw: 7, blush: 0, cue: "머뭇거리며 시선을 내린다" },
    engaged:  { bi: 0, bo: 0, eye: "open", dx: 0, dy: 0, me: 1, mc: 3, mw: 8, blush: 0, cue: "이야기를 들으며 고개를 든다" },
    open:     { bi: -3, bo: -4, eye: "happy", dx: 0, dy: 0, me: 4, mc: 8, mw: 12, blush: .55, cue: "표정이 한결 편해졌다" },
    deep:     { bi: -6, bo: 1, eye: "half", dx: 0, dy: 2, me: 2, mc: 4, mw: 9, blush: .4, cue: "속마음을 꺼내며 눈가가 촉촉하다" },
    closed:   { bi: 7, bo: -3, eye: "narrow", dx: -7, dy: 1, me: -3, mc: -5, mw: 9, blush: 0, cue: "입을 꾹 다물고 고개를 돌린다" },
  };
  const LOW = new Set(["depression", "bipolar_dep"]);
  const EY = 118;                                     // 눈 높이(얼굴 그림 좌표)
  let cur = { look: {}, name: "", key: "", kind: {} };

  const hash = (s) => { let n = 7; for (const c of s || "") n = (n * 131 + c.codePointAt(0)) % 999983; return n; };

  // 이 내담자의 얼굴 생김새(회기 내내 같다)
  function kindOf(look, name) {
    const h = hash(name), age = look.age_band || "young_adult", old = age === "middle" || age === "senior";
    return {
      age,
      eye: EYES[h % EYES.length],
      brow: age === "senior" ? "bushy" : age === "middle" ? "thick" : BROWS[Math.floor(h / 7) % BROWS.length],
      big: age === "teen" ? 1.15 : age === "senior" ? .9 : 1,        // 눈 크기
      glasses: old && Math.floor(h / 11) % 2 === 0,
      sprout: age === "teen",
      curl: age === "young_adult",
      gray: age === "senior",                                          // 흰 머리 몇 가닥 + 이마 주름
      freckles: age === "teen" ? Math.floor(h / 13) % 2 === 0 : age === "young_adult" && Math.floor(h / 13) % 3 === 0,
      lashes: look.gender === "F",
      gap: 22 + (h % 3) * 3,          // 두 눈 사이(얼굴마다 조금씩)
    };
  }
  const EYE_SIZE = { round: [13, 15], dot: [6, 7.5], tall: [10, 17], sleepy: [13, 13] };
  const size = (k) => EYE_SIZE[k.eye].map((v) => v * (k.big || 1));

  // 눈의 위·아래 곡선 조절점(표정마다)
  function lids(k, e) {
    const ry = size(k)[1];
    let t = -1.35 * ry, b = 1.35 * ry;
    if (e.eye === "half") t = -.5 * ry;
    if (e.eye === "narrow") { t = -.55 * ry; b = .8 * ry; }
    if (e.eye === "happy") { t = -1.25 * ry; b = -.55 * ry; }        // 웃는 눈(∩)
    if (k.eye === "sleepy" && e.eye === "open") t = -.75 * ry;       // 졸린 눈은 늘 눈꺼풀이 조금 내려와 있다
    return [t, b];
  }
  function eyePath(x, y, k, e) {
    const rx = size(k)[0], [t, b] = lids(k, e);
    return `M${x - rx} ${y} C${x - rx} ${y + t} ${x + rx} ${y + t} ${x + rx} ${y} C${x + rx} ${y + b} ${x - rx} ${y + b} ${x - rx} ${y} Z`;
  }
  // 속눈썹 세 가닥: 윗눈꺼풀 바깥쪽에 붙어 눈을 뜨고 감는 대로 따라 움직인다
  function lashPath(x, side, k, e) {
    const rx = size(k)[0], t = lids(k, e)[0], n = Math.max(5, rx * .5);
    return [.62, .8, .95].map((u, i) => {
      const s = side > 0 ? u : 1 - u;                                  // 곡선 위 자리(바깥쪽 끝 가까이)
      const px = (x - rx) * ((1 - s) ** 3 + 3 * (1 - s) ** 2 * s) + (x + rx) * (3 * (1 - s) * s * s + s ** 3);
      const py = EY + 3 * t * s * (1 - s);                             // 윗눈꺼풀 곡선 위의 높이
      const len = n + i;
      return `M${px.toFixed(1)} ${py.toFixed(1)} l${(side * len * (.35 + i * .3)).toFixed(1)} ${(-len * (1 - i * .25)).toFixed(1)}`;
    }).join(" ");
  }
  function browPath(side, x, y, k, e) {
    const len = k.brow === "short" ? 9 : 15, inner = x - side * (len - 4), outer = x + side * (len + 2);
    const yi = y + e.bi, yo = y + e.bo, arch = k.brow === "thin" ? -4 : -1.5;
    return `M${outer} ${yo} Q${(inner + outer) / 2} ${(yi + yo) / 2 + arch} ${inner} ${yi}`;
  }
  const mouthPath = (e) => `M${120 - e.mw} ${150 - e.me} C${120 - e.mw / 2} ${150 + e.mc} ${120 + e.mw / 2} ${150 + e.mc} ${120 + e.mw} ${150 - e.me}`;

  function svg(k, tag) {      // tag: 그림마다 다른 그라데이션 id(숨긴 작은 그림의 id를 큰 그림이 가리키면 몸이 안 그려진다)
    const [c1, c2] = tint(k.gauge), [rx, ry] = size(k), L = 120 - k.gap, R = 120 + k.gap, BY = EY - ry - 12;
    const bw = { thick: 7, thin: 3, short: 6, bushy: 9 }[k.brow], bc = k.brow === "bushy" ? "#8b857f" : "#1d1a1a";
    const eye = (x) => `<g class="eye" data-x="${x}"><path class="sclera ${k.eye === "dot" ? "dark" : ""}"/>
        ${k.eye === "dot" ? "" : `<g class="pupil"><circle cx="${x}" cy="${EY + 2}" r="${(Math.min(rx, ry) * .62).toFixed(1)}"/><circle class="glint" cx="${x - 3}" cy="${EY - 2}" r="2.2"/></g>`}
        ${k.lashes ? `<path class="lash"/>` : ""}</g>`;
    const gr = ry + 6;
    // round: 프로필 사진처럼 작은 자리에서는 바닥이 잘린 반구 대신 동그란 공 모양 전체를 그린다(11/27 사용자: "아래쪽이 잘려 있음")
    return `<svg class="face-svg${k.round ? " round" : ""}" viewBox="${k.round ? "-10 -18 260 260" : "0 0 240 205"}" aria-hidden="true" data-eye="${k.eye}">
      <defs><radialGradient id="g-${tag}" cx=".35" cy=".3" r=".85"><stop class="c1" offset=".45" stop-color="${c1}"/><stop class="c2" offset="1" stop-color="${c2}"/></radialGradient></defs>
      ${k.round ? "" : `<ellipse class="ground" cx="120" cy="199" rx="84" ry="6"/>`}
      <g class="body">
        ${k.sprout ? `<path class="sprout" d="M120 16 C118 4 112 -2 104 -4 C106 4 112 10 120 12 C122 2 130 -4 138 -4 C136 6 128 12 120 16 Z"/>` : ""}
        ${k.curl ? `<path class="hair" d="M118 16 C112 4 122 -6 131 -1 C138 3 134 12 127 10 C123 9 124 4 128 4"/>` : ""}
        ${k.gray ? `<path class="hair gray" d="M106 18 C104 8 110 3 115 6 M117 15 C117 4 124 0 128 5 M128 17 C131 8 138 6 141 11"/>` : ""}
        ${k.round ? `<circle cx="120" cy="120" r="106" fill="url(#g-${tag})"/>` : `<path d="M48 198 A106 106 0 1 1 192 198 Z" fill="url(#g-${tag})"/>`}
        <ellipse class="shine" cx="78" cy="58" rx="15" ry="9" transform="rotate(-35 78 58)"/>
        <g class="feat" transform="translate(120 128) scale(1.4) translate(-120 -128)">
        ${k.gray ? `<path class="wrinkle" d="M106 ${BY - 13} Q120 ${BY - 17} 134 ${BY - 13} M110 ${BY - 8} Q120 ${BY - 11} 130 ${BY - 8}"/>` : ""}
        <g class="cheeks"><ellipse cx="${L - 14}" cy="${EY + 24}" rx="11" ry="6"/><ellipse cx="${R + 14}" cy="${EY + 24}" rx="11" ry="6"/></g>
        ${k.freckles ? `<g class="freckles"><circle cx="${L - 16}" cy="${EY + 20}" r="1.6"/><circle cx="${L - 10}" cy="${EY + 25}" r="1.6"/><circle cx="${R + 10}" cy="${EY + 25}" r="1.6"/><circle cx="${R + 16}" cy="${EY + 20}" r="1.6"/></g>` : ""}
        ${eye(L)}${eye(R)}
        <path class="tear" d="M${R + 6} ${EY + 14} C${R + 2} ${EY + 22} ${R + 3} ${EY + 27} ${R + 7} ${EY + 27} C${R + 11} ${EY + 27} ${R + 12} ${EY + 22} ${R + 6} ${EY + 14} Z"/>
        <path class="sweat" d="M${R + 30} ${BY - 4} C${R + 26} ${BY + 4} ${R + 27} ${BY + 9} ${R + 31} ${BY + 9} C${R + 35} ${BY + 9} ${R + 36} ${BY + 4} ${R + 30} ${BY - 4} Z"/>
        ${k.glasses ? `<g class="glasses"><circle cx="${L}" cy="${EY}" r="${gr}"/><circle cx="${R}" cy="${EY}" r="${gr}"/><path d="M${L + gr} ${EY} L${R - gr} ${EY}"/></g>` : ""}
        <g class="brows" stroke="${bc}" stroke-width="${bw}" data-l="${L}" data-r="${R}" data-y="${BY}"><path class="brow-l"/><path class="brow-r"/></g>
        <path class="mouth"/>
        </g>
      </g></svg>`;
  }

  // 표정을 그린다. root가 document면 대화 화면의 살아 있는 그림만, 아니면 그 상자 안의 그림
  function paint(e, k = cur.kind, root = document) {
    root.querySelectorAll(root === document ? ".face-svg[data-live]" : ".face-svg").forEach((s) => {
      const d = (el, p) => { if (el) el.style.d = `path("${p}")`; };
      const b = s.querySelector(".brows"), L = +b.dataset.l, R = +b.dataset.r, BY = +b.dataset.y;
      d(s.querySelector(".brow-l"), browPath(-1, L, BY, k, e)); d(s.querySelector(".brow-r"), browPath(1, R, BY, k, e));
      s.querySelectorAll(".eye").forEach((g) => {
        const x = +g.dataset.x;
        d(g.querySelector(".sclera"), eyePath(x, EY, k, e));
        d(g.querySelector(".lash"), lashPath(x, x > 120 ? 1 : -1, k, e));
        g.classList.toggle("happy", e.eye === "happy");
        const p = g.querySelector(".pupil");
        if (p) p.style.transform = `translate(${e.dx}px, ${e.dy + (e.eye === "half" || e.eye === "narrow" ? 2 : 0)}px)`;
      });
      d(s.querySelector(".mouth"), mouthPath(e));
      s.querySelector(".cheeks").style.opacity = e.blush;
      s.querySelector(".tear").style.opacity = e.tear ? 1 : 0;
      s.querySelector(".sweat").style.opacity = e.sweat ? 1 : 0;
    });
  }
  function expr(key, look = cur.look) {
    const e = { ...(EXPR[key] || EXPR.engaged) }, st = (look || {}).state;
    if (LOW.has(st) && key !== "closed") {          // 우울: 웃음이 작고 눈이 조금 처진다
      e.mc = e.mc > 0 ? e.mc * .5 : e.mc; e.me = Math.min(e.me, 1);
      if (e.eye === "open") e.eye = "half";
      if (e.eye === "happy" && key === "open") e.eye = "half";
    }
    if (st === "anxiety" && key !== "closed") { e.bi -= 3; e.sweat = key === "guarded" || key === "hesitant"; }
    e.tear = key === "deep" && (LOW.has(st) || st === "anxiety");
    return e;
  }
  const recolor = (root, g) => {
    const [c1, c2] = tint(g), sel = root === document ? ".face-svg[data-live] " : ".face-svg ";
    root.querySelectorAll(sel + "stop.c1").forEach((s) => s.style.stopColor = c1);
    root.querySelectorAll(sel + "stop.c2").forEach((s) => s.style.stopColor = c2);
  };
  const bounce = (box, jolt) => {
    if (!jolt || !moving()) return;
    box.classList.remove("nod", "flinch"); void box.offsetWidth; box.classList.add(jolt > 0 ? "nod" : "flinch");
  };
  // 교감도(0~100) → 표정 단계(lab/rules/lamp.py 단계 경계 33·50·67·83)
  const stageOf = (g) => (g >= 83 ? "deep" : g >= 67 ? "open" : g >= 50 ? "engaged" : g >= 33 ? "hesitant" : "guarded");

  function caption(key) {
    const cue = (EXPR[key] || EXPR.engaged).cue;
    $("#face-cue").textContent = cue;
    $("#face").setAttribute("aria-label", `${cur.name}: ${cue}`);
  }
  // 회기 시작: 모습을 그리고 첫 표정을 정한다
  function build(look, name) {
    cur = { look: look || {}, name, key: "", gauge: (look || {}).gauge, kind: { ...kindOf(look || {}, name), gauge: (look || {}).gauge } };
    $("#face-art").innerHTML = svg(cur.kind, "big"); $("#chat-av").innerHTML = svg({ ...cur.kind, round: true }, "mini");
    $("#chat-av").querySelectorAll(".face-svg").forEach((s) => s.dataset.live = "1"); $("#face-art .face-svg").dataset.live = "1";
    $("#face-name").textContent = name; think(false);
    set((look && look.stage) || "guarded", false);
  }
  // 전등 상태가 올 때마다(stage, closed, 교감도 gauge). jolt: +1 교감도가 오름(통통 끄덕), -1 내려감(움찔)
  function set(stage, closed, jolt = 0, gauge = null) {
    if (gauge != null) { cur.gauge = gauge; recolor(document, gauge); }
    const key = closed ? "closed" : (EXPR[stage] ? stage : "engaged");
    if (key !== cur.key) { cur.key = key; paint(expr(key)); caption(key); }
    bounce($("#face"), jolt);
  }
  function think(on) { $("#face").classList.toggle("thinking", !!on); $("#face-think").classList.toggle("hidden", !on); }

  // 대화 화면 밖의 얼굴 하나(첫 화면 예시·내담자 카드·리포트). update(교감도, 단계?, jolt?)로 색과 표정을 바꾼다
  let seq = 0;
  function mount(box, look, name, gauge = 50, tag = "m" + (++seq), stage = null) {
    look = look || {};
    const k = { ...kindOf(look, name), gauge, round: box.matches(".face-av, .face-card") };
    box.innerHTML = svg(k, tag);
    let key = "";
    const api = {
      update(g, stage = null, jolt = 0) {
        recolor(box, g);
        const nk = stage || stageOf(g);
        if (nk !== key) { key = nk; paint(expr(nk, look), k, box); }
        bounce(box, jolt);
      },
      think(on) { box.classList.toggle("thinking", !!on); },
    };
    api.update(gauge, stage);
    return api;
  }
  // 채팅 말풍선 옆 프로필: 그 말을 할 때의 얼굴(색·표정)을 그대로 남긴다. 위로 올려 보면 표정이 어떻게 바뀌어 왔는지 보인다
  function chip(box) { return mount(box, cur.look, cur.name, cur.gauge ?? 50, undefined, cur.key || null); }
  // 리포트 머리의 얼굴: 회기가 끝났을 때의 마음 열림(0~100)으로 표정을 정한다
  function portrait(box, look, name, gauge) { return mount(box, look, name, gauge, "rep"); }
  return { build, set, think, mount, chip, portrait, tint, stageOf };
})();
