"""심리상담 데이터(AI허브 16)에서 한 회기가 어떻게 흘러가는지(기승전결)를 센다 → docs/research/14_회기흐름_분석.md.
외부 API를 쓰지 않고, 원문 발화는 옮기지 않는다(비율·개수만).

보는 것
  1) 회기를 20등분한 자리마다 상담사가 무엇을 하는가(기법 라벨·질문·말 길이), 내담자가 무엇을 말하는가(라벨·길이)
  2) 상담사 말이 바뀌는 자리로 회기를 네 토막으로 나누기(구간 안 차이의 제곱합이 가장 작은 경계, 동적 계획법)
  3) 내담자가 새 이야기(그 회기에서 처음 나온 라벨)를 꺼내는 턴은 상담사의 어떤 말 다음인가, 몇 턴에 하나인가, 어떤 순서인가
  4) 상담사·내담자가 같은 것을 몇 번까지 이어서 하는가

실행: .venv/Scripts/python -P -E tools/analyze_session_flow.py [--root data/raw_counsel16] [--dry]
"""
from __future__ import annotations

import argparse
import collections
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import build_counsel_data as b  # noqa: E402
import speech_features as sf  # noqa: E402

OUT_DOC = ROOT / "docs" / "research" / "14_회기흐름_분석.md"
BINS = 20
MIN_TURNS = 40           # 상담사 말이 이보다 적은 회기는 뺀다(20등분하면 칸이 빈다)
COUNSELOR = ("상담사", "상담자")

# 내담자 라벨을 공개 깊이로 묶기(앱의 공개 층 1~4와 같은 뜻)
DEPTH = {
    "겉 사정": {"stressful_event", "lifestyle", "coping", "social_support", "social_resources", "underlying_physical_condition",
             "history_of_mental_illness", "daily_functioning", "self_management", "negative_consequences", "social_problems",
             "resource_investment", "opportunity", "social_norms"},
    "증상·감정": {"depressive_mood", "anxiety_mood", "irritability", "anhedonia", "fatigue", "sleep_disturbance", "weight_appetite",
              "impaired_cognition", "psychomotor_changes", "physical_symptoms", "concentration", "anxiety_control", "avoidance",
              "emotional_regulation", "craving", "loss_of_control", "perceived_loss_of_control", "withdrawal", "tolerance", "salience",
              "reward_sensitivity", "derealization", "lying", "accepting_attitude", "self_control"},
    "과거·가족": {"family_history", "trauma_experience"},
    "자기 믿음": {"negative_self-image", "worthlessness", "guilt", "belief", "irrational_beliefs"},
}
DEPTH_OF = {k: d for d, ks in DEPTH.items() for k in ks}
CHANGE = set(b.CHANGE)
COUNSELOR_GROUP = {
    "구조화·목표": {"structuring", "goal_setting"},
    "공감·지지": {"sympathy_support"},
    "명료화·반영": {"clarification_reflection"},
    "생각 다루기": {"cognitive_restructuring", "process_feedback", "motivation_for_change"},
    "정보·기술·과제": {"information_provision", "training_of_coping_skills", "behavioral_intervention", "task_assignment",
                 "emotional_regulation_education_training"},
}
GROUP_OF = {k: g for g, ks in COUNSELOR_GROUP.items() for k in ks}
KIND = {"open_q": "열린 질문", "closed_q": "닫힌 질문", "statement": "질문 없는 말"}
FIX = {"emotional_requlation": "emotional_regulation"}


def labels(p: dict, keys) -> set[str]:
    return {FIX.get(k, k) for k, v in p.items() if isinstance(k, str) and v == 1 and FIX.get(k, k) in keys}


def turns_of(d: dict) -> list[dict]:
    """문단 → 말. 같은 사람이 이어서 말한 문단은 하나로 묶는다."""
    out: list[dict] = []
    for p in d["paragraph"]:
        t = p.get("paragraph_text")
        sp = p.get("paragraph_speaker")
        who = "C" if sp in COUNSELOR else "L" if sp == "내담자" else None
        if not who or not isinstance(t, str):
            continue
        t = sf.clean(t)
        if not t:
            continue
        lab = labels(p, set(b.TECH)) if who == "C" else labels(p, set(DEPTH_OF) | CHANGE)
        if out and out[-1]["who"] == who:
            out[-1]["text"] += " " + t
            out[-1]["lab"] |= lab
        else:
            out.append({"who": who, "text": t, "lab": lab})
    for x in out:
        x["bc"] = b.is_backchannel(x["text"])
        if x["who"] == "C":
            x["kind"] = "맞장구" if x["bc"] else KIND[b.counselor_kind(x["text"])]
    return out


def segments(vecs: list[list[float]], k: int) -> list[int]:
    """연속 구간 k개로 나눴을 때 구간 안 차이의 제곱합이 가장 작은 경계(각 구간의 끝, 열린 끝)."""
    n, dim = len(vecs), len(vecs[0])

    def cost(i, j):
        m = [sum(vecs[x][d] for x in range(i, j)) / (j - i) for d in range(dim)]
        return sum((vecs[x][d] - m[d]) ** 2 for x in range(i, j) for d in range(dim))
    best = {(0, 0): (0.0, [])}
    for s in range(1, k + 1):
        for j in range(s, n + 1):
            opts = [(best[(s - 1, i)][0] + cost(i, j), best[(s - 1, i)][1] + [j]) for i in range(s - 1, j) if (s - 1, i) in best]
            if opts:
                best[(s, j)] = min(opts)
    return best[(k, n)][1]


def run_lengths(seq: list) -> list[tuple]:
    out = []
    for x in seq:
        if out and out[-1][0] == x:
            out[-1][1] += 1
        else:
            out.append([x, 1])
    return [tuple(r) for r in out]


def analyze(root: Path) -> dict:
    docs, alc_ids, _ = b.read_all(root)
    count = collections.Counter
    C, L, F, T = ([count() for _ in range(BINS)] for _ in range(4))      # 상담사 / 내담자 / 첫 회기 상담사 / 나중 회기 상담사
    Cn, Ln, Fn, Tn = ([0] * BINS for _ in range(4))
    Llen = [[] for _ in range(BINS)]
    by_kind = collections.defaultdict(lambda: [0, 0, 0, []])      # 상담사 말 → [내담자 턴, 새 라벨 턴, 깊은 새 라벨 턴, 어절]
    by_grp = collections.defaultdict(lambda: [0, 0, 0, []])
    first_pos, order, meta = collections.defaultdict(list), count(), count()
    gaps, per_turn, same_kind, same_grp, same_lab, new_per_sess, sess_len, open_first = ([] for _ in range(8))
    led = [0, 0]
    depth_at = collections.defaultdict(count)      # 자리 → 새로 나온 깊이
    for d in docs.values():
        if not b.domain(d, alc_ids):
            continue
        ts = turns_of(d)
        real = [x for x in ts if x["who"] == "C" and not x["bc"]]
        if len(real) < MIN_TURNS:
            meta["짧아서 뺀 회기"] += 1
            continue
        meta["회기"] += 1
        meta["상담사 말"] += len(real)
        sess = b.session_no(d["filename"])
        n = len(ts)
        sess_len.append(len(real))
        seen: set[str] = set()
        last_new, count_new, li = None, 0, 0
        depth_first: dict[str, float] = {}
        prev = None
        for i, x in enumerate(ts):
            bi = min(BINS - 1, int(i / n * BINS))
            if x["bc"]:
                continue
            if x["who"] == "C":
                prev = x
                Cn[bi] += 1
                C[bi][x["kind"]] += 1
                grp = {GROUP_OF[k] for k in x["lab"]}
                tgt, tn = (F, Fn) if sess == 1 else (T, Tn)
                tn[bi] += 1
                for g in grp:
                    C[bi][g] += 1
                    tgt[bi][g] += 1
                for k in x["lab"]:
                    C[bi]["T:" + k] += 1
                continue
            li += 1
            Ln[bi] += 1
            ej = len(x["text"].split())
            Llen[bi].append(ej)
            dl = x["lab"] - CHANGE
            for dd in {DEPTH_OF[k] for k in dl}:
                L[bi][dd] += 1
            if x["lab"] & CHANGE:
                L[bi]["변화"] += 1
            fresh = dl - seen
            deep = any(DEPTH_OF[k] in ("과거·가족", "자기 믿음") for k in fresh)
            if prev is not None:
                rows = [by_kind[prev["kind"]]] + [by_grp[g] for g in {GROUP_OF[k] for k in prev["lab"]} or {"라벨 없음"}]
                for r in rows:
                    r[0] += 1
                    r[1] += bool(fresh)
                    r[2] += deep
                    r[3].append(ej)
                if fresh:
                    led[0] += 1
                    led[1] += prev["kind"] in ("열린 질문", "닫힌 질문") or bool(prev["lab"])
            if fresh:
                count_new += len(fresh)
                per_turn.append(len(fresh))
                if last_new is not None:
                    gaps.append(li - last_new)
                last_new = li
                for k in fresh:
                    depth_first.setdefault(DEPTH_OF[k], i / n)
                    depth_at[bi][DEPTH_OF[k]] += 1
            seen |= dl
        new_per_sess.append(count_new)
        for dd, pos in depth_first.items():
            first_pos[dd].append(pos)
        if len(depth_first) >= 3:
            order[" → ".join(sorted(depth_first, key=lambda k: depth_first[k]))] += 1
        same_kind += run_lengths([x["kind"] for x in real])
        same_grp += [r for r in run_lengths([(sorted({GROUP_OF[k] for k in x["lab"]}) or ["-"])[0] for x in real]) if r[0] != "-"]
        same_lab += [r for r in run_lengths([tuple(sorted({DEPTH_OF[k] for k in x["lab"] - CHANGE})) for x in ts
                                             if x["who"] == "L" and not x["bc"]]) if r[0]]
        st = next((i / n for i, x in enumerate(ts) if x["who"] == "C" and "structuring" in x["lab"]), None)
        if st is not None:
            open_first.append(st)
    groups = list(COUNSELOR_GROUP) + ["열린 질문", "닫힌 질문"]
    deps = list(DEPTH) + ["변화"]

    def mix(cnt, tot, keys):
        return [[100 * cnt[i][g] / max(1, tot[i]) for g in keys] for i in range(BINS)]
    cmix, lmix = mix(C, Cn, groups), mix(L, Ln, deps)
    sd = [statistics.pstdev([r[j] for r in cmix]) or 1 for j in range(len(groups))]
    z = [[v / sd[j] for j, v in enumerate(r)] for r in cmix]
    # 구간 안 제곱합으로 2~6토막을 비교(토막을 늘려도 크게 안 줄면 그만)
    sse = {}
    for k in range(1, 7):
        cut, s, lo = segments(z, k), 0.0, 0
        for hi in cut:
            m = [sum(r[j] for r in z[lo:hi]) / (hi - lo) for j in range(len(groups))]
            s += sum((r[j] - m[j]) ** 2 for r in z[lo:hi] for j in range(len(groups)))
            lo = hi
        sse[k] = (round(s, 1), cut)
    return {"meta": dict(meta), "groups": groups, "deps": deps, "cmix": cmix, "lmix": lmix,
            "Llen": [statistics.median(x) for x in Llen], "sse": sse,
            "tech": [{k: 100 * C[i]["T:" + k] / max(1, Cn[i]) for k in b.TECH} for i in range(BINS)],
            "first": mix(F, Fn, list(COUNSELOR_GROUP)), "later": mix(T, Tn, list(COUNSELOR_GROUP)),
            "by_kind": dict(by_kind), "by_grp": dict(by_grp), "gaps": gaps, "per_turn": per_turn, "first_pos": dict(first_pos),
            "order": order, "same_kind": same_kind, "same_grp": same_grp, "same_lab": same_lab, "new_per_sess": new_per_sess,
            "sess_len": sess_len, "led": led, "open_first": open_first, "depth_at": {k: dict(v) for k, v in depth_at.items()}}


def qt(xs, p):
    xs = sorted(xs)
    return xs[int(p * (len(xs) - 1))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT / "data" / "raw_counsel16"))
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    r = analyze(Path(a.root))
    doc = render(r)
    if a.dry:
        print(doc)
        return
    OUT_DOC.write_text(doc, encoding="utf-8")
    print("저장:", OUT_DOC)


def render(r: dict) -> str:
    cut = r["sse"][4][1]
    names = ["기(시작)", "승(탐색)", "전(깊어짐)", "결(마무리)"]
    bounds = list(zip([0] + cut[:-1], cut))
    P = 100 // BINS

    def seg(rows, j):
        return [round(sum(x[j] for x in rows[lo:hi]) / (hi - lo), 1) for lo, hi in bounds]
    L = ["# 실제 상담 회기의 흐름(기승전결) 분석", "",
         "`tools/analyze_session_flow.py`가 만든다. AI허브 '16. 심리상담 데이터' 개방데이터의 상담사·내담자 말과 라벨을 센 값이다. 원문은 옮기지 않는다.",
         f"쓴 회기 {r['meta']['회기']}개(우울·불안·알코올·일반군, 상담사 말이 {MIN_TURNS}번 미만인 {r['meta'].get('짧아서 뺀 회기', 0)}회기 뺌), "
         f"맞장구를 뺀 상담사 말 {r['meta']['상담사 말']:,}번, 한 회기 중앙값 {qt(r['sess_len'], .5)}번.", "",
         "## 1. 어디서 나뉘나", "",
         "회기를 20등분하고, 상담사가 하는 일(기법 5묶음과 열린·닫힌 질문의 비율, 표준화)이 가장 크게 달라지는 자리를 찾았다(구간 안 차이의 제곱합이 가장 작은 나누기).", "",
         "| 토막 수 | 경계(회기의 %) | 남은 차이(제곱합) |", "|---|---|---|"]
    for k, (s, c) in r["sse"].items():
        L.append(f"| {k} | {', '.join(str(x * P) for x in c[:-1]) or '-'} | {s} |")
    L += ["", "네 토막이면 **" + " / ".join(f"{n} {lo * P}~{hi * P}%" for n, (lo, hi) in zip(names, bounds)) + "**다.", "",
          "## 2. 토막마다 상담사가 하는 일 (상담사 말 중 %)", "", "| 하는 일 | " + " | ".join(names) + " |", "|---|---|---|---|---|"]
    for j, g in enumerate(r["groups"]):
        L.append(f"| {g} | " + " | ".join(str(v) for v in seg(r["cmix"], j)) + " |")
    L += ["", "첫 회기만 보면 구조화·목표가 처음 5%에서 " f"{r['first'][0][0]:.0f}%, 5~10%에서 {r['first'][1][0]:.0f}%, 10~15%에서 {r['first'][2][0]:.0f}%다"
          f"(2회기부터는 {r['later'][0][0]:.0f}% / {r['later'][1][0]:.0f}% / {r['later'][2][0]:.0f}%). 첫 회기는 시작 토막이 15% 안팎까지 길다.", "",
          "## 3. 토막마다 내담자가 말하는 것 (맞장구를 뺀 내담자 말 중 %)", "", "| 말하는 것 | " + " | ".join(names) + " |", "|---|---|---|---|---|"]
    for j, g in enumerate(r["deps"]):
        L.append(f"| {g} | " + " | ".join(str(v) for v in seg(r["lmix"], j)) + " |")
    L.append("| 말 길이(어절 중앙값의 평균) | " + " | ".join(str(round(sum(r["Llen"][lo:hi]) / (hi - lo), 1)) for lo, hi in bounds) + " |")
    L += ["", "끝부분의 '증상·감정'은 회기 끝에 검사 문항에 답하는 자료가 섞여 있어 올라간 것이다(80~95% 자리).", "",
          "## 4. 새 이야기는 언제, 몇 개씩 나오나", "",
          f"- 새 이야기 = 그 회기에서 처음 붙은 라벨. 한 회기에 중앙값 **{qt(r['new_per_sess'], .5)}가지**.",
          f"- 한 번에 하나만 나온 턴이 **{100 * sum(x == 1 for x in r['per_turn']) / len(r['per_turn']):.0f}%**.",
          f"- 새 이야기 사이 간격(내담자 말): 25% {qt(r['gaps'], .25)}번, 중앙값 {qt(r['gaps'], .5)}번, 75% {qt(r['gaps'], .75)}번.",
          "- 처음 나오는 자리(회기의 %, 중앙값): " + ", ".join(
              f"{k} {100 * statistics.median(v):.0f}%({len(v)}회기)" for k, v in sorted(r["first_pos"].items(), key=lambda kv: statistics.median(kv[1]))) + ".",
          "- 많이 나온 순서: " + " / ".join(f"{k} {v}회기" for k, v in r["order"].most_common(4)) + ".",
          f"- 새 이야기 {r['led'][0]:,}번 가운데 {100 * r['led'][1] / r['led'][0]:.0f}%는 상담사의 질문이나 기법 라벨이 붙은 말 다음이다.", "",
          "| 바로 앞 상담사 말 | 내담자 말 수 | 새 이야기 % | 깊은 새 이야기(과거·가족·자기 믿음) % | 내담자 말 길이(어절) |", "|---|---|---|---|---|"]
    for tbl in ("by_kind", "by_grp"):
        for k, v in sorted(r[tbl].items(), key=lambda kv: -kv[1][1] / kv[1][0]):
            L.append(f"| {k} | {v[0]:,} | {100 * v[1] / v[0]:.1f} | {100 * v[2] / v[0]:.1f} | {statistics.median(v[3]):g} |")
    L += ["", "## 5. 같은 것을 몇 번까지 이어서 하나 (이어진 횟수)", "", "| 누가 무엇을 | 이어진 묶음 수 | 중앙값 | 90% | 95% | 2번 이하 % |", "|---|---|---|---|---|---|"]
    for name, rows in (("상담사", "same_kind"), ("상담사", "same_grp"), ("내담자", "same_lab")):
        d = collections.defaultdict(list)
        for k, v in r[rows]:
            d[k if isinstance(k, str) else " + ".join(k)].append(v)
        for k, v in sorted(d.items(), key=lambda kv: -len(kv[1]))[:5]:
            L.append(f"| {name} {k} | {len(v):,} | {qt(v, .5)} | {qt(v, .9)} | {qt(v, .95)} | {100 * sum(x <= 2 for x in v) / len(v):.0f} |")
    L += ["", "## 6. 앱에 넣은 것 (`lab/rules/hidden_items.py`, `config/constants/dialogue.yaml`)", "",
          "단계는 이 네 토막이 아니라 `16_회기흐름_6단계.md`의 6단계를 쓴다(규칙 3.6.0). 여기서는 새 이야기와 되풀이만 쓴다.", "",
          "| 데이터 | 앱의 규칙 |", "|---|---|",
          f"| 한 회기에 새 이야기 {qt(r['new_per_sess'], .5)}가지, {100 * sum(x == 1 for x in r['per_turn']) / len(r['per_turn']):.0f}%가 한 번에 하나, 간격 25%가 {qt(r['gaps'], .25)}번 | 비밀을 8개 안팎으로 나누고 한 번에 하나, 적어도 2턴 간격 |",
          "| 깊은 새 이야기는 반영·열린 질문 다음에 가장 많고 정보·구조화 다음에 가장 적음 | 상담사가 묻거나 되짚은 턴에만 새 이야기. 3~4층은 반영·열린 질문 다음에만 |",
          "| 열린 질문은 95%가 2번 이하로 이어짐 | 열린 질문만 3번째부터는 저항이 내려가지 않고 새 이야기도 나오지 않음 |",
          "| 내담자가 같은 이야기를 3번 이상 잇는 일은 1~8% | 같은 행동은 최근 2턴 안에 다시 쓰지 않고, 같은 화제어는 회기에 2번까지만 흘림 |", "",
          "## 7. 아는 한계", "",
          "- 실제 회기는 상담사 말이 120번 안팎, 우리 회기는 15~22번이다. 비율은 옮겼지만 횟수는 줄였다[설계값].",
          "- 새 이야기는 라벨로 센 것이라 같은 라벨 안에서 깊어지는 것은 잡지 못한다.",
          "- 상담 기법 라벨이 붙은 상담사 말은 일부다(명료화·반영 약 12%). 라벨이 없다고 기법이 아닌 것은 아니다.",
          "- 자살·자해 라벨은 쓰지 않았다(위기는 카드의 위기 규칙만 쓴다).", ""]
    return chr(10).join(L)


if __name__ == "__main__":
    main()
