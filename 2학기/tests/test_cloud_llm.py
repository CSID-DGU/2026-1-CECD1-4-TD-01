"""선택 기능: 내담자 대사만 외부 API로(lab/cloud_llm.py). 실제 API는 부르지 않고 가짜 클라이언트로 시험한다."""
from pathlib import Path
from types import SimpleNamespace

from lab import cloud_llm
from lab.cloud_llm import CloudLLM
from lab.llm import ScriptedLLM

ROOT = Path(__file__).resolve().parents[1]


class FakeClient:
    def __init__(self, text="그냥 좀 피곤해요.", stop="end_turn", fail=False):
        self.calls, self.text, self.stop, self.fail = [], text, stop, fail
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        if self.fail:
            raise ConnectionError("network down")
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="thinking", thinking=""),
                                                               SimpleNamespace(type="text", text=self.text)])


MSGS = [{"role": "system", "content": "너는 내담자다."}, {"role": "user", "content": "상담자: 요즘 어떠세요?"}]


def test_dialogue_goes_to_cloud_with_system_split():
    fc = FakeClient()
    m = CloudLLM(local=ScriptedLLM(), model="claude-sonnet-5-5", client=fc, track_spend=False)
    assert m.chat(MSGS, purpose="eval", seed=3, temperature=0.3) == "그냥 좀 피곤해요."
    kw = fc.calls[0]
    assert kw["system"][0]["text"] == "너는 내담자다." and kw["messages"][0]["role"] == "user"
    assert "temperature" not in kw and "seed" not in kw            # 샘플링 값은 보내지 않는다
    assert all(s.strip() for s in kw["stop_sequences"])


def test_card_and_survey_use_cloud_json_without_local_fallback():
    """설문 점검·카드 서술도 대사와 같은 모델이 한다. 실패하면 로컬로 몰래 넘기지 않고 실패로 남긴다."""
    import pytest
    from lab.llm import LLMError
    fc, local = FakeClient(text='답은 이래요 ```json\n{"answers": [1, 0, 2]}\n```'), ScriptedLLM()
    m = CloudLLM(local=local, client=fc, track_spend=False)
    assert m.chat_json(MSGS, {"properties": {"answers": {"minItems": 3}}}, purpose="survey", seed=1) == {"answers": [1, 0, 2]}
    assert "JSON 스키마" in fc.calls[0]["messages"][-1]["content"] and not local.calls
    m = CloudLLM(local=local, client=FakeClient(fail=True), track_spend=False)
    with pytest.raises(LLMError):
        m.chat_json(MSGS, {"properties": {}}, purpose="survey")
    assert not local.calls


def test_budget_stops_cloud(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud_llm, "SPEND_FILE", tmp_path / "spend.json")
    monkeypatch.setattr(cloud_llm, "USAGE_LOG", tmp_path / "usage.jsonl")

    class Billed(FakeClient):
        def _create(self, **kw):
            r = super()._create(**kw)
            r.usage = SimpleNamespace(input_tokens=1_000_000, output_tokens=0)        # Sonnet 5.5 입력 1M = 2달러
            return r
    fc = Billed()
    m = CloudLLM(local=ScriptedLLM(replies=["로컬이에요."]), model="claude-sonnet-5-5", client=fc, budget=3)
    m.chat(MSGS, purpose="eval")
    assert abs(cloud_llm.spent() - 2.0) < 1e-6
    m.chat(MSGS, purpose="eval")                                   # 4달러 → 한도 넘음
    assert m.chat(MSGS, purpose="eval") == "로컬이에요." and len(fc.calls) == 2 and "예산" in m.note
    assert "대화" not in (tmp_path / "usage.jsonl").read_text(encoding="utf-8")


def test_switch_is_env_only(monkeypatch):
    monkeypatch.delenv("LAB_DIALOGUE_LLM", raising=False)
    assert not cloud_llm.enabled()
    monkeypatch.setenv("LAB_DIALOGUE_LLM", "cloud")
    assert cloud_llm.enabled()


def test_scoring_never_uses_cloud():
    """채점·피드백(counsel_eval)은 외부 API 모듈을 불러오지 않는다."""
    for p in (ROOT / "counsel_eval").rglob("*.py"):
        assert "cloud_llm" not in p.read_text(encoding="utf-8"), p


def test_app_has_no_budget_unless_set(monkeypatch):
    """11/26 사용자 결정: 앱 요금 한도 없음. 환경 변수나 budget=을 준 측정 도구만 한도가 있다."""
    monkeypatch.delenv("LAB_CLOUD_BUDGET_USD", raising=False)
    assert CloudLLM(local=None, client=FakeClient()).budget is None
    assert not CloudLLM(local=None, client=FakeClient()).over_budget()
    monkeypatch.setenv("LAB_CLOUD_BUDGET_USD", "7")
    assert CloudLLM(local=None, client=FakeClient()).budget == 7.0


def test_strict_app_never_falls_back_to_local():
    """11/26 사용자 결정: 앱은 API가 안 되면 로컬 모델·미리 정한 대사로 대신하지 않고 까닭과 함께 멈춘다."""
    import pytest
    from lab.llm import CloudDown
    local = ScriptedLLM(replies=["로컬이에요."])
    m = CloudLLM(local=local, client=FakeClient(fail=True), track_spend=False, strict=True)
    with pytest.raises(CloudDown) as e:
        m.chat(MSGS, purpose="practice")
    assert "인터넷" in e.value.reason and not local.calls and "연결되지 않습니다" in m.note


def test_outage_reasons_are_plain():
    class AuthenticationError(Exception):
        pass
    assert "키" in cloud_llm.explain(AuthenticationError("invalid x-api-key"))
    assert "크레딧" in cloud_llm.explain(Exception("Your credit balance is too low to access the Anthropic API"))
    assert "바쁩니다" in cloud_llm.explain(Exception("Overloaded"))


def test_generator_does_not_cover_an_outage_with_canned_lines():
    """대사 만들기에서 CloudDown이면 대체 대사로 잇지 않고 그대로 올린다(session.counselor_turn이 그 말을 되돌린다)."""
    import json
    import pytest
    from counsel_eval.coder import Coder
    from lab.llm import CloudDown
    from lab.session import Session
    card = json.loads((ROOT / "personas" / "P3.json").read_text(encoding="utf-8"))
    m = CloudLLM(local=ScriptedLLM(), client=FakeClient(fail=True), track_spend=False, strict=True)
    s = Session(session_id="t-strict", card=card, llm=m, coder=Coder(), mode="practice", seed=1)
    s.begin()
    before = len(s.st.turns)
    with pytest.raises(CloudDown):
        s.counselor_turn("요즘 어떻게 지내세요?")
    assert len(s.st.turns) == before          # 보낸 말은 없던 일로 돌아간다
