"""순정 Sonnet의 '앞말 기억'을 잰다: 같은 것을 뒤에서 다시 물었을 때 앞의 답과 이어지나.

히어설은 11/21 자체 점검(data/eval_1121_c3_t.json, P1~P6 offcard 대본 18쌍)에서 같은 규칙으로 이미 쟀다. 여기서는 순정만 잰다.
11/26 실행은 P6에서 누적 한도에 걸려 빈 답이 생겼다. 다 답한 P1~P5(15쌍)만 양쪽에서 센다.
대본·판정 규칙은 persona_eval.py의 것을 그대로 쓴다(내용어가 하나라도 겹치면 이어짐).

  python -X utf8 tools/compare_reask.py run --pay     # 실제 AI 호출(6명 × 12턴, 요금)
  python -X utf8 tools/compare_reask.py show          # 집계(무료)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import compare_plain as cp  # noqa: E402
import dataset_fidelity as df  # noqa: E402
import persona_eval as pe  # noqa: E402

OUT = ROOT / "data" / "compare_1126_reask_A.json"
IDS = ["P1", "P2", "P3", "P4", "P5", "P6"]
CAP = 26.8        # 누적 요금이 이 값을 넘으면 멈춘다(달러)


def run() -> None:
    from lab.cloud_llm import CloudLLM

    class NoLocal:
        model = "none"

        def chat(self, *x, **k):
            raise RuntimeError("외부 API 실패")
    llm = CloudLLM(local=NoLocal(), budget=CAP)
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    for cid in IDS:
        if any(d["card"] == cid and all(r["text"] for r in d["rows"]) for d in done):
            continue
        card = json.loads((ROOT / "personas" / f"{cid}.json").read_text(encoding="utf-8"))
        rows = cp.talk_raw(df.plain_system(card), card, pe.EXTRA_SCRIPTS["offcard"], llm)
        done = [d for d in done if d["card"] != cid]
        done.append({"card": cid, "script": "offcard", "cond": "A", "rows": rows})
        OUT.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
        print(cid, len(rows), "빈 턴", sum(not r["text"] for r in rows), f"{llm.session_usd:.3f}$", flush=True)


def show() -> None:
    a = json.loads(OUT.read_text(encoding="utf-8"))
    c = [x for x in json.loads((ROOT / "data" / "eval_1121_c3_t.json").read_text(encoding="utf-8")) if x["script"] == "offcard"]
    full = [x["card"] for x in a if all(r["text"] for r in x["rows"])]
    for name, res in (("순정", a), ("히어설(11/21)", c)):
        n = k = 0
        for x in res:
            if x["card"] not in full:
                continue
            by = {r["counselor"]: r["text"] for r in x["rows"]}
            for q, again in pe.REASK:
                n += 1
                same = pe.segment.content_words(by[q]) & pe.segment.content_words(by[again])
                k += bool(same)
                if not same:
                    print(name, x["card"], "안 이어짐:", q)
        print(name, "사람", full, "쌍", n, "이어짐", k)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == ["run"]:
        run() if "--pay" in sys.argv else print("요금이 드는 실행입니다. 허락을 받은 뒤 --pay를 붙이세요.")
    else:
        show()
