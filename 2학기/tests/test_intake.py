"""상담 신청서(접수 기록): 다섯 묶음이 모두 있고, 카드와 맞고, 숨긴 이야기가 새지 않는다."""
import datetime as dt
import json
from pathlib import Path

import pytest

from counsel_eval import config
from lab.client import prompt
from lab.persona import generator, intake
from lab.rules import hidden_items
from lab.rules.client_plan import Plan

ROOT = Path(__file__).resolve().parents[1]
CARDS = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "personas").glob("*.json"))}


@pytest.mark.parametrize("cid", CARDS)
def test_form_is_complete_and_keeps_secrets(cid):
    card = CARDS[cid]
    form = intake.build(card)
    assert [s["title"] for s in form] == ["기본 인적 사항", "상담 신청 사유(내담자가 적음)", "현재 증상(접수 면접·사전 설문에서 확인)",
                                          "안전 확인", "건강과 생활 습관", "과거 상담 및 치료 이력", "현재 생활 및 지지 체계",
                                          "문제에 대한 생각과 상담 기대", "사전 설문 결과"]
    for k in ("문제가 시작된 때", "얼마나 자주", "스스로 느끼는 어려움(0~10)", "일상에서 불편한 점", "본인이 생각하는 문제",
              "달라지고 싶은 정도(0~10)", "상담에서 바라는 것"):
        assert k in dict(r for s in form for r in s["rows"]), (cid, k)
    assert any(r[0].startswith("PHQ-9") for r in form[-1]["rows"])
    rows = dict(r for s in form for r in s["rows"])
    blank = [k for k, v in rows.items() if not v or v == intake.BLANK]
    assert blank in ([], ["가족의 정신건강·음주 문제"]), (cid, blank)   # 프리셋은 빈 칸이 없다(P6 가족력은 숨긴 사연이라 적지 않음)
    text = " ".join(rows.values())
    for it in hidden_items.items(card):
        assert not all(k in text for k in it["reveal_keywords"]), (cid, it["say"] if "say" in it else it["content"])
    assert rows["수면"] == config.content("intake")["past2weeks"][card["questionnaire"]["phq9"]["items"][2]]
    assert ("보호자 동의" in rows) == (card["profile"]["age"] < 18)


def test_birth_matches_card_age_on_any_day():
    for card in CARDS.values():
        for today in (dt.date(2026, 1, 1), dt.date(2026, 11, 24), dt.date(2026, 12, 31)):
            b = intake.birth(card, today)
            assert today.year - b.year - ((today.month, today.day) < (b.month, b.day)) == card["profile"]["age"]
    assert intake.birth(CARDS["P4"]) == intake.birth(CARDS["P4b"])


def test_generated_card_also_has_form():
    for i, (st, style) in enumerate((("depression", "reserved"), ("anxiety", "verbose"), ("alcohol", "plain"))):
        card = generator.generate({"state": st, "age_band": "middle", "gender": "F", "style": style, "resistance": "medium",
                                   "crisis_level": 0}, seed=31 + i, llm=None, card_id=f"GT{i}")
        rows = dict(r for s in intake.build(card) for r in s["rows"])
        assert all(rows.values())
        text = " ".join(rows.values())
        assert not any(all(k in text for k in it["reveal_keywords"]) for it in hidden_items.items(card))


def test_leaky_text_is_blanked():
    card = json.loads(json.dumps(CARDS["P2"]))
    card["id"], card["chief_complaint"] = "GX", "최종 면접에서 떨어졌다"
    assert intake.written(card)["reason"] == intake.BLANK


def test_client_is_told_what_the_form_says_only_when_asked():
    card = CARDS["P2"]
    ask = lambda t: prompt.turn_prompt(card, Plan(mode="engaged", band=1), t, [], "", [])  # noqa: E731
    assert "신청서에 적은 것] 수면" in ask("요즘 잠은 좀 어떠세요?")
    assert "복용 중인 약물: 없음" in ask("드시는 약은 있으세요? 처방받은 거요.")
    assert "[신청서에 적은 것]" not in ask("그 약속이 마음에 걸리셨군요.")
