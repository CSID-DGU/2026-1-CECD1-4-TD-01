"""기준 1: 즉석 생성(직접 조합) 페르소나가 설문 점검을 5번 안에 통과하는가(docs/research/11_판단기준.md).

실행: python tools/gen_check.py --n 8 [--cloud]
카드는 personas/에 저장하지 않고 결과 요약만 data/gen_check_1121.json에 남긴다.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab.persona import generator  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--seed", type=int, default=21)
    ap.add_argument("--cloud", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "data/gen_check_1121.json"))
    a = ap.parse_args()
    llm = None
    if a.cloud:
        from lab.cloud_llm import CloudLLM
        llm = CloudLLM(local=None)
    conds = generator.stratified_sample(a.n, seed=a.seed, strata=("state",))[:a.n]
    rows = []
    for i, c in enumerate(conds):
        t0 = time.time()
        card = generator.generate(c, seed=a.seed * 100 + i, llm=llm, card_id=f"GC{i}")
        v = card["validation"]
        ok, why = generator.usable(card)
        rows.append({"cond": c, "passed": v["passed"], "usable": ok, "why": why,
                     "attempts": len(v.get("survey_attempts") or []), "source": v.get("narrative_source"),
                     "rule_errors": v["rule_errors"], "survey_errors": v.get("survey_errors"),
                     "totals": {x["name"]: x["totals"] for x in v.get("llm_survey") or []},
                     "sec": round(time.time() - t0, 1)})
        r = rows[-1]
        print(f"{i} {c['state']}/{c['style']}/{c['resistance']}/{c['age_band']}: "
              f"{'통과' if r['usable'] else '실패 ' + why} 시도 {r['attempts']} {r['totals']} {r['sec']}s", flush=True)
    n_ok = sum(r["usable"] for r in rows)
    out = {"n": len(rows), "usable": n_ok, "rows": rows, "llm": getattr(llm, "model", None)}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"통과 {n_ok}/{len(rows)}")
    return 0 if n_ok == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
