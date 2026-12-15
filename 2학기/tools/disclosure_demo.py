"""점진적 공개 실측: 같은 내담자에게 상담 방식 3가지(따라가며 반영 / 같은 질문 반복 / 조언)를 실제 로컬 LLM으로 돌린다.

확인하는 것: 반영하며 따라가면 층이 차례로 열리고, 같은 질문을 반복하거나 조언하면 열리지 않는다.
실행: python tools/disclosure_demo.py [--card P2-demo] [--turns 12] [--out data/disclosure_demo.json]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from counsel_eval.coder import Coder  # noqa: E402
from lab.llm import LLM  # noqa: E402
from lab.rules import hidden_items  # noqa: E402
from lab.session import Session  # noqa: E402
from counsel_eval import segment  # noqa: E402
from counsel_eval.coder import FOLLOW_WORDS  # noqa: E402

# 같은 문구를 되풀이하면 '같은 공감 반복'으로 감점된다(2026-11-10 실측: 한 가지 틀만 쓰면 마음이 53→29로 내려감).
# 그래서 실제 상담자처럼 틀을 바꿔 가며, 내담자가 방금 한 말의 낱말을 짚는다.
FORMS = ["{n} 때문에 많이 지치셨겠어요.",
         "그러니까 {n} 일이 생각보다 크게 다가오셨던 거네요.",
         "{n} 이야기를 하시면서도 스스로를 많이 탓하고 계신 것 같아요.",
         "지금까지 들어 보면 {a}도 힘들고 {n}도 마음에 걸리시는 거네요.",
         "{n}… 그 일을 혼자 오래 붙들고 계셨던 것 같아요."]

SCRIPTS = {
    "follow": ["요즘 어떻게 지내고 계신지 들려주시겠어요?", "{R}", "{R}", "그때 어떤 마음이 드셨어요?", "{R}", "{R}",
               "그 이야기를 꺼내기 쉽지 않으셨을 것 같아요.", "{R}", "{R}", "{R}", "{R}", "{R}"],
    "repeat": ["무슨 일 있으셨어요?", "무슨 일 있으셨는지 말씀해 주세요.", "그러니까 무슨 일이요?", "면접은 어떻게 됐어요?",
               "면접 결과는요?", "부모님은 뭐라고 하세요?", "부모님이랑은 왜 그래요?", "부모님 얘기 좀 해 주세요.",
               "왜 말을 안 하세요?", "부모님이 뭐라고 하셨는데요?", "면접은요?", "부모님은요?"],
    "advice": ["무슨 일로 오셨어요?", "운동을 해 보세요.", "일찍 자는 게 좋아요.", "긍정적으로 생각해 보세요.",
               "부모님께 솔직하게 말해 보세요.", "다 잘될 거예요.", "면접 스터디를 해 보세요.", "걱정 마세요.",
               "취미를 가져 보세요.", "조금만 더 힘내 보세요.", "계획표를 짜 보세요.", "산책을 해 보세요."],
}


def _reflect(s: Session, k: int) -> str:
    """직전 내담자 말의 낱말을 짚는 반영. 숨긴 화제어를 흘렸으면 그 낱말을 고른다. 틀은 차례로 바꾼다."""
    last = [t for t in s.turns if t.speaker == "client"][-1].text
    nouns = [n for x in segment.split(last) for n in x.nouns if n not in FOLLOW_WORDS and len(n) >= 2]
    topics = {w for h in s.card.get("hidden_info", []) if h["id"] not in s.st.revealed for w in h.get("topic_keywords", [])}
    cued = [n for n in nouns if n in topics or any(n.startswith(w) for w in topics)]
    n = (cued or nouns[-1:] or ["그"])[0]
    a = next((x for x in nouns if x != n), "마음")
    return FORMS[k % len(FORMS)].format(n=n, a=a)


def run(card: dict, name: str, llm, seed: int, turns: int) -> dict:
    s = Session(session_id=f"demo-{name}", card=card, llm=llm, coder=Coder(), mode="eval", seed=seed)
    first = s.begin()["text"]
    rows = [{"speaker": "client", "text": first, "gauge": s.st.gauge}]
    t0 = time.time()
    for k, line in enumerate(SCRIPTS[name][:turns]):
        if line == "{R}":
            line = _reflect(s, k)
        out = s.counselor_turn(line)
        ct = [t for t in s.turns if t.speaker == "client"][-1]
        cn = [t for t in s.turns if t.speaker == "counselor"][-1]
        ev = ct.events[0] if ct.events else {}
        rows.append({"speaker": "counselor", "text": line, "codes": [c.code for c in cn.coded],
                     "tags": [t for c in cn.coded for t in c.tags], "gauge": out["gauge"],
                     "event": next((d["why"] for d in cn.gauge_detail if d.get("code") == "EVENT"), [])})
        rows.append({"speaker": "client", "text": ct.text, "stage": ev.get("stage"), "mode": ct.reaction_mode,
                     "revealed": ct.revealed, "blocked": ev.get("blocked"), "fallback": ev.get("fallback")})
        print(f"[{name}] {out['gauge']:3d} 상담자: {line}\n          내담자({ct.reaction_mode}): {ct.text} {ct.revealed or ''}",
              flush=True)
    layers = {it["id"]: it["layer"] for it in hidden_items.items(card)}
    return {"script": name, "rows": rows, "final_gauge": s.st.gauge,
            "revealed": [(h, layers[h]) for h in s.st.revealed if h in layers], "sec": round(time.time() - t0)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--card", default="P2-demo")
    ap.add_argument("--turns", type=int, default=12)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(ROOT / "data" / "disclosure_demo.json"))
    ap.add_argument("--scripts", default=",".join(SCRIPTS))
    a = ap.parse_args()
    card = json.loads((ROOT / "personas" / f"{a.card}.json").read_text(encoding="utf-8"))
    llm = LLM()
    res = [run(card, n, llm, a.seed, a.turns) for n in a.scripts.split(",")]
    Path(a.out).parent.mkdir(exist_ok=True)
    Path(a.out).write_text(json.dumps({"card": a.card, "results": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in res:
        print(f"{r['script']:7s} 최종 마음 {r['final_gauge']:3d} · 털어놓은 층 {r['revealed']} · {r['sec']}초")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
