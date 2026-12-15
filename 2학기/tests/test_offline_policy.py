"""평가 모듈은 완전 오프라인: 외부 LLM API·API 키·클라우드 판정 모드가 없어야 한다. LLM 호스트는 localhost만."""
import re
from pathlib import Path

import pytest

from lab.llm import LLM, LLMError

ROOT = Path(__file__).resolve().parents[1]
BANNED = re.compile(r"anthropic|claude|openai|api[_-]?key|x-api-key", re.I)


def test_eval_module_has_no_external_llm():
    files = (list((ROOT / "counsel_eval").rglob("*.py")) + list((ROOT / "rules").rglob("*.yaml"))
             + list((ROOT / "config").rglob("*.yaml")) + list((ROOT / "web").rglob("*.*")))
    for p in files:
        assert not BANNED.search(p.read_text(encoding="utf-8")), p


def test_llm_host_must_be_local():
    with pytest.raises(LLMError):
        LLM(host="http://example.com:11434")
