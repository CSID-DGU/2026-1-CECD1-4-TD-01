"""실제 연습 한 회기에 든 API 요금을 기록에서 더한다(API를 부르지 않는다).

실행: python -X utf8 -P -E tools/session_cost.py
회기 = 캐시를 새로 쓴 연습 호출부터 소감 호출까지. 대화 호출이 15번 못 되는 짧은 회기는 뺀다.
"""
import json
from pathlib import Path

KRW = 1400
rows = []
for ln in (Path(__file__).resolve().parents[1] / "data" / "cloud_usage.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
    try:
        rows.append(json.loads(ln))
    except ValueError:
        pass
out, cur = [], []
for r in rows:
    if r["purpose"] not in ("practice", "summary", "reflection"):
        continue
    if r["purpose"] == "practice" and r["cache_write"]:
        cur = []
    cur.append(r)
    if r["purpose"] == "reflection":
        out.append(cur)
        cur = []
tot = []
for c in out:
    n = sum(r["purpose"] == "practice" for r in c)
    if n >= 15:
        tot.append(sum(r["usd"] for r in c))
        print(c[0]["t"], "~", c[-1]["t"], "대화 호출", n, f"{tot[-1]:.4f}달러", f"{tot[-1] * KRW:.0f}원")
if tot:
    a = sum(tot) / len(tot)
    print(len(tot), "회기 평균", f"{a:.4f}달러", f"{a * KRW:.0f}원")

# 길게 할 때의 어림. 대화 호출은 최근 대화만 보내 값이 거의 일정하고, 요약(6번마다)은 앞 대화 전체를 다시 읽어 점점 비싸진다
def estimate(turns, call, tok):
    """turns번 주고받기. call = 대화 호출 한 번 값, tok = 요약할 때 한 번 주고받은 말의 토큰 수"""
    s = 0.011 + turns * 1.11 * call + 0.0025          # 첫 호출(캐시 쓰기), 다시 쓰기 포함 1.11번, 소감
    for k in range(6, turns + 1, 6):
        s += (k - 4) * tok * 2e-6 + 220 * 1e-5
    return s


for t in (18, 40, 100, 130):
    lo, hi = estimate(t, .0041, 88), estimate(t, .0046, 139)   # 대본 말 길이(상담사 9어절) / 실제 상담 말 길이(22어절)
    print(f"{t}번 어림 {lo:.2f}~{hi:.2f}달러, {lo * KRW:.0f}~{hi * KRW:.0f}원")
