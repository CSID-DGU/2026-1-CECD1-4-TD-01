"""AI허브 심리상담 데이터에서 실제 한 회기의 시간과 주고받은 말 수를 센다(개수만, 원문은 옮기지 않는다. 무료).

실행: python -X utf8 -P -E tools/count_sessions.py
같은 사람이 이어서 말한 문단은 한 번으로 묶는다(tools/analyze_session_flow.py turns_of와 같은 규칙). 맞장구도 한 번으로 센다.
"""
import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT)]
import analyze_session_flow as a  # noqa: E402

n, real, sec, bad = [], [], [], 0
for f in (ROOT / "data" / "raw_counsel16").rglob("label_*.json"):
    try:
        d = json.loads(f.read_bytes().decode("utf-8-sig"))
    except ValueError:
        bad += 1
        continue
    c = [x for x in a.turns_of(d) if x["who"] == "C"]
    n.append(len(c))
    real.append(sum(len(x["text"].split()) >= 3 for x in c))
    sec.append(d["total_time"])
print(len(n), "회기, 읽지 못한 파일", bad)
for name, v in (("시간(분)", [x / 60 for x in sec]), ("상담사 말", n), ("세 어절 이상인 상담사 말", real)):
    q = st.quantiles(v, n=4)
    print(name, "중앙값", round(st.median(v), 1), "평균", round(st.mean(v), 1), "가운데 절반", round(q[0], 1), "~", round(q[2], 1))
