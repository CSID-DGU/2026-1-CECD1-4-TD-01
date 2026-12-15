"""공유 크레딧 장부(11/26 사용자 요청: "사용할 때마다 대략적인 남은 량을 확인 가능하게, 무료로").

같은 API 키를 여러 PC가 나눠 쓸 때 남은 크레딧을 함께 어림한다.
- Anthropic은 일반 API 키로 잔액을 알려 주지 않는다. 그래서
  남은 크레딧 ≈ 마지막으로 Console에서 확인한 잔액(기준) − 그 시각 뒤에 모든 PC가 쓴 금액.
- 장부는 깃허브 비밀 gist 하나다(무료). 각 PC는 자기 칸(무작위 PC 번호)만 고쳐 쓴다.
  두 PC가 동시에 쓰면 한쪽 값이 잠깐 빠질 수 있지만, 각 칸은 '기준 시각 뒤 그 PC의 합계'라서 다음 보고 때 맞춰진다.
- 보내는 것: 금액, 무작위 PC 번호, 시각. 대화·이름·가명 ID·API 키는 보내지 않는다.
- 어림값이다. 요금은 이 앱이 토큰 수로 계산한 값이고, 이 앱 밖에서 같은 키로 쓴 돈은 빠진다. 정확한 값은 Console에서 본다.

설정: 폴더의 장부.json {"gist": "<gist id>", "token": "<깃허브 토큰>"}. tools/credit_ledger.py가 만든다.
공유 zip에는 tools/make_share.py --with-key일 때만 들어간다(.gitignore·일반 zip에서는 뺀다).
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from pathlib import Path

from . import cloud_llm

log = logging.getLogger("lab")
ROOT = Path(__file__).resolve().parents[1]
CONF_FILE = ROOT / "장부.json"
PC_FILE = ROOT / "data" / "pc_id.txt"
GIST_FILE = "hearsal_ledger.json"
API = "https://api.github.com/gists"
MIN_GAP = 60.0          # 초. 이보다 자주 장부를 고치지 않는다
LOW_USD = 1.0           # 이보다 적게 남으면 화면에 경고
TIMEOUT = 10.0
_lock = threading.Lock()
_state: dict = {"doc": None, "checked": 0.0, "pushed": 0.0, "error": ""}


def conf() -> dict | None:
    try:
        c = json.loads(CONF_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return c if c.get("gist") and c.get("token") else None


def enabled() -> bool:
    return conf() is not None


def pc_id() -> str:
    try:
        v = PC_FILE.read_text(encoding="utf-8").strip()
        if v:
            return v
    except OSError:
        pass
    v = "pc-" + uuid.uuid4().hex[:10]
    try:
        PC_FILE.parent.mkdir(parents=True, exist_ok=True)
        PC_FILE.write_text(v, encoding="utf-8")
    except OSError:
        pass
    return v


def headers(token: str) -> dict:
    return {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "hearsal-ledger"}


def fetch(c: dict, client=None) -> dict:
    import httpx
    r = (client or httpx).get(f"{API}/{c['gist']}", headers=headers(c["token"]), timeout=TIMEOUT)
    r.raise_for_status()
    f = (r.json().get("files") or {}).get(GIST_FILE)
    if not f:
        raise ValueError("장부 파일이 gist에 없습니다")
    return json.loads(f.get("content") or "{}")


def save(c: dict, doc: dict, client=None) -> None:
    import httpx
    body = {"files": {GIST_FILE: {"content": json.dumps(doc, ensure_ascii=False, indent=1)}}}
    r = (client or httpx).patch(f"{API}/{c['gist']}", headers=headers(c["token"]), json=body, timeout=TIMEOUT)
    r.raise_for_status()


def spent_since(ts: float) -> float:
    """이 PC가 ts(초) 뒤에 쓴 금액. 호출 기록의 ts를 본다. ts가 없는 옛 기록(11/26 저녁 전)은 기준 전으로 본다."""
    total = 0.0
    try:
        with cloud_llm.USAGE_LOG.open("rb") as f:
            for raw in f:
                try:
                    row = json.loads(raw)
                except ValueError:
                    continue
                if float(row.get("ts") or 0) >= ts:
                    total += float(row.get("usd") or 0)
    except OSError:
        pass
    return round(total, 6)


def remaining(doc: dict | None) -> float | None:
    if not doc or doc.get("base_usd") is None:
        return None
    base_ts = float(doc.get("base_ts") or 0)
    used = sum(float(p.get("spent") or 0) for p in (doc.get("pcs") or {}).values()
               if float(p.get("base_ts") or 0) == base_ts)
    return round(float(doc["base_usd"]) - used, 2)


def status() -> dict:
    doc = _state["doc"]
    rem = remaining(doc)
    return {"enabled": enabled(), "remaining": rem, "low": rem is not None and rem < LOW_USD,
            "base_usd": (doc or {}).get("base_usd"), "base_at": (doc or {}).get("base_at", ""),
            "pcs": len((doc or {}).get("pcs") or {}), "error": _state["error"],
            "checked": time.strftime("%H:%M", time.localtime(_state["checked"])) if _state["checked"] else ""}


def report(force: bool = False, client=None) -> dict:
    """이 PC의 사용액을 장부에 반영하고 장부를 새로 읽는다. 실패해도 앱은 그대로 돈다(마지막 값과 오류만 남김)."""
    c = conf()
    if not c:
        return status()
    with _lock:
        now = time.time()
        if not force and now - _state["checked"] < MIN_GAP:
            return status()
        _state["checked"] = now
        try:
            doc = fetch(c, client)
            base_ts = float(doc.get("base_ts") or 0)
            mine = round(spent_since(base_ts), 6)
            me = (doc.setdefault("pcs", {})).get(pc_id()) or {}
            if me.get("spent") != mine or float(me.get("base_ts") or -1) != base_ts:
                doc["pcs"][pc_id()] = {"spent": mine, "base_ts": base_ts, "at": time.strftime("%Y-%m-%d %H:%M")}
                save(c, doc, client)
                _state["pushed"] = now
            _state.update(doc=doc, error="")
        except Exception as e:      # noqa: BLE001  장부는 보조 기능이다. 연결이 안 돼도 상담은 이어 간다
            _state["error"] = f"장부를 읽지 못했습니다({type(e).__name__})"
            log.warning("크레딧 장부 실패: %s", str(e)[:200])
    return status()


def keep_reporting(gap: float = MIN_GAP) -> None:
    """서버가 켜져 있는 동안 1분마다 보고한다. 바뀐 게 없으면 읽기만 한다(깃허브 무료 한도: 시간당 5000번)."""
    while True:
        time.sleep(gap)
        report()


def set_base(usd: float, client=None) -> dict:
    """Console에서 확인한 잔액을 새 기준으로 넣는다(충전·확인할 때마다). 그 시각 뒤의 사용액부터 다시 뺀다."""
    c = conf()
    if not c:
        raise RuntimeError("장부.json이 없습니다. tools/credit_ledger.py setup 을 먼저 하세요")
    doc = fetch(c, client)
    now = time.time()
    doc.update(base_usd=round(float(usd), 2), base_ts=now, base_at=time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), pcs={})
    save(c, doc, client)
    _state.update(doc=doc, checked=now, error="")
    return status()


def text(st: dict | None = None) -> str:
    st = st or status()
    if not st["enabled"]:
        return ""
    if st["remaining"] is None:
        return "남은 크레딧: 아직 모릅니다" + (f" ({st['error']})" if st["error"] else "")
    s = f"남은 크레딧 약 ${st['remaining']:.2f}"
    if st["low"]:
        s += " — 거의 다 썼습니다. 충전이 필요합니다"
    return s
