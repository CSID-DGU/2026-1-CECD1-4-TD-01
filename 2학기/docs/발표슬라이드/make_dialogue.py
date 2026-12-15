"""data/disclosure_demo.json(실제 LLM 실행)에서 대화 슬라이드용 발췌를 만든다 → scratchpad/dialogue_demo.json."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
d = json.loads(Path(r"F:\종설\data\disclosure_demo.json").read_text(encoding="utf-8"))
res = {r["script"]: r for r in d["results"]}
fol = res["follow"]["rows"]

# 상담자 행 → 태그(규칙 코더의 실제 판정)
NAME = {"OQ": "열린 질문", "CQ": "닫힌 질문", "SR": "단순 반영", "CR": "깊은 반영", "SUM": "요약", "AF": "인정",
        "EMPH": "공감", "PWOP": "허락 없는 조언", "GI": "정보", "OTHER": ""}
card = json.loads(Path(r"F:\종설\personas\%s.json" % d["card"]).read_text(encoding="utf-8"))
LAYER = {h["id"]: h.get("layer") for h in card["hidden_info"]}
turns = []
prev_g = None
for r in fol:
    if r["speaker"] == "counselor":
        codes = [c for c in r["codes"] if NAME.get(c)]
        tag = NAME[codes[0]] if codes else ""
        g = r["gauge"]
        delta = "" if prev_g is None or g == prev_g else f" · 마음 {prev_g}→{g}"
        prev_g = g
        turns.append({"speaker": "counselor", "text": r["text"], "tag": tag + delta, "good": True, "gauge": g})
    else:
        if prev_g is None:
            prev_g = r.get("gauge")
        lay = " · ".join(f"{LAYER.get(h)}층을 털어놓음" for h in r.get("revealed") or [])
        turns.append({"speaker": "client", "text": r["text"], "tag": lay, "good": True, "mode": r.get("mode")})

if "--dump" in sys.argv:
    for i, t in enumerate(turns):
        print(i, t["speaker"][:2], t.get("gauge", ""), t.get("mode", ""), t["text"], "|", t["tag"])
    for k, r in res.items():
        print(k, r["final_gauge"], r["revealed"], r["sec"])
    raise SystemExit

pick = [int(x) for x in sys.argv[1].split(",")] if len(sys.argv) > 1 else list(range(len(turns)))
out = {"title": "실제 실행 (로컬 EXAONE 3.5 7.8B · 저항 높은 내담자 · 발췌)",
       "turns": [x for k, i in enumerate(pick) for x in
                 ([{"speaker": "gap", "text": f"⋯ ({(i - pick[k - 1] - 1) // 2}턴 생략)"}] if k and i - pick[k - 1] > 1 else []) + [turns[i]]],
       "compare": [{"script": k, "final": r["final_gauge"], "layers": [x[1] for x in r["revealed"]], "sec": r["sec"],
                    "turns": sum(1 for x in r["rows"] if x["speaker"] == "counselor")} for k, r in res.items()]}
(HERE / "dialogue_demo.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok", len(out["turns"]))
