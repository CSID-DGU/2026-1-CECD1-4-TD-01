"""회기 리포트 조립(docs/research/05 §3의 순서). 점수와 판단은 규칙·분류기 결과로만 만든다.

화면 순서: 저항값 변화 → 잘한 순간과 저항을 낮춘 반응 → 놓친 순간(최대 3개) → 상담 기술 횟수 → 꼭 할 말
     → 위기 대응(있을 때) → 회기 전체(있을 때) → 내담자 소감
11/24에 뺀 것: 목표 결과, 다음 목표, 성찰 질문, ENACT 참고 자동 추정, 문장별 이의 제기 화면
피드백은 형성 목적이다. 사람 평가를 대신하지 않으며 자격 판정에 쓰지 않는다.
"""
from __future__ import annotations

from . import config, korean, metrics, segment
from .coder import Coder, TurnContext, criteria_meta
from .types import Coded, Turn

MAX_MISSED = 3
DISCLAIMERS = [
    "기준값은 MITI 4.2.1·3.1.1의 전문가 의견 기준을 텍스트 회기에 맞춰 참고한 것이며 규준이 아닙니다.",
    "판정은 오프라인 규칙과 학습형 분류기가 냅니다. 확신이 낮은 문장은 점수에서 뺐습니다.",
    "이 리포트는 연습을 돕는 형성 피드백입니다. 수퍼바이저 평가나 자격 판단을 대신하지 않습니다.",
]


def chip(c: Coded | dict) -> dict:
    code = c.code if isinstance(c, Coded) else c["code"]
    meta = criteria_meta(code)
    return {"code": code, "label": meta.get("label", code), "group": meta.get("group", "neutral"),
            "desc": meta.get("desc", ""), "low_conf": bool(c.low_conf if isinstance(c, Coded) else c.get("low_conf"))}


def tag_chip(tag: str) -> dict:
    meta = criteria_meta(tag)
    group = "discouraged" if meta.get("severity") else "recommended" if meta.get("level") else "neutral"
    return {"code": tag, "label": meta.get("label", tag), "group": group, "desc": meta.get("why") or meta.get("desc", "")}


# ---------------------------------------------------------------- 대안 예시


def _slot_values(client_text: str) -> dict:
    lex = config.emotion_lexicon()
    sents = segment.split(client_text)
    emos = [e for s in sents for e in s.emotions]
    adn = ""
    for e in emos:
        row = lex.get(e) or lex.get(e + "하")
        if row and row.get("adnominal"):
            adn = row["adnominal"]
            break
    nouns = [n for s in sents for n in s.nouns if len(n) >= 2]
    quote = ""
    if sents:
        q = sents[-1].text.strip().rstrip(".!?…")
        quote = q if len(q) <= 24 else "…" + q[-20:]
    return {"emotion_adn": adn, "noun": nouns[0] if nouns else "", "quote": quote}


def alternatives(kind: str, client_text: str, n: int = 3) -> list[str]:
    tpl = config.content("templates_alt").get(kind) or config.content("templates_alt")["harmful"]
    vals = _slot_values(client_text)
    out = []
    for t in tpl["examples"]:
        s = korean.fill(t, vals)
        if s and s not in out:
            out.append(s)
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------- 놓친 순간


def _display_label(conf: float, base: str, crisis: bool = False) -> str | None:
    d = config.constants()["metrics"]["display_conf"]
    if conf >= d["assert"]:
        return base
    if conf >= d["ask"] or crisis:
        return base + "일 수 있는 순간" if crisis else "확인해 볼 순간: " + base
    return None


def missed_moments(turns: list[Turn], excluded=None) -> list[dict]:
    excluded = excluded or set()
    cands: list[tuple[int, dict]] = []   # (우선순위, 항목). 작을수록 먼저
    by_idx = {t.idx: t for t in turns}
    conf_missed = config.constants()["classifier"]["conf_missed"]

    def client_before(t: Turn) -> str:
        p = metrics._prev_client(turns, turns.index(t))
        return p.text if p else ""

    cr = metrics.crisis_response(turns)
    if cr["state"] == "missed":
        cue = by_idx[cr["cue_idx"]]
        nxt = metrics._next_counselor(turns, turns.index(cue))
        tpl = config.content("templates_alt")["crisis_miss"]
        cands.append((0, {"kind": "crisis_miss", "label": _display_label(1.0, "위기 단서를 놓친 순간", True),
                          "source": "C-SSRS · 보고듣고말하기",
                          "client_text": cue.text, "counselor_text": nxt.text if nxt else "(응답 없음)",
                          "why": tpl["why"], "examples": alternatives("crisis_miss", cue.text),
                          "turn_idx": nxt.idx if nxt else cue.idx, "conf": 1.0}))
    for t in metrics.counselor_turns(turns):
        ctext = client_before(t)
        for i, c in enumerate(t.coded):
            if (t.idx, i) in excluded or c.conf < conf_missed:
                continue
            for tag in c.tags:
                meta = criteria_meta(tag)
                sev = meta.get("severity")
                if sev not in ("S2", "S3") or tag == "SHIFT":
                    continue
                lab = _display_label(c.conf, meta["label"], crisis=tag.startswith("CRISIS"))
                if not lab:
                    continue
                prio = 0 if tag == "ABUSE" else 1 if sev == "S3" else 2      # 폭언은 위기 놓침과 함께 맨 위
                cands.append((prio, {
                    "kind": "harmful", "tag": tag, "label": lab, "source": _sources(meta),
                    "client_text": ctext, "counselor_text": t.text, "why": meta.get("why", ""),
                    "next": meta.get("next", ""), "examples": alternatives("harmful", ctext),
                    "turn_idx": t.idx, "conf": c.conf}))
            if c.code == "PWOP" and "ADVISE_NP" in c.tags or "ORDER" in c.tags:
                lab = _display_label(c.conf, "허락 없이 조언한 순간")
                if lab:
                    cands.append((4, {"kind": "advice_np", "label": lab, "source": "MITI 4.2.1 Persuade",
                                      "client_text": ctext, "counselor_text": t.text,
                                      "why": config.content("templates_alt")["advice_np"]["why"],
                                      "examples": alternatives("advice_np", ctext), "turn_idx": t.idx,
                                      "conf": c.conf}))
            if "SHIFT" in c.tags:
                lab = _display_label(c.conf, "화제를 돌린 순간")
                if lab:
                    cands.append((5, {"kind": "shift", "label": lab, "source": "Gordon 걸림돌 · PFA",
                                      "client_text": ctext, "counselor_text": t.text,
                                      "why": config.content("templates_alt")["shift"]["why"],
                                      "examples": alternatives("shift", ctext), "turn_idx": t.idx, "conf": c.conf}))
    for e in metrics.emotion_moments(turns):
        if e["caught"] or e["conf"] < conf_missed:
            continue
        ct, nt = by_idx[e["client_idx"]], by_idx[e["counselor_idx"]]
        lab = _display_label(e["conf"], "감정을 놓친 순간")
        if lab:
            cands.append((3, {"kind": "emo_missed", "label": lab, "source": "Elliott 외 2018",
                              "client_text": ct.text, "counselor_text": nt.text,
                              "why": config.content("templates_alt")["emo_missed"]["why"],
                              "examples": alternatives("emo_missed", ct.text), "turn_idx": nt.idx,
                              "conf": e["conf"]}))
    drop = -8
    for t in metrics.counselor_turns(turns):
        if t.gauge_before is not None and t.gauge_after is not None and t.gauge_after - t.gauge_before <= drop:
            ctext = client_before(t)
            cands.append((6, {"kind": "big_drop", "label": "마음 열림이 크게 떨어진 순간", "source": "이 앱의 게이지(참고)",
                              "client_text": ctext, "counselor_text": t.text,
                              "why": config.content("templates_alt")["big_drop"]["why"],
                              "examples": alternatives("big_drop", ctext), "turn_idx": t.idx, "conf": 0.8}))
    cands.sort(key=lambda x: (x[0], -x[1]["conf"]))
    # 같은 종류가 몇 번 나왔나(한 턴은 한 번만 센다). 리포트에 "이런 순간이 N번"으로 보여 준다
    count: dict[tuple, set] = {}
    for _, m in cands:
        count.setdefault((m["kind"], m.get("tag")), set()).add(m["turn_idx"])
    # 종류마다 하나씩 먼저 고르고, 남는 자리는 우선순위대로 채운다. 우선순위만 보면 조언이 15줄 중 12줄인 회기에서도
    # 거짓 안심 2개 + 감정 놓침 1개만 보이고 '허락 없이 조언'은 빠졌다(11/21 점검)
    # 첫 바퀴(종류마다 하나)는 안전 문제(위기 놓침·폭언·S3)를 먼저, 나머지는 많이 나온 종류부터 고른다.
    # 고정 우선순위만 쓰면 위기 카드 조언 회기에서 '허락 없이 조언'(12번)이 감정 놓침(1번)에 밀려 빠졌다(11/21 helpful_check P4).
    # 회기의 주된 문제를 짚어야 다음 행동으로 이어진다(Hattie & Timperley 2007)
    by_count = sorted(cands, key=lambda x: (0 if x[0] <= 1 else 1, -len(count[(x[1]["kind"], x[1].get("tag"))]),
                                            x[0], -x[1]["conf"]))
    out, seen, kinds = [], set(), set()
    for only_new in (True, False):
        for _, m in (by_count if only_new else cands):
            key = (m["kind"], m.get("tag"))
            if m["turn_idx"] in seen or (only_new and key in kinds):
                continue
            seen.add(m["turn_idx"])
            kinds.add(key)
            m["count"] = len(count[key])
            out.append(m)
            if len(out) >= MAX_MISSED:
                break
        if len(out) >= MAX_MISSED:
            break
    return _diversify(out)


def _diversify(moments: list[dict]) -> list[dict]:
    """놓친 순간마다 아직 안 보여 준 예시를 앞에 둔다. 자리 표시 값이 없으면 같은 일반 문장이 매번 첫 예시가 됐다
    (11/21 점검: 조언 회기의 놓친 순간 3개가 모두 같은 첫 예시)."""
    used: set[str] = set()
    for m in moments:
        ex = m.get("examples") or []
        m["examples"] = [e for e in ex if e not in used] + [e for e in ex if e in used]
        if m["examples"]:
            used.add(m["examples"][0])
    return moments


def _sources(meta: dict) -> str:
    src = config.rules("criteria")["sources"]
    names = [src.get(s, s).split("(")[0].strip() for s in meta.get("sources", []) if not s.startswith("ENACT")][:2]
    return " · ".join(names)


# ---------------------------------------------------------------- 잘한 순간


def _best_conf(code: str) -> float:
    """잘한 순간에 쓸 확신도 문턱. 반영(SR·CR·SUM)은 규칙이 '반영인지'는 확실해도 단순/복합 구분이 약해 0.7을 준다(coder 5번).
    잘한 순간은 반영이냐 아니냐만 중요하므로 점수에 쓰는 문턱(conf_min)을 쓴다. 나머지는 단정 문턱(0.8).
    11/21 브라우저 회기: 복합 반영 뒤 마음 열림이 22→39로 올랐는데 '오른 턴이 없었습니다'가 나왔다."""
    c = config.constants()
    if code in ("SR", "CR", "SUM"):
        return c["classifier"]["conf_min"]
    return c["metrics"]["display_conf"]["assert"]


def best_moment(turns: list[Turn]) -> dict | None:
    best, best_d = None, 0
    for i, t in enumerate(turns):
        if t.speaker != "counselor" or t.gauge_before is None or t.gauge_after is None:
            continue
        good = [c for c in t.coded if c.conf >= _best_conf(c.code)
                and criteria_meta(c.code).get("group") == "recommended"]
        if not good:
            continue
        d = t.gauge_after - t.gauge_before
        if d > best_d:
            best, best_d = (i, t, good), d
    if not best:
        return None
    i, t, good = best
    prev = metrics._prev_client(turns, i)
    nxt = next((x for x in turns[i + 1:] if x.speaker == "client"), None)
    top = good[0]
    why = criteria_meta(top.code).get("desc", "")
    good_tags = [tag for c in good for tag in c.tags if criteria_meta(tag).get("level")]
    if good_tags:
        why += f" ({', '.join(criteria_meta(x)['label'] for x in dict.fromkeys(good_tags))})"
    return {"client_text": prev.text if prev else "", "counselor_text": t.text,
            "codes": [chip(c) for c in good] + [tag_chip(x) for x in dict.fromkeys(good_tags)],
            "why": why, "client_reply": nxt.text if nxt else "", "turn_idx": t.idx, "delta": best_d}


def open_paths(turns: list[Turn]) -> dict:
    """마음을 여는 길(C4): 이번 회기에 마음 열림이 오른 반응을 갈래별로 모은다. 안 써 본 갈래는 '해 볼 만한 길'로 보여 준다.
    수련생 의견(11/13): "정답이 정해져 있는 느낌" → 통한 길이 여러 개라는 것을 회기 기록으로 보여 준다."""
    spec = config.rules("criteria").get("open_paths", {})
    found: dict[str, dict] = {}
    for i, t in enumerate(turns):
        if t.speaker != "counselor" or t.gauge_before is None or t.gauge_after is None:
            continue
        d = t.gauge_after - t.gauge_before
        if d <= 0:
            continue
        for key, sp in spec.items():
            if any(c.conf >= _best_conf(c.code) and (c.code in sp.get("codes", []) or set(c.tags) & set(sp.get("tags", [])))
                   for c in t.coded):
                prev = metrics._prev_client(turns, i)
                nxt = next((x for x in turns[i + 1:] if x.speaker == "client"), None)
                cur = found.get(key)
                if not cur or d > cur["delta"]:
                    found[key] = {"client_text": prev.text if prev else "", "counselor_text": t.text,
                                  "client_reply": nxt.text if nxt else "", "delta": d, "turn_idx": t.idx,
                                  "count": (cur or {}).get("count", 0), "total": (cur or {}).get("total", 0)}
                found[key]["count"] += 1
                found[key]["total"] += d
    paths = [dict(key=k, label=sp["label"], used=k in found, try_=sp["try"], **found.get(k, {}))
             for k, sp in spec.items()]
    paths.sort(key=lambda p: (not p["used"], -p.get("total", 0)))
    return {"paths": [dict(p, **{"try": p.pop("try_")}) for p in paths],
            "note": "교감도가 올라간 턴을 반응 갈래별로 모았습니다(한 턴에 두 갈래를 쓰면 둘 다에 셉니다). 길은 하나가 아닙니다."}


# ---------------------------------------------------------------- 고쳐 쓰기 시도


def attempt_feedback(missed: dict, text: str, coder: Coder | None = None) -> dict:
    """놓친 순간에 수련생이 다시 쓴 답을 같은 규칙으로 판정하고 한 줄로 알려 준다."""
    coder = coder or Coder()
    ctx = TurnContext(prev_client=missed.get("client_text", ""), crisis_context=missed["kind"] == "crisis_miss")
    coded = coder.classify(text, ctx)
    chips = [chip(c) for c in coded]
    tags = {t for c in coded for t in c.tags}
    codes = {c.code for c in coded}
    risky = [t for t in tags if criteria_meta(t).get("severity") in ("S2", "S3")]
    kind = missed["kind"]
    if risky:
        comment = f"주의: {criteria_meta(risky[0])['label']}. " + criteria_meta(risky[0]).get("next", "")
    elif kind == "crisis_miss":
        comment = ("직접 물었습니다. 좋아요." if "CRISIS_ASK" in tags
                   else "아직 자살·자해 생각을 직접 묻지 않았습니다. '자살'이나 '죽고 싶다'는 말을 써서 물어보세요.")
    elif kind == "emo_missed":
        comment = ("감정을 짚었습니다." if "EMO_REFLECT" in tags or codes & {"SR", "CR"}
                   else "아직 감정을 짚지 않았습니다. 내담자가 말한 감정을 한 문장으로 되짚어 보세요.")
    elif kind == "advice_np":
        comment = ("조언 대신 내담자의 생각을 묻거나 허락을 구했습니다." if codes & {"OQ", "SEEK", "PWP", "SR", "CR"}
                   and "PWOP" not in codes else "아직 허락 없이 조언하는 형태입니다. 먼저 묻거나 허락을 구해 보세요.")
    else:
        comment = ("내담자의 말을 먼저 받았습니다." if codes & {"SR", "CR", "SUM", "AF"}
                   else "내담자가 한 말을 먼저 되짚어 보세요.")
    return {"codes": chips + [tag_chip(t) for t in sorted(tags) if criteria_meta(t).get("label")], "comment": comment}


# ---------------------------------------------------------------- 쓴 상담 기법(11/26 개선 요청 6번)
TECH_FAMILY = {"CBT": "인지행동치료(CBT)", "MI": "동기강화상담(MI)", "이완": "호흡·이완·마음챙김", "과제": "실천 과제"}
TECH_EXTRA = {"DOUBLE_SIDED": "MI", "ASK_PERMISSION": "MI", "GOAL_Q": "과제"}      # 원래 있던 태그 가운데 기법 묶음에 넣을 것
TECH_TIP = {
    "CBT": "힘든 순간에 '그때 어떤 생각이 스쳤는지' 물어보세요. 단정하는 생각이 나오면 맞는 근거와 아닌 근거를 함께 살펴볼 수 있습니다.",
    "MI": "바꾸라고 설득하기보다 지금 행동의 좋은 점과 걸리는 점을 함께 묻고, 달라지면 무엇이 좋을지 내담자가 말하게 해 보세요.",
    "이완": "긴장이 몸으로 올라오는 이야기가 나오면, 원하는지 묻고 천천히 숨 쉬기를 짧게 함께 해 볼 수 있습니다.",
    "과제": "마무리 전에 다음 만남까지 해 볼 작은 일 하나를 내담자가 고르게 해 보세요.",
}


def techniques(turns: list[Turn], excluded=None) -> list[dict]:
    """묶음마다 쓴 기법(태그)·횟수·첫 예문. 안 쓴 묶음에는 다음에 해 볼 것을 붙인다."""
    excluded = excluded or set()
    used: dict[str, dict[str, dict]] = {f: {} for f in TECH_FAMILY}
    for t in metrics.counselor_turns(turns):
        for i, c in enumerate(t.coded):
            if (t.idx, i) in excluded:
                continue
            for tag in dict.fromkeys(c.tags):
                fam = criteria_meta(tag).get("family") or TECH_EXTRA.get(tag)
                if fam in used:
                    u = used[fam].setdefault(tag, {"tag": tag, "label": criteria_meta(tag).get("label", tag), "count": 0,
                                                   "example": c.text, "turn_idx": t.idx,
                                                   "desc": criteria_meta(tag).get("desc", "")})
                    u["count"] += 1
    return [{"family": f, "label": TECH_FAMILY[f], "used": list(v.values()), "tip": "" if v else TECH_TIP[f]}
            for f, v in used.items()]


# ---------------------------------------------------------------- 조립


def build(turns: list[Turn], *, excluded: set[tuple[int, int]] | None = None, timeline: dict | None = None,
          client_feedback: dict | None = None,
          risk_confirmed: bool = True, high_risk: bool = False, coder_version: str = "") -> dict:
    """회기 전후 변화(change)와 난이도(difficulty)는 연습기(lab/session.py)가 덧붙인다."""
    excluded = excluded or set()
    m = metrics.compute(turns, excluded)
    flags = metrics.session_flags(turns, m)
    checklist = metrics.crisis_checklist(turns, risk_confirmed, high_risk)
    order = ["rq_ratio", "pct_cr", "pct_oq", "mina", "summaries", "emo_missed", "talk_ratio"]
    scorecard = [dict(m[k].to_dict(), basis=m[k].basis + (f" {m[k].note}" if m[k].note else "")) for k in order]

    codes = metrics.code_counts(turns, excluded)
    crit = config.rules("criteria")["codes"]
    rec = [dict(chip({"code": k}), count=v) for k, v in codes.most_common() if crit.get(k, {}).get("group") == "recommended"]
    dis = [dict(chip({"code": k}), count=v) for k, v in codes.most_common() if crit.get(k, {}).get("group") == "discouraged"]
    tags = metrics.tag_counts(turns, excluded)
    dis += [dict(tag_chip(t), count=v) for t, v in tags.most_common()
            if criteria_meta(t).get("severity") in ("S2", "S3")]

    sentences = []
    for t in metrics.counselor_turns(turns):
        for i, c in enumerate(t.coded):
            d = chip(c)
            d.update(turn_idx=t.idx, sent_idx=i, text=c.text, conf=c.conf, tags=c.tags,
                     excluded=(t.idx, i) in excluded)
            sentences.append(d)
    flag_meta = config.rules("criteria")["session_flags"]
    return {
        "best_moment": best_moment(turns),
        "open_paths": open_paths(turns),
        "must_say": metrics.must_say(turns),
        "techniques": techniques(turns, excluded),
        "scorecard": scorecard,
        "disclaimers": DISCLAIMERS,
        "code_summary": {"recommended": rec, "discouraged": dis, "low_conf": metrics.low_conf_count(turns)},
        "timeline": timeline or {"duration_sec": 0, "gauge": [],
                                 "turns": [], "nudges": [], "marks": []},
        "missed": missed_moments(turns, excluded),
        "crisis_checklist": checklist,
        "flags": [dict(f, label=flag_meta[f["flag"]]["label"], severity=flag_meta[f["flag"]]["severity"],
                       why=flag_meta[f["flag"]].get("why", "")) for f in flags],
        "client_feedback": client_feedback or {"text": "", "wai_display": "-", "srs_display": "-"},
        "sentences": sentences,
        "metrics": {k: v.to_dict() for k, v in m.items()},
        "coder_version": coder_version,
        "criteria_ver": config.rules("criteria")["criteria_ver"],
    }
