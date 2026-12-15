"""사람 이중 코딩 결과로 상담 기술 판정 정확도를 잰다. 외부 API를 쓰지 않는다.

입력: data/gold_private/gold_sheet_A.csv, gold_sheet_B.csv('코드' 칸을 채운 것), gold_key.json(규칙 판정)
      합의본이 있으면 gold_sheet_agreed.csv(두 사람이 갈린 문장을 의논해 정한 코드)를 정답으로 쓴다.
      없으면 두 사람이 같게 고른 문장만 정답으로 쓴다.
출력: 사람끼리 일치도(카파) = 기준 자체가 믿을 만한지, 규칙 대 사람 일치도(카파) = 판정 정확도, 코드별 정밀도·재현율.
주의: 문장은 규칙 판정별로 층을 나눠 뽑았다(드문 코드도 들어가게). 전체 정확도는 실제 비율과 다를 수 있다.

실행: .venv/Scripts/python tools/score_gold.py
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G = ROOT / "data" / "gold_private"
CODES = {"OQ", "CQ", "SR", "CR", "SUM", "AF", "SEEK", "EMPH", "GI", "PWP", "PWOP", "CON", "OTHER"}
# 묶음(판넬·피드백에서 쓰는 단위): 열린 질문 / 닫힌 질문 / 반영 / 인정 / 정보 / 조언 / 협력·자율 / 직면 / 기타
GROUP = {"OQ": "열린 질문", "CQ": "닫힌 질문", "SR": "반영", "CR": "반영", "SUM": "반영", "AF": "인정",
         "GI": "정보", "PWP": "조언", "PWOP": "조언", "SEEK": "협력·자율", "EMPH": "협력·자율", "CON": "직면", "OTHER": "기타"}


def read(name: str) -> dict[int, str]:
    out = {}
    with open(G / name, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            c = (row.get("코드") or "").strip().upper()
            if c:
                if c not in CODES:
                    sys.exit(f"{name} {row['번호']}번: 모르는 코드 '{c}' (쓸 수 있는 코드: {' '.join(sorted(CODES))})")
                out[int(row["번호"])] = c
    return out


def kappa(a: list[str], b: list[str]) -> float | None:
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else None


def per_code(gold: list[str], pred: list[str]) -> dict:
    out = {}
    for k in sorted(set(gold) | set(pred)):
        tp = sum(g == k and p == k for g, p in zip(gold, pred))
        fp = sum(g != k and p == k for g, p in zip(gold, pred))
        fn = sum(g == k and p != k for g, p in zip(gold, pred))
        out[k] = {"정답 수": tp + fn, "정밀도": round(tp / (tp + fp), 2) if tp + fp else None,
                  "재현율": round(tp / (tp + fn), 2) if tp + fn else None}
    return out


def main() -> int:
    key = {k["no"]: k["rule_code"] for k in json.loads((G / "gold_key.json").read_text(encoding="utf-8"))}
    A, B = read("gold_sheet_A.csv"), read("gold_sheet_B.csv")
    both = sorted(set(A) & set(B))
    res = {"코딩한 문장": {"A": len(A), "B": len(B), "둘 다": len(both)}}
    for lv, f in (("세부 코드", lambda c: c), ("묶음", lambda c: GROUP[c])):
        a = [f(A[i]) for i in both]
        b = [f(B[i]) for i in both]
        r = [f(key[i]) for i in both]
        res[lv] = {"사람 A-B 카파": kappa(a, b), "사람 A-B 일치율": round(sum(x == y for x, y in zip(a, b)) / len(both), 3) if both else None,
                   "규칙-A 카파": kappa(r, a), "규칙-B 카파": kappa(r, b)}
        agreed_path = G / "gold_sheet_agreed.csv"
        if agreed_path.exists():
            C = read("gold_sheet_agreed.csv")
            ids = sorted(set(C) & set(key))
            gold = [f(C[i]) for i in ids]
            src = "합의본"
        else:
            ids = [i for i in both if f(A[i]) == f(B[i])]
            gold = [f(A[i]) for i in ids]
            src = "두 사람이 같게 고른 문장"
        pred = [f(key[i]) for i in ids]
        res[lv]["정답 기준"] = f"{src} {len(ids)}문장"
        res[lv]["규칙-정답 카파"] = kappa(pred, gold)
        res[lv]["규칙-정답 일치율"] = round(sum(x == y for x, y in zip(pred, gold)) / len(ids), 3) if ids else None
        res[lv]["코드별"] = per_code(gold, pred)
    out = ROOT / "data" / "gold_score.json"          # 숫자만(원문 없음)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print("저장:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
