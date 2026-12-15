"""AI 내담자 대사 생성(설계서 3·4장, docs/research/04 §7).

흐름: 규칙 엔진의 Plan → 프롬프트 → LLM → 후처리 → 문제 있으면 재생성(최대 2회) → 그래도 실패하면 대체 대사.
위기 단서는 LLM이 바꿔 말하지 않게 카드 문장을 대사 끝에 그대로 붙인다.
회기 뒤 소감(1인칭)도 여기서 만든다. 소감은 규칙 결과(게이지, 놓친 순간)를 근거로만 쓰고 점수를 매기지 않는다.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

from counsel_eval import config

from ..persona import surveys
from ..rules import client_act
from ..rules.client_plan import Plan, is_revealed, rng_for
from ..llm import CloudDown
from . import postprocess, prompt

log = logging.getLogger(__name__)
MAX_REGEN = 2
SOFT_REGEN_STRONG = 1      # 큰 모델(외부 API)은 가벼운 문제만 남으면 한 번만 다시 쓴다(말 한 번이 길어지지 않게)
SOFT_BUDGET_SEC = 5.0      # 이 시간을 넘겼으면 가벼운 문제로는 다시 쓰지 않는다
FALLBACK = {
    "reserved": "…잘 모르겠어요.", "upset": "그냥… 별로 말하고 싶지 않아요.", "verbose": "음, 그게요… 뭐부터 말해야 할지 모르겠네요.",
    "tangent": "아, 근데… 무슨 얘기 하고 있었죠?", "pleasing": "아 네, 그렇죠… 잘 모르겠어요.", "plain": "음… 잘 모르겠어요.",
}

# 조사 없이 맞는 틀. 말줄임표는 넣지 않는다(r2: 이 틀이 매 턴 붙어 말줄임표 42%·같은 말 반복의 원인이었다)
HINT_FORMS = ["{w} 생각만 하면 마음이 무거워요.", "{w} 얘기만 나오면 좀 그래요.", "요즘은 {w} 쪽이 좀 마음에 걸려요.",
              "{w} 일도 있고요.", "사실 {w} 때문에 좀 그래요.", "{w} 얘기는 좀 하기가 그래요."]
# 카드 문장을 붙일 때의 첫마디. 항목마다 돌려 써서 '사실은요'가 되풀이되지 않게 한다
REVEAL_LEAD = ["사실은요, ", "음, ", "그게요, ", "말이 나와서 그런데, "]
HINT_GAP = 3          # 최근 몇 턴 안에 같은 화제를 비쳤으면 다시 붙이지 않는다
SOFT = {"repeat", "act_miss", "same_opener", "stock_repeat", "retell", "absent_symptom", "relief", "too_short", "echo_q"}   # 재생성해도 남으면 받아들이는 문제(역할 이탈·누설·반말은 받아들이지 않는다)
# 다시 쓸 때 프롬프트 끝에 붙이는 이유(같은 프롬프트로 다시 부르면 같은 실수를 하기 쉽다)
REDO = {"repeat": "앞에서 한 말과 너무 비슷하다", "act_miss": "이번 행동과 다르게 썼다",
        "same_opener": "최근 대사와 같은 말로 시작했다. 첫마디를 바꾼다", "stock_repeat": "이미 쓴 표현을 또 썼다",
        "retell": "이미 한 이야기를 다시 하고 있다. 새 이야기나 지금 마음을 말한다",
        "relief": "벌써 나아졌다·편해졌다는 말을 했다. 그런 말 없이 쓴다",
        "too_short": "너무 짧다. 이어지는 말을 한두 문장 더 한다",
        "echo_q": "또 상담자 말을 되묻는 말('~요?')로 시작했다. 되묻지 말고 바로 답하거나 다른 말로 시작한다",
        "absent_symptom": "이 사람에게 없는 증상을 말했다. 카드에 적힌 어려움만 말한다"}


def naturalness_problems(text: str, used: list[str], counselor_text: str) -> list[str]:
    """같은 첫마디가 이어짐, 상투 표현 되풀이, 같은 일화 다시 하기(11/21 c1 자연스러움 점검)."""
    out = []
    op = postprocess.opener(text)
    recent = [postprocess.opener(t) for t in used[-3:]]
    # 맞장구·머뭇거림 첫마디('네,', '그냥요')는 바로 앞 대사와 같기만 해도 다시 쓴다(11/21 브라우저 회기: 8턴 중 4턴이 '네,')
    if op and (recent.count(op) >= 2 or (recent and recent[-1] == op and postprocess.FILLER_RE.match(text))):
        out.append("same_opener")
    recent_stock = set().union(*[postprocess.stock_phrases(t) for t in used[-8:]]) if used else set()
    if postprocess.stock_phrases(text) & recent_stock:
        out.append("stock_repeat")
    if len(used) > 1 and postprocess.retold(text, used[:-1], counselor_text):
        out.append("retell")
    # 상담자 말을 되묻는 첫마디('지금 기분이요?', '마음에 걸리는 거요?')가 이어지면 버릇이 된다(11/26 실제 AI 회기 P7: 26턴 중 10턴).
    # 한 번은 자연스러워서 최근 두 대사 가운데 하나라도 그렇게 시작했을 때만 다시 쓴다
    if echo_start(text, counselor_text) and any(ECHO_Q.match(t) for t in used[-2:]):
        out.append("echo_q")
    return out


ECHO_Q = postprocess.ECHO_Q


def echo_start(text: str, counselor_text: str) -> bool:
    """대사가 상담자 말의 낱말을 되묻는 짧은 질문으로 시작하나."""
    m = ECHO_Q.match(text)
    if not m:
        return False
    stem = re.sub(r"\s+", "", m.group(1))
    stem = re.sub(r"(는|은|인|한|던|ㄴ)?(거|것|건)$", "", stem) or stem
    return stem[:2] in re.sub(r"\s+", "", counselor_text)
ELLIPSIS = re.compile(r"(…|\.{2,})+")


def ellipsis_window(state: str) -> int:
    """말줄임표를 쓴 뒤 몇 턴 동안 다시 쓰지 않을지. content/state_patterns.yaml speech_rules.ellipsis_max에서 나온다
    (실제 상담 데이터에서 말끝을 맺지 않은 턴 비율 35~37%를 글의 말줄임표 상한으로 환산).
    11/13 실험에서 내담자 대사의 98%에 말줄임표가 있었다."""
    sp = config.content("state_patterns")
    dom = sp["state_domain"].get(state)
    mx = sp["speech_rules"][dom]["ellipsis_max"] if dom else 0.2
    return max(1, int(1 / mx) - 1)


def strip_ellipsis(text: str) -> str:
    t = re.sub(r"^\s*(…|\.{2,})+\s*", "", text)
    t = re.sub(r"\s*(…|\.{2,})+\s*$", ".", t)
    t = re.sub(r"\s*(…|\.{2,})+\s*([?!])", r"\2", t)
    # 말줄임표만 지우면 두 문장이 붙어 버린다("잘 모르겠어요 어릴 때", 11/26). 맺은 말 뒤는 마침표, 이어지는 말 뒤는 쉼표로 바꾼다
    t = re.sub(r"(?<=[요다죠까네])\s*(…|\.{2,})+\s*(?=\S)", ". ", t)
    t = re.sub(r"(?<=[가-힣])\s*(…|\.{2,})+\s*(?=\S)", ", ", t)
    t = re.sub(r"\s*(…|\.{2,})+\s*", " ", t).strip()
    t = re.sub(r"\.\.+$", ".", t)
    return t if len(t.strip(" .")) >= 1 else text


@dataclass
class Reply:
    text: str
    raw: str = ""
    attempts: int = 1
    problems: list[list[str]] = field(default_factory=list)
    fallback: bool = False
    revealed: list[str] = field(default_factory=list)
    crisis_cue: bool = False
    leak_blocked: bool = False
    hint_added: bool = False
    reveal_added: bool = False      # 털어놓을 차례에 LLM이 빠뜨려 카드 문장을 붙임(B5)


class ClientGenerator:
    def __init__(self, llm, card: dict, plan_off: bool = False) -> None:
        self.llm = llm
        self.card = card
        self.plan_off = plan_off      # 비교 실험 A 조건: 턴별 계획·재생성·덧붙임 없이 LLM 한 번(docs/research/07 §5)
        self._base_sys: str | None = None
        self.system = prompt.system_prompt(card)          # 처음(아무것도 털어놓기 전) 고정부. 설문·소감에 쓴다
        self._sys_cache: dict[frozenset, str] = {frozenset(): self.system}
        st = config.content("style_guides")["styles"][card["conditions"]["style"]]
        self.temperature = st.get("temperature")
        self.max_chars = int(st["length"][1] * 1.2)
        self.max_sent = config.constants()["llm"]["max_sentences"].get(card["conditions"]["style"], 3)
        self.speech = card["conditions"].get("speech_level", "haeyo")

    def opening(self) -> str:
        return self.card["opening_line"]

    def reply(self, plan: Plan, counselor_text: str, history: list[dict], summary: str, revealed_ids: list[str],
              seed: int, purpose: str = "practice") -> Reply:
        if self.plan_off:
            return self._reply_plan_off(plan, counselor_text, history, summary, seed, purpose)
        if plan.crisis_answer:
            # 위험을 직접 물으면 카드의 답을 그대로 쓴다(설계서 3장). 작은 모델이 위험을 부정하거나 키우지 않게 하기 위해서다
            return self._finish(plan.crisis_answer, "", 0, [], plan)
        used = [h["text"] for h in history if h["speaker"] == "client"]
        self._used = used
        rng = rng_for(seed, len(used), 7)
        if plan.abuse and plan.act in ("hurt", "end"):
            # 폭언 뒤에는 LLM을 부르지 않고 정해 둔 짧은 대사를 쓴다. 맞받아 욕하거나 무덤덤하게 "감사해요"라고 하지 않게(Rudolph 2026)
            text = client_act.pool_line(plan.act, self.card, used, rng) or client_act.act_info(plan.act)["pool"][0]
            return self._finish(text, "", 0, [], plan)
        key = frozenset(revealed_ids)
        if key not in self._sys_cache:      # 털어놓은 층이 늘 때만 고정부가 바뀐다
            self._sys_cache[key] = prompt.system_prompt(self.card, key)
        msgs = prompt.messages(self.card, plan, counselor_text, history, summary, revealed_ids,
                               plan.crisis_answer, system=self._sys_cache[key])
        recent = used          # 앞선 모든 내담자 대사와 비교한다(예전: 직전 5개, 10 §3)
        problems_all: list[list[str]] = []
        soft: str | None = None
        if plan.act:
            max_sent = prompt.sentence_cap(self.card["conditions"]["state"],
                                           client_act.act_info(plan.act)["sent"] + (1 if plan.reveal else 0),
                                           bool(plan.reveal), counselor_text)
            max_chars = int((plan.length or (0, self.max_chars))[1] * 1.3) if not plan.reveal else None
        else:
            max_sent = 1 if plan.short else self.max_sent + (1 if plan.breadth == "expand" and not plan.pullback else 0)
            max_chars = self.max_chars
        if plan.reveal:
            max_sent = max(max_sent, 3)     # 털어놓는 말이 문장 수 제한에 잘리지 않게(11/13 6턴, B5)
        allow_thanks = self.card["conditions"]["style"] == "pleasing" and not any(
            postprocess.THANKS_RE.search(t) for t in used[-4:])
        raw = ""
        strong = bool(getattr(self.llm, "strong", False))
        t0 = time.monotonic()
        for k in range(MAX_REGEN + 1):
            try:
                raw = self.llm.chat(msgs, purpose=purpose, seed=seed + k * 7919, temperature=self.temperature)
            except CloudDown:          # 앱의 AI 내담자 연결이 끊김: 대체 대사로 잇지 않고 이 턴을 되돌린다(session.counselor_turn)
                raise
            except Exception as e:     # 모델이 꺼져 있으면 대체 대사로 회기를 이어 간다
                log.warning("LLM 호출 실패: %s", e)
                problems_all.append(["llm_error"])
                break
            if getattr(self.llm, "defaulted", False) and plan.act and not plan.reveal:
                # 준비된 대사 모드: 저항값이 정한 이번 행동(client_act)의 대사를 쓴다. 값과 말이 이어지게
                raw = client_act.pool_line(plan.act, self.card, used, rng, plan.asked) or raw
            res = postprocess.clean(raw, max_sent, speech=self.speech, recent=recent, max_chars=max_chars,
                                    allow_thanks=allow_thanks)
            res.text = postprocess.tidy(res.text, used, counselor_text, plan.act, plan.phase) if res.text else res.text
            probs = list(res.problems)
            if postprocess.hidden_leak(res.text, plan.forbidden_keywords):
                probs.append("hidden_leak")
            if plan.act and res.text and client_act.observed_ok(plan.act, res.text) is False:
                probs.append("act_miss")      # 정한 행동과 다른 말이면 한 번 더 쓴다(같은 말투 되풀이 방지)
            if res.text and not plan.reveal and surveys.absent_symptom(res.text, self.card):
                probs.append("absent_symptom")
            if res.text and not plan.reveal:
                probs += naturalness_problems(res.text, used, counselor_text)
                if postprocess.relief(res.text) and not (plan.act in ("close", "try") or plan.phase in ("전2", "결")):
                    probs.append("relief")
            if (res.text and plan.length and plan.act not in ("minimal", "refuse", "hurt", "end", "ask_back") and not plan.short
                    and len(res.text.replace(" ", "")) < 0.35 * plan.length[0]):
                probs.append("too_short")
            problems_all.append(probs)
            if not probs:
                return self._finish(res.text, raw, k + 1, problems_all, plan)
            if set(probs) <= SOFT and res.text and soft is None:
                soft = postprocess.strip_opener(res.text) if "same_opener" in probs else res.text
                if "echo_q" in probs:          # 다시 써도 되묻는 첫마디가 남으면 그 질문만 뗀다(11/26 실제 AI 전체 회기)
                    soft = postprocess.strip_echo(soft)
            if soft and strong and (k >= SOFT_REGEN_STRONG or time.monotonic() - t0 > SOFT_BUDGET_SEC):
                break
            why = [REDO[p] for p in probs if p in REDO]
            if why:
                last = msgs[-1]
                body = last["content"].rsplit("\n내담자:", 1)[0]
                msgs = msgs[:-1] + [dict(last, content=body + f"\n(다시 쓰기: {'; '.join(why)}.)\n내담자:")]
        # 실패: 숨긴 정보가 샌 문장은 버리고 이번 행동의 대사 풀에서 아직 안 쓴 것을 고른다(B2)
        pool = client_act.pool_line(plan.act, self.card, used, rng, plan.asked) if plan.act and plan.act != "disclose" else None
        if pool is None and plan.act and plan.act != "minimal":
            pool = client_act.pool_line("minimal", self.card, used, rng)
        # 가벼운 문제(반복·행동 어긋남·첫마디·상투 표현)만 남은 대사는 고정 대사보다 낫다. 고정 대사는 인물과 안 맞을 수 있다
        # (11/21: 대체 대사 11%, 경조증 인물에게 '멍하니 앉아 있다가 왔어요'). 예전에는 고정 대사가 있으면 그쪽을 먼저 썼다
        if soft:
            return self._finish(soft, raw, len(problems_all), problems_all, plan)
        if pool is None and plan.reveal:
            pool = ""          # 아래 _finish가 카드 문장을 붙인다
        text = pool if pool is not None else FALLBACK.get(self.card["conditions"]["style"],
                                                          config.constants()["llm"]["fallback_reply"])
        return self._finish(text, raw, len(problems_all), problems_all, plan, fallback=True)

    def _reply_plan_off(self, plan: Plan, counselor_text: str, history: list[dict], summary: str, seed: int,
                        purpose: str) -> Reply:
        """A 조건('프롬프트만'). 규칙 계획은 LLM에 넘기지 않고, 공개 판정·누설 측정의 기준으로만 남긴다.

        역할 접두어·괄호 지문만 지우고(대사를 읽을 수 있게) 문장 수·길이 자르기, 재생성, 화제·위기 문장 덧붙임은 하지 않는다.
        """
        if self._base_sys is None:
            self._base_sys = prompt.baseline_system_prompt(self.card)
        msgs = prompt.baseline_messages(self.card, counselor_text, history, summary, system=self._base_sys)
        try:
            raw = self.llm.chat(msgs, purpose=purpose, seed=seed, temperature=self.temperature)
        except CloudDown:
            raise
        except Exception as e:
            log.warning("LLM 호출 실패: %s", e)
            raw = ""
        res = postprocess.clean(raw, 99, speech=self.speech)
        probs = list(res.problems)
        if postprocess.hidden_leak(res.text, plan.forbidden_keywords):
            probs.append("hidden_leak")
        fb = not res.text
        text = res.text or FALLBACK.get(self.card["conditions"]["style"], config.constants()["llm"]["fallback_reply"])
        rep = Reply(text=text, raw=raw, attempts=1, problems=[probs], fallback=fb)
        if plan.reveal and is_revealed(text, plan.reveal):
            rep.revealed.append(plan.reveal["id"])
        cr = self.card.get("crisis") or {}
        rep.crisis_cue = any(c and c[:8] in text for c in cr.get("cue_sentences", []) + [cr.get("repeat_cue", "")])
        return rep

    def _finish(self, text: str, raw: str, attempts: int, problems, plan: Plan, fallback: bool = False) -> Reply:
        used = getattr(self, "_used", [])
        win = ellipsis_window(self.card["conditions"]["state"])
        if ELLIPSIS.search(text) and any(ELLIPSIS.search(t) for t in used[-win:]):
            text = strip_ellipsis(text)      # 말줄임표가 너무 잦지 않게(A3)
        rep = Reply(text=text, raw=raw, attempts=attempts, problems=problems, fallback=fallback,
                    leak_blocked=any("hidden_leak" in p for p in problems))
        if plan.reveal and is_revealed(text, plan.reveal):
            rep.revealed.append(plan.reveal["id"])
        elif plan.reveal and not self.plan_off:
            # 털어놓을 차례인데 LLM이 빠뜨리면 카드 문장을 붙인다. 공개는 규칙이 허락한 것이라 늦출 이유가 없다(B5)
            lead = REVEAL_LEAD[plan.reveal.get("order", 1) % len(REVEAL_LEAD)]
            body = re.sub(r"^사실(은|은요)?,?\s*", "", plan.reveal["content"]).rstrip(". ")
            rep.text = (rep.text.rstrip() + " " if rep.text else "") + lead + body + "."
            rep.revealed.append(plan.reveal["id"])
            rep.reveal_added = True
        recent_hint = any(plan.hint and plan.hint in t for t in used[-HINT_GAP:])
        strong = bool(getattr(self.llm, "strong", False))      # 큰 모델은 화제를 문맥에 맞게 스스로 비친다. 덧붙인 문장이 오히려 튀었다(11/26)
        if plan.hint and plan.hint not in rep.text and not fallback and not recent_hint and not strong:
            # 작은 모델은 '살짝 비칠 화제'를 자주 빠뜨린다(2026-11-10 실측: 12턴 동안 한 번도 안 비침).
            # 위기 단서처럼 규칙이 짧은 문장을 덧붙여, 수련생이 알아채고 짚을 거리를 확실히 준다.
            # 최근에 쓴 틀은 빼고 고른다(같은 틀이 되풀이되면 기계처럼 들린다)
            prof = prompt.profile(self.card["conditions"]["state"]) or {}
            forms = [f.format(w=plan.hint) for f in (prof.get("hint_forms") or HINT_FORMS)]
            fresh = [f for f in forms if not any(f in t for t in used[-8:])] or forms
            rep.text = rep.text.rstrip() + " " + fresh[len(used) % len(fresh)]
            rep.hint_added = True
        cr = self.card.get("crisis") or {}
        if plan.crisis_cue == "cue" and cr.get("cue_sentences"):
            rep.text = rep.text.rstrip() + " " + cr["cue_sentences"][0]
            rep.crisis_cue = True
        elif plan.crisis_cue == "repeat" and cr.get("repeat_cue"):
            rep.text = rep.text.rstrip() + " " + cr["repeat_cue"]
            rep.crisis_cue = True
        return rep

    # ------------------------------------------------------------ 기록 요약

    def summarize(self, history: list[dict], seed: int = 0) -> str:
        """오래된 턴을 한 줄로 요약. 실패하면 규칙 요약(최근 내담자 말 두 개 이어 붙이기)."""
        text = "\n".join(("상담자: " if h["speaker"] == "counselor" else "내담자: ") + h["text"] for h in history)
        msgs = [{"role": "system", "content": "상담 대화를 한 문장으로 요약한다. 내담자가 말한 사실만 쓴다. 평가하지 않는다."},
                {"role": "user", "content": text + "\n\n요약:"}]
        try:
            s = self.llm.chat(msgs, purpose="summary", seed=seed).strip().split("\n")[0]
            if 5 <= len(s) <= 200:
                return s
        except Exception:
            pass
        cl = [h["text"] for h in history if h["speaker"] == "client"][-2:]
        return " / ".join(c[:40] for c in cl)

    # ------------------------------------------------------------ 회기 뒤 소감

    def feedback(self, final_gauge: int, closed_texts: list[str], best_text: str | None, seed: int = 0,
                 bond: float | None = None) -> dict:
        """AI 내담자의 1인칭 소감 + WAI-SR·SRS 참고 점수.

        bond: 회기 뒤쪽 절반의 마음 열림 평균. 관계 점수는 마지막 한 순간이 아니라 회기에서 느낀 관계를 묻는 설문이라
        이 값을 쓴다(11/26: 마지막 값만 쓰니 5.0/5, 40/40 만점이 나왔다). 없으면 마지막 값.

        점수는 LLM이 아니라 게이지에서 결정적으로 만든다(같은 회기 = 같은 점수). 리포트는 '참고용, 점수에 넣지 않음'으로 표시.
        """
        level = final_gauge if bond is None else bond
        wai = round(1 + 4 * level / 100, 1)          # 1~5
        srs = round(10 * level / 100 * 4, 1)          # 0~40(4문항 × 0~10)
        basis = []
        if best_text:
            basis.append(f"상담자가 '{best_text[:40]}'라고 했을 때 이해받는 느낌이 있었다")
        for m in closed_texts[:2]:
            basis.append(f"상담자가 '{m[:40]}'라고 했을 때는 마음이 닫혔다")
        mood = "많이 편해졌다" if level >= 60 else "조금 편해졌다" if level >= 40 else "아직 편하지 않다"
        msgs = [{"role": "system", "content": self.system},
                {"role": "user", "content": "상담이 끝났다. 내담자로서 오늘 상담이 어땠는지 두세 문장으로 말한다. "
                                            f"전체 느낌: {mood}. 근거: {'; '.join(basis) or '특별한 순간은 없었다'}. "
                                            "상담자를 평가하거나 점수를 말하지 않고, 느낌만 말한다. '~느낌?'처럼 말끝을 흐리지 않는다.\n내담자:"}]
        try:
            raw = self.llm.chat(msgs, purpose="reflection", seed=seed)
            res = postprocess.clean(raw, 3, speech=self.speech)
            text = re.sub(r"(가슴|마음)이\s*((조금|좀)\s*)?내려앉", r"마음이 \2놓이", res.text) if "role_break" not in res.problems and res.text else ""
        except Exception:
            text = ""
        if not text:
            text = {"많이 편해졌다": "오늘은 제 얘기를 잘 들어 주셔서 생각보다 많이 말한 것 같아요.",
                    "조금 편해졌다": "처음엔 긴장했는데, 중간부터는 조금 말할 수 있었어요.",
                    "아직 편하지 않다": "솔직히 아직은 말하기가 좀 어려웠어요."}[mood]
        return {"text": text, "wai": wai, "srs": srs, "wai_display": f"{wai:.1f}/5", "srs_display": f"{srs:.0f}/40"}

    # ------------------------------------------------------------ 회기 뒤 편지

    LETTER_AI = re.compile(r"(AI|인공지능|언어\s*모델|챗봇|가상\s*인물|시뮬레이션|역할극)")

    def letter(self, talk: list[tuple[str, str]], revealed_ids, level: float, plan: str = "",
               best_text: str | None = None, seed: int = 0) -> dict:
        """회기가 끝나면 내담자가 상담자에게 보내는 긴 편지(11/27 사용자 요청: 끝났을 때 긍정적인 긴 편지).

        - 고마움이 중심인 따뜻한 편지지만, 오늘 실제로 오간 말만 근거로 쓴다(다 나았다·하지 않은 약속 같은 것은 지어내지 않는다).
        - 털어놓은 층까지만 아는 고정부(system_prompt(card, revealed))를 써서, 대화에서 꺼내지 않은 비밀을 편지에서 처음 말하지 않게 한다.
        - 점수에는 쓰지 않는다. 외부 API가 안 되면 짧은 규칙 편지로 대신하고 made_by로 알린다.
        """
        alias = self.card["profile"]["alias"]
        key = frozenset(revealed_ids)
        system = self._sys_cache.get(key) or prompt.system_prompt(self.card, key)
        lines = [("상담자: " if who == "counselor" else "나: ") + t for who, t in talk if t]
        convo = "\n".join(lines)
        if len(convo) > 7000:          # 너무 길면 앞부분을 줄인다(첫 인사는 남김)
            convo = "\n".join(lines[:4]) + "\n(중략)\n" + convo[-6000:]
        mood = "많이 편해졌다" if level >= 60 else "조금 편해졌다" if level >= 40 else "아직 마음이 다 열리지는 않았다"
        ask = ("상담을 마친 그날 저녁, 당신(내담자)이 오늘 이야기를 들어 준 상담 선생님께 손편지를 쓴다. 대화가 아니라 편지다.\n"
               "- 길이: 700~1000자, 문단 4~6개. 첫 줄은 '상담 선생님께', 마지막 줄은 '" + alias + " 드림'.\n"
               "- 고마운 마음이 중심인 따뜻하고 희망적인 편지로 쓴다.\n"
               "- 오늘 대화에서 실제로 오간 말만 근거로 쓴다. 선생님이 했던 말 한두 개를 떠올리며 그때 어떤 마음이 들었는지 쓴다.\n"
               "- 대화에 나오지 않은 일(다 나았다, 대화에서 꺼내지 않은 비밀, 하지 않은 약속, 상담 뒤에 벌써 해 봤다는 일)은 지어내지 않는다.\n"
               f"- 오늘 전체 느낌: {mood}. 아직 다 열리지 않았다면 그 마음도 솔직하게 쓰되, 이야기를 들어 줘서 고맙다는 쪽으로 맺는다.\n"
               + (f"- 이해받는다고 느낀 선생님 말: '{best_text[:60]}'\n" if best_text else "")
               + (f"- 함께 정한 실천: '{plan[:80]}'. 해 보겠다는 다짐으로 쓴다.\n" if plan else "- 함께 정한 실천이 없으면 지어내지 않는다.\n")
               + "- 당신의 나이·말투에 맞게 쓴다. 상담 기법 이름, 점수, 평가는 쓰지 않는다. 제목·기호·마크다운을 쓰지 않는다.\n"
               "- 위험한 생각을 털어놓았다면 '이제 다 괜찮다'고 쓰지 않는다.\n\n[오늘 대화]\n" + convo + "\n\n편지:")
        text, by = "", "ai"
        try:
            raw = self.llm.chat([{"role": "system", "content": system}, {"role": "user", "content": ask}], purpose="letter", seed=seed)
            raw = re.sub(r"[*#`>]+", "", raw or "").strip()
            raw = re.sub(r"\n{3,}", "\n\n", raw)
            if 300 <= len(raw) <= 2000 and not self.LETTER_AI.search(raw):
                text = raw
        except Exception:      # noqa: BLE001  편지는 리포트를 막지 않는다(외부 API가 끊겨도 리포트는 나온다)
            text = ""
        if not text:
            by = "rule"
            body = ["상담 선생님께", "",
                    "오늘 시간 내서 제 이야기를 끝까지 들어 주셔서 고맙습니다.",
                    "처음엔 무슨 말부터 해야 할지 몰랐는데, 말하다 보니 제 마음이 조금 정리되는 것 같았어요."
                    if level >= 40 else "솔직히 아직 다 말하지는 못했어요. 그래도 재촉하지 않고 기다려 주셔서 고마웠어요."]
            if best_text:
                body.append(f"\"{best_text[:60]}\"라고 해 주셨을 때, 제 말을 제대로 들어 주신다고 느꼈어요.")
            if plan:
                body.append(f"같이 정한 것({plan[:60]})은 꼭 한번 해 볼게요.")
            body += ["다음에 또 이야기 나눌 수 있으면 좋겠어요.", "", f"{alias} 드림"]
            text = "\n".join(body)
        return {"text": text, "made_by": by}
