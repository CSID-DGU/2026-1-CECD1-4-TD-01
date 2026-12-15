"""실제 상담사 말(AI허브 16)을 저항값 규칙에 넣어, 값이 내려감·그대로·올라감이 얼마씩인지 센다.

외부 API를 쓰지 않고, 원문 발화는 찍지 않는다(비율만). 회기마다 앞부분 인사를 빼고 상담사 말 20번까지 본다.
맞장구("네")와 6자 미만은 뺀다. 저항은 중간(시작 58)으로 본다.
실행: .venv/Scripts/python -P -E tools/gauge_real.py [--n 30] [--seed 3]
"""
from __future__ import annotations

import argparse
import collections
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import analyze_session_flow as flow  # noqa: E402
from counsel_eval import config, segment  # noqa: E402
from counsel_eval.coder import Coder, TurnContext  # noqa: E402
from lab.rules import gauge, session_arc  # noqa: E402

TURNS, SKIP, RES = 20, 8, "medium"


def run(d: dict, coder: Coder) -> tuple[list[tuple[str, str]], int]:
    conf = config.constants()["classifier"]["conf_min"]
    g, cl, last, styles, since, out = gauge.start_value(RES), [], [], [], 99, []
    for t in flow.turns_of(d)[SKIP:]:
        if t["who"] == "L":
            cl.append(t["text"][:600])
            continue
        if not cl or t["bc"] or len(t["text"]) < 6:
            continue
        text = t["text"][:600]
        coded = coder.classify(text, TurnContext(prev_client=cl[-1], earlier_client=cl[-3:-1][::-1]))
        styles.append(session_arc.style_of({c.code for c in coded if c.conf >= conf}))
        ctx = gauge.GaugeCtx(set().union(*(segment.content_words(x) for x in cl[-3:])),
                             set().union(*(segment.emotion_words(x) for x in cl[-3:])), last[-3:], turns_since_rise=since,
                             open_run=session_arc.run_length(styles, "OQ") if styles[-1] == "OQ" else 0,
                             ask_run=session_arc.ask_run(styles))
        r = gauge.step(g, coded, ctx, RES)
        since = 0 if r.event.startswith("rise") else since + 1
        g = r.value
        out.append(("내려감" if r.event in ("step", "rise_small", "rise_big") else "올라감" if r.event != "none" else "그대로", r.why[0]))
        last.append(text)
        if len(out) >= TURNS:
            break
    return out, 100 - g


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--root", default=str(ROOT / "data" / "raw_counsel16"))
    a = ap.parse_args()
    files = sorted(Path(a.root).rglob("*.json"))
    random.Random(a.seed).shuffle(files)
    coder, kinds, why, ends = Coder(), collections.Counter(), collections.Counter(), []
    for fp in files:
        if len(ends) >= a.n:
            break
        try:
            d = json.loads(fp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or not isinstance(d.get("paragraph"), list):
            continue
        if sum(t["who"] == "C" for t in flow.turns_of(d)) < flow.MIN_TURNS:
            continue
        rows, end = run(d, coder)
        ends.append(end)
        kinds.update(k for k, _ in rows)
        why.update(rows)
    n = sum(kinds.values())
    print(f"회기 {len(ends)}개, 상담사 말 {n}번: " + ", ".join(f"{k} {100 * kinds[k] / n:.1f}%" for k in ("내려감", "그대로", "올라감")))
    for (k, w), v in why.most_common(16):
        print(f"  {100 * v / n:5.1f}%  {k}  {w}")
    ends.sort()
    q = lambda p: ends[int(p * (len(ends) - 1))]  # noqa: E731
    print(f"20번 뒤 저항(시작 {100 - gauge.start_value(RES)}): 25% {q(.25)}, 중앙값 {q(.5)}, 75% {q(.75)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
