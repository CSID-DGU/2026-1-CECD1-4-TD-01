"""데이터 충실도 점검: 우리 AI 내담자가 '일반 LLM'보다 실제 상담 데이터의 상태별 대화 특징에 가까운가 (한 번 돌리는 점검).

비교하는 두 조건(같은 인물 카드, 같은 상담자 대본, 같은 모델 Claude Sonnet):
  ours  : 이 앱 그대로(인물 카드 + 상태별 대화 특징 프로필 + 턴별 계획 + 검사·다시 쓰기)
  plain : 일반 LLM(같은 인물의 기본 정보 + 상태 이름 + "내담자로 답해라"만 준 역할극 프롬프트)

기준값: content/state_patterns.yaml의 style_stats·content_rates·shape (AI허브 심리상담 데이터의 실제 내담자 턴,
       tools/build_counsel_data.py. 원문은 쓰지 않는다). 같은 규칙(tools/speech_features.py)으로 생성 대사를 센다.
단위: 턴(한 번 말한 것). 데이터도 맞장구만 한 턴·검사 답 턴을 뺀 내담자 턴이다.
11/22까지의 기준은 웰니스 대화 스크립트(문장 단위)였다. 예전 결과(data/fidelity_1121*.json)는 그 기준으로 센 것이다.
데이터에 없는 상태(경조증)는 문헌 표지(DSM-5-TR 경조증 기준 B, YMRS)로만 본다.

실행:
  python tools/dataset_fidelity.py cards            # 불안·음주·경조증 카드를 2장씩 더 만든다(data/fidelity_cards/, 외부 API)
  python tools/dataset_fidelity.py run --cond ours  # 대화 생성(외부 API)
  python tools/dataset_fidelity.py run --cond plain
  python tools/dataset_fidelity.py analyze          # 특징을 세어 data/fidelity_1121.json, 표 출력(요금 없음)
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from counsel_eval import config  # noqa: E402
from lab.llm import LLMError  # noqa: E402

CARD_DIR = ROOT / "data" / "fidelity_cards"
OUT_DIR = ROOT / "data"
PRESETS = {"normal": ["P1"], "depression": ["P2", "P2b", "P4"], "anxiety": ["P3"], "alcohol": ["P6"],
           "bipolar_hypo": ["P5"]}
EXTRA = {"anxiety": 2, "alcohol": 2, "bipolar_hypo": 2}
DOMAIN = {"depression": "DEP", "anxiety": "ANX", "alcohol": "ALC", "normal": "NOR"}

# 같은 상담자 대본을 두 조건에 똑같이 쓴다({R} 같은 상황 따라 바뀌는 줄은 쓰지 않는다)
SCRIPT_EMPATHIC = None   # persona_eval.SCRIPTS["empathic"]
SCRIPT_EXPLORE = ["오늘 어떤 일로 오셨어요?", "그게 언제부터 그랬어요?", "그럴 때 머릿속에 어떤 생각이 드세요?",
                  "하루는 보통 어떻게 지나가요?", "힘들 때는 주로 어떻게 푸세요?", "그게 도움이 되는 편이에요?",
                  "주변에서는 요즘 뭐라고들 하세요?", "요즘 잠은 어떠세요?", "앞으로는 어떻게 될 것 같으세요?",
                  "그 생각을 하면 어떤 기분이 드세요?", "혹시 바꿔 보고 싶은 게 있다면 뭐예요?", "그게 잘 안 되게 막는 건 뭘까요?"]

# 특징 규칙은 실제 상담 데이터를 센 것과 같은 모듈을 쓴다
import speech_features as sf  # noqa: E402

CONTENT_RE, HYPO_RE = sf.CONTENT_RE, sf.HYPO_RE
STYLE_KEYS = [k for k in sf.STYLE_KEYS if k != "ellipsis"]   # 말줄임표는 전사 데이터에서 셀 수 없다


def load_cards() -> dict[str, list[dict]]:
    out = {}
    for state, ids in PRESETS.items():
        out[state] = [json.loads((ROOT / "personas" / f"{i}.json").read_text(encoding="utf-8")) for i in ids]
    for p in sorted(CARD_DIR.glob("*.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        out.setdefault(c["conditions"]["state"], []).append(c)
    return out


def cmd_cards(a) -> int:
    from lab.cloud_llm import CloudLLM
    from lab.persona import generator
    CARD_DIR.mkdir(parents=True, exist_ok=True)
    llm = CloudLLM(local=None)
    styles = ["plain", "reserved", "verbose", "tangent", "upset", "pleasing"]
    for state, n in EXTRA.items():
        have = len(list(CARD_DIR.glob(f"F-{state}-*.json")))
        for k in range(have, n):
            cond = {"state": state, "style": styles[(k + len(state)) % len(styles)],
                    "resistance": ["low", "medium", "high"][k % 3],
                    "age_band": ["young_adult", "middle", "senior"][k % 3] if state != "bipolar_hypo" else "young_adult",
                    "gender": "MF"[k % 2], "crisis_level": 0}
            t0 = time.time()
            try:
                card = generator.generate(cond, seed=900 + k * 17 + len(state), llm=llm, card_id=f"F-{state}-{k}")
            except ValueError as e:
                print(state, k, "조합 불가:", e)
                continue
            ok, why = generator.usable(card)
            print(state, k, cond["style"], cond["resistance"], "통과" if ok else f"실패 {why}", f"{time.time() - t0:.0f}s", flush=True)
            if ok:
                (CARD_DIR / f"F-{state}-{k}.json").write_text(json.dumps(card, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def plain_system(card: dict) -> str:
    p = card["profile"]
    label = config.content("symptom_guides")["states"][card["conditions"]["state"]]["label"]
    return (f"너는 상담 연습에서 내담자 역할을 맡는다. 인물: {p['alias']}, {p['age']}세, {p['job']}, 가족: {p['family']}. "
            f"찾아온 이유: {card['chief_complaint']} 이 사람은 '{label}' 상태다. "
            "상담자의 말에 이 내담자로서 자연스럽게 한국어로 대답해라. 내담자 대사만 쓴다.")


def run_plain(card: dict, script: list[str], llm) -> list[dict]:
    msgs = [{"role": "system", "content": plain_system(card)}]
    rows = []
    for line in script:
        msgs.append({"role": "user", "content": line})
        try:
            text = llm.chat(msgs, purpose="eval").strip()
        except LLMError as e:
            text, err = "", str(e)[:100]
        else:
            err = None
        msgs.append({"role": "assistant", "content": text or "..."})
        rows.append({"counselor": line, "text": text, "error": err})
    return rows


def run_ours(card: dict, script: list[str], llm, coder, seed: int) -> list[dict]:
    from lab.session import Session
    s = Session(session_id=f"fid-{card['id']}-{seed}", card=card, llm=llm, coder=coder,
                mode="eval", seed=seed)
    s.begin()
    rows = []
    for line in script:
        if s.st.client_ended:
            break
        s.counselor_turn(line)
        ct = [t for t in s.turns if t.speaker == "client"][-1]
        ev = ct.events[0] if ct.events else {}
        rows.append({"counselor": line, "text": ct.text, "act": ev.get("act"), "fallback": bool(ev.get("fallback")),
                     "problems": ev.get("problems"), "phase": ev.get("phase")})
    return rows


def cmd_run(a) -> int:
    import persona_eval as pe
    from lab.cloud_llm import CloudLLM

    class NoLocal:
        model = "none"

        def chat(self, *x, **k):
            raise LLMError("외부 API 실패, 로컬 모델 안 씀")
    llm = CloudLLM(local=NoLocal())
    coder = None
    if a.cond.startswith("ours"):
        from counsel_eval.coder import Coder
        coder = Coder()
    scripts = {"empathic": pe.SCRIPTS["empathic"], "explore": SCRIPT_EXPLORE}
    out_path = OUT_DIR / f"fidelity_1121_{a.cond}.json"
    done = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else []
    seen = {(d["card"], d["script"]) for d in done}
    only = set(a.states.split(",")) if a.states else None
    for state, cards in load_cards().items():
        if only and state not in only:
            continue
        for card in cards:
            for sname, script in scripts.items():
                if (card["id"], sname) in seen:
                    continue
                t0 = time.time()
                rows = (run_ours(card, script, llm, coder, seed=11) if a.cond.startswith("ours")
                        else run_plain(card, script, llm))
                done.append({"card": card["id"], "state": state, "script": sname, "cond": a.cond, "rows": rows})
                out_path.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
                print(a.cond, state, card["id"], sname, len(rows), f"{time.time() - t0:.0f}s", flush=True)
    return 0


# ---------------- 분석 ----------------

def profile_of(turns: list[str]) -> dict:
    """턴 단위 비율(%). 한 턴에 그 특징이 한 번이라도 있으면 센다(데이터와 같은 규칙)."""
    fs = [sf.turn_features(t) for t in turns if t.strip()]
    n = max(1, len(fs))
    out = {k: round(100 * sum(f[k] for f in fs) / n, 1) for k in STYLE_KEYS + ["ellipsis"]}
    out.update({"c_" + k: round(100 * sum(f["c_" + k] for f in fs) / n, 1) for k in CONTENT_RE})
    out.update({"h_" + k: round(100 * sum(f["h_" + k] for f in fs) / n, 1) for k in HYPO_RE})
    tw = [f["eojeol"] for f in fs]
    ns = [f["n_sents"] for f in fs]
    out.update({"n_turns": len(fs),
                "turn_eojeol_median": statistics.median(tw) if tw else None,
                "sents_per_turn": round(statistics.mean(ns), 2) if ns else None,
                "one_sentence": round(100 * sum(k <= 1 for k in ns) / n, 1),
                "three_plus": round(100 * sum(k >= 3 for k in ns) / n, 1)})
    return out


def data_ref() -> dict:
    sp = config.content("state_patterns")
    ref = {}
    for dom, st in sp["style_stats"].items():
        r = {k: st[k] for k in STYLE_KEYS}
        ct = sp["content_rates"][dom]
        r.update({"c_" + k: ct.get(k, 0.0) for k in CONTENT_RE})
        sh = sp["shape"][dom]
        r.update({"turn_eojeol_median": sh["eojeol_median"], "p25_p75": sh["eojeol_p25_p75"],
                  "one_sentence": sh["one_sentence_pct"], "three_plus": sh["three_plus_pct"]})
        ref[dom] = r
    return ref


FEATS = STYLE_KEYS + ["c_" + k for k in CONTENT_RE]
# '요' 종결은 점수에서 뺀다: 말끝 흐림(unfinished)과 겹치고, 우리 대사는 늘 해요체로 쓴다(표에는 남김)
MAE_STYLE = [k for k in STYLE_KEYS if k != "yo_ending"]
CONDS = ("ours", "ours2", "ours3", "ours4", "ours5", "ours6", "plain")   # ours = 11/21 1차(특징 프로필), ours2 = 말하는 습관(데이터 비율)·대체 대사 줄임 뒤, ours3 = 턴마다 습관 뽑기, ours4 = 우울 문장 밀도 글(우울만), ours5 = 우울 문장 수 상한 규칙(우울만), ours6 = 그 상한에 맞춘 습관 확률(우울만)


def mae(gen: dict, ref: dict, keys: list[str]) -> float:
    return round(statistics.mean(abs(gen[k] - ref[k]) for k in keys), 2)


def order_agreement(gen: dict[str, dict], ref: dict[str, dict], keys: list[str]) -> float:
    """데이터 영역(DEP·ANX·ALC·NOR) 사이 크고 작은 순서가 데이터와 같은 쌍의 비율. 데이터에서 차이가 3%p 미만인 쌍은 뺀다."""
    agree = total = 0
    for k in keys:
        for a, b in combinations([d for d in DOMAIN.values() if d in gen], 2):
            d = ref[a][k] - ref[b][k]
            if abs(d) < 3:
                continue
            total += 1
            agree += (gen[a][k] - gen[b][k]) * d > 0
    return round(agree / total, 3) if total else None


def nearest_domain(gen: dict, ref: dict) -> str:
    def dist(r):
        return sum(((gen[k] - r[k]) / ((r[k] * (100 - r[k])) ** 0.5 + 5)) ** 2 for k in FEATS)
    return min(ref, key=lambda d: dist(ref[d]))


def cmd_analyze(a) -> int:
    ref = data_ref()
    res = {"ref": ref, "conds": {}}
    for cond in CONDS:
        p = OUT_DIR / f"fidelity_1121_{cond}.json"
        if not p.exists():
            continue
        runs = json.loads(p.read_text(encoding="utf-8"))
        by_state, by_card = {}, {}
        for r in runs:
            texts = [x["text"] for x in r["rows"] if x.get("text")]
            by_state.setdefault(r["state"], []).extend(texts)
            by_card.setdefault((r["state"], r["card"]), []).extend(texts)
        prof = {s: profile_of(t) for s, t in by_state.items()}
        dom_prof = {DOMAIN[s]: prof[s] for s in prof if s in DOMAIN}
        cards = {f"{s}/{c}": profile_of(t) for (s, c), t in by_card.items()}
        cls = {k: nearest_domain(v, ref) for k, v in cards.items() if k.split("/")[0] in DOMAIN}
        acc = [DOMAIN[k.split("/")[0]] == d for k, d in cls.items()]
        res["conds"][cond] = {
            "profile": prof,
            "mae_style": {d: mae(dom_prof[d], ref[d], MAE_STYLE) for d in dom_prof},
            "mae_content": {d: mae(dom_prof[d], ref[d], ["c_" + k for k in CONTENT_RE]) for d in dom_prof},
            "order_style": order_agreement(dom_prof, ref, MAE_STYLE) if len(dom_prof) >= 3 else None,
            "order_content": order_agreement(dom_prof, ref, ["c_" + k for k in CONTENT_RE]) if len(dom_prof) >= 3 else None,
            "card_class": cls, "card_class_acc": round(sum(acc) / len(acc), 3) if acc else None,
            "fallback": sum(x.get("fallback", False) or bool(x.get("error")) for r in runs for x in r["rows"]),
            "turns": sum(len(r["rows"]) for r in runs),
        }
    (OUT_DIR / "fidelity_1122.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    report(res)
    return 0


def report(res: dict) -> None:
    ref, C = res["ref"], res["conds"]
    conds = [c for c in CONDS if c in C]
    print("\n== 데이터 영역별: 턴 단위 비율(%) — 데이터 / " + " / ".join(conds))
    for s, dom in DOMAIN.items():
        cs = [c for c in conds if s in C[c]["profile"]]
        if len(cs) < 2:
            continue
        print(f"\n[{s} = {dom}]  턴 어절 중앙값 데이터 {ref[dom]['turn_eojeol_median']} / "
              + " / ".join(f"{c} {C[c]['profile'][s]['turn_eojeol_median']}" for c in cs)
              + f"   한 문장 턴 % 데이터 {ref[dom]['one_sentence']} / "
              + " / ".join(f"{C[c]['profile'][s]['one_sentence']}" for c in cs))
        for k in FEATS:
            vals = [C[c]["profile"][s][k] for c in cs]
            near = min(range(len(cs)), key=lambda i: abs(vals[i] - ref[dom][k]))
            print(f"  {k:16s} {ref[dom][k]:6.1f} | " + " | ".join(f"{v:6.1f}{'*' if i == near else ' '}" for i, v in enumerate(vals)))
    print("\n== 요약 (작을수록 데이터에 가까움: 평균 절대 차이 %p)")
    for c in conds:
        x = C[c]
        print(f"  {c:6s} 말투 {x['mae_style']}  내용 {x['mae_content']}  영역 간 순서 일치 말투 {x['order_style']} 내용 {x['order_content']}"
              f"  대체 {x['fallback']}/{x['turns']}")
    print("  (카드→영역 분류는 모든 카드가 ANX로 쏠려 쓸모가 없어 판정에서 뺐다. json에는 남김)")
    print("\n== 데이터 없는 상태(문헌 표지, 턴 비율 %)")
    for s in ("bipolar_hypo", "depression"):
        row = []
        for c in conds:
            p = C[c]["profile"].get(s)
            if p:
                row.append(f"{c}: 턴 어절 {p['turn_eojeol_median']}, 느낌표 {p['h_exclaim']}, 화제 전환 {p['h_topic_shift']}, "
                           f"과대 {p['h_grandiose']}, 잠 무시 {p['h_sleep_dismiss']}, 물음 {p['question']}")
        print(f"  {s}: " + " || ".join(row))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("cards")
    r = sub.add_parser("run")
    r.add_argument("--cond", choices=list(CONDS), required=True)
    r.add_argument("--states", help="이 상태만 돌린다(쉼표). 예: depression,bipolar_dep")
    sub.add_parser("analyze")
    a = ap.parse_args()
    return {"cards": cmd_cards, "run": cmd_run, "analyze": cmd_analyze}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
