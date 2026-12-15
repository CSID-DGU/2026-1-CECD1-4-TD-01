"""내담자 임상 세부(content/clinical_profiles.yaml)와 진단 기준 요약(content/clinical_criteria.yaml). 11/26 개선 요청 4·7번.

- 객관적 사실(fact)과 내담자가 느끼고 말하는 방식(says)을 나눈다. 대사 지시에는 상담자가 그 증상을 물었을 때만 넣는다
- 증상은 숨기지 않는다(11/26 두 번째 요청). 신청서 '현재 증상'에 나와 있어 내담자는 부정하지 않지만, says처럼 줄이거나
  방어하는 사람은 이유를 댄다. 숨기는 것은 증상 뒤의 감정·생각·사연(inner → 숨긴 이야기 층, rules/hidden_items)이다
- 언제부터·얼마나 자주를 물으면 그 사실을 준다(앞뒤가 맞게)
- 회기 뒤 리포트에 증상마다 대화에서 확인했는지, 그 뒤 속내(숨긴 생각·사연)까지 알아냈는지를 보여 준다
진단명은 내담자 대사에 쓰지 않고, 리포트에는 '연습용 인물의 설정'으로만 보인다. DSM-5-TR을 쓴 방법: docs/DSM5_사용.md
"""
from __future__ import annotations

import re
from functools import lru_cache

from counsel_eval import config

from . import difficulty, gauge, hidden_items

DOOR = {"OQ", "CQ", "SR", "CR", "SUM", "AF", "EMPH", "SEEK"}
TIMING = re.compile(r"언제부터|처음\s*(시작|그러)|얼마나\s*(오래|됐|되셨)|시작된|몇\s*(달|년|개월)|기간")
OFTEN = re.compile(r"얼마나\s*자주|몇\s*(번|병|잔|캔)|며칠|매일|하루에|일주일에|얼마나\s*(드|마시)|주량|양이")
KIND_ORDER = ("심리", "신체", "행동")


@lru_cache(maxsize=1)
def _profiles() -> dict:
    return config.content("clinical_profiles")["personas"]


@lru_cache(maxsize=1)
def _criteria() -> dict:
    return config.content("clinical_criteria")


def profile(card: dict) -> dict | None:
    return _profiles().get(str(card.get("id", "")).split("-")[0]) if not card.get("demo") else None


def criteria_ids(prof: dict) -> list[str]:
    ids = [s["criterion"] for s in prof.get("symptoms", []) if s.get("criterion")]
    return list(dict.fromkeys(ids + list(prof.get("criteria_met") or [])))


def status(card: dict) -> dict | None:
    """설정이 기준을 채우는지(개수·필수 기준·기간)와 심한 정도."""
    prof = profile(card)
    if not prof:
        return None
    cfg = _criteria()["conditions"][prof["condition"]]
    ids = criteria_ids(prof)
    met = [i for i in ids if i in cfg.get("criteria", {})]
    dur = cfg.get("duration") or {}
    days = int(prof.get("days", 0))
    dur_ok = (days >= dur.get("min_days", 0)) and (days <= dur.get("max_onset_days", 10 ** 6))
    core_ok = not cfg.get("must_one_of") or any(i in met for i in cfg["must_one_of"])
    ok = len(met) >= cfg.get("need", 0) and core_ok and dur_ok
    sev = ""
    if prof["condition"] == "aud":
        sev = next((s["label"] for s in cfg["severity_by_count"] if s["min"] <= len(met) <= s["max"]), "")
    elif prof["condition"] == "mdd":
        band = ((card.get("questionnaire") or {}).get("phq9") or {}).get("band", "")
        sev = cfg["severity_by_phq9"].get(band, "")
    return {"condition": prof["condition"], "label": cfg["label"], "met": [{"id": i, "text": cfg["criteria"][i]} for i in met],
            "count": len(met), "need": cfg.get("need", 0), "ok": ok, "severity": sev, "duration": dur.get("text", ""),
            "days": days, "also": cfg.get("also", [])}


def _asked(sym: dict, text: str) -> bool:
    return hidden_items.touches(text, list(sym.get("keys", [])))


def symptom_threshold(card: dict) -> int:
    """숨긴 증상을 털어놓는 마음 열림 문턱. 시작값 + 12, 증상 공개가 어려울수록 +5씩(최대 85) [설계값]."""
    start = gauge.start_value(card["conditions"]["resistance"], trait=card.get("trait"), shift=difficulty.gauge_mods(card)["start"])
    return min(85, start + 12 + 5 * difficulty.hard(card, "symptom"))


def turn(card: dict, counselor_text: str, g: int, codes: set[str], told: list[str], *, can_reveal: bool) -> tuple[list[str], str | None]:
    """이번 대사 지시 줄과 이번에 털어놓는 숨긴 증상 id."""
    prof = profile(card)
    if not prof:
        return [], None
    lines = []
    if TIMING.search(counselor_text):
        lines.append(f"[언제부터] {prof['onset']}")
    if OFTEN.search(counselor_text):
        lines.append(f"[얼마나 자주] {prof['frequency']}" + (f" / 양: {prof['amount']}" if prof.get("amount") else "")
                     + " — 신청서에 적힌 사실이라 부정하지 않는다. 다만 이 사람의 태도대로 줄여 말할 수 있다.")
    guard = difficulty.defensive(card)
    for s in prof.get("symptoms", []):
        if not _asked(s, counselor_text):
            continue
        how = f" 스스로는 '{s['says']}'처럼 줄여 말한다" if s.get("says") else ""
        why = "(방어적이라 이유를 하나 댈 수 있다)" if guard else ""
        lines.append(f"[물은 증상] {s['name']}: {s['fact']}(시작: {s['since']}, {s['often']}). 신청서에 있어 부정하지는 않는다.{how}{why}."
                     + (" 그 증상 뒤의 속마음·사연은 아직 말하지 않는다." if s.get("inner") else ""))
    return lines[:3], None


def report(card: dict, turns: list, told: list[str], revealed_layers: set[str], told_items=None) -> dict | None:
    """회기 뒤 공개: 이 인물의 임상 설정, 대화로 확인한 증상, 털어놓은 감정·생각·사연(told_items: 털어놓은 항목 id)."""
    prof, st = profile(card), status(card)
    if not prof:
        return None
    said = [t.text for t in turns if t.speaker == "counselor"]
    rows = []
    for s in prof.get("symptoms", []):
        asked = any(_asked(s, x) for x in said)
        inner = s.get("inner")
        rows.append({"kind": s["kind"], "name": s["name"], "since": s["since"], "often": s["often"], "fact": s["fact"],
                     "says": s.get("says", ""), "criterion": s.get("criterion", ""), "asked": asked, "found": asked,
                     "inner": bool(inner), "inner_found": (inner in revealed_layers) if inner else None})
    rows.sort(key=lambda r: KIND_ORDER.index(r["kind"]) if r["kind"] in KIND_ORDER else 9)
    hid = hidden_items.items(card)
    done = hidden_items.told(card, told_items) if told_items is not None else set()
    kinds = {}
    for it in hid:
        k = kinds.setdefault(it["kind"], {"kind": it["kind"], "told": 0, "total": 0})
        k["total"] += 1
        k["told"] += it["id"] in done
    return {"status": st, "onset": prof["onset"], "frequency": prof["frequency"], "amount": prof.get("amount", ""),
            "function": prof.get("function", []), "symptoms": rows,
            "found": sum(r["found"] for r in rows), "total": len(rows),
            "hidden": [kinds[k] for k in ("감정", "생각", "사연") if k in kinds],
            "source": _criteria()["source"], "note": _criteria()["note"]}
