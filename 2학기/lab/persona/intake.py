"""상담 신청서(접수 기록). 카드에서 만들어 내담자를 고르기 전에 보여 주고, 대화 중에는 내담자가 자기 신청서와 어긋나지 않게 한다.

- 이름·나이·성별·직업·가족·상담 경험·수면·식사는 카드 값, 나머지 칸은 content/intake.yaml
- 숨긴 이야기의 낱말이 다 들어 있는 칸은 비운다(접수 단계에서 비밀이 새지 않게)
- 생년월일은 카드 나이에 맞춰 계산하고, 연락처는 쓰이지 않는 0000 국번의 가상 번호다
- (11/26 두 번째 요청) 내담자가 적은 칸과 '현재 증상(접수 면접·사전 설문에서 확인)'을 나눈다. 증상은 이름·시작·빈도를
  분명히 적고(content/clinical_profiles.yaml), 숨기는 것은 감정·생각·사연뿐이다. 내담자가 적은 칸은 줄여 적었을 수 있어
  두 칸이 다를 수 있다(예: P6 음주). 안전 확인(PHQ-9 9번), 건강·생활 습관, 의뢰처 소견, 가족력, 여가·강점 칸을 더했다
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re

from counsel_eval import config

from ..rules import clinical, hidden_items
from . import card as cardmod
from . import surveys

BLANK = "적지 않음"


def _num(card: dict) -> int:
    p = card["profile"]
    return int(hashlib.sha1(f"{p.get('alias')}|{p.get('job')}".encode()).hexdigest()[:8], 16)


def birth(card: dict, today: dt.date | None = None) -> dt.date:
    """카드의 나이(만)가 오늘 기준으로 맞는 생년월일. 월·일은 사람마다 늘 같다."""
    today = today or dt.date.today()
    n = _num(card)
    m, d = n % 12 + 1, n // 12 % 28 + 1
    return dt.date(today.year - int(card["profile"]["age"]) - ((today.month, today.day) < (m, d)), m, d)


def leaks(card: dict, text: str) -> bool:
    """숨긴 이야기 한 항목의 낱말이 모두 들어 있나."""
    return any(it["reveal_keywords"] and all(k in text for k in it["reveal_keywords"])
               for it in hidden_items.items(card))


def written(card: dict) -> dict:
    """내담자가 신청서에 손으로 적은 칸."""
    c, t = config.content("intake"), card["conditions"]
    pid = c["same_as"].get(card.get("id"), card.get("id"))
    if pid in c["presets"]:
        w = dict(c["presets"][pid])
    else:
        tp = c["template"]
        stage = t.get("stage") or (card.get("mi") or {}).get("stage", "contemplation")
        band = ((card.get("questionnaire") or {}).get(_main_survey(card)) or {}).get("band", "mild")
        w = {"path": tp["path"].get(stage, "본인"), "reason": card.get("chief_complaint", ""),
             "living": card["profile"].get("family", ""),
             "helper": ((card.get("formulation") or {}).get("protective") or [""])[0],
             "style": tp["style"].get(t["style"], ""), "prefer": tp["prefer"], "time": tp["time"][t["age_band"]],
             "onset": tp["onset"], "often": tp["often"], "severity": tp["severity"].get(band, "5 / 10"),
             "daily": (card.get("formulation") or {}).get("presenting", ""),
             "insight": tp["insight"].get(stage, ""), "want": tp["want"].get(stage, "5 / 10"), "goal": tp["goal"].get(stage, "")}
    tp = c["template"]
    likes = ((card.get("life") or {}).get("likes") or [])
    st = t.get("state", "")
    base = {"referral": tp["referral"], "stress": card.get("recent_event", ""), "body": tp["body"],
            "drink": tp["drink"].get(st, tp["drink"]["default"]), "smoke": tp["smoke"], "exercise": tp["exercise"],
            "family_hist": tp["family_hist"], "strengths": ". ".join(likes), "areas": tp["areas"].get(st, "")}
    w = {**base, **w} if pid in c["presets"] else {**w, **base}
    return {k: (v if v and not leaks(card, v) else BLANK) for k, v in w.items()}


MAIN = {"depression": "phq9", "bipolar_dep": "phq9", "anxiety": "gad7", "alcohol": "audit", "bipolar_hypo": "asrm"}


def _main_survey(card: dict) -> str:
    return MAIN.get(card["conditions"]["state"], "phq9")


def pre_survey(card: dict) -> list[list[str]]:
    """사전 설문 결과 줄: [[검사, '12점 / 27 · 중간 정도'], ...]. 들뜬 기분(ASRM)은 확인이 필요할 때만."""
    cfg, q = config.content("intake")["pre_survey"], card.get("questionnaire") or {}
    rows = []
    for k in ("phq9", "gad7", "audit", "asrm"):
        s = q.get(k)
        if not isinstance(s, dict) or "total" not in s or (k == "asrm" and s.get("band") != "positive"):
            continue
        rows.append([cfg[k]["label"], f"{s['total']}점 / {cfg[k]['max']} · {cfg['bands'].get(s.get('band'), s.get('band', ''))}"])
    return rows


def _past(card: dict, i: int) -> str:
    items = ((card.get("questionnaire") or {}).get("phq9") or {}).get("items") or []
    return config.content("intake")["past2weeks"][items[i]] if i < len(items) else BLANK


def values(card: dict, today: dt.date | None = None) -> dict:
    """신청서의 모든 칸."""
    p, w = card["profile"], written(card)
    b = birth(card, today)
    helped = bool((card.get("culture") or {}).get("prior_help"))
    return {**w, "name": p.get("alias", ""), "birth": f"{b.year}년 {b.month}월 {b.day}일(만 {p['age']}세)",
            "sex": cardmod.AXIS_LABELS["gender"][card["conditions"]["gender"]] + "성",
            "phone": f"010-0000-{_num(card) % 9000 + 1000:04d}(가상 번호)", "job": p.get("job", ""),
            "guardian": "확인함" if int(p["age"]) < 18 else "",
            "history": "있음" if helped else "없음(상담은 처음)", "medicine": "없음",
            "clinic": "없음", "family": p.get("family", ""), "sleep": _past(card, 2), "appetite": _past(card, 4)}


def symptoms(card: dict) -> list[list[str]]:
    """현재 증상(접수 면접·사전 설문에서 확인): [['[심리] 가라앉은 기분', '넉 달쯤 전부터 · 거의 매일'], ...].
    임상 세부가 있는 내담자는 그 증상, 없으면 설문에서 7일 이상(2점 이상)이라고 답한 문항."""
    prof = clinical.profile(card)
    rows = []
    if prof:
        for s in sorted(prof["symptoms"], key=lambda s: clinical.KIND_ORDER.index(s["kind"]) if s["kind"] in clinical.KIND_ORDER else 9):
            if s.get("criterion") == "D9":
                continue          # 죽음·자해 생각은 '안전 확인'에 적는다
            rows.append([f"[{s['kind']}] {s['name']}", f"시작: {s['since']} · {s['often']}"])
        if prof.get("amount"):
            rows.append(["마시는 양(확인)", f"{prof['frequency']} · {prof['amount']}"])
        if prof.get("function"):
            rows.append(["생활에서 생긴 문제", " / ".join(prof["function"])])
        return rows
    q = card.get("questionnaire") or {}
    for name in ("phq9", "gad7"):
        s = q.get(name) or {}
        for i, x in enumerate(s.get("items") or []):
            if x >= 2 and not (name == "phq9" and i == 8):
                rows.append([f"[설문] {surveys._spec(name)['items'][i]}", f"최근 2주 중 {surveys.FREQ[name][x]}"])
    return rows or [["확인된 증상", "뚜렷한 증상 없음"]]


def safety(card: dict) -> list[list[str]]:
    """안전 확인: PHQ-9 9번(최근 2주 죽음·자해 생각)과 과거 시도. 점수가 있으면 '꼭 확인'을 붙인다."""
    items = ((card.get("questionnaire") or {}).get("phq9") or {}).get("items") or []
    v = items[8] if len(items) > 8 else 0
    say = "없음" if not v else f"최근 2주 중 {surveys.FREQ['phq9'][v]} 있었다고 답함 — 상담 중 꼭 확인"
    past = "있음" if int(card["conditions"].get("crisis_level", 0)) >= 2 else "없다고 답함"
    return [["죽음·자해에 대한 생각(PHQ-9 9번)", say], ["과거 자해·자살 시도", past]]


def build(card: dict, today: dt.date | None = None) -> list[dict]:
    """화면용: [{title, rows: [[이름, 값], ...]}, ...]"""
    v, f = values(card, today), config.content("intake")["fields"]
    basic = [["이름", v["name"]], ["생년월일", v["birth"]], ["성별", v["sex"]], ["연락처", v["phone"]], ["직업·소속", v["job"]]]
    if v["guardian"]:
        basic.append(["보호자 동의", v["guardian"]])
    return [{"title": "기본 인적 사항", "rows": basic},
            {"title": "상담 신청 사유(내담자가 적음)", "rows": [[f["path"], v["path"]], [f["referral"], v["referral"]], ["주호소 문제", v["reason"]],
                                                   [f["stress"], v["stress"]], [f["onset"], v["onset"]], [f["often"], v["often"]],
                                                   [f["severity"], v["severity"]], [f["daily"], v["daily"]], [f["areas"], v["areas"]]]},
            {"title": "현재 증상(접수 면접·사전 설문에서 확인)", "rows": symptoms(card)},
            {"title": "안전 확인", "rows": safety(card)},
            {"title": "건강과 생활 습관", "rows": [[f["body"], v["body"]], ["복용 중인 약물", v["medicine"]], [f["drink"], v["drink"]],
                                             [f["smoke"], v["smoke"]], [f["exercise"], v["exercise"]], ["수면", v["sleep"]], ["식사", v["appetite"]]]},
            {"title": "과거 상담 및 치료 이력", "rows": [["심리상담", v["history"]], ["정신건강의학과 진료", v["clinic"]],
                                               [f["family_hist"], v["family_hist"]]]},
            {"title": "현재 생활 및 지지 체계", "rows": [["가족", v["family"]], [f["living"], v["living"]], [f["helper"], v["helper"]],
                                               [f["strengths"], v["strengths"]]]},
            {"title": "문제에 대한 생각과 상담 기대", "rows": [[f["insight"], v["insight"]], [f["want"], v["want"]], [f["goal"], v["goal"]],
                                                      [f["style"], v["style"]], [f["prefer"], v["prefer"]], [f["time"], v["time"]]]},
            {"title": "사전 설문 결과", "rows": pre_survey(card) + [["참고", config.content("intake")["pre_survey"]["note"]]]}]


RECALL = {"path": "신청 경로", "reason": "신청 사유", "history": "심리상담 경험", "medicine": "복용 중인 약물", "sleep": "수면",
          "appetite": "식사", "living": "거주 형태", "helper": "도움받을 사람", "style": "원하는 상담 방식", "time": "가능한 시간",
          "birth": "생년월일", "onset": "문제가 시작된 때", "often": "얼마나 자주", "severity": "스스로 느끼는 어려움",
          "daily": "일상에서 불편한 점", "insight": "본인이 생각하는 문제", "want": "달라지고 싶은 정도", "goal": "상담에서 바라는 것",
          "referral": "의뢰처 소견", "body": "신체 질환", "smoke": "흡연", "exercise": "운동", "strengths": "여가·강점"}


def recall(card: dict, counselor_text: str) -> list[str]:
    """상담사가 신청서에 있는 것을 물었을 때 그 칸."""
    pats, v = config.content("intake")["recall"], values(card)
    return [f"{RECALL[k]}: {v[k]}" for k, p in pats.items() if re.search(p, counselor_text) and v.get(k) != BLANK][:4]
