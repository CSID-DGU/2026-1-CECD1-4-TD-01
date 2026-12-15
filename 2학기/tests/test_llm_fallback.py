"""메모리가 모자라 큰 모델을 못 올리면 작은 모델로 바꾸고, 화면에 알린다(lab/llm.py, Lab.llm_note)."""
import httpx
import pytest

from lab import llm as llm_mod
from lab.llm import LLM, LLMError, ScriptedLLM
from lab.server import Lab

OOM = '{"error":"llama-server reported out-of-memory during startup: failed to allocate CPU buffer"}'


def fake_ollama(monkeypatch, fails: dict[str, tuple[int, str]]):
    """모델 이름별로 실패를 흉내 내는 가짜 Ollama. 실패 목록에 없는 모델은 정상 답한다."""
    calls = []

    def post(url, json, timeout):
        calls.append(json["model"])
        req = httpx.Request("POST", url)
        if json["model"] in fails:
            code, text = fails[json["model"]]
            return httpx.Response(code, text=text, request=req)
        return httpx.Response(200, json={"message": {"content": f"{json['model']} 대답"}}, request=req)

    monkeypatch.setattr(llm_mod.httpx, "post", post)
    return calls


def test_oom_switches_to_small_model(monkeypatch):
    calls = fake_ollama(monkeypatch, {"big": (500, OOM)})
    m = LLM(model="big", fallback_model="small")
    assert m.chat([{"role": "user", "content": "안녕"}]) == "small 대답"
    assert calls == ["big", "small"]
    assert m.model == "small" and m.loaded is True and "작은 모델" in m.note
    m.chat([{"role": "user", "content": "또"}])       # 바꾼 뒤에는 큰 모델을 다시 시도하지 않는다
    assert calls[-1] == "small"


def test_oom_without_fallback_marks_not_loaded(monkeypatch):
    fake_ollama(monkeypatch, {"big": (500, OOM)})
    m = LLM(model="big")
    with pytest.raises(LLMError):
        m.chat([{"role": "user", "content": "안녕"}])
    assert m.loaded is False and m.model == "big"


def test_other_errors_do_not_switch(monkeypatch):
    calls = fake_ollama(monkeypatch, {"big": (500, '{"error":"template error"}')})
    m = LLM(model="big", fallback_model="small")
    with pytest.raises(LLMError):
        m.chat([{"role": "user", "content": "안녕"}])
    assert calls == ["big"] and m.model == "big"


def test_screen_note(monkeypatch):
    m = LLM(model="big", fallback_model="small")
    lab = Lab(db=":memory:", llm=m)
    assert lab.llm_note() == ""
    m.loaded = False
    assert "메모리에 올리지 못해" in lab.llm_note()
    m.loaded, m.note = True, "메모리가 부족해 작은 모델(small)로 진행합니다"
    assert "작은 모델" in lab.llm_note()
    assert "미리 정한 대사" in Lab(db=":memory:", scripted=True).llm_note()
    assert "미리 정한 대사" in Lab(db=":memory:", llm=ScriptedLLM()).llm_note()
