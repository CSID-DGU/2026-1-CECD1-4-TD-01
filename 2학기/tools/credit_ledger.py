"""공유 크레딧 장부 만들기·고치기(무료, 깃허브 비밀 gist 하나).

  처음 한 번:  python tools/credit_ledger.py setup 5.40
      깃허브 토큰(gist 권한만)을 붙여 넣으라고 묻는다. 화면에 보이지 않고, 폴더의 장부.json에만 적힌다.
      비밀 gist를 새로 만들고 기준 잔액을 5.40달러로 넣는다.
  충전·확인했을 때:  python tools/credit_ledger.py set 12.30
      Console에서 본 잔액을 새 기준으로 넣는다. 그 시각 뒤에 쓴 돈부터 다시 뺀다.
  보기:  python tools/credit_ledger.py show

공유 zip(make_share.py --with-key)에 장부.json이 같이 들어가서, 받은 PC도 같은 장부에 쓴다.
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab import credit  # noqa: E402


def setup(usd: float) -> None:
    import httpx
    if credit.CONF_FILE.exists():
        print(f"이미 {credit.CONF_FILE.name}이 있습니다. 새로 만들려면 그 파일을 먼저 지우세요.")
        raise SystemExit(1)
    token = getpass.getpass("깃허브 토큰을 붙여 넣고 Enter (화면에 안 보입니다): ").strip()
    if not token:
        raise SystemExit("토큰이 비었습니다.")
    now = time.time()
    doc = {"base_usd": round(usd, 2), "base_ts": now, "base_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), "pcs": {}}
    body = {"description": "hearsal credit ledger", "public": False,
            "files": {credit.GIST_FILE: {"content": json.dumps(doc, ensure_ascii=False, indent=1)}}}
    r = httpx.post(credit.API, headers=credit.headers(token), json=body, timeout=credit.TIMEOUT)
    if r.status_code in (401, 403):
        raise SystemExit("깃허브가 토큰을 받지 않았습니다. 토큰을 다시 만들고 gist 권한에 체크했는지 보세요.")
    r.raise_for_status()
    gid = r.json()["id"]
    credit.CONF_FILE.write_text(json.dumps({"gist": gid, "token": token}), encoding="utf-8")
    print(f"장부를 만들었습니다(비밀 gist). 기준 잔액 ${usd:.2f}. 설정은 {credit.CONF_FILE.name}에 적었습니다.")
    show()


def show() -> None:
    st = credit.report(force=True)
    print(credit.text(st) or "장부가 없습니다(장부.json 없음).")
    if st.get("base_at"):
        print(f"  기준: ${st['base_usd']} ({st['base_at']}), 장부에 쓴 PC {st['pcs']}대")
    for pc, v in sorted(((credit._state["doc"] or {}).get("pcs") or {}).items()):
        print(f"  {pc}: ${float(v.get('spent') or 0):.4f} (마지막 보고 {v.get('at', '')})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("setup", help="장부를 처음 만든다"); s.add_argument("usd", type=float, help="지금 Console 잔액(달러)")
    s = sp.add_parser("set", help="충전·확인한 잔액을 새 기준으로"); s.add_argument("usd", type=float)
    sp.add_parser("show", help="장부 보기")
    a = ap.parse_args()
    if a.cmd == "setup":
        setup(a.usd)
    elif a.cmd == "set":
        st = credit.set_base(a.usd)
        print(f"기준 잔액을 ${st['base_usd']}로 바꿨습니다({st['base_at']}). 이제부터 쓴 돈을 다시 뺍니다.")
    else:
        show()


if __name__ == "__main__":
    main()
