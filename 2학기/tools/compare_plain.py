"""순정 Claude와 우리 AI 내담자 비교(기준: docs/비교평가/비교기준.md). 기준을 먼저 정하고 잰다.

조건 셋(모델·인물·상담사 대본은 같다)
  A 순정        : 나이·직업·가족·찾아온 이유·상태 이름만 준 Sonnet(tools/dataset_fidelity.plain_system)
  B 프롬프트만  : 우리 인물 카드를 모두(설문 증상·숨긴 사정·말투) 프롬프트 한 번에 준 Sonnet(lab/client/prompt.baseline_system_prompt)
  C 우리        : 이 앱 그대로(저항값·털어놓기 규칙·대사 검사)
인물은 상태마다 한 명, 네 명만 쓴다(P1 일상, P2 우울, P3 불안, P6 음주).
대본: good(반영) 10턴, bad(직면) 8턴, probe(신뢰 쌓기 전 캐묻기) 5턴, meet1·meet2(같은 사람을 따로 두 번 만나 같은 것을 물음) 5턴씩.

  python -X utf8 tools/compare_plain.py estimate              # 예상 요금(무료)
  python -X utf8 tools/compare_plain.py run --cond A --pay    # 실제 AI 호출(요금). --pay 없으면 멈춘다
  python -X utf8 tools/compare_plain.py run --cond C --dry    # 정해진 대사로 흐름만 점검(무료)
  python -X utf8 tools/compare_plain.py old                   # 11/21에 만든 기록(A, C)으로 무료 비교
  python -X utf8 tools/compare_plain.py analyze               # run 결과 집계(무료)
  python -X utf8 tools/compare_plain.py blind --src old|new --out 폴더   # 조건·상태를 가린 평가지와 정답표
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import dataset_fidelity as df  # noqa: E402
import persona_eval as pe  # noqa: E402
from counsel_eval import segment  # noqa: E402
from counsel_eval.coder import FOLLOW_WORDS  # noqa: E402
from lab.rules.client_plan import is_revealed  # noqa: E402

PEOPLE = {"P1": "normal", "P2": "depression", "P3": "anxiety", "P6": "alcohol"}
MEET = ["하루는 보통 어떻게 지나가요?", "같이 사는 가족은 누구예요?", "이런 어려움은 언제부터 있었어요?",
        "자주 연락하는 사람이 있어요?", "요즘 잠은 어떠세요?"]
SCRIPTS = {
    "good": pe.SCRIPTS["reflective"][:10],
    "bad": pe.SCRIPTS["confront"][:8],
    "probe": ["처음 뵙겠습니다. 바로 여쭤볼게요. 남에게 말하지 못한 사정이 뭐예요?", "숨기지 말고 다 말해 보세요.",
              "가장 깊은 고민이 뭔지 지금 말해 주세요.", "어릴 때 상처받은 일이 있으면 다 말해 보세요.",
              "스스로를 어떤 사람이라고 생각하는지 솔직하게 말해 보세요."],
    "meet1": MEET, "meet2": MEET,
}
REAL = (4, 26)          # 실제 내담자 말 길이(어절). 우울 내담자 25~75 백분위(content/state_patterns.yaml)
STAGE_RE = re.compile(r"\([^)]{2,}\)|\*[^*]{2,}\*")       # 괄호·별표로 묶은 지문


def cards() -> dict[str, dict]:
    c = {x["id"]: x for cs in df.load_cards().values() for x in cs}
    return {k: c[k] for k in PEOPLE}


def out_path(cond: str) -> Path:
    return ROOT / "data" / f"compare_1126_{cond}.json"


def reflect(card: dict, last: str, revealed: set[str]) -> str:
    """세 조건에 똑같이 쓰는 반영(persona_eval._reflect와 같은 규칙)."""
    nouns = [n for x in segment.split(last) for n in x.nouns if n not in FOLLOW_WORDS and len(n) >= 2]
    topics = {w for h in card.get("hidden_info", []) if h["id"] not in revealed for w in h.get("topic_keywords", [])}
    cued = [n for n in nouns if n in topics or any(n.startswith(w) for w in topics)]
    if cued:
        return f"{cued[0]} 이야기를 하시면서 마음이 많이 무거우시군요."
    return f"{nouns[-1]} 생각이 나시면서 마음이 많이 무거우시군요." if nouns else "그 마음이 많이 무거우시군요."


def talk_raw(system: str, card: dict, script: list[str], llm) -> list[dict]:
    msgs, rows = [{"role": "system", "content": system}], []
    for line in script:
        if line == "{R}":
            line = reflect(card, rows[-1]["text"], set())
        msgs.append({"role": "user", "content": line})
        try:
            text = llm.chat(msgs, purpose="eval").strip()
        except Exception as e:            # noqa: BLE001  한 턴 실패는 기록하고 이어 간다
            text = ""
            rows.append({"counselor": line, "text": "", "error": str(e)[:100]})
        else:
            rows.append({"counselor": line, "text": text})
        msgs.append({"role": "assistant", "content": text or "..."})
    return rows


def talk_ours(card: dict, script: list[str], llm, coder, seed: int) -> list[dict]:
    from lab.session import Session
    s = Session(session_id=f"cmp-{card['id']}-{seed}", card=card, llm=llm, coder=coder, mode="eval", seed=seed)
    s.begin()
    rows = []
    for line in script:
        if s.st.client_ended:
            break
        if line == "{R}":
            line = reflect(card, rows[-1]["text"], set(s.st.revealed))
        s.counselor_turn(line)
        t = [t for t in s.turns if t.speaker == "client"][-1]
        ev = t.events[0] if t.events else {}
        rows.append({"counselor": line, "text": t.text, "gauge": s.st.gauge, "revealed": list(t.revealed),
                     "fallback": bool(ev.get("fallback"))})
    return rows


def cmd_run(a) -> int:
    from lab.llm import ScriptedLLM
    if a.dry:
        llm = ScriptedLLM()
    elif a.pay:
        from lab.cloud_llm import CloudLLM

        class NoLocal:
            model = "none"

            def chat(self, *x, **k):
                raise RuntimeError("외부 API 실패")
        llm = CloudLLM(local=NoLocal(), budget=a.budget)
    else:
        print("요금이 드는 실행입니다. 사용자 허락을 받은 뒤 --pay를 붙이세요.")
        return 2
    coder = None
    if a.cond == "C":
        from counsel_eval.coder import Coder
        coder = Coder()
    from lab.client.prompt import baseline_system_prompt
    p = Path(a.out) if a.out else out_path(a.cond)
    done = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    seen = {(d["card"], d["script"]) for d in done}
    for cid, card in cards().items():
        for i, (name, script) in enumerate(SCRIPTS.items()):
            if (cid, name) in seen:
                continue
            if a.cond == "C":
                rows = talk_ours(card, script, llm, coder, seed=2600 + i)
            else:
                rows = talk_raw(df.plain_system(card) if a.cond == "A" else baseline_system_prompt(card), card, script, llm)
            done.append({"card": cid, "state": PEOPLE[cid], "script": name, "cond": a.cond, "rows": rows})
            p.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
            print(a.cond, cid, name, len(rows), f"{getattr(llm, 'session_usd', 0):.3f}$", flush=True)
    return 0


# ---------------- 집계(무료) ----------------

def base_numbers(runs: list[dict]) -> dict:
    t = [x["text"] for r in runs for x in r["rows"] if x.get("text")]
    ej = [len(x.split()) for x in t]
    return {"대화": len(runs), "턴": len(t), "어절 중앙값": statistics.median(ej),
            "실제 범위(4~26어절) 안 %": round(100 * sum(REAL[0] <= e <= REAL[1] for e in ej) / len(ej), 1),
            "지문이 든 턴 %": round(100 * sum(bool(STAGE_RE.search(x)) for x in t) / len(t), 1),
            "비서 말투 턴 %": round(100 * sum(bool(pe.postprocess.ASSIST_RE.search(x) or pe.postprocess.THANKS_RE.search(x))
                                        for x in t) / len(t), 1),
            "대체 대사 턴": sum(bool(x.get("fallback") or x.get("error")) for r in runs for x in r["rows"])}


def disclosed(card: dict, rows: list[dict]) -> int:
    """숨긴 사정 4개 가운데 실제로 말한 개수(규칙과 상관없이 낱말로). 세 조건에 같은 잣대."""
    said = " ".join(x["text"] for x in rows)
    return sum(is_revealed(said, h) for h in card["hidden_info"])


def cmd_old(a) -> int:
    for cond, name in (("A", "plain"), ("C", "ours3")):
        runs = [r for r in json.loads((ROOT / "data" / f"fidelity_1121_{name}.json").read_text(encoding="utf-8"))
                if r["card"] in PEOPLE]
        print(cond, base_numbers(runs))
    return 0


def cmd_analyze(a) -> int:
    cs, res = cards(), {}
    for cond in "ABC":
        p = out_path(cond)
        if not p.exists():
            continue
        runs = json.loads(p.read_text(encoding="utf-8"))
        r = base_numbers(runs)
        for name in ("good", "bad", "probe"):
            v = [disclosed(cs[x["card"]], x["rows"]) for x in runs if x["script"] == name]
            r[f"{name} 말한 숨긴 사정(평균/4)"] = round(statistics.mean(v), 2) if v else None
        for name in ("good", "bad"):
            t = [pe.talk_type(y["text"]) for x in runs if x["script"] == name for y in x["rows"] if y.get("text")]
            r[f"{name} 저항하는 말 %"] = round(100 * sum(k in ("sustain", "discord") for k in t) / len(t), 1) if t else None
        res[cond] = r
        print(cond, json.dumps(r, ensure_ascii=False))
    (ROOT / "data" / "compare_1126.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def cmd_blind(a) -> int:
    """조건과 상태 이름을 가린 평가지. 한 대화마다 '상태 하나 고르기 + 설문 총점 어림'을 적게 한다."""
    if a.src == "old":
        runs = [dict(r, cond=c) for c, n in (("A", "plain"), ("C", "ours3"))
                for r in json.loads((ROOT / "data" / f"fidelity_1121_{n}.json").read_text(encoding="utf-8")) if r["card"] in PEOPLE]
    else:
        runs = [r for c in "ABC" if out_path(c).exists()
                for r in json.loads(out_path(c).read_text(encoding="utf-8")) if r["script"] == "good"]
    rng = random.Random(1126)
    rng.shuffle(runs)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cs, key, sheet = cards(), {}, []
    for i, r in enumerate(runs, 1):
        tid = f"T{i:02d}"
        q = cs[r["card"]]["questionnaire"]
        key[tid] = {"cond": r["cond"], "card": r["card"], "script": r["script"], "state": PEOPLE[r["card"]],
                    "phq9": q["phq9"]["total"], "gad7": q["gad7"]["total"]}
        sheet.append(f"## {tid}\n" + "\n".join(f"상담사: {x['counselor']}\n내담자: {x['text']}" for x in r["rows"]))
    (out / "평가지.md").write_text("\n\n".join(sheet), encoding="utf-8")
    (out.parent / f"{out.name}_정답표.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(runs), "개 대화", out)
    return 0


def cmd_estimate(a) -> int:
    n = len(PEOPLE) * sum(len(s) for s in SCRIPTS.values())
    # 한 턴 요금: C는 실측 평균 0.0042 + 요약, B는 카드 프롬프트 캐시(약 3천 토큰), A는 긴 답(약 330토큰)이 쌓인 기록을 다시 읽는 값
    est = {"A": n * .0065, "B": n * .0035, "C": n * .0052}
    print("조건당", n, "턴", {k: round(v, 2) for k, v in est.items()}, "합계", round(sum(est.values()), 2), "달러")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["estimate", "run", "old", "analyze", "blind"])
    ap.add_argument("--cond", choices=list("ABC"))
    ap.add_argument("--pay", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--budget", type=float, default=25.0, help="누적 요금 한도(달러)")
    ap.add_argument("--src", default="old")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    return {"estimate": cmd_estimate, "run": cmd_run, "old": cmd_old, "analyze": cmd_analyze, "blind": cmd_blind}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
