"""같은 회기를 다섯 번 채점하면 점수가 같은가(비교기준 6번). 순정 Sonnet과 우리 규칙 판정을 견준다.

회기는 compare_1126_C.json의 good 대본(P2·P3·P6). 순정에게는 회기 글과 채점할 항목만 준다.
실행: python -X utf8 tools/compare_grade.py --pay   (요금 약 0.1달러)   /   --show (저장한 결과 보기)
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
OUT = ROOT / "data" / "compare_1126_grade.json"
ASK = ("너는 상담 수련생의 회기를 채점하는 평가자다. 아래 회기에서 상담사의 말만 보고 채점해라. "
       'JSON 한 줄로만 답한다: {"total": 0~100 총점, "open_q": 열린 질문 수, "reflect": 반영 수, "advice": 허락 없는 조언 수}')


def sessions() -> list[dict]:
    d = json.loads((ROOT / "data" / "compare_1126_C.json").read_text(encoding="utf-8"))
    return [x for x in d if x["script"] == "good" and x["card"] in ("P2", "P3", "P6")]


def ours(x: dict) -> dict:
    from counsel_eval.coder import Coder, TurnContext
    c, n = Coder(), {"open_q": 0, "reflect": 0, "advice": 0}
    prev = ""
    for r in x["rows"]:
        for s in c.classify(r["counselor"], TurnContext(prev_client=prev)):
            code = getattr(s, "code", "")
            n["open_q"] += code == "OQ"
            n["reflect"] += code in ("SR", "CR", "SUM")
            n["advice"] += code == "PWOP"
        prev = r["text"]
    return n


def main() -> int:
    if "--pay" in sys.argv:
        from lab.cloud_llm import CloudLLM, parse_json

        class NoLocal:
            model = "none"

            def chat(self, *a, **k):
                raise RuntimeError("외부 API 실패")
        llm = CloudLLM(local=NoLocal(), budget=30)
        res = []
        for x in sessions():
            body = "\n".join(f"상담사: {r['counselor']}\n내담자: {r['text']}" for r in x["rows"])
            got = []
            for _ in range(5):
                try:
                    got.append(parse_json(llm.chat([{"role": "system", "content": ASK}, {"role": "user", "content": body}], purpose="eval")))
                except Exception as e:      # noqa: BLE001
                    got.append({"error": str(e)[:80]})
            res.append({"card": x["card"], "plain": got, "ours": [ours(x) for _ in range(5)]})
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{llm.session_usd:.3f}$")
    for r in json.loads(OUT.read_text(encoding="utf-8")):
        for k in ("total", "open_q", "reflect", "advice"):
            v = [g[k] for g in r["plain"] if k in g]
            print(r["card"], k, "순정", v, f"폭 {max(v) - min(v)} 표준편차 {statistics.pstdev(v):.2f}" if v else "", "우리", [o.get(k) for o in r["ours"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
