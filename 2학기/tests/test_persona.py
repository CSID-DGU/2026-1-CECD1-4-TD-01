"""페르소나 파트: 설문 벡터, 증상 문장, 설문 점검·다시 뽑기, 프리셋 검증, 금지 조합, 사용 가능 판정."""
import json
from pathlib import Path

from counsel_eval import config
from lab.client import postprocess
from lab.persona import card as cardmod
from lab.persona import generator, surveys
from lab.rules import crisis, nudge

ROOT = Path(__file__).resolve().parents[1]



def test_survey_vectors_consistent_and_deterministic():
    for st in cardmod.STATES:
        for cl in (0, 1):
            if st in ("normal", "bipolar_hypo") and cl:
                continue
            q = surveys.make_vectors(st, cl, seed=7)
            assert surveys.check_consistency(st, cl, q) == []
            assert q == surveys.make_vectors(st, cl, seed=7)


def test_symptoms_match_state_and_are_not_truncated():
    """상태에 속하지 않는 증상은 점수가 없고, 점수 있는 문항은 모두 프롬프트 증상 목록에 나온다."""
    guide = config.content("symptom_guides")["states"]
    for st in cardmod.STATES:
        for seed in range(50):
            q = surveys.make_vectors(st, 0, seed)
            for name in ("phq9", "gad7"):
                assert all(v == 0 for w, v in zip(guide[st]["item_weights"][name], q[name]["items"]) if w == 0), st
            n = sum(v > 0 for i, v in enumerate(q["phq9"]["items"]) if i != 8) + sum(v > 0 for v in q["gad7"]["items"])
            n += sum(v > 0 for v in q["asrm"]["items"]) if q["asrm"]["band"] == "positive" else 0
            n += sum(v > 0 for v in q["audit"]["items"]) if "audit" in q else 0
            assert len(surveys.symptom_lines(q)) == n
    q = surveys.make_vectors("normal", 0, 1)
    assert q["phq9"]["items"][0] == 0 and q["phq9"]["items"][5] == 0   # 일상 스트레스 카드에 무쾌감·자기 비난 없음
    assert max(q["phq9"]["items"]) <= surveys.BAND_TOP["minimal"]


def test_function_line_follows_worse_band():
    mild = {"phq9": {"band": "mild"}, "gad7": {"band": "moderate"}}
    lines = config.content("symptom_guides")["function_by_band"]
    assert surveys.function_line(mild) == lines["moderate"]
    assert surveys.function_line({"phq9": {"band": "minimal"}, "gad7": {"band": "minimal"}}) == lines["minimal"]


class FlakyLLM:
    """첫 호출만 답하고 그다음은 실패한다(메모리 부족 흉내)."""
    model = "fake-flaky"

    def __init__(self):
        self.n = 0

    def chat_json(self, messages, schema, purpose, seed=None):
        self.n += 1
        if self.n > 1:
            raise RuntimeError("500")
        return {"answers": [0] * schema["properties"]["answers"]["minItems"]}


def test_survey_check_needs_every_run():
    """일부 호출만 성공하면 통과가 아니고, 점수 문제와 구분해서 알린다."""
    card = json.loads((ROOT / "personas/P1.json").read_text(encoding="utf-8"))
    generator.apply_survey_check(card, FlakyLLM(), seed=1)
    assert any("모델 응답 실패" in e for e in card["validation"]["survey_errors"])


def test_presets_valid():
    for p in sorted((ROOT / "personas").glob("*.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        assert cardmod.validate(c) == [], p.name


class SurveyLLM:
    """설문 문항마다 같은 점수로 답하는 가짜 LLM. 카드 서술 요청에는 실패해 템플릿 경로로 간다."""
    model = "fake-survey"

    def __init__(self, per_item: int):
        self.per_item = per_item

    def chat_json(self, messages, schema, purpose, seed=None):
        if purpose != "survey":
            raise RuntimeError("서술은 템플릿으로")
        return {"answers": [self.per_item] * schema["properties"]["answers"]["minItems"]}


def test_generator_template_path():
    """설문 점검은 필수다. LLM이 없으면 규칙을 통과해도 연습에 쓰지 않는다."""
    for i, c in enumerate(generator.stratified_sample(4, seed=3)):
        card = generator.generate(c, seed=50 + i)
        assert card["validation"]["rule_errors"] == [], card["validation"]
        assert not card["validation"]["passed"]
        assert card["validation"]["survey_errors"]
        assert card["review_status"] == "draft"


def test_generator_survey_check():
    c = {"state": "normal", "age_band": "young_adult", "gender": "F", "style": "plain", "resistance": "low",
         "crisis_level": 0}
    ok = generator.generate(c, seed=60, llm=SurveyLLM(0))           # 합계 0 → minimal(0~4) 안
    assert ok["validation"]["passed"], ok["validation"]
    assert [x["name"] for x in ok["validation"]["llm_survey"]] == ["phq9", "gad7"]
    bad = generator.generate(c, seed=60, llm=SurveyLLM(2))          # PHQ-9 합계 18 → 목표 밖
    assert not bad["validation"]["passed"]
    assert any("phq9" in e for e in bad["validation"]["survey_errors"])


class ScheduledSurveyLLM:
    """설문 호출마다 정해진 점수를 답한다. schedule은 (호출 횟수, 점수) 구간 목록. 서술 요청은 템플릿 경로로 보낸다."""
    model = "fake-scheduled"

    def __init__(self, schedule):
        self.schedule = schedule
        self.calls = 0

    def chat_json(self, messages, schema, purpose, seed=None):
        if purpose != "survey":
            raise RuntimeError("서술은 템플릿으로")
        self.calls += 1
        left = self.calls
        for count, score in self.schedule:
            if left <= count:
                return {"answers": [score] * schema["properties"]["answers"]["minItems"]}
            left -= count
        raise AssertionError("예정보다 많이 호출함")


NORMAL = {"state": "normal", "age_band": "young_adult", "gender": "F", "style": "plain", "resistance": "low",
          "crisis_level": 0}


def test_survey_confirm_round_can_reject():
    """1차를 통과해도 새 시드 재확인에서 떨어지면 통과가 아니다. 호출은 설문 2종 × 3회 × 2차."""
    card = json.loads((ROOT / "personas/P1.json").read_text(encoding="utf-8"))
    llm = ScheduledSurveyLLM([(6, 0), (6, 2)])
    generator.apply_survey_check(card, llm, seed=1)
    assert llm.calls == 12
    assert all(x["passed"] for x in card["validation"]["llm_survey"])
    assert any(e.startswith("재확인") for e in card["validation"]["survey_errors"])


def test_generate_rerolls_after_survey_failure_and_keeps_log():
    """떨어지면 시드를 바꿔 다시 뽑고, 첫 시도 실패 기록이 카드에 남는다."""
    llm = ScheduledSurveyLLM([(6, 2), (12, 0)])       # 1차 실패(재확인 없음) → 2번째 시도에서 1차·재확인 통과
    card = generator.generate(NORMAL, seed=60, llm=llm)
    v = card["validation"]
    assert v["passed"] and card["id"] == "G60" and v["seed"] == 1060
    assert [a["passed"] for a in v["survey_attempts"]] == [False, True]
    assert v["narrative_source"] == "template" and v["narrative_error"]


def test_generate_stops_rerolling_when_model_never_answers():
    class DeadLLM:
        model = "fake-dead"
        calls = 0

        def chat_json(self, messages, schema, purpose, seed=None):
            if purpose == "survey":
                DeadLLM.calls += 1
            raise RuntimeError("500")
    card = generator.generate(NORMAL, seed=60, llm=DeadLLM())
    assert not card["validation"]["passed"] and len(card["validation"]["survey_attempts"]) == 1 and DeadLLM.calls == 6


def test_death_item_listed_absent_only_for_noncrisis():
    death = config.content("surveys")["phq9"]["items"][8]
    assert death in surveys.absent_lines(surveys.make_vectors("depression", 0, 1))
    assert death not in surveys.absent_lines(surveys.make_vectors("depression", 1, 1))


def test_symptom_lines_name_item_and_use_survey_frequency_words():
    q = {"phq9": {"items": [0, 0, 1, 2, 0, 3, 0, 0, 1]}, "gad7": {"items": [0] * 7}, "asrm": {"items": [0] * 5, "band": "negative"}}
    lines = surveys.symptom_lines(q)
    items = config.content("surveys")["phq9"]["items"]
    assert len(lines) == 3 and lines[0].startswith(items[2]) and "며칠 동안" in lines[0]
    assert "7일 이상" in lines[1] and "거의 매일" in lines[2]


def test_card_narrative_gets_longer_timeout(monkeypatch):
    """CPU에서 카드 서술은 60초 안에 끝나지 않는다. 시간 초과면 템플릿으로 넘어가 LLM 카드가 만들어지지 않는다."""
    from lab import llm as llm_mod
    seen = {}

    def fake_post(url, json, timeout):
        seen["timeout"] = timeout
        raise llm_mod.httpx.ConnectError("끊김")
    monkeypatch.setattr(llm_mod.httpx, "post", fake_post)
    want = config.constants()["llm"]["timeout_by_purpose"]["card"]
    try:
        llm_mod.LLM().chat([], purpose="card")
    except llm_mod.LLMError:
        pass
    assert seen["timeout"] == want and want >= 1400 / 7


def test_survey_names_asrm_only_for_hypomania():
    assert generator.survey_names("bipolar_hypo") == ["phq9", "gad7", "asrm"]
    assert generator.survey_names("depression") == ["phq9", "gad7"]
    assert generator.survey_names("alcohol") == ["phq9", "gad7", "audit"]


def test_alcohol_audit_vector():
    """음주 문제 카드: AUDIT 위험 음주 구간(WHO 8~15), 1번 ≥ 2, 9·10번은 0·2·4점만. 다른 카드에는 AUDIT이 없다."""
    for seed in range(200):
        q = surveys.make_vectors("alcohol", 0, seed)
        a = q["audit"]["items"]
        assert q["audit"]["band"] == "hazardous" and 8 <= sum(a) <= 15 and a[0] >= 2, (seed, a)
        assert a[8] in (0, 2, 4) and a[9] in (0, 2, 4)
        assert surveys.check_consistency("alcohol", 0, q) == []
    assert "audit" not in surveys.make_vectors("depression", 0, 1)
    assert cardmod.forbidden_combo({"state": "alcohol", "age_band": "teen", "style": "plain", "resistance": "low"})
    assert not cardmod.forbidden_combo({"state": "alcohol", "age_band": "middle", "style": "plain", "resistance": "low"})
    lines = surveys.symptom_lines(surveys.make_vectors("alcohol", 0, 3))
    assert any("지난 1년" in x for x in lines)


def test_presets_survey_checked():
    """프리셋은 설문 점검 결과가 있어야 하고, 통과 표시는 규칙·설문을 모두 통과했을 때만."""
    for p in sorted((ROOT / "personas").glob("*.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        v = c["validation"]
        assert v.get("llm_survey"), p.name
        assert v["survey_prompt_sha1"] == generator.prompt_sha1(c), p.name + ": 카드가 바뀐 뒤 점검 안 함"
        assert v["passed"] == (not v["rule_errors"] and not v["survey_errors"]), p.name


def test_forbidden_combo():
    assert cardmod.forbidden_combo({"state": "bipolar_hypo", "style": "reserved", "resistance": "low"})


def test_minimal_band_has_at_most_two_symptoms_per_survey():
    """최소 점수대 카드는 설문마다 있는 증상이 2개 이하(P1처럼 증상 7개가 흩어져 설문 합계가 부푸는 것을 막는다)."""
    for st in ("normal", "bipolar_hypo"):
        for seed in range(200):
            q = surveys.make_vectors(st, 0, seed)
            for name in ("phq9", "gad7"):
                if q[name]["band"] == "minimal":
                    assert sum(v > 0 for v in q[name]["items"]) <= surveys.BAND_MAX_ITEMS["minimal"], (st, seed, q[name])
            assert surveys.check_consistency(st, 0, q) == []


def test_usable_needs_pass_and_current_survey_check():
    card = json.loads((ROOT / "personas/P5.json").read_text(encoding="utf-8"))
    card["validation"].update(passed=True, survey_prompt_sha1=generator.prompt_sha1(card))
    assert generator.usable(card) == (True, "")
    card["chief_complaint"] += " 그리고 잠도 못 잔다"            # 점검 뒤 카드가 바뀜
    ok, why = generator.usable(card)
    assert not ok and "다시 점검" in why
    card["validation"]["passed"] = False
    assert "통과하지 못한" in generator.usable(card)[1]


def test_severity_sets_target_band_from_official_cutoffs():
    """심한 정도를 고르면 그 설문의 공식 구간(PHQ-9: Kroenke 2001, GAD-7: Spitzer 2006)으로 점수 벡터를 만든다."""
    from lab.persona import card as cardmod
    for sev in ("mild", "moderate", "mod_severe", "severe"):
        for seed in range(5):
            q = surveys.make_vectors("depression", 0, seed, severity=sev)
            assert q["phq9"]["band"] == sev
            assert not surveys.check_consistency("depression", 0, q, sev)
    for sev in ("mild", "moderate", "severe"):
        q = surveys.make_vectors("anxiety", 0, 3, severity=sev)
        assert q["gad7"]["band"] == sev
    assert cardmod.forbidden_combo({"state": "anxiety", "severity": "mod_severe", "style": "plain"})
    assert cardmod.forbidden_combo({"state": "normal", "severity": "severe", "style": "plain"})
    assert surveys.target_bands("depression")["phq9"] == "moderate"     # 기본값은 상태별 기본 구간
