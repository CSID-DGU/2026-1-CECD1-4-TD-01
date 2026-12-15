"""젯슨과 윈도우의 음성 요청·응답 서명."""

import hashlib
import hmac
import re


def signature(key: str, role: str, method: str, path: str, nonce: str, data: bytes) -> str:
    prefix = "\n".join((role, method, path, nonce)).encode("utf-8")
    return hmac.new(key.encode("utf-8"), prefix + b"\n" + data, hashlib.sha256).hexdigest()


def check(presented: str, expected: str) -> bool:
    return hmac.compare_digest(presented.encode("utf-8"), expected.encode("ascii"))


def valid_nonce(nonce: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{32}", nonce))
