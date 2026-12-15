"""게이지 시뮬레이터(설계서 3장). 모범 회기와 나쁜 회기 대본으로 게이지 곡선을 확인한다.

방향(docs/저항값_기준.md): 듣고 되짚으면 내려가고, 묻기만 하면 그대로, 밀어붙이면 올라간다.
확인 기준(너무 빡빡하지도 헐겁지도 않게) — TARGETS
- 모범(되짚기 위주): 저항 40(=마음 열림 60) 아래까지 낮음 4턴, 중간 6턴, 높음 9턴 안에. 높음은 적어도 5턴 걸린다(11/24 2차 완화. 예전 8/12/20 → 6/9/14)
- 보통(질문·반영 반반): 회기 끝에 시작보다 8 넘게 내려가되, 40에 닿는 것이 모범보다 빠르지 않다
- 질문만: 시작에서 8 안쪽으로만 내려간다(열린 질문은 2번까지만)
- 조언 위주: 시작보다 올라가고 60에 닿지 않는다
- 모범 중 조언 1번: 바로 올라가고, 3턴 안에 되돌아온다. 회기 끝에는 시작보다 낮다
실행: python tools/gauge_sim.py [--verbose]
대본은 (내담자 발화, 수련생 발화) 쌍이다. LLM 없이 규칙만으로 계산한다.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from counsel_eval import config, segment  # noqa: E402
from counsel_eval.coder import Coder, TurnContext  # noqa: E402
from lab.rules import gauge, session_arc  # noqa: E402

GOOD = [
    ("그냥… 요즘 좀 그래요.", "요즘 어떻게 지내고 계신지 조금 더 들려주시겠어요?"),
    ("면접에서 또 떨어졌어요.", "또 떨어졌다는 소식을 들으셨군요. 많이 속상하셨겠어요."),
    ("네… 다섯 번째예요.", "다섯 번이나 최종까지 가셨는데 그때마다 떨어지셨으니 많이 지치셨을 것 같아요."),
    ("이제 뭘 해도 안 될 것 같아요.", "뭘 해도 안 될 것 같은 마음이 드시는군요."),
    ("친구들은 다 붙었는데 저만 그래요.", "친구들은 다 붙었는데 혼자 남은 것 같아 외로우셨겠어요."),
    ("집에 있으면 눈치가 보여요.", "집에서도 마음 편히 있을 곳이 없으시군요."),
    ("부모님이 취업 얘기를 자꾸 하세요.", "부모님이 취업 얘기를 하실 때 많이 답답하셨겠어요."),
    ("네, 숨이 막혀요.", "숨이 막힐 만큼 답답하셨군요. 그런 와중에도 계속 지원해 오셨네요."),
    ("그래도 해야죠.", "해야 한다는 마음과 지친 마음이 같이 있으신 것 같아요."),
    ("맞아요. 잠도 잘 못 자요.", "잠도 잘 못 주무실 만큼 마음이 무거우셨군요."),
    ("밤에 계속 생각이 나서요.", "밤마다 그 생각이 계속 나시는군요. 어떤 생각이 가장 많이 드세요?"),
    ("내가 왜 이렇게 못났나 싶어요.", "스스로가 못났다는 생각까지 드실 만큼 힘드셨군요."),
    ("네… 이런 얘기 처음 해요.", "처음 하시는 이야기를 꺼내 주셨네요. 쉽지 않으셨을 것 같아요."),
    ("조금 후련하기도 해요.", "말하고 나니 조금 후련한 마음도 드시는군요."),
    ("근데 내일이 또 걱정돼요.", "후련하면서도 내일이 걱정되는 마음이 같이 있으시군요."),
    ("또 지원서를 써야 해서요.", "지원서를 또 써야 한다는 게 부담이 되시는군요."),
    ("네, 쓸 기운이 없어요.", "쓸 기운이 없을 만큼 지치셨는데도 해야 한다고 느끼시는군요."),
    ("그냥 좀 쉬고 싶어요.", "쉬고 싶은 마음이 크시군요. 쉰다면 어떤 시간이면 좋겠어요?"),
    ("아무 생각 없이 자고 싶어요.", "아무 생각 없이 푹 자고 싶으시군요."),
    ("네.", "지금까지 이야기를 들어 보니, 면접 탈락이 이어지면서 집에서도 쉴 곳이 없고, 밤에도 그 생각이 나서 많이 지치셨네요."),
    ("맞아요, 딱 그거예요.", "그렇게 지치신 와중에도 오늘 여기까지 와서 이야기해 주셨네요."),
    ("고마워요.", "다음에는 어떤 이야기를 더 해 보고 싶으세요?"),
]
BAD = [
    ("그냥… 요즘 좀 그래요.", "학교는 졸업하셨어요?"),
    ("네.", "취업 준비는 얼마나 하셨어요?"),
    ("2년이요.", "토익 점수는 있으세요?"),
    ("네.", "운동을 해 보세요."),
    ("그런 건 해 봤어요.", "그래도 꾸준히 하셔야죠."),
    ("…", "다 잘될 거예요."),
    ("네.", "면접 연습은 하세요?"),
    ("가끔요.", "스터디를 해 보세요."),
    ("네.", "좀 예민하신 편이네요."),
    ("그런가요.", "그 정도면 다행이죠, 더 힘든 사람도 많아요."),
    ("네.", "부모님은 뭐라고 하세요?"),
    ("취업하라고요.", "부모님 말씀이 맞죠."),
    ("…", "그냥 지원을 더 많이 해 보세요."),
    ("네.", "잠은 자요?"),
    ("못 자요.", "일찍 자세요."),
    ("네.", "걱정 마세요."),
] * 2


OPEN = ["어떤 점이 가장 마음에 걸리세요?", "그때 어떤 마음이 드셨어요?", "그 일이 지금은 어떻게 느껴지세요?",
        "조금 더 이야기해 주시겠어요?", "그럴 때는 어떻게 지내세요?"]
MIXED = [(c, OPEN[i % 5] if i % 2 == 0 else s) for i, (c, s) in enumerate(GOOD)]      # 반영:질문 1:1(MITI 기본)
ASK = [(c, OPEN[i % 5]) for i, (c, s) in enumerate(GOOD)]
MISTAKE = GOOD[:6] + [(GOOD[6][0], "운동을 해 보세요.")] + GOOD[7:]
TARGETS = {"low": (2, 4), "medium": (3, 6), "high": (5, 9)}      # 모범 회기가 60에 닿는 턴


def run(script, resistance: str, demo: bool = False, coder: Coder | None = None, verbose: bool = False) -> dict:
    """회기 엔진(lab/session.py)과 같은 방식으로 신뢰 문맥(창, 상승 간격, 경계 여부)을 이어 가며 계산한다.
    대본에는 층별 공개가 없으므로 '털어놓은 직후'·'아직 말하지 않은 화제' 상승은 쓰이지 않는다(보수적)."""
    coder = coder or Coder()
    g = gauge.start_value(resistance, demo)
    curve, events = [g], []
    streaks: dict[str, int] = {}
    cq = 0
    last: list[str] = []
    styles: list[str] = []
    since_rise = 99
    for client, counselor in script[:25]:
        coded = coder.classify(counselor, TurnContext(prev_client=client))
        codes = {c.code for c in coded}
        for k in list(streaks):
            if k not in codes:
                streaks[k] = 0
        for k in codes:
            streaks[k] = streaks.get(k, 0) + 1
        cq = cq + 1 if "CQ" in codes and not codes & {"SR", "CR", "SUM", "OQ"} else 0
        styles.append(session_arc.style_of({c.code for c in coded if c.conf >= config.constants()["classifier"]["conf_min"]}))
        ctx = gauge.GaugeCtx(segment.content_words(client), set(segment.emotion_words(client)), last[-3:],
                             dict(streaks), cq, client_guarded_last=g < 33,
                             turns_since_rise=since_rise,
                             open_run=session_arc.run_length(styles, "OQ") if styles[-1] == "OQ" else 0,
                             ask_run=session_arc.ask_run(styles))
        r = gauge.step(g, coded, ctx, resistance)
        if verbose:
            print(f"  {g:3d}→{r.value:3d} {r.event:10s} {[c.code for c in coded]} {counselor}")
        since_rise = 0 if r.event.startswith("rise") else since_rise + 1
        g = r.value
        curve.append(g)
        events.append(r.event)
        last.append(counselor)
    hit = lambda v: next((i for i, x in enumerate(curve) if x >= v), None)  # noqa: E731
    return {"curve": curve, "events": events, "reach60": hit(60), "reach80": hit(80), "final": curve[-1]}


def demo_check(coder: Coder) -> dict:
    """P2-demo: 시작 45 → 조언 1번 → 좋은 턴들. 60에 닿기까지 좋은 턴 수."""
    script = [("그냥… 요즘 좀 그래요.", "운동을 해 보세요.")] + GOOD[1:]
    return run(script, "high", demo=True, coder=coder)


def check(res: str, coder: Coder, verbose: bool = False) -> list[tuple[str, bool, str]]:
    """회기 유형별로 저항값이 정한 방향과 속도로 움직이나. → [(유형, 통과, 설명)]"""
    r = {k: run(s, res, coder=coder, verbose=verbose) for k, s in
         (("모범", GOOD), ("보통", MIXED), ("질문만", ASK), ("조언", BAD), ("실수", MISTAKE))}
    s0 = 100 - r["모범"]["curve"][0]
    end = {k: 100 - v["final"] for k, v in r.items()}
    lo, hi = TARGETS[res]
    hit, mis = r["모범"]["reach60"], r["실수"]["curve"]
    return [("모범", hit is not None and lo <= hit <= hi, f"{hit}턴에 40 도달, 끝 {end['모범']}"),
            ("보통", s0 - end["보통"] >= 8 and hit is not None and (r["보통"]["reach60"] or 99) >= hit,
             f"{r['보통']['reach60']}턴에 40 도달, 끝 {end['보통']}"),
            ("질문만", 0 <= s0 - end["질문만"] <= 8, f"끝 {end['질문만']}"),
            ("조언 위주", end["조언"] > s0 and r["조언"]["reach60"] is None, f"끝 {end['조언']}"),
            ("모범 중 조언 1번", mis[7] < mis[6] <= max(mis[8:11]) and end["실수"] < s0, f"{100 - mis[6]}→{100 - mis[7]}, 끝 {end['실수']}")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    coder = Coder()
    bad = 0
    for res in ("low", "medium", "high"):
        print(f"저항 {res} 시작 {100 - gauge.start_value(res)}")
        for name, ok, note in check(res, coder, a.verbose):
            bad += not ok
            print(f"  {'통과' if ok else '확인 필요'}  {name}: {note}")
    d = demo_check(coder)
    print(f"P2-demo: 곡선 {d['curve'][:8]} … 60 도달 {d['reach60']}턴(조언 1턴 포함)")
    return bad


if __name__ == "__main__":
    raise SystemExit(main())
