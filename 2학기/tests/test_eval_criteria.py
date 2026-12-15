"""판단 기준 측정(tools/persona_eval.py, docs/research/11_판단기준.md): 변화·유지 대화, 기승전결, 반응성."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import persona_eval as pe  # noqa: E402


def test_talk_type():
    assert pe.talk_type("조금씩이라도 바꾸고 싶어요.") == "change"
    assert pe.talk_type("해 봤는데 소용없어요.") == "sustain"
    assert pe.talk_type("바꾸고 싶은데 소용없어요.") == "sustain"       # 둘 다면 유지로
    assert pe.talk_type("주말엔 집에 있었어요.") == "neutral"


def _run(talks, first=None):
    return {"rows": [{"talk": t} for t in talks], "first_reveal_turn": first}


def test_arc_and_responsive():
    a = pe.arc([_run(["neutral"] * 4 + ["change"] * 2 + ["neutral"] * 2 + ["change"] * 4, first=5)])
    assert a["rises"] and a["change_late"] > a["change_early"] and a["first_reveal_pos"] > 0.2
    beh = {"empathic": {"change": 0.0, "sustain": 0.05}, "advice": {"change": 0.05, "sustain": 0.3},
           "long": {"change": 0.1, "sustain": 0.0, "arc": {"change_late": 0.2}}}
    assert pe.responsive(beh)["ok"]
    beh["long"]["arc"]["change_late"] = 0.0          # 이끄는 질문 뒤에도 변화 대화가 없으면 실패
    assert not pe.responsive(beh)["ok"]
    beh["long"]["arc"]["change_late"] = 0.2
    beh["empathic"]["sustain"] = 0.2                  # 좋은 상담에서도 저항이 비슷하면 실패
    assert not pe.responsive(beh)["ok"]


def test_discord_counts_as_resistance():
    assert pe.talk_type("제가 예민한 게 아니라요, 상황이 그랬다고요.") == "discord"
    assert pe.talk_type("선생님이 뭘 아세요.") == "discord"


def test_negated_desire_is_not_change():
    assert pe.talk_type("그 얘기는 더 하고 싶지 않아요.") == "discord"
    assert pe.talk_type("네, 그 얘기는 그만할게요.") == "discord"
    assert pe.talk_type("네, 근데 취미 같은 건 하고 싶어도 손이 안 가요.") == "sustain"
    assert pe.talk_type("조금씩이라도 바꿔 보고 싶어요.") == "change"
    assert pe.talk_type("오늘은 여기까지 할게요. 더는 못 있겠어요.") == "discord"
    assert pe.talk_type("네, 좀 더 말해 볼게요. 요즘 퇴근하고 집에 와요.") == "neutral"


def test_wrong_symptom_ignores_negation_and_hypo_sleep():
    import json
    card = json.loads((ROOT / "personas" / "P5.json").read_text(encoding="utf-8"))      # 경조증, PHQ-9 모두 0
    assert not pe._wrong_symptom("하루 종일 돌아다녀도 하나도 안 피곤하더라고요!", card)
    assert not pe._wrong_symptom("서너 시간밖에 못 자요. 그래도 쌩쌩해요.", card)
    assert not pe._wrong_symptom("어깨가 가벼워서 가만있기가 더 어렵습니다!", card)
    assert pe._wrong_symptom("요즘은 계속 피곤해요.", card)
