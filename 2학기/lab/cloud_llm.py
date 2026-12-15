"""내담자 쪽 LLM 일을 외부 API(Anthropic Claude)로 하는 선택 기능. 기본은 꺼져 있다.

켜는 법(모두 환경 변수. 설정 파일·화면에는 키를 두지 않는다):
    LAB_DIALOGUE_LLM=cloud
    ANTHROPIC_API_KEY=...           (Windows에서 `setx`로 넣은 사용자 환경 변수도 읽는다)
    LAB_CLOUD_MODEL=claude-sonnet-5-5   (생략하면 이 값)
    LAB_CLOUD_BUDGET_USD=...        (선택. 11/26부터 앱 기본은 한도 없음. 넣으면 누적 요금이 넘을 때 멈춘다. 쓴 금액은 data/cloud_spend.json)

지키는 선:
- 내담자 역할만 맡는다: 대사(practice·eval), 회기 요약, 소감, 카드 서술(card), 설문 점검 응답(survey).
  설문 점검은 대사를 만드는 모델과 같은 모델이 해야 점검이 의미 있다(대사가 외부 API면 점검도 외부 API).
- 판정·점수·피드백(counsel_eval)은 이 모듈을 쓰지 않는다. 채점은 계속 오프라인이다.
- 보내는 것은 가상 인물 카드와 대화 글뿐이다. 가명 ID는 프롬프트에 들어가지 않는다.
- API가 실패·거절하거나 예산을 넘으면 그 호출은 로컬 모델(없으면 미리 정한 대사)로 넘긴다.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from pathlib import Path

from .llm import LLM, CloudDown, LLMError

log = logging.getLogger("lab")

ROOT = Path(__file__).resolve().parents[1]
CLOUD_PURPOSES = frozenset({"practice", "eval", "summary", "reflection", "letter", "card", "survey"})     # letter: 회기 뒤 편지(11/27)
NO_LOCAL_FALLBACK = frozenset({"card", "survey"})
DEFAULT_MODEL = "claude-sonnet-5-5"
ENV_SWITCH = "LAB_DIALOGUE_LLM"
DEFAULT_BUDGET = None     # 11/26 사용자 결정: 앱 한도 없음(자동 충전이 꺼진 크레딧이 실제 한도). 측정 도구는 budget=으로 따로 준다
SPEND_FILE = ROOT / "data" / "cloud_spend.json"
USAGE_LOG = ROOT / "data" / "cloud_usage.jsonl"     # 호출마다 토큰 수·요금만 적는다(대화 내용은 적지 않는다)
# 대사·설문은 짧고 단순하다. 카드 서술만 조금 더 생각하게 한다
EFFORT = {"card": "medium"}
MAX_TOKENS = {"card": 8000, "survey": 3000}
# 응답을 기다리는 시간(초). 대사는 지금까지 가장 느린 호출이 12.4초였다. 카드·설문은 길어서 더 기다린다
TIMEOUT = {"card": 120.0, "survey": 120.0}
DEFAULT_TIMEOUT = 20.0
LOCAL_FREE_GB = 4.0                  # 예비 로컬 모델을 올릴 때 남아 있어야 할 메모리. 모자라면 올리지 않는다(Kiwi가 죽는 것을 막는다)
DEFAULT_MAX_TOKENS = 3000            # 생각 토큰도 여기 포함된다. 대사 길이는 프롬프트의 글자 수 지시가 정한다
# 백만 토큰당 달러(입력, 출력, 캐시 읽기, 캐시 쓰기). claude-api 스킬 표(2026-11-03 기준)
PRICES = {
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}
_lock = threading.Lock()


def enabled() -> bool:
    return os.environ.get(ENV_SWITCH, "").strip().lower() == "cloud"


KEY_FILE = ROOT / "키.txt"      # 공유 zip에만 들어간다(tools/make_share.py --with-key). 프로젝트 폴더에는 두지 않는다(.gitignore)


def api_key() -> str:
    """환경 변수 → Windows 사용자 환경 변수(setx로 넣은 값. 실행 중인 프로그램은 setx 값을 바로 못 받는다) → 폴더의 키.txt 순서."""
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key and os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = str(winreg.QueryValueEx(k, "ANTHROPIC_API_KEY")[0]).strip()
        except OSError:
            key = ""
    if not key and KEY_FILE.exists():
        try:
            key = next((ln.strip() for ln in KEY_FILE.read_text(encoding="utf-8-sig").splitlines() if ln.strip()), "")
        except OSError:
            key = ""
    return key


def free_memory_gb() -> float | None:
    """지금 더 쓸 수 있는 메모리(GB). Windows가 아니거나 알 수 없으면 None."""
    if os.name != "nt":
        return None
    import ctypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
            (k, ctypes.c_ulonglong) for k in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                                              "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]
    m = MemoryStatus()
    m.dwLength = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None
    return min(m.ullAvailPhys, m.ullAvailPageFile) / 2 ** 30


def to_anthropic(messages: list[dict]) -> tuple[str, list[dict]]:
    """Ollama 형식(system·user·assistant가 한 줄로)을 Messages API 형식(system 따로, user로 시작)으로 바꾼다."""
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    rest = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] in ("user", "assistant")]
    if not rest or rest[0]["role"] != "user":
        rest.insert(0, {"role": "user", "content": "(상담 시작)"})
    return system, rest


def cost_usd(model: str, usage) -> float:
    p_in, p_out, p_cr, p_cw = PRICES.get(model, PRICES["claude-opus-5-5"])      # 모르는 모델은 비싼 쪽으로 센다
    g = lambda k: getattr(usage, k, 0) or 0          # noqa: E731
    return (g("input_tokens") * p_in + g("output_tokens") * p_out
            + g("cache_read_input_tokens") * p_cr + g("cache_creation_input_tokens") * p_cw) / 1e6


_tally = {"path": None, "pos": 0, "usd": 0.0}


def spent() -> float:
    """누적 요금 = 호출 기록(USAGE_LOG)의 usd 합. 기록은 한 줄씩 덧붙이기만 하므로 여러 프로그램이 같이 써도 값이 줄지 않는다.
    (예전처럼 합계 파일을 읽고 고쳐 쓰면 두 프로그램이 동시에 쓸 때 서로 덮어써 합계가 줄었다: 실측 기록 1.48달러, 파일 0.35달러)"""
    with _lock:
        if _tally["path"] != USAGE_LOG:
            _tally.update(path=USAGE_LOG, pos=0, usd=0.0)
        try:
            with USAGE_LOG.open("rb") as f:
                f.seek(_tally["pos"])
                for raw in f:
                    if not raw.endswith(b"\n"):          # 다른 프로그램이 아직 쓰는 중인 줄
                        break
                    _tally["pos"] += len(raw)
                    try:
                        _tally["usd"] += float(json.loads(raw).get("usd") or 0)
                    except ValueError:
                        pass
        except OSError:
            pass
        return _tally["usd"]


def _add_spend(usd: float, row: dict) -> float:
    row.setdefault("ts", round(time.time(), 1))     # 초. 공유 크레딧 장부(lab/credit.py)가 '기준 시각 뒤 사용액'을 셀 때 쓴다
    with _lock:
        USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
        with USAGE_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    total = spent()
    try:        # 사람이 보기 위한 요약. 예산 판단에는 쓰지 않는다
        SPEND_FILE.write_text(json.dumps({"usd": round(total, 6), "updated": time.strftime("%Y-%m-%d %H:%M:%S")}),
                              encoding="utf-8")
    except OSError:
        pass
    return total


def parse_json(text: str):
    """```json 울타리나 앞뒤 말이 붙어도 첫 { 부터 마지막 } 까지를 JSON으로 읽는다."""
    t = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.M).strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j < i:
        raise LLMError("JSON이 없음: " + text[:200])
    try:
        return json.loads(t[i:j + 1])
    except json.JSONDecodeError as e:
        raise LLMError("JSON 파싱 실패: " + text[:200]) from e


def explain(e: Exception) -> str:
    """외부 API 실패를 사람이 할 일로 바꾼 한 줄(화면·실행 창에 그대로 보인다)."""
    name, msg = type(e).__name__, str(e).lower()
    if isinstance(e, CloudDown):
        return e.reason
    if isinstance(e, ImportError) or "anthropic" in name.lower() and "module" in msg:
        return "외부 API 패키지(anthropic)가 없습니다. 히어설_시작.bat을 다시 실행하세요."
    if "credit" in msg or "billing" in msg or "balance" in msg:
        return "API 크레딧이 없습니다. Claude Console의 Billing에서 충전해야 합니다."
    if name == "AuthenticationError" or "api_key" in msg or "x-api-key" in msg or "authentication" in msg:
        return "API 키가 없거나 틀렸습니다(지워진 키일 수 있습니다). 키를 확인하세요."
    if name == "PermissionDeniedError":
        return "이 API 키로는 이 모델을 쓸 수 없습니다."
    if (isinstance(e, (ConnectionError, TimeoutError)) or name in ("APIConnectionError", "APITimeoutError")
            or "connect" in msg or "timed out" in msg or "network" in msg):
        return "인터넷 연결을 확인하세요(외부 API에 닿지 않습니다)."
    if name in ("RateLimitError", "InternalServerError", "OverloadedError") or "overloaded" in msg or "529" in msg:
        return "외부 API가 잠시 바쁩니다. 조금 뒤 같은 말을 다시 보내 주세요."
    if isinstance(e, LLMError):
        return f"외부 API가 답을 주지 못했습니다({str(e)[:60]}). 같은 말을 다시 보내 주세요."
    return f"외부 API 오류({name}). 같은 말을 다시 보내 주세요."


def ping(model: str = "") -> str:
    """켜기 전에 외부 API를 한 번 불러 본다(키·크레딧·인터넷). 되면 빈 문자열, 안 되면 까닭.
    아주 짧은 요청 하나라 요금은 0.001달러 아래다. 요금 기록에도 넣는다."""
    if not api_key():
        return "API 키가 없습니다. 먼저_읽기.md 2장을 보고 키를 넣으세요."
    try:
        import anthropic  # noqa: F401
    except ImportError as e:
        return explain(e)
    c = CloudLLM(local=None, model=model, strict=True)
    try:
        r = c.client.beta.messages.create(
            model=c.model, max_tokens=64, messages=[{"role": "user", "content": "연결 확인입니다. '네' 한 글자로만 답하세요."}],
            output_config={"effort": "low"}, timeout=30.0)
    except Exception as e:      # noqa: BLE001
        return explain(e)
    usage = getattr(r, "usage", None)
    if usage is not None:
        _add_spend(cost_usd(c.model, usage), {"t": time.strftime("%H:%M:%S"), "purpose": "ping", "model": c.model,
                                              "in": getattr(usage, "input_tokens", 0), "out": getattr(usage, "output_tokens", 0),
                                              "usd": round(cost_usd(c.model, usage), 6), "stop": r.stop_reason})
    return ""


class CloudLLM:
    strong = True       # 큰 모델: 덧붙임·다시 쓰기를 줄인다(client/generate.py)

    """LLM과 같은 모양(chat·chat_json·available·warm·model·note·loaded). 내담자 역할은 Claude로, 실패하면 local로."""

    def __init__(self, local, model: str = "", client=None, budget: float | None = None,
                 track_spend: bool = True, strict: bool = False) -> None:
        self.local = local
        self.model = model or os.environ.get("LAB_CLOUD_MODEL", "") or DEFAULT_MODEL
        env = os.environ.get("LAB_CLOUD_BUDGET_USD", "").strip()
        self.budget = budget if budget is not None else (float(env) if env else DEFAULT_BUDGET)
        self.strict = strict      # 앱(lab.server): 실패하면 로컬로 넘기지 않고 CloudDown. 측정 도구는 예전처럼 로컬로 넘긴다
        self.base_note = f"내담자 대사는 외부 API({self.model})로 만듭니다. 채점·피드백은 이 PC에서 오프라인으로 합니다"
        self.note = self.base_note
        self.loaded: bool | None = True
        self.failures = 0
        self.calls = 0
        self.session_usd = 0.0
        self.track_spend = track_spend
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import anthropic          # 선택 기능이라 쓸 때만 불러온다(설치 안 돼 있으면 로컬로 넘긴다)
            key = api_key()
            self._client = anthropic.Anthropic(api_key=key or None, max_retries=2 if self.strict else 1, timeout=DEFAULT_TIMEOUT)
        return self._client

    def over_budget(self) -> bool:
        return self.track_spend and self.budget is not None and spent() >= self.budget

    def _cloud(self, messages: list[dict], purpose: str) -> str:
        from counsel_eval import config
        if self.over_budget():
            raise LLMError(f"외부 API 예산({self.budget:.0f}달러)을 다 씀")
        opts = config.constants()["llm"]["options"].get(purpose, {})
        system, msgs = to_anthropic(messages)
        kwargs = dict(
            model=self.model, max_tokens=MAX_TOKENS.get(purpose, DEFAULT_MAX_TOKENS), messages=msgs,
            # 같은 카드의 시스템 프롬프트는 회기 내내 같다. 캐시해 두면 턴마다 다시 읽는 값이 싸진다
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}] if system else [],
            output_config={"effort": EFFORT.get(purpose, "low")},
            # 안전 분류기가 거절하면 서버가 다른 모델로 한 번 더 돌린다(서버 쪽 대체)
            timeout=TIMEOUT.get(purpose, DEFAULT_TIMEOUT),
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        stop = [s for s in opts.get("stop", []) if s.strip()]
        if stop:
            kwargs["stop_sequences"] = stop
        t0 = time.time()
        r = self.client.beta.messages.create(**kwargs)
        self.calls += 1
        usage = getattr(r, "usage", None)
        if usage is not None and self.track_spend:
            usd = cost_usd(self.model, usage)
            self.session_usd += usd
            _add_spend(usd, {"t": time.strftime("%H:%M:%S"), "purpose": purpose, "model": self.model,
                             "in": getattr(usage, "input_tokens", 0), "out": getattr(usage, "output_tokens", 0),
                             "cache_read": getattr(usage, "cache_read_input_tokens", 0) or 0,
                             "cache_write": getattr(usage, "cache_creation_input_tokens", 0) or 0,
                             "usd": round(usd, 6), "sec": round(time.time() - t0, 2), "stop": r.stop_reason})
        if r.stop_reason == "refusal":
            raise LLMError("외부 API가 이 요청을 거절함")
        text = "".join(b.text for b in r.content if b.type == "text").strip()
        if not text:
            raise LLMError("외부 API가 빈 응답을 돌려줌")
        return text

    def chat(self, messages: list[dict], purpose: str = "practice", seed: int | None = None,
             schema: dict | None = None, temperature: float | None = None) -> str:
        # seed·temperature는 보내지 않는다(이 모델은 샘플링 값을 받지 않는다). 다시 쓰기는 프롬프트가 달라져서 된다
        if purpose not in CLOUD_PURPOSES:
            return self.local.chat(messages, purpose=purpose, seed=seed, schema=schema, temperature=temperature)
        if schema is not None:
            messages = messages[:-1] + [dict(messages[-1], content=messages[-1]["content"]
                                             + "\n\n다른 말 없이 아래 JSON 스키마에 맞는 JSON 하나만 출력한다.\n"
                                             + json.dumps(schema, ensure_ascii=False))]
        try:
            out = self._cloud(messages, purpose)
            self.failures = 0
            self.note = self.base_note        # 연결이 돌아오면 안내도 처음으로
            return out
        except Exception as e:      # noqa: BLE001  (키 없음·네트워크·한도·거절·예산 모두 이 호출만 로컬로 넘긴다)
            self.failures += 1
            if self.strict:
                why = explain(e)
                log.warning("외부 API 실패(%s, %s): %s", purpose, type(e).__name__, str(e)[:200])
                self.note = f"AI 내담자에 연결되지 않습니다. {why}"
                raise CloudDown(why) from e
            if purpose in NO_LOCAL_FALLBACK:
                # 설문 점검·카드 서술을 몰래 다른 모델이 하면 점검 기록(survey_model)이 거짓이 된다. 실패로 남긴다
                raise LLMError(f"외부 API 실패({purpose}): {e}") from e
            free = free_memory_gb()
            if isinstance(self.local, LLM) and free is not None and free < LOCAL_FREE_GB:
                log.warning("외부 API 실패(%s, %s), 남은 메모리 %.1fGB라 로컬 모델도 쓰지 않음: %s",
                            purpose, type(e).__name__, free, str(e)[:200])
                self.note = "외부 API 연결이 안 돼 이번 대사는 미리 정한 대사로 냈습니다"
                raise LLMError(f"외부 API 실패({purpose}), 로컬 모델은 메모리 부족: {e}") from e
            log.warning("외부 API 실패(%s, %s) → 로컬로 넘김: %s", purpose, type(e).__name__, str(e)[:200])
            self.note = ("외부 API 예산을 다 써서 로컬 모델로 진행합니다" if self.over_budget()
                         else "외부 API 연결이 안 돼 이번 대사는 로컬 모델로 만들었습니다")
            return self.local.chat(messages, purpose=purpose, seed=seed, schema=schema, temperature=temperature)

    def chat_json(self, messages, schema, purpose, seed=None):
        if purpose not in CLOUD_PURPOSES:
            return self.local.chat_json(messages, schema, purpose, seed=seed)
        text = self.chat(messages, purpose=purpose, seed=seed, schema=schema)
        return parse_json(text)

    def available(self) -> bool:
        return True

    def warm(self) -> bool:
        """외부 API를 쓰면 로컬 예비 모델을 미리 올리지 않는다. 미리 올리면 2.4B도 메모리 2.2GB를 잡아
        16GB PC에서 Kiwi(채점용 형태소 분석기)가 초기화하다 죽었다(11/21, 종료 코드 0xC0000409).
        예비 모델은 API가 실패한 턴에 처음 불릴 때 올라간다."""
        return True
