"""비밀이 하나씩 나오는지, 회기가 상담사 말을 따라 6단계로 가는지 규칙만으로 확인한다(AI 없이, 준비된 대사).

회기 유형: 모범(묻고 되짚기) / 질문만 / 맞장구만(상담사가 이끌지 않음) / 조언 / 모범 중간에 조언 1번. 프리셋 8명 × 5유형.
확인 기준
- 한 턴에 항목 하나, 다음 항목까지 2턴 이상, 카드 순서대로, 저항이 문턱 아래일 때만
- 모범: 항목이 절반 넘게 나오고 여섯 단계를 건너뛰지 않고 다 지남. 마음 탐색(전)이 오는 자리가 회기의 20~64%
  (실제 상담 1,219회기의 가운데 절반, 가운데 값 36%)
- 모범 중 조언 1번(실수): 항목 2개 이상, 끝에는 시작보다 저항이 낮음
- 질문만: 항목 2개 이하, 되짚기·전이 오지 않음 / 맞장구만: 항목 0개, 기에서 멈춤 / 조언: 항목 1개 이하
- 내담자 행동이 3번 연속 같지 않음
실행: .venv/Scripts/python -P -E tools/flow_check.py [--show P2]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from counsel_eval import segment  # noqa: E402
from counsel_eval.coder import Coder  # noqa: E402
from lab.llm import ScriptedLLM  # noqa: E402
from lab.rules import hidden_items, session_arc  # noqa: E402
from lab.session import Session  # noqa: E402

IDS = ["P1", "P2", "P2a", "P2b", "P3", "P4", "P5", "P6"]
TURNS = 22
REAL = {"승": .08, "승2": .26, "전": .36, "전2": .64, "결": .75}      # 실제 상담에서 그 단계가 시작된 자리(가운데 값)
OPEN = ["요즘 어떻게 지내고 계신지 들려주시겠어요?", "어떤 점이 가장 마음에 걸리세요?", "그때 어떤 마음이 드셨어요?",
        "그 일이 지금은 어떻게 느껴지세요?", "그럴 때는 어떻게 지내세요?", "그 생각은 언제부터 드셨어요?"]
FORMS = ["{n} 이야기를 하시면서 마음이 많이 무거우셨군요.", "{n} 때문에 많이 지치셨을 것 같아요.", "{n} 생각이 자꾸 나서 답답하셨겠어요.",
         "{n} 일이 혼자 감당하기 버거우셨군요."]
WORK = "그 마음을 조금 덜어 줄 만한, 작게 해 볼 수 있는 일이 있다면 무엇일까요?"
BACK = ["네.", "음, 그렇군요.", "아 네.", "네, 그러셨군요."]
ADVICE = ["운동을 해 보세요.", "긍정적으로 생각하셔야죠.", "부모님 말씀이 맞죠.", "일찍 주무세요.", "그 정도는 다들 겪어요."]
CLOSE = "오늘 이야기를 정리해 볼게요. 다음 시간에는 어떤 이야기를 더 해 보고 싶으세요?"


def reflect(s: Session, k: int) -> str:
    last = [t for t in s.turns if t.speaker == "client"][-1].text
    nouns = [n for x in segment.split(last) for n in x.nouns if len(n) >= 2]
    return FORMS[k % len(FORMS)].format(n=(nouns or ["그"])[-1])


def line(kind: str, s: Session, k: int) -> str:
    if k == TURNS - 1:
        return CLOSE
    if kind == "질문만":
        return OPEN[k % len(OPEN)]
    if kind == "맞장구만":
        return BACK[k % len(BACK)]
    if kind == "조언":
        return ADVICE[k % len(ADVICE)] if k else OPEN[0]
    if kind == "실수" and k == 10:
        return ADVICE[0]
    last = [t for t in s.turns if t.speaker == "client"][-1]
    if last.crisis_cue:
        return "혹시 죽고 싶다는 생각까지 드신 적이 있으세요?"
    if k % 3 == 0 and s.st.arc == "전" and k >= 12:
        return WORK
    return OPEN[(k // 3) % len(OPEN)] if k % 3 == 0 else reflect(s, k)


def run(card: dict, kind: str, seed: int = 7, show: bool = False) -> dict:
    s = Session(session_id=f"flow-{kind}", card=card, llm=ScriptedLLM(), coder=Coder(), mode="eval", seed=seed)
    s.begin()
    its = {it["id"]: it for it in hidden_items.items(card)}
    out = {"reveals": [], "phases": [], "acts": [], "bad": [], "resist": [100 - s.st.gauge]}
    for k in range(TURNS):
        text = line(kind, s, k)
        s.counselor_turn(text)
        ct = [t for t in s.turns if t.speaker == "client"][-1]
        ev = ct.events[0]
        out["phases"].append(ev["phase"])
        out["acts"].append(ev["act"])
        out["resist"].append(100 - s.st.gauge)
        if len(ct.revealed) > 1:
            out["bad"].append(f"{k + 1}턴에 항목 {len(ct.revealed)}개")
        for h in ct.revealed:
            if s.st.gauge < its[h]["threshold"]:
                out["bad"].append(f"{k + 1}턴 {h} 문턱 전에 나옴")
            out["reveals"].append((k + 1, h))
        if show:
            print(f"{k + 1:2d} [{ev['phase']}] 저항 {100 - s.st.gauge:3d} {','.join(ct.revealed):6s} {ev['act']:9s} 상: {text}\n"
                  f"{'':26s}내: {ct.text}")
        if s.st.client_ended:
            break
    gaps = [b - a for (a, _), (b, _) in zip(out["reveals"], out["reveals"][1:])]
    if any(g < 2 for g in gaps):
        out["bad"].append(f"간격 {gaps}")
    order = [its[h]["order"] for _, h in out["reveals"]]
    if order != list(range(1, len(order) + 1)):
        out["bad"].append(f"순서 {order}")
    if any(a == b == c for a, b, c in zip(out["acts"], out["acts"][1:], out["acts"][2:])):
        out["bad"].append("같은 행동 3번 연속")
    out["total"] = len(its)
    out["arc"] = session_arc.summarize(out["phases"])
    return out


def judge(kind: str, r: dict) -> list[str]:
    bad, n, arc = list(r["bad"]), len(r["reveals"]), r["arc"]
    if arc["backward"]:
        bad.append("단계가 되돌아감")
    if kind == "모범":
        if n * 2 <= r["total"]:
            bad.append(f"항목 {n}/{r['total']}")
        miss = [p for p in session_arc.PHASES if p not in arc["reached"]]
        if miss:
            bad.append(f"못 지난 단계 {miss}")
        elif not 0.2 <= arc["turn_pos"] <= 0.64:
            bad.append(f"전 자리 {arc['turn_pos']}")
    elif kind == "실수" and (n < 2 or r["resist"][-1] >= r["resist"][0]):
        bad.append(f"항목 {n}/{r['total']}")
    elif kind == "질문만" and (n > 2 or {"승2", "전"} & set(arc["reached"])):
        bad.append(f"항목 {n}, {arc['reached']}")
    elif kind == "맞장구만" and (n or set(r["phases"][:-1]) != {"기"}):
        bad.append(f"항목 {n}, {arc['reached']}")
    elif kind == "조언" and n > 1:
        bad.append(f"항목 {n}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--show")
    a = ap.parse_args()
    load = lambda c: json.loads((ROOT / "personas" / f"{c}.json").read_text(encoding="utf-8"))  # noqa: E731
    if a.show:
        run(load(a.show), "모범", show=True)
        return 0
    fails, starts = 0, {}
    for c in IDS:
        card = load(c)
        print(f"{c} (저항 {card['conditions']['resistance']}, 항목 {len(hidden_items.items(card))}개, "
              f"문턱 저항 {[100 - it['threshold'] for it in hidden_items.items(card)]})")
        for kind in ("모범", "질문만", "맞장구만", "조언", "실수"):
            r = run(card, kind)
            b = judge(kind, r)
            fails += bool(b)
            if kind == "모범":
                for p in session_arc.PHASES[1:]:
                    if p in r["phases"]:
                        starts.setdefault(p, []).append(r["phases"].index(p) / len(r["phases"]))
            print(f"  {'통과' if not b else '확인 필요'} {kind}: 항목 {len(r['reveals'])}/{r['total']} {[t for t, _ in r['reveals']]}턴, "
                  f"저항 {r['resist'][0]}→{r['resist'][-1]}, {session_arc.spans(r['phases'])} {'; '.join(b)}")
    print("모범 회기에서 단계가 시작된 자리(가운데 값, 괄호는 실제 상담):",
          ", ".join(f"{session_arc.LABEL[p]} {100 * statistics.median(v):.0f}% ({100 * REAL[p]:.0f}%)" for p, v in starts.items()))
    print("확인 필요", fails)
    return fails


if __name__ == "__main__":
    raise SystemExit(main())
