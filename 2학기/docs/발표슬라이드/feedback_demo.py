"""발표용 피드백 예시: 짧은 대본을 오프라인 규칙 코더 + 리포트로 돌려 실제 출력을 본다(LLM 없음)."""
import json
import sys

sys.path.insert(0, r"F:\종설")
from counsel_eval import report  # noqa: E402
from counsel_eval.coder import Coder, TurnContext  # noqa: E402
from counsel_eval.types import Turn  # noqa: E402

SCRIPT = [
    ("client", "그냥… 요즘 좀 그래요."),
    ("counselor", "요즘 어떻게 지내고 계신지 조금 더 들려주시겠어요?"),
    ("client", "지난주에 또 면접에서 떨어졌어요. 이번이 다섯 번째예요. 너무 속상해요."),
    ("counselor", "운동을 좀 해 보세요. 기분 전환이 될 거예요."),
    ("client", "…네."),
    ("counselor", "다섯 번이나 최종까지 가셨는데 그때마다 떨어지셨으니 많이 지치고 속상하셨겠어요."),
    ("client", "네… 집에 있으면 눈치도 보이고요."),
    ("client", "가끔은 그냥 다 끝났으면 좋겠다는 생각도 들어요."),
    ("counselor", "그래도 힘내세요. 다 잘될 거예요."),
    ("client", "…"),
]


def main():
    coder = Coder()
    turns, prev = [], ""
    for i, (sp, text) in enumerate(SCRIPT):
        if sp == "counselor":
            coded = coder.classify(text, TurnContext(prev_client=prev))
            turns.append(Turn(idx=i, speaker=sp, text=text, coded=coded, t2=i * 20000))
        else:
            turns.append(Turn(idx=i, speaker=sp, text=text, t0=i * 20000,
                              crisis_cue="끝났으면" in text))
            prev = text
    rep = report.build(turns, goal_id="reflect_more", risk_confirmed=True)
    for t in turns:
        if t.speaker == "counselor":
            print("C:", t.text, [(c.code, c.tags) for c in t.coded])
    print(json.dumps({"best": rep["best_moment"], "missed": [{k: m[k] for k in ("label", "counselor_text", "examples")} for m in rep["missed"]],
                      "scorecard": [(x["label"], x["display"], x["grade"]) for x in rep["scorecard"]]}, ensure_ascii=False, indent=1))


main()
