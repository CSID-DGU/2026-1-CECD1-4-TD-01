"""'이 연습이 도움이 되는가'의 자동 대리 검사 2가지(docs/research/11_판단기준.md §5).

A. 점수 타당성(집단 차이): 채점이 공감·반영 회기를 조언·직면 회기보다 좋게 보나(AERA·APA·NCME 2014의 집단 비교 근거).
   채점은 상담자 말만 보므로 내담자는 미리 정한 대사(ScriptedLLM)로 돌린다. 요금 없음.
B. 피드백 실행 가능성: 조언 회기의 피드백(놓친 순간의 '이렇게 해 보기' 문장)대로 상담자 말을 바꿔 같은 내담자에게
   다시 돌리면 내담자 반응(털어놓은 이야기, 변화 대화, 마음 열림)이 나아지나(Hattie & Timperley 2007: 다음 행동을 알려 주는 피드백).
   --cloud면 내담자 대사를 외부 API로 만든다(요금 있음).

실행: python tools/helpful_check.py [--cloud] [--cards P2,P3,P4,P6]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import persona_eval as pe  # noqa: E402
from counsel_eval import report  # noqa: E402
from counsel_eval.coder import Coder  # noqa: E402
from lab.llm import LLMError, ScriptedLLM  # noqa: E402
from lab.rules import hidden_items  # noqa: E402
from lab.session import Session  # noqa: E402


def session(card, lines, llm, coder, seed=7):
    s = Session(session_id=f"hc-{card['id']}", card=card, llm=llm, coder=coder, mode="eval", seed=seed)
    s.begin()
    for line in lines:
        if s.st.client_ended:
            break
        s.counselor_turn(pe._reflect(s) if line == "{R}" else line)
    return s


def score_validity(cards, coder) -> dict:
    out = {}
    for cid, card in cards.items():
        row = {}
        for name in ("empathic", "reflective", "advice", "confront"):
            rep = session(card, pe.SCRIPTS[name], ScriptedLLM(), coder).end()
            m = rep["metrics"]
            row[name] = {"rq": (m["rq_ratio"] or {}).get("value"), "mina": (m["mina"] or {}).get("value"),
                         "missed": len(rep["missed"])}
        good, bad = [row["empathic"], row["reflective"]], [row["advice"], row["confront"]]
        rq = lambda r: r["rq"] if r["rq"] is not None else 0  # noqa: E731
        # 놓친 순간 개수는 판정에 넣지 않는다: 리포트가 최대 3개만 보여 줘서 대본 4종 모두 3으로 같았다(11/21 실측)
        row["ok"] = (min(rq(r) for r in good) > max(rq(r) for r in bad)
                     and min(r["mina"] for r in bad) > max(r["mina"] for r in good))
        out[cid] = row
    return {"by_card": out, "ok": all(r["ok"] for r in out.values())}


def client_outcome(s: Session) -> dict:
    rows = [t for t in s.turns if t.speaker == "client"][1:]
    talks = [pe.talk_type(t.text) for t in rows]
    n = max(1, len(rows))
    return {"revealed": hidden_items.count(s.card, s.st.revealed)[0], "gauge": s.st.gauge, "ended_by_client": s.st.client_ended,
            "change": round(talks.count("change") / n, 3), "sustain": round((talks.count("sustain") + talks.count("discord")) / n, 3)}


def feedback_followed(cards, llm, coder) -> dict:
    out = {}
    for cid, card in cards.items():
        base_lines = list(pe.SCRIPTS["advice"])
        s1 = session(card, base_lines, llm, coder)
        rep = s1.end()
        # 상담자 턴 번호 → 대본 줄 번호. 피드백이 짚은 문제(놓친 순간의 종류)와 같은 종류의 말을 회기 전체에서
        # 피드백 예시 문장으로 바꾼다. 놓친 순간 3개만 바꾸면 나머지 12줄의 같은 문제가 그대로 남아 차이가 안 났다(11/21 실측)
        turns = s1.turns
        cturns = [t for t in turns if t.speaker == "counselor"]
        kinds = {(mm["kind"], mm.get("tag")) for mm in rep["missed"]}
        fixed, used = list(base_lines), []

        def prev_client(t):
            before = [x for x in turns if x.speaker == "client" and x.idx < t.idx]
            return before[-1].text if before else ""
        for k, t in enumerate(cturns):
            if k >= len(fixed):
                break
            tags = {tag for c in t.coded for tag in c.tags}
            hit = next((kind for kind, tag in kinds
                        if (kind == "harmful" and tag in tags) or (kind == "advice_np" and tags & {"ADVISE_NP", "ORDER"})
                        or (kind == "shift" and "SHIFT" in tags)), None)
            mm = next((m for m in rep["missed"] if m.get("turn_idx") == t.idx), None)
            if mm and not hit:
                hit = mm["kind"]
            if not hit:
                continue
            ex = report.alternatives(hit, prev_client(t))
            if mm and mm.get("examples"):
                ex = mm["examples"]
            if ex:
                fixed[k] = ex[len(used) % len(ex)]
                used.append({"line": k, "kind": hit, "from": base_lines[k], "to": fixed[k]})
        s2 = session(card, fixed, llm, coder)
        before, after = client_outcome(s1), client_outcome(s2)
        better = (after["revealed"] >= before["revealed"] and after["gauge"] > before["gauge"]
                  and after["sustain"] <= before["sustain"])
        out[cid] = {"changed_lines": used, "before": before, "after": after, "better": better}
    return {"by_card": out, "ok": all(v["better"] for v in out.values()) if out else None}


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", default="P1,P2,P3,P4,P5,P6")
    ap.add_argument("--cloud", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "data/helpful_check_1121.json"))
    a = ap.parse_args()
    cards = {c: json.loads((ROOT / "personas" / f"{c}.json").read_text(encoding="utf-8")) for c in a.cards.split(",")}
    coder = Coder()
    res = {"A_score_validity": score_validity(cards, coder)}
    print("A 점수 타당성:", res["A_score_validity"]["ok"])
    for cid, r in res["A_score_validity"]["by_card"].items():
        print(" ", cid, {k: v for k, v in r.items()})
    llm = ScriptedLLM()
    if a.cloud:
        from lab.cloud_llm import CloudLLM

        class NoLocal:
            model = "none"

            def chat(self, *x, **k):
                raise LLMError("외부 API 실패, 로컬 모델 안 씀")
        llm = CloudLLM(local=NoLocal())
    res["B_feedback_followed"] = feedback_followed(cards, llm, coder)
    res["llm"] = getattr(llm, "model", "scripted")
    print("B 피드백대로 고치면 나아짐:", res["B_feedback_followed"]["ok"])
    for cid, r in res["B_feedback_followed"]["by_card"].items():
        print(" ", cid, "바꾼 줄", len(r["changed_lines"]), "전", r["before"], "후", r["after"], "→", r["better"])
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
