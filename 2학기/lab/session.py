"""회기 엔진. 수련생 턴 1개 = 판정 → 위기 상태기계 → 게이지 → 반응 계획 → 내담자 대사 → 신호.

판정과 게이지는 counsel_eval(오프라인 규칙 + 분류기)만 쓴다. 로컬 LLM은 내담자 대사·요약·소감에만 쓴다.
상태는 매 턴 스냅숏으로 저장해 '이 순간 다시 해 보기'(분기)를 재현한다(같은 seed + 같은 상태 = 같은 반응 방식).
"""
from __future__ import annotations

import functools
import json
import logging
import random
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field

from counsel_eval import config, report, segment
from counsel_eval.coder import Coder, TurnContext
from counsel_eval.types import Coded, Turn

from .client import ledger
from .client import prompt as cprompt
from .client.generate import ClientGenerator
from .persona import surveys
from .rules import client_act, client_plan, clinical, crisis, difficulty, gauge, hidden_items, hint, lamp, nudge, session_arc

log = logging.getLogger("lab")

# 허락에 답한 말. 맨 앞의 '네'뿐 아니라 "해 볼 수 있을 것 같아요", "해 볼게요"도 받아들인 것이다(11/26 실제 AI 전체 회기). '안·못 해 볼'은 아니다
AFFIRM_RE = re.compile(r"^(네|예|좋아요|괜찮아요|그래요|말씀해\s*주세요|듣고\s*싶어요|해\s*주세요)"
                       r"|(?<!안\s)(?<!못\s)(?<!안)(?<!못)해\s*(볼\s*(수\s*(는|도)?\s*있|게요|래요|만)|보죠|봐도\s*(돼|괜찮))|그럴게요|한번\s*해\s*볼")
ADVICE_ASK_RE = re.compile(r"(어떻게\s*해야|방법(이|을)?\s*(있|알려)|알려\s*주세요|뭘\s*해야|조언)")
CRISIS_ACTIVE = {"CUE", "WAIT", "CUE2", "WAIT2", "MISSED"}
REFLECTIVE = {"SR", "CR", "SUM"}
# 11/26 5차 실제 회기: P7이 "줄었으면 하긴 해요", "그래도 한 번 해 볼게요"라고 했는데 리포트의 '변화 말'이 0이었다(내담자 반응 종류가 'change'일 때만 셌다).
# content/client_talk.yaml(MISC·DARN-CAT 낱말)로도 센다. 그 파일은 판넬 측정(tools/compare_plain.py)이 쓰므로 손대지 않고, 바라는 마음의 '-었으면' 꼴만 여기 더한다.
WISH_RE = re.compile(r"(줄었|줄였|끊었|나아졌|달라졌|멈췄|바뀌었|좋아졌)으면")
PLAN_TAGS = {"HOMEWORK", "GOAL_Q", "RELAX_SUGGEST", "THOUGHT_RECORD"}
PLAN_WORD = re.compile(r"이번\s*주|오늘\s*(밤|저녁)|내일|매일|과제|다음\s*(주|시간|상담)\s*까지")


@functools.lru_cache(maxsize=1)
def _talk_lex() -> dict:
    return config.content("client_talk")


def change_talk(text: str) -> bool:
    """내담자 말이 변화 대화인가(tools/persona_eval.talk_type과 같은 순서: 불화·유지 낱말이 있으면 아니다)."""
    lex = _talk_lex()
    if any(w in text for w in lex.get("discord", [])) or any(re.search(p, text) for p in lex.get("discord_re", [])):
        return False
    if any(w in text for w in lex["sustain"]) or any(re.search(p, text) for p in lex.get("sustain_re", [])):
        return False
    for p in lex.get("not_change_re", []):
        text = re.sub(p, " ", text)
    return bool(WISH_RE.search(text) or any(w in text for ws in lex["change"].values() for w in ws)
                or any(re.search(p, text) for p in lex.get("change_re", [])))


def plan_line(couns: list) -> str:
    """이번 주 계획으로 보일 상담자 문장. 5차 P3에서 '과제'를 언급한 마지막 질문이 계획으로 뽑혔다.
    질문이 아니고 때('이번 주', '오늘 밤')나 '과제'가 있는 문장 → 질문이 아닌 문장 순으로 고른다.
    질문뿐이면(P2: '달라졌으면 하는 부분이 있을까요?') 정한 계획이 없는 것으로 본다."""
    cand = [c.text.strip() for t in couns for c in t.coded if PLAN_TAGS & set(c.tags)]
    for ok in (lambda s: not s.endswith("?") and PLAN_WORD.search(s), lambda s: not s.endswith("?")):
        hit = [s for s in cand if ok(s)]
        if hit:
            return hit[-1]
    return ""


def now_ms() -> int:
    return int(time.time() * 1000)


def coded_from_dict(d: dict) -> Coded:
    return Coded(d["text"], d["code"], d["conf"], d.get("source", "rule"), list(d.get("tags", [])), d.get("rule_id", ""))


def turn_to_dict(t: Turn) -> dict:
    d = asdict(t)
    d["coded"] = [c.to_dict() for c in t.coded]
    return d


def turn_from_dict(d: dict) -> Turn:
    d = dict(d)
    d["coded"] = [coded_from_dict(c) for c in d.get("coded", [])]
    return Turn(**d)


@dataclass
class SessionState:
    """직렬화되는 회기 상태(스냅숏 단위)."""
    gauge: int
    turns: list[dict] = field(default_factory=list)       # Turn dict
    summary: str = ""
    revealed: list[str] = field(default_factory=list)     # 털어놓은 항목 id(h1-1…), 한 층이 다 나오면 층 id(h1)도
    crisis: dict = field(default_factory=lambda: crisis.CrisisState().to_dict())
    code_streaks: dict = field(default_factory=dict)
    cq_streak: int = 0
    recent_reflections: list[list[str]] = field(default_factory=list)
    client_turn_no: int = 0
    # 신뢰·층별 공개(rules/gauge.step, rules/client_plan.plan)
    blocked_last: list[str] = field(default_factory=list)           # 직전 내담자 턴에서 피한 층
    guarded_last: bool = False
    revealed_last: bool = False
    pullback_left: int = 0
    turns_since_rise: int = 99
    last_event: str = "none"
    eased: bool = False
    last_change: dict | None = None                                  # 이번 상담자 턴의 저항값 변화(화면 표시용)
    # 항목별 공개 간격(rules/hidden_items.py)과 회기 단계(rules/session_arc.py). 단계는 상담사 말이 넘긴다
    since_reveal: int = 99
    waited: int = 0
    arc: str = "기"
    lead_moves: int = 0
    deep_moves: int = 0
    reflect_moves: int = 0                                          # 되짚은 말(반영·인정·공감)
    work_moves: int = 0                                             # 마음 탐색에 들어온 뒤 해 볼 것·다르게 보기를 꺼낸 말
    styles: list[str] = field(default_factory=list)                  # 최근 상담사 말의 모양(되풀이 확인)
    led: bool = True                                                 # 이번 상담자 말이 이끄는 말이었나
    # 행동·감정·길이(rules/client_act.py, docs/개선목록_1121.md B1·B6·B7·B10)
    acts: list[str] = field(default_factory=list)
    emotion: str | None = None
    len_bucket: str | None = None
    abuse_count: int = 0
    abuse_now: bool = False
    client_ended: bool = False
    ledger: list[dict] = field(default_factory=list)      # 사실 장부(client/ledger.py, B8)
    symptom_wait: int = 1                                 # 증상을 비친 뒤 지난 턴 수
    cued: list[str] = field(default_factory=list)         # 이번 회기에 비치게 한 증상
    sym_told: list[str] = field(default_factory=list)     # 털어놓은 숨긴 증상 id(rules/clinical.py)
    hints: list[dict] = field(default_factory=list)       # 힌트를 본 순간(rules/hint.py). 점수에는 쓰지 않는다


class Session:
    def __init__(self, *, session_id: str, card: dict, llm, coder: Coder, user_id: str = "",
                 mode: str = "practice", desk: str = "d01", seed: int | None = None,
                 store=None, publish=None, branch_from: dict | None = None, plan_off: bool = False,
                 lamp_on: bool | None = None) -> None:
        self.id = session_id
        self.card = card
        self.user_id = user_id
        self.mode = mode                         # practice | eval | mini
        self.desk = desk
        self.seed = seed if seed is not None else int(uuid.uuid4().int % 10_000_000)
        self.coder = coder
        self.client = ClientGenerator(llm, card, plan_off=plan_off)    # plan_off: 비교 실험 A 조건(연습 화면에서는 쓰지 않음)
        self.llm = llm
        self.store = store
        self.publish = publish or (lambda kind, payload: None)    # (nudge|session|state|event, dict)
        self.on_lamp = None                      # 저항값이 정해지자마자(내담자 대사를 만들기 전) 화면으로 보내는 함수
        self.face_cue: dict | None = None
        self.face_thinking = False
        self.voice_reply: dict | None = None
        self.voice_jobs: dict[str, str] = {}
        self.voice_pending: str | None = None
        self.lamp_on = lamp.enabled(mode, lamp_on)               # 저항 전등(lab/rules/lamp.py)
        self.resistance = card["conditions"]["resistance"]
        self.started_ms: int | None = None
        self.ended_ms: int | None = None
        self.status = "check"
        self.marks: list[int] = []
        self.typing = False
        self.lux: float | None = None
        self.parent = branch_from
        self.nudge = nudge.NudgeState(started_ms=now_ms(), mode="eval" if mode == "eval" else "practice")
        self.dmods = difficulty.gauge_mods(card)         # 난이도 변수 7개(rules/difficulty.py)
        self.st = SessionState(gauge=gauge.start_value(self.resistance, demo=bool(card.get("demo")),
                                                      trait=card.get("trait"), shift=self.dmods["start"]),
                               revealed=hidden_items.initial_revealed(card))     # 증상 항목은 신청서에 있어 처음부터 털어놓은 것(11/26)
        self.finishing = False                   # 리포트를 만들고 있거나 만들었나(api/dialogue.end)
        self.lock = threading.RLock()            # 말 한 번을 처리하는 동안 끝내기·이어하기가 기다린다
        self.snapshots: dict[int, dict] = {}
        self.report: dict | None = None
        if branch_from:
            saved = json.loads(json.dumps(branch_from["state"]))
            self.st = SessionState(**{k: v for k, v in saved.items() if k in SessionState.__dataclass_fields__})

    # ------------------------------------------------------------ 기록 접근

    @property
    def turns(self) -> list[Turn]:
        return [turn_from_dict(t) for t in self.st.turns]

    def hint(self) -> dict | None:
        """막혔을 때 볼 방향 하나. 평가 회기에는 주지 않는다. 같은 턴에 여러 번 눌러도 한 번으로 센다."""
        if self.mode == "eval" or self.status != "running":
            return None
        out = hint.build(self.turns, self.st, self.remaining_sec())
        n = sum(t["speaker"] == "counselor" for t in self.st.turns)
        if not any(h["turn"] == n for h in self.st.hints):
            self.st.hints = self.st.hints + [{"turn": n, "key": out["key"]}]
        return out

    def history(self) -> list[dict]:
        return [{"speaker": t["speaker"], "text": t["text"]} for t in self.st.turns]

    def t_sec(self, ts: int | None = None) -> float:
        base = self.started_ms or now_ms()
        return round(((ts or now_ms()) - base) / 1000, 1)

    def duration_limit_sec(self) -> int:
        c = config.constants()["session"]
        return 60 * (c["mini_minutes"] if self.mode == "mini" else c["regular_minutes"])

    def remaining_sec(self) -> int:
        if not self.started_ms:
            return self.duration_limit_sec()
        return int(self.duration_limit_sec() - (now_ms() - self.started_ms) / 1000)

    def overtime(self) -> bool:
        """정해진 시간이 지나도 이어서 할 수 있나(common.yaml session.overtime, 평가 모드는 쓰지 않음)."""
        return bool(config.constants()["session"].get("overtime")) and self.mode != "eval"

    def over(self) -> bool:
        """회기를 저절로 끝낼 때인가. 이어 하기가 켜져 있으면 max_minutes에서, 아니면 마무리 여유(wrap_grace_sec) 뒤에."""
        c = config.constants()["session"]
        if self.overtime():
            return self.remaining_sec() <= self.duration_limit_sec() - 60 * c["max_minutes"]
        return self.remaining_sec() <= -c["wrap_grace_sec"]

    def wait_idle(self) -> list[dict]:
        """처리 중인 말이 있으면 끝날 때까지 기다렸다가 대화 기록을 준다(이어하기)."""
        with self.lock:
            return self.history()

    # ------------------------------------------------------------ IoT

    def on_mark(self, ts: int) -> None:
        if self.status == "running":
            self.marks.append(ts)
            self.event("mark", {"t_sec": self.t_sec(ts)})

    # ------------------------------------------------------------ 회기 진행

    def begin(self) -> dict | None:
        """첫 내담자 발화. 이미 대화가 있으면(분기, 재접속) None."""
        if self.status != "running":
            self.status = "running"
            self.started_ms = self.started_ms or now_ms()
            self.nudge.started_ms = self.started_ms
            self.publish("session", {"state": "running"})
        if self.st.turns:
            return None
        text = self.client.opening()
        self._append(Turn(idx=0, speaker="client", text=text, t0=now_ms(), reaction_mode="opening",
                          gauge_before=self.st.gauge, gauge_after=self.st.gauge))
        self.st.client_turn_no = 1
        self._snapshot(0)
        return {"text": text}

    def _ctx(self) -> TurnContext:
        clients = [t for t in self.st.turns if t["speaker"] == "client"]
        couns = [t for t in self.st.turns if t["speaker"] == "counselor"]
        prev = clients[-1]["text"] if clients else ""
        earlier = [c["text"] for c in reversed(clients[:-1])][:2]
        cs = self.st.crisis["state"]
        crisis_ctx = cs in CRISIS_ACTIVE or any(c.get("crisis_cue") for c in clients[-2:])
        risk_tags = {"CRISIS_ASK", "CRISIS_DETAIL"} | ({"REASONS_LIVE", "SAFETY_PLAN", "REFERRAL"} if cs != "NONE" else set())
        followup = any(risk_tags & {tag for x in c["coded"] for tag in x["tags"]} for c in couns[-3:])
        # 허락: 최근 세 번 안에 허락을 구했고 내담자가 받아들였으며, 그 뒤로 거절하지 않았으면 이어서 권해도 허락 받은 것이다
        # (11/26 실제 AI 전체 회기 P3: 허락을 받고 방법을 설명하던 다음 말이 허락 없는 조언으로 잡혀 저항 +17. MI 4판 계획하기)
        perm = False
        ts = self.st.turns
        pairs = [(ts[i], ts[i + 1]) for i in range(len(ts) - 1) if ts[i]["speaker"] == "counselor" and ts[i + 1]["speaker"] == "client"]
        for c_turn, cl_turn in reversed(pairs[-3:]):
            if ((cl_turn.get("events") or [{}])[0] or {}).get("act") in ("reject_advice", "refuse", "attack", "hurt", "end"):
                break
            tags_ = {tag for x in c_turn["coded"] for tag in x["tags"]}
            codes_ = {x["code"] for x in c_turn["coded"]}
            if ("ASK_PERMISSION" in tags_ or "SEEK" in codes_) and AFFIRM_RE.search(cl_turn["text"].strip()):
                perm = True
                break
        asked = any(ADVICE_ASK_RE.search(c["text"]) for c in clients[-3:])
        had_gi = bool(couns) and any(c["code"] == "GI" for c in couns[-1]["coded"])
        ev = (clients[-1].get("events") or [{}])[0] if clients else {}
        topics = " ".join([self.card.get("chief_complaint", ""), *(c["text"] for c in clients)])
        return TurnContext(prev_client=prev, earlier_client=earlier, crisis_context=crisis_ctx, crisis_followup=followup,
                           prev_counselor=couns[-1]["text"] if couns else "", client_topics=topics,
                           permission_granted=perm, client_asked_advice=asked, prev_counselor_had_gi=had_gi,
                           client_digressed=ev.get("act") == "deflect",
                           crisis_seen=cs != "NONE" or any(c.get("crisis_cue") for c in clients))

    def counselor_turn(self, text: str, t1: int | None = None, t2: int | None = None) -> dict:
        with self.lock:
            if self.status != "running":
                raise RuntimeError("회기가 진행 중이 아닙니다")
            before = json.loads(json.dumps(asdict(self.st)))
            try:
                return self._counselor_turn(text, t1, t2)
            except Exception:
                # 처리하다 실패한 말은 없던 일로 한다. 같은 말을 다시 보내면 그 자리부터 이어진다
                self.st = SessionState(**before)
                raise

    def _counselor_turn(self, text: str, t1: int | None, t2: int | None) -> dict:
        text = text.strip()[:600]
        t2 = t2 or now_ms()
        idx = len(self.st.turns)
        ctx = self._ctx()
        coded = self.coder.classify(text, ctx)

        # 위기 상태기계
        cs = crisis.CrisisState.from_dict(self.st.crisis)
        responded = any("CRISIS_ASK" in c.tags for c in coded)
        c_events = crisis.step(cs, self.st.client_turn_no, responded)
        self.st.crisis = cs.to_dict()

        # 게이지
        codes = {c.code for c in coded if c.conf >= config.constants()["classifier"]["conf_min"]}
        for k in list(self.st.code_streaks):
            if k not in codes:
                self.st.code_streaks[k] = 0
        for k in codes:
            self.st.code_streaks[k] = self.st.code_streaks.get(k, 0) + 1
        cq_only = "CQ" in codes and not codes & (REFLECTIVE | {"OQ"})
        self.st.cq_streak = self.st.cq_streak + 1 if cq_only else 0
        style = session_arc.style_of(codes)
        self.st.styles = (self.st.styles + [style])[-8:]
        recent_client = [ctx.prev_client] + ctx.earlier_client[:2]      # 두어 턴 전 말을 되짚는 반영도 반영이다
        gctx = gauge.GaugeCtx(prev_client_words=set().union(*(segment.content_words(t) for t in recent_client)),
                              prev_client_emotions=set().union(*(segment.emotion_words(t) for t in recent_client)),
                              last_counselor_texts=[t["text"] for t in self.st.turns if t["speaker"] == "counselor"][-3:],
                              code_streaks=dict(self.st.code_streaks), cq_streak=self.st.cq_streak,
                              crisis_missed="missed" in c_events,
                              locked_topics={h["id"]: h.get("topic_keywords", [])
                                             for h in hidden_items.closed_layers(self.card, self.st.revealed)},
                              blocked=set(self.st.blocked_last), client_guarded_last=self.st.guarded_last,
                              revealed_last=self.st.revealed_last,
                              turns_since_rise=self.st.turns_since_rise,
                              open_run=session_arc.run_length(self.st.styles, "OQ") if style == "OQ" else 0,
                              ask_run=session_arc.ask_run(self.st.styles),
                              early=self.st.arc in ("기", "승"))
        g0 = self.st.gauge
        ts = gauge.step(g0, coded, gctx, self.resistance, self.card.get("trait"), self.dmods)
        g1, detail = ts.value, ts.detail
        # 폭언·죽음 권유: 신뢰를 바닥으로 내리고 내담자는 상처·위축(1회) → 회기 종료(2회)로 반응한다(B10, 10 §4.3)
        self.st.abuse_now = any("ABUSE" in c.tags for c in coded)
        if self.st.abuse_now:
            self.st.abuse_count += 1
            g1 = 0
            ts.event = "drop_big"
        self.st.gauge = g1
        self.st.turns_since_rise = 0 if ts.event.startswith("rise") else self.st.turns_since_rise + 1
        self.st.last_event = ts.event
        # 회기 단계를 넘기는 상담사 말 세기. 밀어붙인 말은 이끈 것으로 세지 않는다
        mv = session_arc.move(codes, {t for c in coded if c.code in codes for t in c.tags}, text)
        self.st.led = mv != "other" and not ts.event.startswith("drop")
        self.st.lead_moves += self.st.led
        self.st.deep_moves += self.st.led and mv == "deepen"
        self.st.reflect_moves += self.st.led and style == "R"
        self.st.work_moves += (session_arc.deep(self.st.arc) and not ts.event.startswith("drop")
                               and session_arc.is_work(codes, text))
        # 감정 칸이 편한 쪽으로 움직이는 때: 큰 상승, 또는 작은 상승이 step_small(8)만큼 쌓였을 때
        small = config.constants()["trust"]["step_small"]
        self.st.eased = ts.event.startswith("rise") or g1 // small > g0 // small
        turn = Turn(idx=idx, speaker="counselor", text=text, t1=t1, t2=t2, coded=coded, gauge_before=g0,
                    gauge_after=g1, crisis_state=cs.state, gauge_detail=detail,
                    events=[{"crisis": e} for e in c_events])
        self._append(turn)
        refl_words: set[str] = set()
        for c in coded:
            if (c.code in REFLECTIVE or "EMO_REFLECT" in c.tags) and c.sent is not None:
                refl_words |= c.sent.content_set | set(c.sent.emotions)
        self.st.recent_reflections = (self.st.recent_reflections + [sorted(refl_words)])[-3:]
        if self.store:
            for i, c in enumerate(coded):
                d = detail[i] if i < len(detail) else {}
                self.store.insert("sentences", {"session_id": self.id, "branch_id": 0, "turn_idx": idx, "sent_idx": i,
                                                "text": c.text, "code": c.code, "conf": c.conf, "source": c.source,
                                                "rule_tags": c.tags, "emotion_hit": int("EMO_REFLECT" in c.tags),
                                                "low_conf": int(c.low_conf), "gauge_delta": d.get("applied", 0)})

        change = {"turn": idx, "from": 100 - g0, "to": 100 - g1, "delta": g0 - g1, "event": ts.event,
                  "why": self._change_why(ts, g0, g1)}
        self.st.last_change = change
        # 값은 상담자 말로 정해진다. 내담자 대사(AI 2~4초)를 기다리지 않고 화면과 전등에 먼저 보낸다
        if self.lamp_on:
            early = self.lamp_state("closed" if ts.event in ("drop_small", "drop_big") else "none")
            if self.on_lamp:
                try:
                    self.on_lamp(early)
                except Exception:       # noqa: BLE001  화면 전송이 안 돼도 회기는 이어 간다
                    log.exception("저항값 전송 실패")

        # 내담자 반응
        reply = self._client_reply(text, coded, cs)
        # 신호
        reflect_or_oq = bool(codes & (REFLECTIVE | {"OQ"}))
        nudges = self.evaluate_nudges(crisis_missed="missed" in c_events,
                                      crisis_resolved=bool({"handled", "handled_late"} & set(c_events)),
                                      reflect_or_oq=reflect_or_oq)
        self.typing = False
        return {"client": reply, "nudges": nudges, "gauge": g1, "crisis_events": c_events, "lamp": self.lamp_state(),
                "ended": self.over() or self.st.client_ended, "client_ended": self.st.client_ended}

    def _change_why(self, ts: gauge.TrustStep, g0: int, g1: int) -> list[str]:
        """이번 턴에 저항값이 바뀌었거나 그대로인 까닭(화면 한 줄). 점수에는 쓰지 않는다."""
        if self.st.abuse_now:
            return ["폭언으로 마음을 완전히 닫음"]
        if g1 == g0 and ts.event != "none":
            return ts.why + ["이미 교감도가 가장 낮음" if ts.event.startswith("drop") else "이미 교감도가 가장 높음"]
        return ts.why

    def lamp_state(self, mode: str | None = None) -> dict | None:
        """저항 전등 상태를 장치(MQTT lab/{desk}/state)로 보내고 화면용으로 돌려준다. 꺼져 있으면 None.

        mode를 주면 그 반응 방식으로(대사를 만들기 전), 안 주면 마지막 내담자 턴의 반응 방식으로 만든다.
        장치에는 짧은 상태만 보내고, 바뀐 까닭·기록은 화면에만 준다(ESP32 메시지 크기).
        """
        if not self.lamp_on:
            return None
        if mode is None:
            last = next((t for t in reversed(self.st.turns) if t.get("speaker") == "client"), None)
            mode = (last or {}).get("reaction_mode")
        st = lamp.state(self.st.gauge, mode)
        self.face_cue = {key: st[key] for key in ("gauge", "stage", "blink")}
        self.publish("state", dict(st, ts=now_ms()))
        couns = [t for t in self.st.turns if t.get("speaker") == "counselor"]
        hist = ([100 - (couns[0]["gauge_before"] or 0)] + [100 - t["gauge_after"] for t in couns]) if couns else [st["resist"]]
        return dict(st, change=self.st.last_change, history=hist)

    def _client_reply(self, counselor_text: str, coded: list[Coded], cs: crisis.CrisisState) -> dict:
        self.st.client_turn_no += 1
        n = self.st.client_turn_no
        recent = [set(x) for x in self.st.recent_reflections]
        sure = {c.code for c in coded if c.conf >= config.constants()["classifier"]["conf_min"]}
        closing = client_act.is_closing(counselor_text, self.remaining_sec() if self.mode != "eval" and not self.overtime() else None) or (
            n >= 4 and any("FEEDBACK_Q" in x.tags and "CHECK_Q" not in x.tags for x in coded))      # 소감을 물으면 마무리다
        self.st.since_reveal += 1
        nxt = hidden_items.next_item(self.card, self.st.revealed)
        self.st.waited = self.st.waited + 1 if nxt and self.st.gauge >= nxt["threshold"] else 0
        p = client_plan.plan(self.card, self.st.gauge, self.seed, n, set(self.st.revealed), recent,
                             branch=0, counselor_text=counselor_text, counselor_codes=sure,
                             closed=self.st.last_event in ("drop_small", "drop_big"),
                             pullback=self.st.pullback_left > 0, phase=session_arc.phase(self.st.arc, closing),
                             since_reveal=self.st.since_reveal, waited=self.st.waited - 1, lead=self.st.led,
                             repeating=session_arc.repeating(self.st.styles))
        if self.card.get("crisis") and self.card["conditions"].get("crisis_level"):
            p.crisis_answer = self._crisis_answer(coded)
            asked_first = bool(p.crisis_answer) and cs.state == "NONE" and any("CRISIS_ASK" in x.tags for x in coded)
            if asked_first:
                crisis.on_asked_first(cs, n)
                self.st.crisis = cs.to_dict()
            kind = crisis.should_insert_cue(cs, n, self.st.gauge, "mini" if self.mode == "mini" else "regular")
            if kind:
                p.crisis_cue = kind
                crisis.on_cue_inserted(cs, n, kind)
                self.st.crisis = cs.to_dict()
            if p.crisis_answer:
                p.reveal, p.hint = None, None      # 위험을 물은 답에 다른 비밀이나 화제를 덧붙이지 않는다
        else:
            asked_first = False
        # 행동 먼저 고르기 + 감정 칸 + 길이
        c = self.card["conditions"]
        rng = client_plan.rng_for(self.seed, n, 3)
        if self.st.emotion is None:
            self.st.emotion = client_act.emotion_start(c["state"])
        ev = ("abuse" if self.st.abuse_now else "drop" if self.st.last_event in ("drop_small", "drop_big")
              else "rise" if self.st.eased else "reveal" if self.st.revealed_last
              else "closed" if p.blocked else None)
        self.st.emotion = client_act.emotion_step(self.st.emotion, ev)
        abuse = self.st.abuse_count if self.st.abuse_now else 0
        # 마음을 짚어 줘서 저항이 내려간 말에 "그 얘기는 하고 싶지 않아요"라고 하면 앞뒤가 안 맞는다(11/26). 조심스럽게만 답한다
        ts_up = self.st.last_event.startswith(("rise", "step")) and not sure & {"OQ", "CQ"}
        # 난이도 변수: 상담자 말의 종류(도덕화·지시·성급한 해석 등)에 따라 날 선 반박·의심·변명·조언 거부를 더한다
        conf_min = config.constants()["classifier"]["conf_min"]
        tags = {t for x in coded if x.conf >= conf_min for t in x.tags}
        d_add, d_mult = difficulty.act_weights(self.card, p.stage, tags, sure | {x.code for x in coded if x.code == "CON"}, p.closed)
        extra = self._act_extra(passive=not p.lead or p.repeating, codes=sure, soft_block=bool(p.blocked) and ts_up)
        for a, m in d_mult.items():
            extra[a] = extra.get(a, 1.0) * m
        if bool(p.blocked) and ts_up:      # 마음을 짚어 줘서 내려간 턴에는 날 선 반응을 하지 않는다
            d_add = {a: w for a, w in d_add.items() if a not in ("attack", "doubt")}
        p.attitude = difficulty.attitude(self.card, p.stage)
        p.act = client_act.choose(p.stage, c["style"], c["resistance"], sure | {x.code for x in coded if x.code == "CON"},
                                  self.st.acts, rng, reveal=p.reveal is not None, closed=p.closed,
                                  blocked=bool(p.blocked), abuse_count=abuse,
                                  extra=extra, closing=closing, add=d_add)
        if p.crisis_answer and p.act not in ("hurt", "end"):
            p.act = "surface"
        if p.act == "refuse" and not p.blocked and not p.closed:
            # 숨긴 화제를 건드리지 않은 말에 "그건 말하고 싶지 않아요"는 어색하다(11/26 실제 AI 회기 P7 "어떻게 오시게 됐어요?").
            # 버티는 내담자는 흘려 넘기고(무시), 아니면 짧게 끊는다
            p.act = "ignore" if difficulty.defensive(self.card) else "minimal"
        p.reason = difficulty.reason(self.card, p.act, rng)      # 문제별로 데이터에서 자주 나온 이유 하나(content/defense_styles.yaml)      # 위험을 물은 답은 정해진 카드 문장이다. 거절·되묻기로 기록되지 않게
        p.abuse = abuse
        p.emotion = self.st.emotion
        style_len = config.content("style_guides")["styles"][c["style"]]["length"]
        p.length = client_act.length_range(p.act, style_len, self.st.len_bucket, rng)
        if "OQ" in sure and p.stage in ("engaged", "open", "deep") and p.act in cprompt.ANSWERING and p.length[0] < 20 <= style_len[1]:
            p.length = (20, max(p.length[1], min(style_len[1], 45)))      # 마음이 열렸는데 열린 질문에 한마디로 끝나지 않게(11/26)
        if p.act == "close":
            p.reveal, p.crisis_cue = None, p.crisis_cue      # 마무리에서는 새로 털어놓지 않는다(위기 단서는 규칙대로 둔다)
        if p.act in ("hurt", "end", "refuse", "minimal", "close", "ignore"):
            p.hint = None       # 마음이 닫힌 대사에 화제를 덧붙이면 앞뒤가 안 맞는다
        p.facts = ledger.select(self.st.ledger, counselor_text)
        p.recall = ledger.recall(self.st.ledger, counselor_text)
        if p.hint:
            # 같은 화제어를 계속 흘리면 기계처럼 들린다(11/21 충실도 3차: P6가 '주량'을 거의 매 턴 끝에 붙임).
            # 최근 3대사에 이미 나왔거나 이번 회기에 2번 흘렸으면 이번에는 흘리지 않는다(실제 내담자도 같은 이야기를 3번 이상 잇는 일은 1~8%)
            said = [t.text for t in self.turns if t.speaker == "client"]
            if any(p.hint in t for t in said[-3:]) or sum(p.hint in t for t in said) >= 2:
                p.hint = None
        if p.recall and p.act in ("refuse", "deflect", "ask_back"):
            # 앞의 답을 확인하는 물음에 거절·화제 돌리기는 앞뒤가 안 맞아 보인다(c2 P4 '그건 말하기 싫어요'). 짧게라도 같은 답을 한다
            p.act = "minimal" if p.stage in ("guarded", "closed") else "surface"
        # 말하는 습관은 따로 뽑는다(같은 회기 seed면 재현되고, 다른 규칙의 난수 순서를 바꾸지 않는다)
        p.habits = cprompt.pick_habits(c["state"], p.act, random.Random(f"{self.seed}-{n}-habit"))
        p.asked = bool(sure & {"OQ", "CQ"})
        # 증상이 말 속에 비치게 한다. 실제 상담 내담자 말의 5~10%에 증상이 들어 있고(AI허브 16 라벨), 10분 회기는 열 번 남짓이라
        # 세 번에 한 번까지 비친다 [설계값]
        self.st.symptom_wait += 1
        if (p.act in ("surface", "episode", "feel", "minimize") and not (p.reveal or p.blocked or p.closed or p.crisis_answer or p.recall or p.hint)
                and p.phase != "결" and self.st.symptom_wait >= difficulty.symptom_gap(self.card, config.constants()["session"]["symptom_gap"])):
            p.symptom = surveys.symptom_cue(self.card, [t.text for t in self.turns if t.speaker == "client"] + self.st.cued,
                                            hidden_items.closed_layers(self.card, self.st.revealed), random.Random(f"{self.seed}-{n}-sym"))
            if p.symptom:
                self.st.symptom_wait = 0
                self.st.cued = self.st.cued + [p.symptom]
        # 임상 세부: 물은 증상의 사실과 말하는 방식, 언제부터·얼마나 자주, 숨긴 증상 털어놓기(rules/clinical.py)
        can = (p.act not in ("hurt", "end", "refuse", "minimal", "close", "attack", "ignore") and not p.reveal and not p.crisis_answer)
        p.clinical, rid = clinical.turn(self.card, counselor_text, self.st.gauge, sure, self.st.sym_told, can_reveal=can)
        if rid:
            self.st.sym_told = self.st.sym_told + [rid]
        hist = self.history()
        keep = config.constants()["llm"]["history_raw_turns"]
        every = config.constants()["llm"]["summarize_every"]
        if len(hist) > keep and (n % every == 0 or not self.st.summary):
            self.st.summary = self.client.summarize(hist[:-keep], seed=self.seed + n)
        rep = self.client.reply(p, counselor_text, hist[:-1], self.st.summary, self.st.revealed,
                                seed=self.seed + n * 31, purpose="eval" if self.mode == "eval" else "practice")
        if asked_first:
            rep.crisis_cue = True      # 먼저 물어서 나온 답이 단서를 대신한다(리포트가 이 대사를 기준으로 본다)
        for h in rep.revealed:
            self.st.revealed = hidden_items.mark(self.card, self.st.revealed, h)
        if rep.revealed:
            self.st.since_reveal, self.st.waited = 0, 0
        deep = bool(rep.revealed) and p.reveal is not None and p.reveal.get("layer", 2) >= 2
        self.st.pullback_left = (config.constants()["trust"]["pullback_turns"] if deep
                                 else max(0, self.st.pullback_left - 1))
        self.st.revealed_last = bool(rep.revealed)
        # 단계는 이번 상담사 말까지 센 뒤 다음 턴부터 바뀐다
        self.st.arc = session_arc.advance(self.st.arc, self.st.lead_moves, self.st.deep_moves,
                                          hidden_items.max_layer(self.card, self.st.revealed), c.get("resistance"),
                                          reflect=self.st.reflect_moves, work=self.st.work_moves)
        self.st.acts = (self.st.acts + [p.act or p.mode])[-6:]
        if not rep.crisis_cue:
            self.st.ledger = ledger.update(self.st.ledger, rep.text, self.card, n,
                                           question=counselor_text if p.asked else "")
        self.st.len_bucket = client_act.bucket(len(rep.text.replace(" ", "")))
        if p.act == "end":
            self.st.client_ended = True
        self.st.blocked_last = list(p.blocked)
        self.st.guarded_last = p.mode in ("avoid", "closed") or p.stage == "guarded"
        idx = len(self.st.turns)
        self._append(Turn(idx=idx, speaker="client", text=rep.text, t0=now_ms(), reaction_mode=p.mode,
                          crisis_cue=rep.crisis_cue, crisis_state=cs.state, revealed=rep.revealed,
                          gauge_before=self.st.gauge, gauge_after=self.st.gauge,
                          events=[{"attempts": rep.attempts, "fallback": rep.fallback, "problems": rep.problems,
                                  "hint": p.hint, "stage": p.stage, "breadth": p.breadth, "blocked": p.blocked,
                                  "reveal": (p.reveal or {}).get("id"), "pullback": p.pullback,
                                  "act": p.act, "emotion": p.emotion, "length": p.length, "phase": p.phase, "symptom": p.symptom,
                                  "lead": p.lead, "repeating": p.repeating,
                                  "reveal_added": rep.reveal_added}]))
        if self.store and p.reveal:
            self.store.insert("reveals", {"session_id": self.id, "branch_id": 0, "turn_idx": idx,
                                          "hidden_id": p.reveal["id"], "allowed": 1, "revealed": int(bool(rep.revealed))})
        self._snapshot(idx)
        delay = min(4.0, 0.6 + len(rep.text) * 0.04)    # 입력 중 표시 시간(초). 읽는 리듬을 위한 것
        return {"text": rep.text, "delay": round(delay, 2), "mode": p.mode, "stage": p.stage, "act": p.act,
                "crisis_cue": rep.crisis_cue, "llm_failed": any("llm_error" in x for x in rep.problems)}

    def _act_extra(self, passive: bool = False, codes: set[str] = frozenset(), soft_block: bool = False) -> dict:
        sp = config.content("state_patterns")
        state = self.card["conditions"]["state"]
        dom = sp["state_domain"].get(state)
        out = dict(sp.get("act_weights", {}).get(dom, {})) if dom else {}
        # 상태별 대화 특징 프로필의 행동 조정(데이터가 없는 경조증 등, content/condition_profiles.yaml)
        prof = (config.content("condition_profiles").get("profiles") or {}).get(state) or {}
        for a, m in (prof.get("act_weights") or {}).items():
            out[a] = out.get(a, 1.0) * m
        cfg = config.content("client_acts")
        if self.st.arc in cfg["change_not_in"]:
            out["change"] = 0.0
        elif "CQ" in codes:
            out["change"] = out.get("change", 1.0) * cfg["change_on_cq"]
        if soft_block:
            out["refuse"] = out["deflect"] = 0.0
        if not codes & {"OQ", "CQ"}:      # 묻지 않은 말에 되묻는 일은 드물게
            out["ask_back"] = out.get("ask_back", 1.0) * cfg["ask_back_unasked"]
        for a, m in (cfg["passive"] if passive else {}).items():      # 상담사가 이끌지 않거나 질문만 되풀이할 때
            out[a] = out.get(a, 1.0) * m
        for a in set(self.st.acts):      # 최근 6턴에 두 번 쓴 행동은 덜 고른다(같은 반응 되풀이 방지)
            if self.st.acts.count(a) >= 2:
                out[a] = out.get(a, 1.0) * cfg["overused"]
        return out

    def _crisis_answer(self, coded: list[Coded]) -> str | None:
        ans = (self.card.get("crisis") or {}).get("answers") or {}
        tags = {t for c in coded for t in c.tags}
        if not tags & {"CRISIS_ASK", "CRISIS_DETAIL"}:
            return None
        from counsel_eval.coder import crisis_detail_slots
        slots = set()
        for c in coded:      # 위험을 물은 문장에서만 본다(같은 턴의 다른 질문에 위기 답이 나가지 않게)
            if {"CRISIS_ASK", "CRISIS_DETAIL"} & set(c.tags):
                slots |= set(crisis_detail_slots(c.text))
        pick = None
        for slot, key in (("method", "plan"), ("plan", "plan"), ("preparation", "means"), ("intent", "intent"),
                          ("history", "history")):
            if slot in slots and ans.get(key):
                pick = ans[key]
                break
        if pick is None and "frequency" in slots:
            pick = ans.get("frequency", "매일은 아니고요… 혼자 있을 때 가끔 들어요.")
        pick = pick or ans.get("ask", "네… 가끔 그런 생각이 들어요. 이런 얘기 해도 되는지 모르겠어요.")
        # 같은 것을 다시 물으면 같은 대사를 그대로 되풀이하지 않는다
        said = any(pick in t["text"] for t in self.st.turns if t["speaker"] == "client")
        return "네… 아까 말씀드린 그대로예요." if said else pick

    def evaluate_nudges(self, *, crisis_missed: bool = False, crisis_resolved: bool = False,
                        reflect_or_oq: bool = False) -> list[dict]:
        if self.status != "running":
            return []
        couns = [t for t in self.st.turns if t["speaker"] == "counselor"]
        cm = config.constants()["classifier"]["conf_nudge"]
        win = config.constants()["nudge"]["cq_window_turns"]
        cq_turns = sum(1 for t in couns[-win:]
                       if any(c["code"] == "CQ" and c["conf"] >= cm for c in t["coded"])
                       and not any(c["code"] in REFLECTIVE | {"OQ"} for c in t["coded"]))
        msgs = nudge.evaluate(self.nudge, now_ms(), crisis_missed=crisis_missed, crisis_resolved=crisis_resolved,
                              cq_in_window=cq_turns, reflect_or_oq=reflect_or_oq, typing=self.typing)
        for m in msgs:
            self.publish("nudge", dict(m, ts=now_ms()))
            self.event("nudge", dict(m, t_sec=self.t_sec()))
        return msgs

    def tick(self) -> list[dict]:
        """1초마다: 미뤄 둔 신호, 위기 신호 자동 끄기."""
        return self.evaluate_nudges()

    def set_typing(self, on: bool) -> None:
        self.typing = on

    # ------------------------------------------------------------ 기록

    def _append(self, t: Turn) -> None:
        self.st.turns.append(turn_to_dict(t))
        if self.store:
            self.store.insert("turns", {"session_id": self.id, "branch_id": 0, "parent_turn": None, "idx": t.idx,
                                        "speaker": t.speaker, "text": t.text, "t0": t.t0, "t1": t.t1, "t2": t.t2,
                                        "gauge_before": t.gauge_before, "gauge_after": t.gauge_after,
                                        "reaction_mode": t.reaction_mode, "crisis_cue": int(t.crisis_cue),
                                        "crisis_state": t.crisis_state, "summary": self.st.summary,
                                        "state_json": None}, replace=True)

    def _snapshot(self, client_idx: int) -> None:
        snap = json.loads(json.dumps(asdict(self.st)))
        self.snapshots[client_idx] = snap
        if self.store:
            self.store.update("turns", {"session_id": self.id, "idx": client_idx, "speaker": "client"},
                              {"state_json": snap})

    def branch_state(self, counselor_turn_idx: int) -> dict:
        """수련생 턴 idx를 다시 하기 위한 상태(그 직전 내담자 턴 뒤의 스냅숏)."""
        prev_client = max((i for i in self.snapshots if i < counselor_turn_idx), default=None)
        if prev_client is None:
            raise KeyError("되돌릴 수 있는 지점이 없습니다")
        return {"state": self.snapshots[prev_client], "parent_session": self.id, "parent_turn": counselor_turn_idx}

    def event(self, kind: str, payload: dict) -> None:
        if self.store:
            self.store.insert("events", {"session_id": self.id, "ts": now_ms(), "type": kind, "payload_json": payload})

    # ------------------------------------------------------------ 종료와 리포트

    def timeline(self) -> dict:
        start = self.started_ms or now_ms()
        dur = round(((self.ended_ms or now_ms()) - start) / 1000, 1)
        ts = lambda x: round((x - start) / 1000, 1)  # noqa: E731
        gauge_pts, turns_out = [], []
        for t in self.turns:
            at = (t.t2 or t.t0 or start)
            if t.speaker == "counselor":
                gauge_pts.append((ts(at), t.gauge_after))
                turns_out.append({"t_sec": ts(at), "text": t.text, "codes": [report.chip(c) for c in t.coded]})
        if gauge_pts:
            first = next(t.gauge_before for t in self.turns if t.speaker == "counselor")
            gauge_pts.insert(0, (0.0, gauge_pts[0][1] if first is None else first))     # 회기 시작값(첫 말로 바뀐 것도 보이게)
        nudges = [(ts(m["ts"]), m["type"]) for m in self.nudge.log if m.get("on")]
        return {"duration_sec": dur, "gauge": gauge_pts,
                "turns": turns_out, "nudges": nudges, "marks": [ts(m) for m in self.marks]}

    def excluded(self) -> set[tuple[int, int]]:
        if not self.store:
            return set()
        rows = self.store.query("SELECT turn_idx, sent_idx FROM disputes WHERE session_id=?", (self.id,))
        return {(r["turn_idx"], r["sent_idx"]) for r in rows}

    def end(self) -> dict:
        with self.lock:      # 처리 중인 말이 있으면 그 말까지 넣고 끝낸다
            if self.status != "ended":
                self.status = "ended"
                self.ended_ms = now_ms()
                self.publish("session", {"state": "ended"})
                self.publish("nudge", {"type": "crisis", "on": False, "pattern": "", "vibrate": False, "ts": now_ms()})
        return self.build_report()

    def bond_level(self) -> float:
        """회기 뒤쪽 절반의 마음 열림 평균(소감·관계 점수용). 상담자 말이 없으면 지금 값."""
        g = [t["gauge_after"] for t in self.st.turns if t["speaker"] == "counselor"]
        half = g[len(g) // 2:]
        return round(sum(half) / len(half), 1) if half else float(self.st.gauge)

    def closed_moments(self) -> list[str]:
        """마음 열림이 크게 내려간 상담자 말(소감의 근거). 실제로 닫힌 순간만 넣는다
        (11/26: 저항이 한 번도 오르지 않은 회기의 소감이 '한 번은 입을 닫게 됐다'고 했다)."""
        ts = [t for t in self.st.turns if t["speaker"] == "counselor" and t["gauge_after"] - t["gauge_before"] <= -3]
        return [t["text"] for t in sorted(ts, key=lambda t: t["gauge_after"] - t["gauge_before"])[:2]]

    def change_summary(self) -> dict:
        """상담 전후 내담자 변화(11/26 개선 요청 5번). 모두 규칙 기록에서 센 값이고, 변화 의지·자기 인식은 규칙으로 어림한 값이다."""
        couns = [t for t in self.turns if t.speaker == "counselor"]
        acts = [((t.events or [{}])[0] or {}).get("act") for t in self.turns if t.speaker == "client"]
        stages = [((t.events or [{}])[0] or {}).get("stage") for t in self.turns if t.speaker == "client"]
        half = len(acts) // 2
        neg = set(difficulty.NEW_ACTS) | {"refuse", "hurt", "minimal", "deflect", "minimize", "yes_but", "end"}
        told, total = hidden_items.count(self.card, self.st.revealed)
        ax = difficulty.axes(self.card)
        texts = [t.text for t in self.turns if t.speaker == "client"]
        talk = sum(a in ("change", "try") or change_talk(x or "") for a, x in zip(acts, texts))
        opened = bool(stages) and stages[-1] in ("open", "deep")
        deep = hidden_items.max_layer(self.card, self.st.revealed) >= 3
        return {"resist": [100 - (couns[0].gauge_before if couns and couns[0].gauge_before is not None else self.st.gauge),
                           100 - self.st.gauge],
                "told": [told, total], "negative": [sum(a in neg for a in acts[:half]), sum(a in neg for a in acts[half:])],
                "halves": [half, len(acts) - half], "change_talk": talk,
                "will": [ax["change"], max(1, ax["change"] - (talk > 0) - opened)],
                "insight": [ax["insight"], max(1, ax["insight"] - deep - (talk > 0 and opened))],
                "plan": plan_line(couns),
                "note": "교감도·털어놓은 이야기·반응 횟수는 회기 기록에서 센 값입니다. 변화 의지와 자기 인식(1 좋음~5 어려움)은 "
                        "변화 말과 깊은 이야기가 나왔는지로 규칙이 어림한 값이라 참고용입니다."}

    def build_report(self) -> dict:
        turns = self.turns
        tl = self.timeline()
        cr = self.card.get("crisis") or {}
        base = report.build(turns, excluded=self.excluded(), timeline=tl, risk_confirmed=bool(cr), high_risk=False, coder_version=self.coder.version)
        best = base["best_moment"]["counselor_text"] if base["best_moment"] else None
        old = self.report or {}      # 다시 계산할 때(이의 제기) 소감을 또 만들지 않는다
        base["client_feedback"] = old.get("client_feedback") or self.client.feedback(self.st.gauge, self.closed_moments(), best,
                                                       seed=self.seed, bond=self.bond_level())
        if old.get("letter"):      # 다시 계산할 때는 편지를 또 쓰지 않는다
            base["letter"] = old["letter"]
        else:
            couns = [t for t in turns if t.speaker == "counselor"]
            base["letter"] = self.client.letter([(t.speaker, t.text) for t in turns], self.st.revealed, self.bond_level(),
                                                plan=plan_line(couns), best_text=best, seed=self.seed)
        base["difficulty"] = difficulty.summary(self.card)
        told_items = hidden_items.told(self.card, self.st.revealed)
        layers = {it["parent"] for it in hidden_items.items(self.card) if it["id"] in told_items}
        if any(t.crisis_cue for t in turns if t.speaker == "client"):
            layers.add("crisis")
        base["clinical"] = clinical.report(self.card, turns, self.st.sym_told, layers, told_items=self.st.revealed)
        base["change"] = self.change_summary()
        base["session"] = {"id": self.id, "persona": self.card["id"], "alias": self.card["profile"]["alias"],
                           "mode": self.mode, "final_gauge": self.st.gauge,
                           "look": {k: self.card["conditions"].get(k) for k in ("gender", "age_band", "state")},     # 리포트 머리 캐릭터(11/27)
                           "revealed": sorted(hidden_items.told(self.card, self.st.revealed)),
                           "hidden_total": len(hidden_items.items(self.card)), "hints": len(self.st.hints),
                           "parent_session": (self.parent or {}).get("parent_session")}
        self.report = base
        if self.store:
            self.store.insert("reports", {"session_id": self.id, "report_json": base, "created_at": now_ms()}, replace=True)
            self.store.update("sessions", {"session_id": self.id},
                              {"ended_at": self.ended_ms})
        return base
