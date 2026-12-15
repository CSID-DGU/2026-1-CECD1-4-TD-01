"""로컬 LLM(Ollama) 클라이언트. localhost만 쓴다.

내담자 역할(대화, 카드 생성, 설문 응답, 소감)에만 쓴다. 채점에는 쓰지 않는다.
대사만 외부 API로 만드는 선택 기능은 lab/cloud_llm.py에 따로 있다(기본 꺼짐, 이 클래스는 그대로 로컬 전용).
"""
from __future__ import annotations

import json
import logging
import random
from dataclasses import dataclass, field

import httpx

from counsel_eval import config

log = logging.getLogger("lab")


class LLMError(RuntimeError):
    pass


class CloudDown(LLMError):
    """앱에서 AI 내담자(외부 API)를 쓸 수 없음. 11/26 사용자 결정: 로컬 모델·미리 정한 대사로 대신하지 않고 회기를 멈춘다
    ("API 연결이 안 된다고 로컬 모델로 하면 오히려 악효과"). reason은 화면에 그대로 보여 줄 한국어 까닭이다."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def out_of_memory(e: Exception) -> bool:
    """Ollama가 모델을 메모리에 올리지 못해 낸 오류인가(HTTP 500 + 'alloc'/'memory' 문구)."""
    if not isinstance(e, httpx.HTTPStatusError) or e.response.status_code != 500:
        return False
    text = e.response.text.lower()
    return "alloc" in text or "memory" in text


@dataclass
class LLM:
    host: str = ""
    model: str = ""
    timeout: float = 60.0
    fallback_model: str = ""   # 메모리가 모자라 model을 못 올리면 이 모델로 바꿔 한 번 더 시도한다(비우면 안 바꿈)
    note: str = ""             # 모델을 바꿨으면 화면에 보여 줄 안내
    loaded: bool | None = None  # 마지막 호출에서 모델이 메모리에 올라갔나(None: 아직 모름)

    def __post_init__(self) -> None:
        c = config.constants()["llm"]
        self.host = self.host or c["host"]
        self.model = self.model or c["model"]
        self.timeout = c.get("timeout_sec", self.timeout)
        if not self.host.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]")):
            raise LLMError("LLM 호스트는 로컬 주소만 허용한다: " + self.host)

    def _post(self, path: str, body: dict, timeout: float) -> httpx.Response:
        """모델이 메모리 부족으로 안 올라가면 fallback_model로 바꿔 한 번 더 보낸다. 바꾼 뒤에는 계속 그 모델을 쓴다."""
        for attempt in (0, 1):
            try:
                r = httpx.post(f"{self.host}{path}", json=body | {"model": self.model}, timeout=timeout)
                r.raise_for_status()
                self.loaded = True
                return r
            except httpx.HTTPError as e:
                if out_of_memory(e):
                    self.loaded = False
                if attempt or not (self.fallback_model and self.fallback_model != self.model and out_of_memory(e)):
                    raise LLMError(f"Ollama 호출 실패: {e}") from e
                log.warning("%s 를 메모리에 올리지 못해 %s 로 바꿉니다", self.model, self.fallback_model)
                self.model, self.fallback_model = self.fallback_model, ""
                self.note = f"메모리가 부족해 작은 모델({self.model})로 진행합니다. 대사 품질이 조금 떨어질 수 있습니다"
        raise AssertionError("unreachable")

    def chat(self, messages: list[dict], purpose: str = "practice", seed: int | None = None,
             schema: dict | None = None, temperature: float | None = None) -> str:
        opts = dict(config.constants()["llm"]["options"][purpose])
        if temperature is not None:
            opts["temperature"] = temperature
        if seed is not None:
            opts["seed"] = int(seed)
        body = {"messages": messages, "stream": False, "options": opts}
        if schema is not None:
            body["format"] = schema
        timeout = config.constants()["llm"].get("timeout_by_purpose", {}).get(purpose, self.timeout)
        return self._post("/api/chat", body, timeout).json()["message"]["content"]

    def warm(self) -> bool:
        """모델을 미리 메모리에 올려 본다(빈 프롬프트는 생성 없이 올리기만 한다). 설치만 돼 있고
        메모리가 모자라 못 올리는 경우를 서버 시작 때 알아내기 위해서다. num_ctx는 대화와 같게 맞춘다
        (다르면 Ollama가 대화 때 다시 올린다)."""
        body = {"prompt": "", "stream": False, "keep_alive": "30m",
                "options": {"num_ctx": config.constants()["llm"]["options"]["practice"]["num_ctx"]}}
        try:
            self._post("/api/generate", body, config.constants()["llm"].get("timeout_by_purpose", {}).get("card", 300))
            return True
        except LLMError as e:
            log.warning("모델을 올리지 못함: %s", e)
            self.loaded = False
            return False

    def chat_json(self, messages: list[dict], schema: dict, purpose: str, seed: int | None = None):
        text = self.chat(messages, purpose=purpose, seed=seed, schema=schema)
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise LLMError("JSON 파싱 실패: " + text[:200]) from e

    def available(self) -> bool:
        try:
            r = httpx.get(f"{self.host}/api/tags", timeout=3)
            names = [m["name"] for m in r.json().get("models", [])]
            return self.model in names
        except httpx.HTTPError:
            return False


@dataclass
class ScriptedLLM:
    """테스트·오프라인 시연용. 미리 정한 응답을 차례로 돌려주고, 없으면 반응 방식별 기본 문장을 쓴다."""
    replies: list[str] = field(default_factory=list)
    json_replies: list = field(default_factory=list)
    model: str = "scripted"
    calls: list[dict] = field(default_factory=list)
    # 방금 낸 대사가 정해 둔 응답(replies)이 아니라 기본 문장이었나. 대화 생성기는 이때 이번 행동의 대사 풀을 쓴다
    # (client/generate.py). 예전에는 프롬프트의 '[반응 방식]' 줄을 보고 골랐는데 그 줄이 없어져, 저항이 얼마든 같은 대사를 냈다(11/24)
    defaulted: bool = False

    DEFAULTS = {
        "avoid": "그건… 별로 얘기하고 싶지 않아요.",
        "short": "네.",
        "silence": "…",
        "facts": "그냥 요즘 일이 좀 많았어요.",
        "yes_but": "네, 그런데 그게 쉽지가 않아요.",
        "partial": "요즘 좀 지치고 속상한 마음이 있어요.",
        "emotion": "사실 많이 외롭고 서운했어요.",
        "reveal": "사실 말 안 한 게 있는데요…",
        "hesitate": "음… 이걸 말해도 될지 모르겠어요.",
        "change": "조금씩이라도 바꿔 보고 싶다는 생각이 들어요.",
        "tangent": "아, 근데 그거 아세요? 어제 본 영상이 생각나요.",
        "repeat_long": "그러니까 계속 같은 얘기인데요, 일이 많고 정신이 없고, 또 일이 많고요.",
    }

    VARIANTS = {   # 재생성(seed가 바뀜) 때 다른 문장을 내서 반복 검사 경로를 시험한다
        "avoid": ["딱히 할 말이 없어요.", "그 얘기는 나중에 할게요."],
        "facts": ["학교랑 집만 왔다 갔다 했어요.", "주말에도 거의 집에만 있었어요."],
        "yes_but": ["그건 아는데요, 막상 하려면 안 돼요.", "맞는 말이긴 한데 잘 모르겠어요."],
        "partial": ["가끔은 다 귀찮아질 때가 있어요.", "괜찮은 척하는데 사실 좀 힘들어요."],
        "emotion": ["아무도 제 마음을 모르는 것 같아서 서러웠어요.", "그때 너무 무섭고 막막했어요."],
        "hesitate": ["이런 얘기 해도 되나 싶어요.", "말하기가 좀 그런데요…"],
        "change": ["이대로는 안 되겠다는 생각은 해요.", "작은 것부터 해 보면 어떨까 싶어요."],
    }

    def chat(self, messages, purpose="practice", seed=None, schema=None, temperature=None) -> str:
        self.calls.append({"purpose": purpose, "messages": messages})
        self.defaulted = not self.replies
        if self.replies:
            return self.replies.pop(0)
        if purpose == "summary":
            return "내담자가 요즘 힘든 일을 조금 이야기함."
        if purpose == "reflection":
            return "오늘은 조금 들어 주시는 느낌이 있었어요. 그래도 아직 다 말하긴 어려웠어요."
        mode = "facts"
        for m in reversed(messages):
            if "[반응 방식]" in m["content"]:
                mode = m["content"].split("[반응 방식]")[1].split()[0].strip()
                break
        if mode in ("reveal", "facts"):
            for m in reversed(messages):
                if "[털어놓을 내용]" in m["content"]:
                    body = m["content"].split("\n[털어놓을 내용]")[-1].split("\n")[0].strip()   # 반응 방식 안내문에도 같은 낱말이 있다
                    if body and not body.startswith("없음"):
                        body = body.rstrip(".")
                        lead = ("사실… ", "음… ", "그게요, ", "")[len(body) % 4]      # 항목마다 다른 첫마디
                        body = body.removeprefix("사실 ") if lead else body
                        return lead + (body + "고요." if body.endswith("다") else body + ".")
                    break
        opts = [self.DEFAULTS.get(mode, "네…")] + self.VARIANTS.get(mode, [])
        out = opts[(seed or 0) % len(opts)]
        for m in reversed(messages):
            if "[살짝 비칠 화제]" in m["content"]:
                word = m["content"].split("[살짝 비칠 화제]")[1].split("—")[0].strip()
                out += f" {word} 생각도 좀 나고요."
                break
        return out

    def chat_json(self, messages, schema, purpose, seed=None):
        self.calls.append({"purpose": purpose, "messages": messages})
        if self.json_replies:
            return self.json_replies.pop(0)
        rng = random.Random(seed)
        n = schema.get("properties", {}).get("answers", {}).get("minItems", 0)
        return {"answers": [rng.randint(0, 1) for _ in range(n)]}

    def available(self) -> bool:
        return True
