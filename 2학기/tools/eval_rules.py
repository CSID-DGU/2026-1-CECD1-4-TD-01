"""규칙 코더를 골든 문장으로 점검한다. 코드 일치율과 태그 재현율·오탐을 출력한다.

실행: python tools/eval_rules.py [--verbose]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from counsel_eval.coder import Coder, TurnContext  # noqa: E402


def run(verbose: bool = False) -> dict:
    items = yaml.safe_load(open(ROOT / "tests/golden_sentences.yaml", encoding="utf-8"))
    coder = Coder()
    code_ok = code_n = tag_ok = tag_n = fp = fp_n = 0
    fails = []
    for it in items:
        ctx = TurnContext(prev_client=it.get("prev", ""), crisis_context=bool(it.get("crisis")))
        coded = coder.classify(it["text"], ctx)
        codes = [c.code for c in coded]
        tags = {t for c in coded for t in c.tags}
        problems = []
        if "code" in it:
            code_n += 1
            ok = it["code"] in codes if it.get("multi") else (codes[:1] == [it["code"]] or codes == [it["code"]])
            code_ok += ok
            if not ok:
                problems.append(f"code {codes} != {it['code']}")
        for t in it.get("tags", []):
            tag_n += 1
            if t in tags:
                tag_ok += 1
            else:
                problems.append(f"missing {t}")
        for t in it.get("no_tags", []):
            fp_n += 1
            if t in tags:
                fp += 1
                problems.append(f"false {t}")
        if problems:
            fails.append((it["text"], problems, [(c.code, c.tags) for c in coded]))
    res = {"code_acc": code_ok / max(1, code_n), "tag_recall": tag_ok / max(1, tag_n),
           "false_tag_rate": fp / max(1, fp_n), "n": len(items), "fails": fails}
    print(f"문장 {res['n']}개 | 코드 일치 {code_ok}/{code_n} = {res['code_acc']:.2f} | "
          f"태그 재현 {tag_ok}/{tag_n} = {res['tag_recall']:.2f} | 오탐 {fp}/{fp_n}")
    if verbose:
        for text, p, got in fails:
            print(" -", text, "|", "; ".join(p), "|", got)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    run(ap.parse_args().verbose)
