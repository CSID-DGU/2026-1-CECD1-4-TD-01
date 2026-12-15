"""사람 이중 코딩용 문장 시트를 만든다(상담 기술 판정 정확도 검증). 외부 API를 쓰지 않는다.

문장 출처: AI허브 '16. 심리상담 데이터' Validation 묶음의 상담사 문단(실제 상담자 말). 규칙 코더는 이 묶음으로 만든 적이 없다.
뽑는 법: 문단을 문장으로 나눈 뒤 규칙 코더의 판정별로 층을 나눠 정해진 수만큼 무작위로 뽑는다(드문 코드도 충분히 들어가게).
         코더 판정은 시트에 넣지 않는다(채점자가 보면 따라가게 된다). 정답 대조용 키는 따로 저장한다.
지키는 선: 시트에는 원문 문장이 들어가므로 data/gold_private/ 에만 두고 공유 zip에서 뺀다(tools/make_share.py).
           팀 안에서 코딩용으로만 쓰고 판넬·보고서에는 숫자만 쓴다.

실행: .venv/Scripts/python tools/make_gold_sheet.py [--n 200] [--seed 7]
결과: data/gold_private/gold_sheet_A.csv, gold_sheet_B.csv(같은 문장, 빈 코드 칸), gold_key.json(규칙 판정)
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from build_counsel_data import load  # noqa: E402
from counsel_eval import segment  # noqa: E402
from counsel_eval.coder import Coder, TurnContext, strip_wrap_quotes  # noqa: E402

DATA = ROOT / "data" / "raw_counsel16" / "16.심리상담 데이터" / "3.개방데이터" / "1.데이터" / "Validation" / "02.라벨링데이터"
OUT = ROOT / "data" / "gold_private"
# 판정별 목표 수(합 200). 모자라면 OTHER로 채운다
QUOTA = {"OQ": 25, "CQ": 25, "SR": 25, "CR": 25, "SUM": 8, "AF": 15, "GI": 20, "PWOP": 12, "PWP": 5,
         "SEEK": 8, "EMPH": 6, "CON": 6, "OTHER": 20}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    coder = Coder()
    pool: dict[str, list[dict]] = {}
    for f in sorted(DATA.rglob("*.json")):
        d = load(f)          # 원본 일부는 앞에 잡문자·깨진 summary가 있어 고쳐 읽는다
        prev_client = ""
        for p in d["paragraph"]:
            text = str(p.get("paragraph_text") or "").strip()
            if p.get("paragraph_speaker") != "상담사":
                if text:
                    prev_client = text
                continue
            if not text:
                continue
            ctx = TurnContext(prev_client=prev_client)
            sents = segment.split(strip_wrap_quotes(text))
            coded = [coder.code_sentence(s, ctx) for s in sents]
            for i, c in enumerate(coded):
                if len(c.text) < 4 and c.code == "OTHER":
                    continue        # '네.' 같은 맞장구는 몇 개만(아래 OTHER 몫에서)
                before = " ".join(x.text for x in coded[max(0, i - 2):i])
                pool.setdefault(c.code, []).append({
                    "ref": f"{f.stem}#{p.get('index')}#{i}", "class": d.get("class"),
                    "prev_client": prev_client[-160:], "before": before[-160:], "text": c.text,
                    "rule_code": c.code, "rule_tags": c.tags, "rule_id": c.rule_id})
    rng = random.Random(a.seed)
    picked = []
    for code, k in QUOTA.items():
        items = pool.get(code, [])
        picked += rng.sample(items, min(k, len(items)))
    rest = [x for x in pool.get("OTHER", []) if x not in picked]
    while len(picked) < a.n and rest:
        picked.append(rest.pop(rng.randrange(len(rest))))
    rng.shuffle(picked)
    OUT.mkdir(parents=True, exist_ok=True)
    for who in ("A", "B"):
        with open(OUT / f"gold_sheet_{who}.csv", "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["번호", "앞 내담자 말(끝부분)", "같은 문단 앞 문장", "판정할 문장", "코드", "메모"])
            for i, x in enumerate(picked, 1):
                w.writerow([i, x["prev_client"], x["before"], x["text"], "", ""])
    key = [{"no": i, **{k: v for k, v in x.items() if k not in ("prev_client", "before", "text")}}
           for i, x in enumerate(picked, 1)]
    (OUT / "gold_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print("뽑은 문장", len(picked), Counter(x["rule_code"] for x in picked))
    print("후보 수", {k: len(v) for k, v in pool.items()})
    print("저장:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
