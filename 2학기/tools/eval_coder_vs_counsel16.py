"""상담 기술 판정(규칙 코더)이 실제 상담 데이터의 전문가 라벨과 얼마나 맞는지 잰다. 외부 API를 쓰지 않는다.

데이터: AI허브 '16. 심리상담 데이터'(개방데이터). 상담사 문단마다 상담 기법 라벨(0/1)이 붙어 있다.
        규칙 코더는 이 라벨로 만들거나 고친 적이 없다(build_counsel_data.py는 내담자 쪽 분석에만 씀).
기본은 Validation 묶음(176회기). --split Training 으로 학습 묶음도 볼 수 있다.

대응(결과를 보기 전에 정해 둔 것. 바꾸면 그 사실을 보고서에 적는다):
  명료화·반영 clarification_reflection  ↔ 주 코드 SR·CR·SUM(단순·복합 반영, 요약)
  공감·지지   sympathy_support          ↔ 주 코드 AF(인정) 또는 태그 EMO_REFLECT(감정 반영)·NORMALIZE(정상화)
  정보 주기   information_provision     ↔ 주 코드 GI(정보 제공)
판정 단위: 상담사 문단 1개. 문단 안 문장 중 하나라도 해당 코드면 '있음'.
지키는 선: 원문 발화를 결과 파일에 옮기지 않는다(재배포 금지). '파일명#문단 번호'와 0/1만 남긴다.

실행: .venv/Scripts/python tools/eval_coder_vs_counsel16.py [--split Validation] [--limit N]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from build_counsel_data import load  # noqa: E402
from counsel_eval.coder import Coder, TurnContext  # noqa: E402

DATA = ROOT / "data" / "raw_counsel16" / "16.심리상담 데이터" / "3.개방데이터" / "1.데이터"
OUT = ROOT / "data"

MAP = {
    "clarification_reflection": {"codes": {"SR", "CR", "SUM"}, "tags": set(), "name": "명료화·반영"},
    "sympathy_support": {"codes": {"AF"}, "tags": {"EMO_REFLECT", "NORMALIZE"}, "name": "공감·지지"},
    "information_provision": {"codes": {"GI"}, "tags": set(), "name": "정보 주기"},
}


def stats(pairs: list[tuple[int, int]]) -> dict:
    tp = sum(1 for g, p in pairs if g and p)
    fp = sum(1 for g, p in pairs if not g and p)
    fn = sum(1 for g, p in pairs if g and not p)
    tn = sum(1 for g, p in pairs if not g and not p)
    n = len(pairs)
    po = (tp + tn) / n if n else 0
    pe = (((tp + fn) * (tp + fp)) + ((tn + fp) * (tn + fn))) / (n * n) if n else 0
    kappa = (po - pe) / (1 - pe) if pe < 1 else None
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else None
    r = lambda x: None if x is None else round(x, 3)  # noqa: E731
    return {"n": n, "label_rate": r((tp + fn) / n), "pred_rate": r((tp + fp) / n), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "agree": r(po), "kappa": r(kappa), "precision": r(prec), "recall": r(rec), "f1": r(f1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="Validation")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    files = sorted((DATA / a.split / "02.라벨링데이터").rglob("*.json"))
    if a.limit:
        files = files[:a.limit]
    coder = Coder()
    rows, t0 = [], time.time()
    for fi, f in enumerate(files):
        d = load(f)          # 원본 일부는 앞에 잡문자·깨진 summary가 있어 고쳐 읽는다
        prev_client, earlier = "", []
        for p in d["paragraph"]:
            text = str(p.get("paragraph_text") or "").strip()
            if p.get("paragraph_speaker") != "상담사":
                if text:
                    if prev_client:
                        earlier.insert(0, prev_client)
                    prev_client = text
                continue
            if not text:
                continue
            coded = coder.classify(text, TurnContext(prev_client=prev_client, earlier_client=earlier[:3]))
            codes = {c.code for c in coded}
            tags = {t for c in coded for t in c.tags}
            row = {"ref": f"{f.stem}#{p.get('index')}", "class": d.get("class"), "n_sent": len(coded),
                   "codes": sorted(codes), "rules": sorted({c.rule_id for c in coded})}
            for k, m in MAP.items():
                row["gold_" + k] = int(p.get(k, 0) == 1)
                row["pred_" + k] = int(bool(codes & m["codes"] or tags & m["tags"]))
            rows.append(row)
        if (fi + 1) % 20 == 0:
            print(f"{fi + 1}/{len(files)} 파일, 문단 {len(rows)}, {time.time() - t0:.0f}s", flush=True)
    res = {"split": a.split, "files": len(files), "paragraphs": len(rows), "map": {k: {"name": m["name"],
           "codes": sorted(m["codes"]), "tags": sorted(m["tags"])} for k, m in MAP.items()}, "overall": {}, "by_class": {}}
    for k in MAP:
        res["overall"][k] = stats([(r["gold_" + k], r["pred_" + k]) for r in rows])
        for cls in sorted({r["class"] for r in rows}):
            res["by_class"].setdefault(cls, {})[k] = stats([(r["gold_" + k], r["pred_" + k]) for r in rows if r["class"] == cls])
    out = OUT / f"coder_vs_counsel16_{a.split.lower()}.json"
    out.write_text(json.dumps({"result": res, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res["overall"], ensure_ascii=False, indent=1))
    print("저장:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
