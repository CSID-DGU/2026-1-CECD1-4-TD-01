"""실제 상담 회기가 몇 단계로 흐르는지 데이터로 고른다(AI허브 16) → docs/research/16_회기흐름_6단계.md.
외부 API를 쓰지 않고, 원문 발화는 옮기지 않는다(비율·개수만).

모델: 회기는 단계 1→2→…→S를 차례로 지나고(되돌아가지 않음), 넘어가는 자리는 회기마다 다르다.
  한 단계 안에서는 상담사의 말하기 방식 M가지가 오간다(방식의 모습은 모든 단계가 같고, 섞이는 비율과 이어지는 방식이 단계마다 다르다).
  상담사 말 하나를 질문 종류 3칸 + 기법 라벨 5묶음 + 낱말 단서 6칸으로 적은 은닉 마르코프 모형이다.
고르는 법: 내담자를 4묶음으로 나눠(같은 사람이 양쪽에 들어가지 않게) 세 묶음으로 맞추고 남은 묶음의 회기를 얼마나 잘 맞히나를 본다.
  단계를 하나 늘린 이득이 내담자별 표준오차의 2배를 넘는 마지막 단계 수를 쓴다.

실행: .venv/Scripts/python -P -E tools/session_flow_model.py --cv [--modes 5]   교차검증(묶음·단계마다 저장, 멈춰도 이어서)
      .venv/Scripts/python -P -E tools/session_flow_model.py [--stages 6]       고른 단계의 모습을 뽑아 문서로
"""
from __future__ import annotations

import argparse
import collections
import json
import random
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import analyze_session_flow as f  # noqa: E402

CACHE = ROOT / "data" / "flow_model"
OUT_DOC = ROOT / "docs" / "research" / "16_회기흐름_6단계.md"
FOLDS, SMAX, NB, MIN_LEFT = 4, 8, 40, 30
KINDS = ["열린 질문", "닫힌 질문", "질문 없는 말"]
GROUPS = list(f.COUNSELOR_GROUP)
CUE = {
    "지난 일 확인": r"지난\s*(주|번|시간|회기)|한\s*주|일주일|그동안|잘\s*지내",
    "예전 일": r"어릴|어렸|예전|옛날|과거|학창|초등|중학|자라",
    "감정 묻기·짚기": r"기분|마음|느낌|감정|느끼|느껴",
    "생각": r"생각|믿음|의미",
    "해 보기·과제": r"해\s*보(시|면|는|자|기|셔)|연습|과제|숙제|시도|계획|실천",
    "마무리": r"오늘\s*(상담|이야기|얘기|여기)|마무리|정리를?\s*해|다음\s*(시간|주|회기|번)|수고|고생하|마치",
}
CUE = {k: re.compile(v) for k, v in CUE.items()}
TEST = re.compile(r"전혀\s*(없|아니)|거의\s*매일|몇\s*점|문항|검사지|체크|설문|점수")
NAMES = KINDS + GROUPS + list(CUE)
CLIENT = ["어절", "새 이야기", "깊은 새 이야기"] + list(f.DEPTH) + ["변화"]
LABELS = ["시작", "탐색", "되짚기", "마음 탐색", "함께 찾기", "정리"]
P = len(NAMES)


def load(root: Path) -> list[dict]:
    docs, alc, _ = f.b.read_all(root)
    out = []
    for d in docs.values():
        if not f.b.domain(d, alc):
            continue
        ts = f.turns_of(d)
        if sum(x["who"] == "C" and not x["bc"] for x in ts) < f.MIN_TURNS:
            continue
        X, C, T, seen = [], [], [], set()
        for x in ts:
            if x["bc"]:
                continue
            if x["who"] == "C":
                grp = {f.GROUP_OF[k] for k in x["lab"]}
                X.append([x["kind"] == k for k in KINDS] + [g in grp for g in GROUPS] + [bool(r.search(x["text"])) for r in CUE.values()])
                C.append([0.0] * len(CLIENT))
                T.append(bool(TEST.search(x["text"])))
            elif C:
                dl = x["lab"] - f.CHANGE
                fresh, c = dl - seen, C[-1]
                seen |= dl
                c[0] += len(x["text"].split())
                c[1] = c[1] or float(bool(fresh))
                c[2] = c[2] or float(any(f.DEPTH_OF[k] in ("과거·가족", "자기 믿음") for k in fresh))
                for j, k in enumerate(f.DEPTH):
                    c[3 + j] = c[3 + j] or float(any(f.DEPTH_OF[y] == k for y in dl))
                c[-1] = c[-1] or float(bool(x["lab"] & f.CHANGE))
        # 검사 문항에 답하는 구간(앞뒤 5번 가운데 검사 낱말이 40% 넘음)은 상담 흐름이 아니라 뺀다
        keep = [i for i in range(len(T)) if np.mean(T[max(0, i - 5):i + 6]) < .4]
        if len(keep) >= MIN_LEFT:
            out.append({"id": d["id"], "first": f.b.session_no(d["filename"]) == 1, "X": np.array(X, np.uint8)[keep],
                        "C": np.array(C, np.float32)[keep], "p": (np.arange(len(keep)) + .5) / len(keep)})
    return out


# ── 은닉 마르코프 모형 ─────────────────────────────────────────────

def emis(X, th):
    cat = np.log(np.clip(th[:, :3], 1e-6, 1))
    q = np.clip(th[:, 3:], 1e-5, 1 - 1e-5)
    w, c = np.log(q) - np.log(1 - q), np.log(1 - q).sum(1)
    return X @ np.concatenate([cat, w], 1).T.astype(np.float32) + c.astype(np.float32)


def fb(X, M, th, A, pi, end):
    B = emis(X, th)
    n, T, K = B.shape
    mx = B.max(2, keepdims=True)
    E = np.exp(B - mx).astype(np.float32)
    al, c = np.zeros((n, T, K), np.float32), np.ones((n, T))
    a = pi * E[:, 0]
    s = a.sum(1)
    al[:, 0], c[:, 0] = a / s[:, None], s
    for t in range(1, T):
        a, m = (al[:, t - 1] @ A) * E[:, t], M[:, t]
        s = a.sum(1)
        al[:, t] = np.where(m[:, None], a / np.where(s > 0, s, 1)[:, None], al[:, t - 1])
        c[:, t] = np.where(m, s, 1)
    fin = (al[:, -1] * end).sum(1) + 1e-30
    ll = (np.log(c) * M).sum(1) + (mx[..., 0] * M).sum(1) + np.log(fin)
    be = np.ones((n, T, K), np.float32) * (end / fin[:, None]).astype(np.float32)[:, None, :]
    xi = np.zeros((K, K))
    for t in range(T - 2, -1, -1):
        m = M[:, t + 1]
        eb = E[:, t + 1] * be[:, t + 1]
        be[:, t] = np.where(m[:, None], (eb @ A.T) / c[:, t + 1][:, None], be[:, t])
        xi += A * (al[m, t].T @ (eb[m] / c[m, t + 1][:, None]))
    g = al * be
    return ll, g / g.sum(2, keepdims=True), xi


def run(ss, th, A, pi, end, keep=False):
    """짧은 회기부터 40묶음씩(메모리). 로그우도, 충분통계, 회기별 상태 확률."""
    ll, num, den, xi, p0, gs = np.zeros(len(ss)), 0, 0, 0, 0, [None] * len(ss)
    o = sorted(range(len(ss)), key=lambda i: len(ss[i]["X"]))
    for ix in (o[int(i * len(o) / 40):int((i + 1) * len(o) / 40)] for i in range(40)):
        if not ix:
            continue
        T = max(len(ss[i]["X"]) for i in ix)
        X, M = np.zeros((len(ix), T, P), np.float32), np.zeros((len(ix), T), bool)
        for j, i in enumerate(ix):
            n = len(ss[i]["X"])
            X[j, :n], M[j, :n] = ss[i]["X"], True
        ll[ix], g, x = fb(X, M, th, A, pi, end)
        W = g * M[..., None]
        num, den, xi, p0 = num + np.einsum("ntk,ntp->kp", W, X), den + W.sum((0, 1)), xi + x, p0 + g[:, 0].sum(0)
        if keep:
            for j, i in enumerate(ix):
                gs[i] = g[j, :len(ss[i]["X"])].astype(np.float32)
    return ll, num, den, xi, p0, gs


def base_rate(ss):
    return sum(s["X"].sum(0) for s in ss) / sum(len(s["X"]) for s in ss)


def fixed_cut(ss, K):
    """고정 비율 경계: 회기를 40칸으로 나눠 우도를 가장 크게 하는 K구간."""
    num, den = np.zeros((NB, P)), np.zeros(NB)
    for s in ss:
        bi = np.minimum(NB - 1, (s["p"] * NB).astype(int))
        np.add.at(num, bi, s["X"])
        np.add.at(den, bi, 1)
    cn, cd = np.vstack([np.zeros(P), num.cumsum(0)]), np.concatenate([[0], den.cumsum()])

    def seg(i, j):
        n, d = cn[j] - cn[i], cd[j] - cd[i]
        q = np.clip(n / d, 1e-6, 1 - 1e-6)
        return (n[:3] * np.log(q[:3])).sum() + (n[3:] * np.log(q[3:]) + (d - n[3:]) * np.log(1 - q[3:])).sum()
    best = {(0, 0): (0.0, [])}
    for k in range(1, K + 1):
        for j in range(k, NB + 1):
            o = [(best[k - 1, i][0] + seg(i, j), best[k - 1, i][1] + [j]) for i in range(k - 1, j) if (k - 1, i) in best]
            if o:
                best[k, j] = max(o, key=lambda z: z[0])
    ed = [0] + best[K, NB][1]
    return ed, num, den


def update(num, den, base):
    return (num + 20 * base) / (den[:, None] + 20)


def fit_modes(ss, M, it=40):
    """말하기 방식 M가지(자유롭게 오감). 단계 모형의 출발점."""
    base = base_rate(ss)
    ed, num, den = fixed_cut(ss, M)
    th = np.array([(num[a:b].sum(0) + 20 * base) / (den[a:b].sum() + 20) for a, b in zip(ed, ed[1:])])
    L, A, pi, end, prev = den.sum() / len(ss), np.zeros((M, M)), np.array([1 / 5 ** k for k in range(M)]), np.ones(M), -1e18
    pi /= pi.sum()
    for k in range(M):
        w = np.array([4.0 ** -(abs(j - k) - 1 + (j < k)) if j != k else 0 for j in range(M)])
        A[k] = w / w.sum() / max(2, (ed[k + 1] - ed[k]) / NB * L)
        A[k, k] = 1 - A[k].sum()
    for _ in range(it):
        ll, num, den, xi, p, _ = run(ss, th, A, pi, end)
        th = update(num, den, base)
        A = (xi + .01) / (xi + .01).sum(1, keepdims=True)
        pi = p / len(ss) + 1e-4
        pi /= pi.sum()
        if ll.sum() - prev < 2e-6 * abs(ll.sum()):
            break
        prev = ll.sum()
    return th, A, pi


def fit(ss, S, M, modes, it=40):
    """단계 S(앞으로만, 모두 지남) × 방식 M(오감, 모습은 공유)."""
    base, (th, A0, p0), K = base_rate(ss), modes, S * M
    mask = np.zeros((K, K), bool)
    for s in range(S):
        mask[s * M:(s + 1) * M, s * M:min(S, s + 2) * M] = True
    ed = [e / NB for e in fixed_cut(ss, S)[0]]
    gs, occ = run(ss, th, A0, p0, np.ones(M), keep=True)[5], np.ones((S, M))
    for s, g in zip(ss, gs):
        st = np.clip(np.searchsorted(ed[1:-1], s["p"], side="right"), 0, S - 1)
        for k in range(S):
            occ[k] += g[st == k].sum(0)
    occ /= occ.sum(1, keepdims=True)
    L, A, pi, end, prev = sum(len(s["X"]) for s in ss) / len(ss), np.zeros((K, K)), np.zeros(K), np.zeros(K), -1e18
    end[(S - 1) * M:] = 1
    for s in range(S):
        q = 1 / max(2, (ed[s + 1] - ed[s]) * L) if s < S - 1 else 0
        tr = A0 * (occ[s] / occ.mean(0))
        A[s * M:(s + 1) * M, s * M:(s + 1) * M] = (1 - q) * tr / tr.sum(1, keepdims=True)
        if s < S - 1:
            A[s * M:(s + 1) * M, (s + 1) * M:(s + 2) * M] = q * occ[s + 1]
    pi[:M] = occ[0] / occ[0].sum()
    for _ in range(it):
        ll, num, den, xi, p, _ = run(ss, np.tile(th, (S, 1)), A, pi, end)
        th = update(num.reshape(S, M, -1).sum(0), den.reshape(S, M).sum(0), base)
        xi = (xi + .05) * mask
        A = xi / xi.sum(1, keepdims=True)
        pi = np.where(np.arange(K) < M, p / len(ss) + 1e-4, 0)
        pi /= pi.sum()
        if ll.sum() - prev < 2e-6 * abs(ll.sum()):
            break
        prev = ll.sum()
    return np.tile(th, (S, 1)), A, pi, end


# ── 교차검증 ─────────────────────────────────────────────────────

def cv(ss, M):
    CACHE.mkdir(parents=True, exist_ok=True)
    ids = sorted({s["id"] for s in ss})
    random.Random(0).shuffle(ids)
    for fo in range(FOLDS):
        out, modes = set(ids[fo::FOLDS]), None
        tr, te = [s for s in ss if s["id"] not in out], [s for s in ss if s["id"] in out]
        base = base_rate(tr)
        b0 = [emis(s["X"][None].astype(np.float32), base[None])[0, :, 0].sum() for s in te]
        for S in range(1, SMAX + 1):
            fn = CACHE / f"cv_M{M}_f{fo}_S{S}.json"
            if fn.exists():
                continue
            modes = modes or fit_modes(tr, M)
            m = fit(tr, S, M, modes)
            l1 = run(te, *m)[0]
            l2 = run([dict(s, X=s["X"][::-1]) for s in te], *m)[0]      # 거꾸로 돌린 회기: 순서가 정말 있는지
            a = collections.defaultdict(lambda: [0.0, 0.0, 0])
            for s, x, y, z in zip(te, l1, l2, b0):
                r = a[s["id"]]
                r[0], r[1], r[2] = r[0] + float(x - z), r[1] + float(x - y), r[2] + len(s["X"])
            fn.write_text(json.dumps([a[k] for k in sorted(a)]), encoding="utf-8")
            print(f"묶음 {fo} 단계 {S}", flush=True)


def cv_table(M):
    rows, prev = [], None
    for S in range(1, SMAX + 1):
        v = []
        for fo in range(FOLDS):
            fn = CACHE / f"cv_M{M}_f{fo}_S{S}.json"
            if not fn.exists():
                return rows
            v += json.loads(fn.read_text(encoding="utf-8"))
        g, d = (np.array([1000 * x[j] / x[2] for x in v]) for j in (0, 1))
        r = {"S": S, "gain": g.mean(), "dir": d.mean(), "n": len(g)}
        if prev is not None:
            x = g - prev
            r |= {"up": x.mean(), "se": x.std(ddof=1) / len(x) ** .5, "better": 100 * (x > 0).mean()}
        rows.append(r)
        prev = g
    return rows


def pick(rows):
    """이득이 표준오차의 2배를 넘는 마지막 단계 수(처음 못 넘는 곳에서 멈춘다)."""
    for a, b in zip(rows, rows[1:]):
        if b["up"] <= 2 * b["se"]:
            return a["S"]
    return rows[-1]["S"] if rows else 6


# ── 고른 단계의 모습 ────────────────────────────────────────────────

def describe(ss, S, M):
    th, A, pi, end = fit(ss, S, M, fit_modes(ss, M, 60), 60)
    ll, *_, gs = run(ss, th, A, pi, end, keep=True)
    n = sum(len(s["X"]) for s in ss)
    F, C, W, occ = np.zeros((S, P)), np.zeros((S, len(CLIENT))), np.zeros(S), np.zeros((S, M))
    start, first, later = ([[] for _ in range(S)] for _ in range(3))
    for s, g in zip(ss, gs):
        g3 = g.reshape(len(g), S, M)
        gk = g3.sum(2)
        F, C, W, occ = F + gk.T @ s["X"].astype(np.float32), C + gk.T @ s["C"], W + gk.sum(0), occ + g3.sum(0)
        z = np.zeros(len(g), int)
        for k in range(1, S):
            z[gk[:, k:].sum(1) > .5] = k
        z = np.maximum.accumulate(z)
        for k in range(S):
            i = np.where(z >= k)[0]
            start[k].append(i[0] / len(z) if len(i) else 1.0)
            (first if s["first"] else later)[k].append(float((z == k).mean()))
    return {"ll": float(ll.sum()), "n": n, "sessions": len(ss), "clients": len({s["id"] for s in ss}),
            "share": W / n, "F": F / W[:, None], "base": F.sum(0) / n, "C": C / W[:, None], "Ctot": C.sum(0),
            "Cshare": C / C.sum(0), "start": [np.percentile(v, [25, 50, 75]) for v in start],
            "first": [np.median(v) for v in first], "later": [np.median(v) for v in later],
            "modes": th[:M], "occ": occ / occ.sum(1, keepdims=True), "mshare": occ.sum(0) / n}


def render(r, rows, rows4, fixed, M):
    S = len(r["share"])
    lab = LABELS if S == len(LABELS) else [f"{k + 1}" for k in range(S)]
    pc = lambda v, d=1: f"{100 * float(v):.{d}f}"  # noqa: E731
    med = [x[1] for x in r["start"]] + [1.0]
    L = ["# 실제 상담 회기는 몇 단계로 흐르나 (6단계)", "",
         "`tools/session_flow_model.py`가 만든다. AI허브 '16. 심리상담 데이터' 개방데이터의 상담사 말과 라벨을 센 값이다. 원문은 옮기지 않는다.",
         f"쓴 회기 {r['sessions']:,}개, 내담자 {r['clients']}명, 맞장구와 검사 문항 구간을 뺀 상담사 말 {r['n']:,}번.", "",
         "## 1. 왜 다시 나눴나", "",
         "처음에는 기승전결에 맞춰 네 토막으로 정하고 경계만 계산했다(`14_회기흐름_분석.md`: 5·45·90%). 토막 수를 우리가 고른 것이고, "
         "모든 회기를 같은 %에서 자르는 방식이라 잘 맞지 않았다. 그래서 단계 수와 넘어가는 자리를 데이터가 정하게 했다.", "",
         "- 회기는 단계를 차례로 지난다(되돌아가지 않음). 넘어가는 자리는 회기마다 다르다.",
         f"- 한 단계 안에서는 말하기 방식 {M}가지가 오간다.",
         "- 내담자를 4묶음으로 나눠, 세 묶음으로 맞춘 모형이 처음 보는 묶음의 회기를 얼마나 잘 맞히는지 본다(같은 내담자가 양쪽에 들어가지 않음).",
         "- 단계를 하나 늘린 이득이 표준오차의 2배를 넘는 마지막 수를 고른다.", "", "## 2. 몇 단계가 가장 잘 맞나", "",
         "점수 = 처음 보는 회기에서 상담사 말 1번을 맞히는 로그우도가 '흐름 없음'보다 얼마나 큰가(×1000, 내담자 평균). "
         "순서 = 같은 회기를 거꾸로 돌렸을 때보다 얼마나 더 잘 맞나(클수록 순서가 뚜렷함).", "",
         "| 단계 수 | 점수 | 하나 늘린 이득 (표준오차) | 나아진 내담자 | 순서 |", "|---|---|---|---|---|"]
    for x in rows:
        up = f"{x['up']:+.2f} ({x['se']:.2f}){' *' if x['up'] > 2 * x['se'] else ''}" if "up" in x else "-"
        L.append(f"| {x['S']} | {x['gain']:.1f} | {up} | {str(round(x['better'])) + '%' if 'up' in x else '-'} | {x['dir']:.1f} |")
    L += ["", f"`*`는 이득이 표준오차의 2배를 넘는 자리다. **{pick(rows)}단계**까지 넘고 그다음은 못 넘는다. "
          "6단계의 이득은 표준오차의 2배를 조금 넘을 뿐이고(나아진 내담자 56%), 5단계까지가 큰 이득이다.",
          "", "단계를 건너뛸 수 있게 한 모형(5묶음)에서는 5단계 +2.36(0.41), 6단계 +1.05(0.36), 7단계 +1.23(0.32), 8단계 +0.58(0.34)로 "
          "7단계까지 넘는다. 앱의 회기는 단계를 건너뛰지 않으므로 모두 차례로 지나는 모형으로 골랐다."]
    if rows4:
        L += ["", "말하기 방식을 4가지로 줄이면: " + ", ".join(
            f"{x['S']}단계 {x['up']:+.2f}({x['se']:.2f})" for x in rows4 if "up" in x) + f" → 같은 기준으로 {pick(rows4)}단계다. 방식 5가지가 점수가 더 높아(6단계 {rows[5]['gain']:.1f} 대 {rows4[5]['gain']:.1f}) 그쪽의 결과를 쓴다."]
    L += ["", "모든 회기를 같은 %에서 자르면(같은 4묶음): " + ", ".join(f"{k}토막 {v:.1f}" for k, v in fixed.items()) + ". "
          f"위 점수가 훨씬 높은 까닭의 대부분은 말하기 방식이 오가는 것까지 본 덕분이고(1단계도 {rows[0]['gain']:.1f}), 단계가 더한 몫은 "
          f"{max(x['gain'] for x in rows if x['S'] == S) - rows[0]['gain']:.1f}다. 말하기 방식 없이 단계만 회기마다 다르게 넘긴 모형(5묶음)도 "
          "4단계 144.4, 6단계 182.3으로 같은 %에서 자르는 것보다 2.5배 넘게 잘 맞았다.", "", "## 3. 여섯 단계의 모습" if S == 6 else "## 3. 단계의 모습", "",
          "넘어간 자리는 회기마다 많이 다르다(가운데 절반이 넓다). 그래서 앱은 %나 턴 수로 자르지 않고 상담사 말로 넘긴다.", "",
          "| | " + " | ".join(lab) + " |", "|---|" + "---|" * S,
          "| 시작 자리(회기의 %, 가운데 값) | " + " | ".join(pc(x[1], 0) for x in r["start"]) + " |",
          "| 시작 자리의 가운데 절반 | " + " | ".join(f"{pc(x[0], 0)}~{pc(x[2], 0)}" for x in r["start"]) + " |",
          "| 20턴 회기로 줄이면(턴) | " + " | ".join(f"{20 * (b - a):.1f}" for a, b in zip(med, med[1:])) + " |",
          "| 상담사 말의 몫 % | " + " | ".join(pc(v) for v in r["share"]) + " |",
          "| 첫 회기에서 차지하는 % (가운데 값) | " + " | ".join(pc(v) for v in r["first"]) + " |",
          "| 2회기부터 | " + " | ".join(pc(v) for v in r["later"]) + " |", "",
          "상담사가 하는 일(말 가운데 %, 괄호는 전체 평균의 몇 배)", "", "| | " + " | ".join(lab) + " |", "|---|" + "---|" * S]
    for j, nm in enumerate(NAMES):
        L.append(f"| {nm} | " + " | ".join(f"{pc(r['F'][k, j])} ({r['F'][k, j] / r['base'][j]:.1f})" for k in range(S)) + " |")
    L += ["", "내담자(상담사 말 1번 뒤에)", "", "| | " + " | ".join(lab) + " |", "|---|" + "---|" * S,
          "| 말 길이(어절 평균) | " + " | ".join(f"{v:.1f}" for v in r["C"][:, 0]) + " |"]
    for j, nm in enumerate(CLIENT[1:], 1):
        L.append(f"| {nm} % | " + " | ".join(pc(v) for v in r["C"][:, j]) + " |")
    L += ["| 새 이야기 가운데 깊은 이야기 % | " + " | ".join(pc(a / b, 0) for a, b in zip(r["C"][:, 2], r["C"][:, 1])) + " |",
          "| 변화 말이 나온 몫 % | " + " | ".join(pc(v, 0) for v in r["Cshare"][:, -1]) + " |", "",
          "한 단계 안에서 오가는 말하기 방식(단계마다 섞이는 %)", "",
          "| 방식 | 전체 % | " + " | ".join(lab) + " |", "|---|---|" + "---|" * S]
    for m in range(M):
        t = r["modes"][m]
        top = [NAMES[j] for j in np.argsort(-t / r["base"])[:2]]
        kind = KINDS[int(np.argmax(t[:3] / r["base"][:3]))]
        L.append(f"| {kind} · {' · '.join(x for x in top if x != kind)} | {pc(r['mshare'][m], 0)} | " + " | ".join(pc(v, 0) for v in r["occ"][:, m]) + " |")
    L += ["", "## 4. 앱에 넣은 것 (`lab/rules/session_arc.py`, `lab/rules/hidden_items.py`, `config/constants/dialogue.yaml`)", "",
          "| 데이터 | 앱의 규칙 |", "|---|---|",
          "| 시작: 닫힌 질문과 지난 일 확인·구조화가 많다 | 상담사가 묻거나 되짚은 말 1/2/3번(저항 낮음/중간/높음)이면 탐색으로. 비밀은 나오지 않는다 |",
          "| 탐색: 질문과 반영이 섞이고 새 이야기가 가장 많다 | 겉 사정과 지금의 어려움(1~2층)이 하나씩 |",
          "| 되짚기: 반영이 2배 넘고 내담자 말이 가장 길다 | 이끈 말 3/4/5번 가운데 되짚은 말이 1/2/3번이면. 새 화제보다 꺼낸 이야기를 더 길게 잇는다 |",
          "| 마음 탐색: 감정·생각을 묻고 짚기가 늘고 깊은 이야기의 몫이 가장 크다 | 깊이 짚은 말 2/3/4번 + 2층 이야기 하나. 과거·핵심 믿음(3~4층)은 여기부터 |",
          "| 함께 찾기: 생각 다루기·정보·해 보기가 2배, 변화 말이 가장 많다 | 깊이 짚은 말 4/5/6번 + 상담사가 다르게 보기·해 볼 것을 꺼낸 말 1번. 바라는 마음과 망설임을 함께 말한다 |",
          "| 정리: 마무리 말이 늘고 질문이 가장 적고 새 이야기가 가장 적다 | 상담사가 마무리하면. 새 이야기를 꺼내지 않는다 |",
          "| 넘어가는 자리가 회기마다 다르다 | 턴 수나 %가 아니라 상담사 말이 넘긴다 |",
          "| 한 단계 안에서 묻기·되짚기·듣기가 오간다 | 내담자는 단계 안에서도 그 턴의 상담사 말에 맞춰 답한다. 같은 모양의 질문만 이어지면 되풀이로 본다 |", "",
          "## 5. 아는 한계", "",
          "- 넘어가는 데 필요한 횟수(1/2/3번 등)는 실제 회기(말 120번 안팎)를 20턴으로 줄인 [설계값]이다. 데이터가 정한 것은 단계 수·순서·각 단계의 모습이다.",
          "- 실제 상담의 '정리'는 회기 뒤쪽 4분의 1로 길고 듣는 말이 많다. 앱에서는 상담사가 마무리할 때만 정리로 본다.",
          "- 실제로는 단계를 건너뛰거나 짧게 지나는 회기가 많다(되짚기·함께 찾기의 가운데 값은 말 2번). 앱은 건너뛰지 않는다.",
          "- 단계 이름은 우리가 붙였다. 데이터가 준 것은 '어떤 말이 많아지는 구간인가'뿐이다.",
          "- 기법 라벨과 낱말 단서로 본 것이라, 말의 뜻이 달라지는 것은 잡지 못한다. 자살·자해 라벨은 쓰지 않았다.", ""]
    return "\n".join(L)


def fixed_scores(ss, ks=(4, 6, 8)):
    ids = sorted({s["id"] for s in ss})
    random.Random(0).shuffle(ids)
    res = {}
    for K in ks:
        a = collections.defaultdict(lambda: [0.0, 0])
        for fo in range(FOLDS):
            out = set(ids[fo::FOLDS])
            tr = [s for s in ss if s["id"] not in out]
            base = base_rate(tr)
            ed, num, den = fixed_cut(tr, K)
            th = np.array([(num[x:y].sum(0) + 20 * base) / (den[x:y].sum() + 20) for x, y in zip(ed, ed[1:])] + [base])
            for s in ss:
                if s["id"] in out:
                    B = emis(s["X"][None].astype(np.float32), th)[0]
                    k = np.searchsorted(ed[1:], np.minimum(NB - 1, (s["p"] * NB).astype(int)), side="right")
                    r = a[s["id"]]
                    r[0], r[1] = r[0] + float(B[np.arange(len(k)), k].sum() - B[:, -1].sum()), r[1] + len(k)
        res[K] = 1000 * float(np.mean([x / n for x, n in a.values()]))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT / "data" / "raw_counsel16"))
    ap.add_argument("--cv", action="store_true")
    ap.add_argument("--modes", type=int, default=5)
    ap.add_argument("--stages", type=int, default=0)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    ss = load(Path(a.root))
    print("회기", len(ss), "상담사 말", sum(len(s["X"]) for s in ss), flush=True)
    if a.cv:
        cv(ss, a.modes)
    rows = cv_table(a.modes)
    for x in rows:
        print({k: round(float(v), 2) for k, v in x.items()})
    S = a.stages or pick(rows)
    if a.cv:
        print("고른 단계 수", S)
        return
    r = describe(ss, S, a.modes)
    print("단계", S, "로그우도", round(r["ll"], 1))
    rows4 = cv_table(4)
    text = render(r, rows, rows4 if len(rows4) == SMAX else [], fixed_scores(ss), a.modes)
    if not a.dry:
        OUT_DOC.write_text(text, encoding="utf-8", newline="\n")
        print("저장:", OUT_DOC)


if __name__ == "__main__":
    main()
