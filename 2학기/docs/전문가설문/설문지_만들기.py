"""히어설 전문가 설문지(문항 10개, A4 한 장) Word 파일을 만든다. 실행: python 설문지_만들기.py"""
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

OUT = Path(__file__).resolve().parent / "히어설_전문가_의견조사_설문지.docx"
FONT = "맑은 고딕"
ITEMS = [
    "1. 상담 수련생에게 이런 연습 도구가 필요하다.",
    "2. 미리 읽는 신청서가 상담 준비에 도움이 되었다.",
    "3. 내담자의 말투, 성격, 사연이 자연스럽고 일관되었다.",
    "4. 시작부터 마무리까지 실제 상담처럼 진행되었다.",
    "5. 저항값이 오르내린 것이 내 판단과 맞았다.",
    "6. 힌트가 답을 주지 않고도 막힐 때 도움이 되었다.",
    "7. 리포트가 잘한 순간과 놓친 순간을 타당하게 짚었다.",
    "8. 놓친 순간을 다시 해 보며 상담 기술을 익힐 수 있다.",
    "9. 상담 교육에 쓰거나 수련생에게 추천하고 싶다.",
]
HEAD = ["문항"] + [x.replace("/", chr(10)) for x in ("1/전혀/아니다", "2/아니다", "3/보통", "4/그렇다", "5/매우/그렇다", "모름")]
WIDTHS = [Mm(100)] + [Mm(12.4)] * 5 + [Mm(12)]

doc = Document()
s = doc.sections[0]
s.page_width, s.page_height = Mm(210), Mm(297)
s.left_margin = s.right_margin = Mm(18)
s.top_margin = s.bottom_margin = Mm(16)
st = doc.styles["Normal"]
st.font.name, st.font.size = FONT, Pt(11)
st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)
st.paragraph_format.space_after = Pt(6)
st.paragraph_format.line_spacing = 1.0


def para(text, bold=False, size=None, before=0, after=None, align=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = bold
    if size:
        r.font.size = Pt(size)
    p.paragraph_format.space_before = Pt(before)
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    if align:
        p.alignment = align
    return p


def fill(cell, text, center=True, bold=False, size=11):
    p = cell.paragraphs[0]
    if center:      # 좁은 칸에서 글자가 줄바꿈되지 않게 칸 안쪽 여백을 줄인다
        mar = OxmlElement("w:tcMar")
        for side in ("left", "right"):
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:w"), "20")
            e.set(qn("w:type"), "dxa")
            mar.append(e)
        cell._tc.get_or_add_tcPr().append(mar)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for i, line in enumerate(text.split("\n")):
        r = p.add_run(line)
        r.bold, r.font.size = bold, Pt(size)
        if i < text.count("\n"):
            r.add_break()
    cell.vertical_alignment = 1


def table(rows, cols, widths):
    t = doc.add_table(rows, cols)
    t.style, t.alignment, t.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
    for row in t.rows:
        trpr = row._tr.get_or_add_trPr()
        trpr.append(OxmlElement("w:cantSplit"))
        for c, w in zip(row.cells, widths):
            c.width = w
    return t


title = para("히어설(Hearsal) 전문가 의견 조사", bold=True, size=18, after=8, align=WD_ALIGN_PARAGRAPH.CENTER)
para("동국대학교 종합설계 팀 TD가 만든 AI 내담자 상담 연습 서비스 히어설에 대해 상담 전문가의 의견을 듣습니다. 문항은 10개이고 약 3분 걸립니다.", after=4)
para("이름과 연락처는 받지 않으며, 답은 서비스 개선과 결과 보고에만 씁니다. 체험 중 나눈 대화는 이 서버에 저장되고, 내담자의 말을 만들기 위해 외부 AI 서비스(Anthropic Claude)로 전송되니 개인 정보는 입력하지 말아 주세요. 공개 전인 연구이니 화면과 설문의 내용을 외부에 알리지 말아 주세요.", after=4)
para("☐ 위 내용을 읽었고 참여, 대화 내용의 외부 AI 전송, 비밀 유지에 동의합니다.", after=4)

para("응답자 정보", bold=True, before=8, after=3)
para("☐ 상담사   ☐ 수퍼바이저   ☐ 교수·강사   ☐ 대학원생·수련생   ☐ 심리상담 관련 전공자", after=2)
para("☐ 기타 (              )        상담 경력 (          )년", after=4)

para("1~9. 해당하는 칸에 표시해 주세요.", bold=True, before=8, after=4)
t = table(len(ITEMS) + 1, 7, WIDTHS)
for c, h in zip(t.rows[0].cells, HEAD):
    fill(c, h, bold=True, size=9 if h != "문항" else 11)
for row, item in zip(t.rows[1:], ITEMS):
    row.height, row.height_rule = Mm(11), WD_ROW_HEIGHT_RULE.AT_LEAST
    fill(row.cells[0], item, center=False)
    for c in row.cells[1:]:
        fill(c, "☐", size=13)

para("10. 내담자나 상담이 실제와 달라 어색했던 장면, 꼭 고칠 점을 적어 주세요.", bold=True, before=12, after=4)
b = table(1, 1, [Mm(174)])
b.rows[0].height, b.rows[0].height_rule = Mm(24), WD_ROW_HEIGHT_RULE.AT_LEAST
para("답해 주셔서 고맙습니다.", before=8, after=0, align=WD_ALIGN_PARAGRAPH.CENTER)

doc.core_properties.title = "히어설 전문가 의견 조사"
doc.core_properties.author = "팀 TD"
doc.save(OUT)
print(OUT)
