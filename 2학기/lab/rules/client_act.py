"""내담자 행동(act)과 감정 칸. 규칙이 매 턴 행동을 먼저 고르고 LLM은 그 행동으로 대사만 쓴다(docs/개선목록_1121.md B1·B2·B6·B7).

- 행동 14가지와 확률표는 content/client_acts.yaml. 마음 상태 → 기본 가중치, 상담자 말·스타일·저항이 곱해진다.
- 직전 recent_block턴에 쓴 행동은 빼고 고른다(PatientAct: 직전 행동을 넣고 다른 행동을 고름). 털어놓기·상처·종료는 규칙이 정한다.
- 길이는 행동 길이와 스타일 길이가 겹치는 구간에서, 직전 턴과 다른 길이대(짧음·중간·김)를 고른다.
- 감정은 이웃한 감정으로만 한 칸씩 움직인다(AnnaAgent의 가까운 감정 섭동).
같은 seed·같은 턴이면 같은 행동이 나온다(다시 해 보기 재현).
"""
from __future__ import annotations

import random
import re
from collections import deque

from counsel_eval import config

FORCED = {"disclose", "hurt", "end"}
BUCKETS = [(0, 20, "short"), (20, 60, "mid"), (60, 10_000, "long")]


def _acts() -> dict:
    return config.content("client_acts")


def act_info(act: str) -> dict:
    return _acts()["acts"][act]


def choose(stage: str, style: str, resistance: str, counselor_codes: set[str], recent: list[str], rng: random.Random,
           *, reveal: bool = False, closed: bool = False, blocked: bool = False, abuse_count: int = 0,
           extra: dict | None = None, closing: bool = False, add: dict | None = None) -> str:
    """add: 난이도 변수가 더하는 새 부정 반응 가중치(rules/difficulty.act_weights). extra: 곱하는 배율."""
    if abuse_count >= 2:
        return "end"
    if abuse_count == 1:
        return "hurt"
    if closing:
        return "close"          # 마무리에서는 새 이야기를 털어놓지 않는다
    if reveal:
        return "disclose"
    cfg = _acts()
    base = dict(cfg["closed"] if closed else cfg["blocked"] if blocked else cfg["by_stage"][stage])
    for a, w in (add or {}).items():
        base[a] = base.get(a, 0.0) + w
    for code in counselor_codes:
        for a, m in (cfg["by_counselor"].get(code) or {}).items():
            if a in base:
                base[a] *= m
    for a, m in (cfg["by_style"].get(style) or {}).items():
        if a in base:
            base[a] *= m
    for a, m in (cfg["by_resistance"].get(resistance) or {}).items():
        if a in base:
            base[a] *= m
    for a, m in (extra or {}).items():       # 데이터 영역별 조정(content/state_patterns.yaml act_weights)
        if a in base:
            base[a] *= m
    block = set(recent[-cfg["recent_block"]:])
    cand = {a: w for a, w in base.items() if a not in block and w > 0} or {a: w for a, w in base.items() if w > 0}
    names = sorted(cand)
    return rng.choices(names, weights=[cand[a] for a in names])[0]


# 상담자가 회기를 정리·마무리하는 말. 요약(SUM) 코드만으로는 회기 중간 요약과 구분이 안 돼 마무리 낱말을 같이 본다
CLOSING_RE = re.compile(r"오늘\s*(이야기|얘기|말씀|상담)\S*\s*(모아|종합해|돌아|요약해)\s*보면|오늘(은|의)?\s*(이야기|얘기|상담)?\s*(를|을)?\s*(정리|마무리)|오늘은\s*여기까지|마칠\s*시간|"
                        r"시간이\s*다\s*(됐|되었)|다음\s*(시간|번|회기|주)에(는)?|다음에는\s*어떤|오늘\s*(상담|이야기|얘기)(은|는)?\s*(어떠|어땠)|오늘\s*(이렇게\s*)?(상담|이야기|얘기|말씀)\S*(\s*\S+){0,2}\s*(어떠셨|어땠|어떠신|어떤\s*(마음|느낌|기분))")


def is_closing(counselor_text: str, remaining_sec: int | None = None) -> bool:
    """상담자가 마무리하는가. 남은 시간이 1분 안쪽이어도 마무리로 본다(실습 화면은 시간이 정해져 있다)."""
    # 시간이 다 된 뒤의 마무리 여유(음수)도 마무리다
    return bool(CLOSING_RE.search(counselor_text)) or (remaining_sec is not None and remaining_sec <= 60)


# 나온 대사에 붙이는 종류 태그(PatientAct식 '행동 먼저'의 확인 단계). 겉으로 확인되는 표지만 본다.
# 표면 사실·감정 비치기·화제 돌리기처럼 겉으로 가르기 어려운 행동은 확인하지 않는다(None).
_ACT_MARK = {
    "ask_back": re.compile(r"\?"),
    "yes_but": re.compile(r"^(네|예|맞아요|그렇죠|그렇긴|알죠|알아요)[^.?!]{0,12}?(근데|그런데|는데|지만|긴 한데)|(근데|그런데|긴 한데|지만)"),
    "refuse": re.compile(r"(하고\s*싶지\s*않|말하기\s*(싫|좀)|나중에|안\s*할래|그만|얘기\s*안|별로\s*(얘기|말))"),
    "minimize": re.compile(r"(별거|별일|다들|그\s*정도|괜찮|큰\s*문제|누구나|그냥\s*좀)"),
    "blame": re.compile(r"(때문에|탓|이\s*자꾸|가\s*자꾸|맨날|만\s*아니면|가\s*안\s*|이\s*안\s*)"),
    "end": re.compile(r"(그만|갈게|여기까지|끝낼|못\s*있겠)"),
}


def observed_ok(act: str, text: str) -> bool | None:
    """계획한 행동이 실제 대사에 보이는가. True/False, 겉으로 가르기 어려운 행동은 None."""
    t = text.strip()
    if act == "minimal":
        return len(t.replace(" ", "")) <= 15
    if act in _ACT_MARK:
        return bool(_ACT_MARK[act].search(t))
    if act in ("surface", "episode", "feel", "minimize", "blame", "change", "close", "try") and t.endswith("?"):
        return False        # 답하는 행동인데 질문으로 끝나면 되묻기가 된 것
    return None


def observed_tag(text: str) -> str | None:
    """대사만 보고 붙이는 거친 종류 태그(측정용). 여러 개면 앞의 것."""
    t = text.strip()
    if len(t.replace(" ", "")) <= 8:
        return "minimal"
    for act in ("refuse", "end", "ask_back", "yes_but", "minimize", "blame", "episode"):
        if _ACT_MARK[act].search(t):
            return act
    return None


def bucket(n: int) -> str:
    return next(b for lo, hi, b in BUCKETS if lo <= n < hi)


def length_range(act: str, style_len: list[int], prev_bucket: str | None, rng: random.Random) -> tuple[int, int]:
    """행동 길이 ∩ 스타일 길이. 겹치는 구간에서 직전 턴과 다른 길이대를 고른다(같은 길이 연속 금지)."""
    alo, ahi = act_info(act)["length"]
    slo, shi = style_len
    if slo > ahi:          # 장황형: 행동 길이보다 길게 말하는 사람. 행동 길이의 2배까지 늘린다(r2 P3: 상한에 막혀 장황하지 않았다)
        lo, hi = ahi, min(shi, ahi * 2)
    elif shi < alo:        # 과묵형: 행동 길이보다 짧게
        lo, hi = max(slo, alo // 2), shi
    else:
        lo, hi = max(alo, slo), min(ahi, shi)
    if lo > hi:
        lo, hi = alo, ahi
    parts = [(max(lo, blo), min(hi, bhi - 1), b) for blo, bhi, b in BUCKETS if max(lo, blo) <= min(hi, bhi - 1)]
    other = [p for p in parts if p[2] != prev_bucket] or parts
    if not other:
        return lo, hi
    plo, phi, _ = rng.choice(other)
    return plo, max(phi, plo + 4)


def _fill_values(card: dict) -> dict:
    job = card.get("profile", {}).get("job", "")
    jobseek = any(w in job for w in ("취준", "취업", "준비생"))
    student = not jobseek and any(w in job for w in ("학생", "학년", "고등", "중학", "대학"))
    life = card.get("life") or {}
    places = [p.get("name", p) if isinstance(p, dict) else p for p in life.get("places", [])]
    people = [p.get("name") or p.get("relation") for p in life.get("people", []) if isinstance(p, dict)]
    topic = "취업 준비" if jobseek else "학교" if student else "일"
    return {"topic": life.get("topic") or topic,
            "place": places[0] if places else ("도서관" if jobseek else "학교" if student else "회사"),
            "person": people[0] if people else "친구"}


def _josa(text: str, vals: dict) -> str:
    """넣은 낱말 뒤 조사를 받침에 맞춘다(원룸는 → 원룸은, 서아이랑 → 서아랑)."""
    for v in vals.values():
        last = str(v)[-1:]
        if "가" <= last <= "힣":
            batchim = (ord(last) - 0xAC00) % 28 != 0
            for yes, no in (("은", "는"), ("이랑", "랑"), ("을", "를")):
                text = re.sub(re.escape(str(v)) + f"({yes}|{no})(?=[\\s.,?!…])", str(v) + (yes if batchim else no), text)
    return text


def pool_line(act: str, card: dict, used: list[str], rng: random.Random, asked: bool = True) -> str | None:
    """재생성에 실패했을 때 쓸 대사. 이미 쓴 대사는 빼고 고른다(같은 대체 대사 반복 방지, 10 §3)."""
    from . import difficulty         # 문제별 방어 대사(content/defense_styles.yaml)를 앞에 둔다
    vals = _fill_values(card)
    lines = []
    own = difficulty.defense(card)["pool"].get(act, [])
    for ln in own + ([] if own and rng.random() < 0.7 else act_info(act).get("pool", [])):
        try:
            lines.append(_josa(ln.format(**vals), vals))
        except (KeyError, IndexError):
            continue
    if not asked:      # 상담자가 묻지 않았는데 "그걸 왜 물어보세요?"라고 하지 않게(11/26)
        lines = [ln for ln in lines if "물어" not in ln]
    fresh = [ln for ln in lines if ln not in used]
    if not fresh:
        return None
    return rng.choice(fresh)


def emotion_start(state: str) -> str:
    return _acts()["emotion_start"].get(state, "flat")


def emotion_label(e: str) -> str:
    return _acts()["emotions"][e]["label"]


def emotion_step(cur: str, event: str | None) -> str:
    """사건이 향하게 하는 감정으로 한 칸 다가간다. 사건이 없으면 그대로."""
    cfg = _acts()
    target = cfg["emotion_target"].get(event or "")
    if not target or target == cur:
        return cur
    graph = {k: v["next"] for k, v in cfg["emotions"].items()}
    prev = {cur: None}
    q = deque([cur])
    while q:
        x = q.popleft()
        if x == target:
            break
        for y in graph.get(x, []):
            if y not in prev:
                prev[y] = x
                q.append(y)
    if target not in prev:
        return cur
    step = target
    while prev[step] != cur:
        step = prev[step]
    return step
