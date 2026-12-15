"""발표 때 나눠 줄 대화 기록 인쇄본(docs/판넬/대화기록_인쇄본.docx)을 만든다. 실제 AI 기록 그대로 옮긴다(데이터셋 원문 없음).

실행: python -P -E tools/make_panel_handout.py [회기ID]     (python-docx 필요, 요금 없음)
"""
import json
import sqlite3
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "판넬" / "대화기록_인쇄본.docx"
SID = sys.argv[1] if len(sys.argv) > 1 else "a0ffeffa682e"
FONT, BLUE, GRAY = "맑은 고딕", RGBColor(0x2F, 0x55, 0x97), RGBColor(0x55, 0x5F, 0x6B)

doc = Document()
s = doc.sections[0]
s.page_width, s.page_height = Mm(210), Mm(297)
s.left_margin = s.right_margin = Mm(17)
s.top_margin = s.bottom_margin = Mm(15)
st = doc.styles["Normal"]
st.font.name, st.font.size = FONT, Pt(10)
st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)
st.paragraph_format.space_after = Pt(3)
st.paragraph_format.line_spacing = 1.1


def para(t, size=10, bold=False, color=None, before=0, after=3, cell=None):
    p = cell.paragraphs[0] if cell is not None else doc.add_paragraph()
    r = p.add_run(t)
    r.bold, r.font.size = bold, Pt(size)
    if color is not None:
        r.font.color.rgb = color
    p.paragraph_format.line_spacing = Pt(round(size * 1.36, 1))
    p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(before), Pt(after)
    return p


def shade(cell, color):
    e = OxmlElement("w:shd")
    for k, v in (("val", "clear"), ("color", "auto"), ("fill", color)):
        e.set(qn("w:" + k), v)
    cell._tc.get_or_add_tcPr().append(e)


def table(widths, head):
    t = doc.add_table(1, len(widths))
    t.style, t.alignment, t.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
    for c, w, h in zip(t.rows[0].cells, widths, head):
        c.width = w
        shade(c, "E9EEF6")
        para(h, 9.5, True, after=0, cell=c)
    t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    return t


def row(t, widths, vals, fill=None):
    r = t.add_row()
    r._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    for c, w, v in zip(r.cells, widths, vals):
        c.width = w
        txt, bold, color, size = v if isinstance(v, tuple) else (v, False, None, 9.5)
        para(txt, size, bold, color, after=0, cell=c)
        if fill:
            shade(c, fill)


# ── 1. 실제 AI 회기 ──
con = sqlite3.connect(f"file:{(ROOT / 'data' / 'demo_cloud.sqlite3').as_posix()}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
se = con.execute("select * from sessions where session_id=?", (SID,)).fetchone()
rows = con.execute("select * from turns where session_id=? order by idx", (SID,)).fetchall()
det = {t["idx"]: t for t in json.loads([r for r in rows if r["speaker"] == "client"][-1]["state_json"])["turns"]}
card = json.loads((ROOT / "personas" / f"{se['persona_id']}.json").read_text(encoding="utf-8"))
para("AI 내담자 연습기: 실제 대화 기록", 16, True, BLUE, after=2)
para("팀 TD · 2026학년도 2학기 S.M.A.R.T. 토너먼트", 10, color=GRAY, after=8)
para("1. 한 회기 전체 기록", 13, True, after=2)
para(f"내담자: {card['profile']['alias']}({card['profile']['age']}세, {card['profile']['job']}) · 찾아온 이유: {card['chief_complaint']}", after=1)
para(f"내담자 말은 모두 AI({se['llm_model']})가 썼고, 저항값과 까닭은 규칙({se['rules_ver']})이 정했습니다. 고치거나 골라내지 않은 기록입니다. "
     "상담사 말은 팀이 동작을 점검하려고 넣은 것으로, 전문 상담사가 한 말이 아닙니다. 17번은 허락 없이 조언한 예입니다.", 9, color=GRAY, after=2)
para("저항값은 0(마음을 엶)~100(마음을 닫음)입니다. 15번은 규칙이 조언으로 잘못 본 것으로 보이는 예입니다.", 9, color=GRAY, after=5)
W = [Mm(9), Mm(17), Mm(96), Mm(54)]
t = table(W, ["", "", "말", "저항값과 까닭"])
for r in rows:
    if r["speaker"] == "counselor":
        a, b = 100 - r["gauge_before"], 100 - r["gauge_after"]
        why = " · ".join(w for g in det.get(r["idx"], {}).get("gauge_detail", []) if g.get("applied") for w in g["why"])
        mark = "▼" if b < a else "▲" if b > a else "="
        col = RGBColor(0x1F, 0x66, 0x50) if b < a else RGBColor(0xB0, 0x2A, 0x20) if b > a else GRAY
        row(t, W, [(str(r["idx"]), False, GRAY, 8.5), ("상담사", True, BLUE, 9.5), (r["text"], False, BLUE, 9.5),
                   (f"{a} → {b} {mark}" + (f"\n{why}" if why else ""), False, col, 8.5)])
    else:
        row(t, W, [(str(r["idx"]), False, GRAY, 8.5), "내담자", r["text"], ""], "F6F7F9")
rep = json.loads(con.execute("select report_json from reports where session_id=?", (SID,)).fetchone()[0])
para("회기 뒤 내담자 소감(AI)", 10.5, True, before=8, after=1)
para("“" + rep["client_feedback"]["text"] + "”", 10)

# ── 2. 순정 Sonnet과 나란히 ──
doc.add_page_break()
para("2. 순정 Claude Sonnet과 나란히 보기", 13, True, after=2)
para("같은 Claude Sonnet에 같은 상담자 말을 차례로 넣었습니다(2026-11-21). 순정은 이름·나이·직업·가족·찾아온 이유·상태만 알려 주었고, "
     "우리는 인물 카드·말투 규칙·턴별 계획·검사를 거쳤습니다. 대본 앞부분을 그대로 옮겼습니다.", 9, color=GRAY, after=5)
A = json.loads((ROOT / "data" / "fidelity_1121_plain.json").read_text(encoding="utf-8"))
B = json.loads((ROOT / "data" / "fidelity_1121_ours3.json").read_text(encoding="utf-8"))
W = [Mm(34), Mm(88), Mm(54)]
for cid, script, n, title in (("P2", "explore", 4, "우울 · 과묵형 내담자"), ("P3", "empathic", 3, "불안 · 장황형 내담자")):
    a, b = ([x for x in D if x["card"] == cid and x["script"] == script][0]["rows"][:n] for D in (A, B))
    if cid == "P3":
        doc.add_page_break()
    para(title, 11, True, before=6, after=2)
    t = table(W, ["상담사 말", "순정 Claude Sonnet", "우리 AI 내담자"])
    for x, y in zip(a, b):
        tx = "\n".join(q for q in x["text"].split("\n") if q.strip())
        row(t, W, [(x["counselor"], True, BLUE, 9.5), (f"{tx}\n({len(x['text'].split())}어절)", False, None, 9),
                   (f"{y['text']}\n({len(y['text'].split())}어절)", False, None, 9.5)])
doc.save(str(OUT))
print("저장", OUT)
