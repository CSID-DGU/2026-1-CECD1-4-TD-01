"""기계–인간 일치도 검증과 코드별 표시 등급(docs/research/03 §6.2).

입력: 사람 이중 코딩 골드셋 CSV(분류기 학습에 쓰지 않은 보유셋)
  열: session_id, text, prev(직전 내담자 발화), gold(평정자 1 또는 합의 코드), rater2(선택, 평정자 2 코드),
      gold_tags(선택, ';'로 구분), crisis(선택, 1이면 위기 맥락)
출력: 코드별 support·precision·recall·F1·κ(95% 세션 부트스트랩 CI)·세션 집계 ICC(2,1), 전체 ECE, 판정 보류율,
      안전 태그 재현율 → rules/display_tiers.yaml (A 공개 / B 집계만 / C 숨김)
등급 규칙
  A: κ ≥ .60 그리고 기계 κ ≥ 인간–인간 κ × .80(rater2가 있을 때) 그리고 세션 ICC ≥ .75
  B: .40 ≤ κ < .60 그리고 세션 ICC ≥ .75
  C: 그 밖(ICC < .75 또는 κ < .40)
  안전 태그(CRISIS_ASK 등): 재현율 ≥ .90이 아니면 규칙 보강 대상으로 표시
실행: python tools/validate_coder.py data/gold.csv [--write]
      python tools/validate_coder.py --golden   (tests/golden_sentences.yaml로 동작만 확인. 검증 근거로 쓰지 않음)
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from counsel_eval import config  # noqa: E402
from counsel_eval.classifier import default_model, expected_calibration_error  # noqa: E402
from counsel_eval.coder import Coder, TurnContext  # noqa: E402

SAFETY_TAGS = ["CRISIS_ASK", "CRISIS_DETAIL", "REFERRAL", "SAFETY_PLAN"]


def kappa(a: list, b: list) -> float | None:
    n = len(a)
    if n == 0:
        return None
    labels = set(a) | set(b)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(l) / n) * (b.count(l) / n) for l in labels)
    return None if pe == 1 else (po - pe) / (1 - pe)


def icc21(x: list[float], y: list[float]) -> float | None:
    """ICC(2,1) 절대 일치(Shrout & Fleiss 1979; Koo & Li 2016). 두 평정(기계, 사람) × n 세션."""
    n, k = len(x), 2
    if n < 3:
        return None
    rows = list(zip(x, y))
    grand = sum(x + y) / (n * k)
    rmeans = [(a + b) / 2 for a, b in rows]
    cmeans = [sum(x) / n, sum(y) / n]
    ssr = k * sum((m - grand) ** 2 for m in rmeans)
    ssc = n * sum((m - grand) ** 2 for m in cmeans)
    sst = sum((v - grand) ** 2 for r in rows for v in r)
    sse = sst - ssr - ssc
    msr, msc, mse = ssr / (n - 1), ssc / (k - 1), sse / ((n - 1) * (k - 1))
    den = msr + (k - 1) * mse + k * (msc - mse) / n
    return None if den == 0 else (msr - mse) / den


def prf(gold: list[str], pred: list[str], code: str) -> dict:
    tp = sum(g == code and p == code for g, p in zip(gold, pred))
    fp = sum(g != code and p == code for g, p in zip(gold, pred))
    fn = sum(g == code and p != code for g, p in zip(gold, pred))
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"support": tp + fn, "precision": round(p, 3), "recall": round(r, 3),
            "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0}


def load_csv(path: str) -> list[dict]:
    with open(path, encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if r.get("text") and r.get("gold")]


def load_golden() -> list[dict]:
    items = yaml.safe_load(open(ROOT / "tests/golden_sentences.yaml", encoding="utf-8"))
    out = []
    for i, it in enumerate(items):
        if "code" not in it or it.get("multi"):
            continue
        out.append({"session_id": f"g{i // 5}", "text": it["text"], "prev": it.get("prev", ""), "gold": it["code"],
                    "gold_tags": ";".join(it.get("tags", [])), "crisis": "1" if it.get("crisis") else ""})
    return out


def evaluate(rows: list[dict], coder: Coder, boot: int = 500, seed: int = 0) -> dict:
    conf_min = config.constants()["classifier"]["conf_min"]
    preds, confs, tagsets = [], [], []
    for r in rows:
        coded = coder.classify(r["text"], TurnContext(prev_client=r.get("prev", ""), crisis_context=r.get("crisis") == "1"))
        top = coded[0] if coded else None
        preds.append(top.code if top else "OTHER")
        confs.append(top.conf if top else 0.0)
        tagsets.append({t for c in coded for t in c.tags})
    gold = [r["gold"] for r in rows]
    has_r2 = any(r.get("rater2") for r in rows)
    sessions = sorted({r["session_id"] for r in rows})
    by_s = defaultdict(list)
    for i, r in enumerate(rows):
        by_s[r["session_id"]].append(i)
    rng = random.Random(seed)
    codes = sorted(set(gold) | set(preds))
    res = {"n": len(rows), "sessions": len(sessions), "codes": {}}
    for code in codes:
        g1 = [x == code for x in gold]
        p1 = [x == code for x in preds]
        k = kappa(g1, p1)
        boots = []
        for _ in range(boot):
            idx = [i for s in rng.choices(sessions, k=len(sessions)) for i in by_s[s]]
            kb = kappa([g1[i] for i in idx], [p1[i] for i in idx])
            if kb is not None:
                boots.append(kb)
        boots.sort()
        ci = (boots[int(.025 * len(boots))], boots[int(.975 * len(boots)) - 1]) if boots else (None, None)
        hk = None
        if has_r2:
            r2 = [r.get("rater2") == code for r in rows if r.get("rater2")]
            g2 = [r["gold"] == code for r in rows if r.get("rater2")]
            hk = kappa(g2, r2)
        mx = [sum(p1[i] for i in by_s[s]) / len(by_s[s]) for s in sessions]
        gx = [sum(g1[i] for i in by_s[s]) / len(by_s[s]) for s in sessions]
        icc = icc21(mx, gx)
        row = prf(gold, preds, code) | {"kappa": None if k is None else round(k, 3),
                                        "kappa_ci": [None if v is None else round(v, 3) for v in ci],
                                        "human_kappa": None if hk is None else round(hk, 3),
                                        "session_icc": None if icc is None else round(icc, 3)}
        row["tier"] = tier(row)
        res["codes"][code] = row
    res["accuracy"] = round(sum(g == p for g, p in zip(gold, preds)) / max(1, len(rows)), 3)
    res["overall_kappa"] = round(kappa(gold, preds) or 0, 3)
    res["ece"] = round(expected_calibration_error(confs, [g == p for g, p in zip(gold, preds)]), 3)
    res["abstain_rate"] = round(sum(c < conf_min for c in confs) / max(1, len(confs)), 3)
    safety = {}
    for t in SAFETY_TAGS:
        want = [i for i, r in enumerate(rows) if t in (r.get("gold_tags") or "").split(";")]
        if want:
            rec = sum(t in tagsets[i] for i in want) / len(want)
            safety[t] = {"support": len(want), "recall": round(rec, 3), "ok": rec >= 0.90}
    res["safety"] = safety
    return res


def tier(row: dict) -> str:
    k, icc, hk = row["kappa"], row["session_icc"], row["human_kappa"]
    if k is None or icc is None:
        return "pending"
    if k >= 0.60 and icc >= 0.75 and (hk is None or k >= 0.8 * hk):
        return "A"
    if 0.40 <= k and icc >= 0.75:
        return "B"
    return "C"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--golden", action="store_true")
    ap.add_argument("--write", action="store_true", help="rules/display_tiers.yaml에 등급을 쓴다")
    a = ap.parse_args()
    if not a.csv and not a.golden:
        print(__doc__)
        return 1
    rows = load_golden() if a.golden else load_csv(a.csv)
    res = evaluate(rows, Coder(default_model()), boot=200 if a.golden else 1000)
    print(f"문장 {res['n']}개, 세션 {res['sessions']}개 | 정확도 {res['accuracy']} | 전체 κ {res['overall_kappa']} | "
          f"ECE {res['ece']} | 보류율 {res['abstain_rate']}")
    print(f"{'코드':6s} {'n':>4s} {'P':>6s} {'R':>6s} {'F1':>6s} {'κ':>6s} {'95% CI':>15s} {'인간κ':>6s} {'ICC':>6s} 등급")
    for c, r in res["codes"].items():
        ci = r["kappa_ci"]
        print(f"{c:6s} {r['support']:4d} {r['precision']:6.3f} {r['recall']:6.3f} {r['f1']:6.3f} "
              f"{(r['kappa'] if r['kappa'] is not None else float('nan')):6.3f} "
              f"[{ci[0] if ci[0] is not None else '-'}, {ci[1] if ci[1] is not None else '-'}]".ljust(60)
              + f" {r['human_kappa'] if r['human_kappa'] is not None else '-':>6} "
              f"{r['session_icc'] if r['session_icc'] is not None else '-':>6} {r['tier']}")
    for t, s in res["safety"].items():
        print(f"안전 태그 {t}: 재현율 {s['recall']} (n={s['support']}) {'통과' if s['ok'] else '규칙 보강 필요'}")
    if a.golden:
        print("주의: 골든 문장은 규칙을 만들 때 본 자료라 검증 근거가 아니다. 등급 파일은 쓰지 않는다.")
        return 0
    if a.write:
        out = {"source": str(a.csv), "criteria_ver": config.rules("criteria")["criteria_ver"],
               "coder": Coder(default_model()).version,
               "tiers": {c: r["tier"] for c, r in res["codes"].items()},
               "safety": res["safety"], "ece": res["ece"]}
        (ROOT / "rules/display_tiers.yaml").write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False),
                                                       encoding="utf-8")
        print("rules/display_tiers.yaml 저장")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
