from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / ".codex-docs" / "assets"
OUTPUT = ROOT / "종설_wkfy" / "온맘_통합_프로젝트_소개서_2026-08-02.docx"

BLUE = "2E74B5"
DEEP_BLUE = "163A5F"
SKY = "EAF3FA"
NAVY = "17324D"
TEAL = "1A7F78"
GREEN = "2E7D5B"
AMBER = "B97816"
RED = "B33A3A"
INK = "273746"
MID = "607080"
LIGHT = "F2F4F7"
LINE = "D8DEE6"
WHITE = "FFFFFF"

PAGE_W = Inches(8.5)
PAGE_H = Inches(11)
MARGIN = Inches(1)
CONTENT_W_DXA = 9360


def hex_rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value)


def set_cell_shading(cell, color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), color)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for edge, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def prevent_row_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def set_table_geometry(table, widths: Sequence[int]) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    for tag in ("w:tblW", "w:tblInd", "w:tblLayout"):
        existing = tbl_pr.find(qn(tag))
        if existing is not None:
            tbl_pr.remove(existing)
    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), str(sum(widths)))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_w)
    tbl_ind = OxmlElement("w:tblInd")
    tbl_ind.set(qn("w:w"), "120")
    tbl_ind.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_ind)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)

    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        grid_col = OxmlElement("w:gridCol")
        grid_col.set(qn("w:w"), str(width))
        grid.append(grid_col)
    for row in table.rows:
        prevent_row_split(row)
        for idx, cell in enumerate(row.cells):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths[min(idx, len(widths) - 1)]))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def set_repeat_header(row) -> None:
    set_repeat_table_header(row)


def add_field_page_number(paragraph) -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for node in (begin, instruction, separate, text, end):
        run._r.append(node)


def set_font(run, size: float | None = None, bold: bool | None = None, color: str | None = None, name="Calibri") -> None:
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = hex_rgb(color)


def style_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = PAGE_W
    section.page_height = PAGE_H
    section.top_margin = MARGIN
    section.bottom_margin = MARGIN
    section.left_margin = MARGIN
    section.right_margin = MARGIN
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)
    section.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = hex_rgb(INK)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    for style_name, size, color, before, after in (
        ("Title", 27, DEEP_BLUE, 0, 12),
        ("Subtitle", 13, MID, 0, 10),
        ("Heading 1", 16, BLUE, 16, 8),
        ("Heading 2", 13, BLUE, 12, 6),
        ("Heading 3", 12, "1F4D78", 8, 4),
    ):
        style = doc.styles[style_name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
        style.font.size = Pt(size)
        style.font.color.rgb = hex_rgb(color)
        style.font.bold = style_name != "Subtitle"
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    for style_name in ("List Bullet", "List Number"):
        style = doc.styles[style_name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
        style.font.size = Pt(10.5)
        style.paragraph_format.left_indent = Inches(0.5)
        style.paragraph_format.first_line_indent = Inches(-0.25)
        style.paragraph_format.space_after = Pt(5)
        style.paragraph_format.line_spacing = 1.10

    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run("ONMOM  |  통합 프로젝트 소개서")
    set_font(r, 8.5, True, MID)
    p_pr = p._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "3")
    bottom.set(qn("w:color"), LINE)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)

    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    fp.paragraph_format.space_before = Pt(0)
    rr = fp.add_run("개발 현황 설명용 · 의료기기 아님   |   ")
    set_font(rr, 8, False, MID)
    add_field_page_number(fp)


def p(doc: Document, text: str = "", *, style=None, bold_lead: str | None = None, color: str | None = None, align=None):
    para = doc.add_paragraph(style=style)
    if align is not None:
        para.alignment = align
    if bold_lead and text.startswith(bold_lead):
        first = para.add_run(bold_lead)
        set_font(first, bold=True, color=color)
        rest = para.add_run(text[len(bold_lead):])
        set_font(rest, color=color)
    else:
        run = para.add_run(text)
        set_font(run, color=color)
    return para


def bullet(doc: Document, text: str, level: int = 0):
    para = p(doc, text, style="List Bullet")
    if level:
        para.paragraph_format.left_indent = Inches(0.5 + 0.25 * level)
    return para


def new_number_id(doc: Document) -> int:
    numbering = doc.part.numbering_part.element
    abstract_ids = [int(x.get(qn("w:abstractNumId"))) for x in numbering.findall(qn("w:abstractNum"))]
    num_ids = [int(x.get(qn("w:numId"))) for x in numbering.findall(qn("w:num"))]
    abstract_id = max(abstract_ids, default=-1) + 1
    num_id = max(num_ids, default=0) + 1

    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    nsid = OxmlElement("w:nsid")
    nsid.set(qn("w:val"), f"{0xA1000000 + abstract_id:08X}")
    abstract.append(nsid)
    multi = OxmlElement("w:multiLevelType")
    multi.set(qn("w:val"), "singleLevel")
    abstract.append(multi)
    lvl = OxmlElement("w:lvl")
    lvl.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:start")
    start.set(qn("w:val"), "1")
    num_fmt = OxmlElement("w:numFmt")
    num_fmt.set(qn("w:val"), "decimal")
    lvl_text = OxmlElement("w:lvlText")
    lvl_text.set(qn("w:val"), "%1.")
    lvl_jc = OxmlElement("w:lvlJc")
    lvl_jc.set(qn("w:val"), "left")
    p_pr = OxmlElement("w:pPr")
    tabs = OxmlElement("w:tabs")
    tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "num")
    tab.set(qn("w:pos"), "720")
    tabs.append(tab)
    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), "720")
    ind.set(qn("w:hanging"), "360")
    p_pr.extend((tabs, ind))
    lvl.extend((start, num_fmt, lvl_text, lvl_jc, p_pr))
    abstract.append(lvl)
    first_num = numbering.find(qn("w:num"))
    if first_num is None:
        numbering.append(abstract)
    else:
        numbering.insert(numbering.index(first_num), abstract)

    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    abstract_ref = OxmlElement("w:abstractNumId")
    abstract_ref.set(qn("w:val"), str(abstract_id))
    num.append(abstract_ref)
    lvl_override = OxmlElement("w:lvlOverride")
    lvl_override.set(qn("w:ilvl"), "0")
    start_override = OxmlElement("w:startOverride")
    start_override.set(qn("w:val"), "1")
    lvl_override.append(start_override)
    num.append(lvl_override)
    numbering.append(num)
    return num_id


def numbered(doc: Document, text: str):
    previous_num_id = None
    if doc.paragraphs:
        previous_num = doc.paragraphs[-1]._p.find("./w:pPr/w:numPr/w:numId", namespaces={"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"})
        if previous_num is not None:
            previous_num_id = int(previous_num.get(qn("w:val")))
    num_id = previous_num_id if previous_num_id is not None else new_number_id(doc)
    para = doc.add_paragraph()
    para.paragraph_format.space_after = Pt(5)
    para.paragraph_format.line_spacing = 1.10
    p_pr = para._p.get_or_add_pPr()
    num_pr = OxmlElement("w:numPr")
    ilvl = OxmlElement("w:ilvl")
    ilvl.set(qn("w:val"), "0")
    num = OxmlElement("w:numId")
    num.set(qn("w:val"), str(num_id))
    num_pr.extend((ilvl, num))
    p_pr.append(num_pr)
    run = para.add_run(text)
    set_font(run)
    return para


def add_page_break(doc: Document) -> None:
    p(doc).add_run().add_break(WD_BREAK.PAGE)


def add_callout(doc: Document, title: str, body: str, color=SKY, accent=BLUE) -> None:
    table = doc.add_table(rows=1, cols=1)
    set_table_geometry(table, [CONTENT_W_DXA])
    set_repeat_header(table.rows[0])
    cell = table.cell(0, 0)
    set_cell_shading(cell, color)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    para = cell.paragraphs[0]
    para.paragraph_format.space_after = Pt(3)
    r = para.add_run(title)
    set_font(r, 11, True, accent)
    para2 = cell.add_paragraph()
    para2.paragraph_format.space_after = Pt(0)
    r2 = para2.add_run(body)
    set_font(r2, 9.8, False, INK)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def add_table(doc: Document, headers: Sequence[str], rows: Iterable[Sequence[str]], widths: Sequence[int], header_color=LIGHT):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    set_table_geometry(table, widths)
    hdr = table.rows[0]
    set_repeat_header(hdr)
    for i, value in enumerate(headers):
        set_cell_shading(hdr.cells[i], header_color)
        para = hdr.cells[i].paragraphs[0]
        para.paragraph_format.space_after = Pt(0)
        r = para.add_run(value)
        set_font(r, 9.3, True, NAVY)
    for row_data in rows:
        row = table.add_row()
        prevent_row_split(row)
        for i, value in enumerate(row_data):
            para = row.cells[i].paragraphs[0]
            para.paragraph_format.space_after = Pt(0)
            r = para.add_run(str(value))
            set_font(r, 9.1, False, INK)
    return table


def add_picture(doc: Document, path: Path, width=Inches(6.5), alt_text="") -> None:
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.paragraph_format.space_after = Pt(5)
    run = para.add_run()
    inline = run.add_picture(str(path), width=width)
    doc_pr = inline._inline.docPr
    doc_pr.set("descr", alt_text)


def add_caption(doc: Document, text: str) -> None:
    para = p(doc, text, color=MID, align=WD_ALIGN_PARAGRAPH.CENTER)
    para.paragraph_format.space_after = Pt(8)
    for run in para.runs:
        set_font(run, 8.5, False, MID)


def make_font(size: int, bold=False):
    paths = [
        Path("C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
    ]
    for path in paths:
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def rounded(draw, box, fill, outline=None, radius=22, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def center_text(draw, box, text, font, fill, spacing=5):
    x1, y1, x2, y2 = box
    bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing, align="center")
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.multiline_text(((x1 + x2 - w) / 2, (y1 + y2 - h) / 2), text, font=font, fill=fill, spacing=spacing, align="center")


def arrow(draw, start, end, color="#607080", width=5):
    draw.line([start, end], fill=color, width=width)
    ex, ey = end
    sx, sy = start
    if abs(ex - sx) >= abs(ey - sy):
        direction = 1 if ex > sx else -1
        pts = [(ex, ey), (ex - direction * 14, ey - 9), (ex - direction * 14, ey + 9)]
    else:
        direction = 1 if ey > sy else -1
        pts = [(ex, ey), (ex - 9, ey - direction * 14), (ex + 9, ey - direction * 14)]
    draw.polygon(pts, fill=color)


def make_architecture(path: Path) -> None:
    im = Image.new("RGB", (1500, 850), "#FFFFFF")
    d = ImageDraw.Draw(im)
    title = make_font(32, True)
    head = make_font(25, True)
    body = make_font(20)
    small = make_font(17)
    d.text((55, 35), "온맘 전체 시스템 구조", font=title, fill="#17324D")
    d.text((55, 83), "모바일 데이터와 생활 환경을 Jetson의 맥락·대화 엔진이 연결하고, 실제 동작은 Home Assistant가 수행", font=small, fill="#607080")

    boxes = {
        "app": (55, 165, 385, 535),
        "context": (455, 140, 830, 365),
        "llm": (455, 430, 830, 655),
        "ha": (900, 165, 1245, 535),
        "guardian": (55, 635, 385, 790),
        "devices": (1305, 165, 1450, 535),
    }
    rounded(d, boxes["app"], "#EAF3FA", "#2E74B5")
    d.text((85, 195), "Android 앱", font=head, fill="#163A5F")
    d.multiline_text((85, 250), "상담·기억·건강\n수면 세션·피노타입\n보호자 알림·IoT 화면\n로컬 이미지/음성 분석", font=body, fill="#273746", spacing=18)

    rounded(d, boxes["context"], "#EEF7F5", "#1A7F78")
    d.text((485, 170), "Jetson Context / Action 서비스", font=head, fill="#145E59")
    d.multiline_text((485, 225), "파생 요약·원본 내보내기 수신\n개인 기준선·추세·정책·알림\nIoT 명령 및 Home Assistant 연결", font=body, fill="#273746", spacing=16)

    rounded(d, boxes["llm"], "#F2EFF9", "#6B55A3")
    d.text((485, 460), "Jetson 상담 Gateway", font=head, fill="#544180")
    d.multiline_text((485, 515), "Wake word · VAD · Whisper STT\nGemma 계열 LLM · 맥락 프롬프트\nTTS · 능동 대화 · 동의 기반 행동", font=body, fill="#273746", spacing=16)

    rounded(d, boxes["ha"], "#FFF6E8", "#B97816")
    d.text((930, 195), "Home Assistant", font=head, fill="#8D5B10")
    d.multiline_text((930, 250), "실제 기기 상태의 기준점\n조명·출입·수면 상태·날씨\n이벤트 자동화와 명령 실행", font=body, fill="#273746", spacing=18)

    rounded(d, boxes["guardian"], "#FDEEEE", "#B33A3A")
    d.text((85, 662), "보호자 모드", font=head, fill="#8D2F2F")
    d.multiline_text((85, 705), "위험 알림 수신 · 확인(ACK)\n중요 이벤트 이력", font=small, fill="#273746", spacing=10)

    rounded(d, boxes["devices"], "#F2F4F7", "#607080")
    center_text(d, boxes["devices"], "조명\nRFID·도어\n카메라\n외부 스피커", body, "#273746", 22)

    arrow(d, (385, 285), (455, 285))
    arrow(d, (642, 365), (642, 430))
    arrow(d, (830, 255), (900, 255))
    arrow(d, (900, 455), (830, 540))
    arrow(d, (1245, 350), (1305, 350))
    arrow(d, (455, 555), (385, 690))

    d.text((410, 247), "8765", font=small, fill="#607080")
    d.text((845, 217), "상태/행동", font=small, fill="#607080")
    d.text((847, 493), "날씨/센서", font=small, fill="#607080")
    d.text((401, 614), "위험 알림", font=small, fill="#607080")
    im.save(path, quality=95)


def make_sleep_flow(path: Path) -> None:
    im = Image.new("RGB", (1500, 690), "#FFFFFF")
    d = ImageDraw.Draw(im)
    title = make_font(32, True)
    head = make_font(20, True)
    body = make_font(17)
    tiny = make_font(15)
    d.text((55, 35), "수면 코치의 판단과 행동 흐름", font=title, fill="#17324D")
    steps = [
        ("1. 수면 세션", "Health Connect\n시작·종료 시각"),
        ("2. 개인 기준선", "최근 유효 21회\n자정 경계 원형 중앙값"),
        ("3. 이탈 판단", "MAD 기반 이상치\n분 단위 편차"),
        ("4. 상황 결합", "예상 취침창\n조명 ON·재실"),
        ("5. 능동 대화", "LLM 전용 프롬프트\n공감·질문·선택지"),
        ("6. 동의 후 실행", "조명 끄기\n백색소음·위험 알림"),
    ]
    x = 55
    w = 210
    gap = 28
    for idx, (h, b) in enumerate(steps):
        box = (x, 180, x + w, 405)
        fill = ["#EAF3FA", "#EEF7F5", "#FFF6E8", "#F2EFF9", "#EAF3FA", "#EEF7F5"][idx]
        outline = ["#2E74B5", "#1A7F78", "#B97816", "#6B55A3", "#2E74B5", "#1A7F78"][idx]
        rounded(d, box, fill, outline, radius=20, width=3)
        center_text(d, (x + 10, 200, x + w - 10, 260), h, head, "#17324D")
        center_text(d, (x + 10, 270, x + w - 10, 385), b, body, "#273746", 10)
        if idx < len(steps) - 1:
            arrow(d, (x + w, 292), (x + w + gap - 5, 292), width=4)
        x += w + gap

    rounded(d, (155, 485, 1345, 625), "#F8FAFC", "#D8DEE6", radius=18, width=2)
    d.text((190, 510), "행동 안전장치", font=head, fill="#17324D")
    d.multiline_text((190, 552), "• ‘꺼줘’ 같은 직접 요청 또는 명확한 동의가 있어야 실제 기기 명령 실행   • 허용된 행동만 실행   • 부정·거절 시 즉시 중단\n• 심각한 위험은 보호자 알림으로 전환   • 수면 권유는 의료 진단이 아닌 생활 지원", font=body, fill="#273746", spacing=11)
    d.text((1120, 642), "현재 개발 데이터 예: 69개 세션 · 평균 03:03 · 최근 편차 170분", font=tiny, fill="#607080")
    im.save(path, quality=95)


def make_voice_flow(path: Path) -> None:
    im = Image.new("RGB", (1500, 520), "#FFFFFF")
    d = ImageDraw.Draw(im)
    title = make_font(32, True)
    head = make_font(21, True)
    body = make_font(16)
    d.text((55, 35), "Jetson 로컬 음성 상담 파이프라인", font=title, fill="#17324D")
    labels = [
        ("마이크", "VAD로 발화 감지"),
        ("Wake word", "‘마음아’ 또는 활성 세션"),
        ("Whisper STT", "음성을 텍스트로 변환"),
        ("Gemma LLM", "기억·건강·환경 맥락 결합"),
        ("행동 판단", "허용 목록·동의 확인"),
        ("TTS/스피커", "외부 BT·USB 출력"),
    ]
    x = 55
    w = 210
    gap = 28
    for idx, (h, b) in enumerate(labels):
        box = (x, 165, x + w, 355)
        rounded(d, box, "#F6F8FB", "#2E74B5" if idx not in (3, 4) else "#1A7F78", radius=18, width=3)
        center_text(d, (x + 10, 185, x + w - 10, 245), h, head, "#17324D")
        center_text(d, (x + 15, 255, x + w - 15, 335), b, body, "#273746", 8)
        if idx < len(labels) - 1:
            arrow(d, (x + w, 260), (x + w + gap - 5, 260), width=4)
        x += w + gap
    d.text((55, 405), "대화가 없으면 모델을 쉬게 하여 메모리를 아끼고, 호출 또는 능동 이벤트가 있을 때 깨운다. 음성 종단 간 검증은 현재 통합 점검 중이다.", font=body, fill="#607080")
    im.save(path, quality=95)


def build() -> Path:
    ASSETS.mkdir(parents=True, exist_ok=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    architecture = ASSETS / "onmom_architecture.png"
    sleep_flow = ASSETS / "onmom_sleep_flow.png"
    voice_flow = ASSETS / "onmom_voice_flow.png"
    make_architecture(architecture)
    make_sleep_flow(sleep_flow)
    make_voice_flow(voice_flow)

    doc = Document()
    style_document(doc)

    # Cover — editorial_cover pattern
    for _ in range(3):
        p(doc)
    cover_label = p(doc, "ONMOM · EDGE AI CARE PLATFORM", color=TEAL, align=WD_ALIGN_PARAGRAPH.CENTER)
    cover_label.paragraph_format.space_after = Pt(22)
    for run in cover_label.runs:
        set_font(run, 10, True, TEAL)
    title = p(doc, "온맘(OnMom)\n통합 프로젝트 소개서", align=WD_ALIGN_PARAGRAPH.CENTER)
    title.paragraph_format.space_after = Pt(18)
    for run in title.runs:
        set_font(run, 29, True, DEEP_BLUE)
    subtitle = p(doc, "모바일 상담 앱 · Jetson 엣지 AI · Home Assistant · 생활 IoT를\n하나의 능동형 돌봄 흐름으로 연결하는 프로젝트", align=WD_ALIGN_PARAGRAPH.CENTER)
    subtitle.paragraph_format.space_after = Pt(30)
    for run in subtitle.runs:
        set_font(run, 13.5, False, MID)

    line = doc.add_table(rows=1, cols=1)
    set_table_geometry(line, [CONTENT_W_DXA])
    set_repeat_header(line.rows[0])
    line.cell(0, 0).height = Inches(0.06)
    set_cell_shading(line.cell(0, 0), BLUE)
    for para in line.cell(0, 0).paragraphs:
        para.paragraph_format.space_after = Pt(0)
    p(doc)
    add_table(
        doc,
        ["문서 성격", "작성 기준", "핵심 범위"],
        [["구현 현황 및 기술 구조 소개", "2026-08-02", "Android · Jetson · Home Assistant · IoT"]],
        [3000, 1800, 4560],
        header_color=SKY,
    )
    p(doc)
    note = p(doc, "이 문서는 저장소 코드, Jetson 배포 상태 및 통합 테스트 기록을 바탕으로 작성되었습니다. 구현 완료 항목과 실제 환경 검증이 남은 항목을 구분해 표시합니다.", align=WD_ALIGN_PARAGRAPH.CENTER, color=MID)
    note.paragraph_format.space_before = Pt(20)
    for run in note.runs:
        set_font(run, 9.5, False, MID)

    add_page_break(doc)
    doc.add_heading("한눈에 보는 온맘", level=1)
    p(doc, "온맘은 사용자의 말과 생활 데이터를 한곳에 모으는 단순 챗봇이 아니라, 개인 기기 안에서 상담 맥락을 만들고 Jetson이 주변 환경까지 이해하여 필요한 순간 먼저 말을 건네는 엣지 AI 돌봄 플랫폼입니다.")
    add_callout(doc, "핵심 가치", "대화·건강·생활 패턴·주거 환경을 연결하되, 원본 데이터 노출은 줄이고 실제 기기 동작에는 사용자 동의와 허용 목록을 적용합니다.")

    doc.add_heading("프로젝트가 해결하려는 문제", level=2)
    bullet(doc, "사용자가 힘들 때 매번 앱을 열고 먼저 질문해야 하는 수동형 상담 경험")
    bullet(doc, "수면·활동·정서·조명 같은 정보가 서로 분리되어 맥락 있는 지원이 어려운 문제")
    bullet(doc, "클라우드 전송 중심 서비스에서 발생하는 민감 데이터 노출과 네트워크 의존성")
    bullet(doc, "말로 제안하는 데 그치고 실제 생활 환경을 바꾸지 못하는 디지털 상담의 한계")

    doc.add_heading("온맘의 해법", level=2)
    add_table(
        doc,
        ["원칙", "구현 방식", "사용자에게 주는 가치"],
        [
            ["개인 맥락", "건강·피노타입·기억·최근 대화를 구조화", "평소와 다른 상태를 알아차리는 대화"],
            ["엣지 중심", "상담 LLM과 음성 파이프라인을 Jetson에서 실행", "지연과 외부 전송을 줄인 상시 사용"],
            ["환경 연결", "Home Assistant를 실제 기기 상태와 명령의 기준점으로 사용", "조명·날씨·출입·스피커까지 이어지는 도움"],
            ["안전한 행동", "허용된 행동, 동의 확인, 위험도별 보호자 알림", "사용자 통제권을 유지하는 능동성"],
        ],
        [1700, 3900, 3760],
    )

    add_page_break(doc)
    doc.add_heading("1. 전체 시스템 구조", level=1)
    add_picture(doc, architecture, alt_text="Android 앱, Jetson 컨텍스트 서비스와 상담 게이트웨이, Home Assistant 및 IoT 기기의 연결 구조")
    add_caption(doc, "그림 1. 온맘은 앱·Jetson·Home Assistant를 역할별로 분리하고 표준 API로 연결합니다.")
    p(doc, "Android 앱은 상담과 데이터 수집의 사용자 접점입니다. Jetson은 개인 맥락을 만들고 LLM 대화와 능동 이벤트를 처리합니다. Home Assistant는 실제 조명·출입·날씨·수면 상태의 기준점이자 기기 명령 실행자입니다.")
    add_table(
        doc,
        ["영역", "주요 책임", "대표 결과"],
        [
            ["Android 앱", "상담 UI, Health Connect, 피노타입, 기억, 보호자 알림", "대화·개인 요약·수면 세션·사용자 선택"],
            ["Jetson Context/Action", "데이터 수신, 기준선·추세, 알림, IoT 명령", "개인화 컨텍스트 카드·안전 행동"],
            ["Jetson 상담 Gateway", "음성 입출력, LLM, 능동 대화, 세션", "공감형 응답·행동 제안·TTS"],
            ["Home Assistant", "센서·기기 상태, 날씨, 자동화, 명령", "실제 조명 제어·생활 이벤트"],
            ["IoT·출력 장치", "조명, RFID/도어, 카메라, 외부 스피커", "환경 변화·관찰 요약·소리 출력"],
        ],
        [1900, 3900, 3560],
    )

    add_page_break(doc)
    doc.add_heading("2. 사용자가 경험하는 대표 흐름", level=1)
    doc.add_heading("음성 상담", level=2)
    numbered(doc, "사용자가 Jetson의 마이크를 향해 ‘마음아’라고 부릅니다.")
    numbered(doc, "VAD와 Wake word가 호출을 감지하고 Whisper가 발화를 텍스트로 바꿉니다.")
    numbered(doc, "LLM은 최근 대화, 중요 기억, 건강·생활 요약과 현재 환경을 함께 참고합니다.")
    numbered(doc, "응답은 TTS로 변환되어 선택된 외부 Bluetooth/USB 스피커로 출력됩니다.")

    doc.add_heading("수면 패턴 이탈 시 능동 지원", level=2)
    numbered(doc, "앱이 Health Connect의 수면 시작·종료 시각을 Jetson으로 보냅니다.")
    numbered(doc, "Jetson이 개인 평균 취침 시각과 최근 편차를 계산합니다.")
    numbered(doc, "예상 취침 시간대인데 침실 조명이 켜져 있고 사용자가 재실 중이면 능동 대화 후보가 됩니다.")
    numbered(doc, "LLM은 고정 문장을 재생하지 않고 전용 시스템 프롬프트로 공감, 질문, 선택지를 구성합니다.")
    numbered(doc, "사용자가 동의하면 Home Assistant 조명을 끄거나 외부 스피커로 백색소음을 재생합니다.")

    doc.add_heading("위험 상황과 보호자 연결", level=2)
    p(doc, "낙상 의심, 무단 출입 등 높은 위험 이벤트는 Jetson의 경보 API로 전달되고 보호자 역할의 앱에 중요도와 함께 표시됩니다. 보호자는 알림을 확인(ACK)할 수 있으며, 일반 건강 조언과 긴급 알림은 별도 흐름으로 관리됩니다.")

    doc.add_heading("아침 첫 만남", level=2)
    p(doc, "기상 이후 처음 만났을 때 Home Assistant의 날씨 엔티티를 읽어 현재 날씨와 생활 맥락을 반영한 인사를 생성할 수 있습니다. 단순 시각 기반 문구보다 실제 환경에 맞는 대화를 목표로 합니다.")

    add_page_break(doc)
    doc.add_heading("3. Android 앱", level=1)
    p(doc, "Android 앱은 사용자가 온맘을 설정하고 상담하며 자신의 생활 데이터를 확인하는 중심 화면입니다. 현재 개발 버전은 2.0.3이며, 앱 내부 상담과 Jetson 연동을 함께 지원하도록 구성되어 있습니다.")

    doc.add_heading("상담·기억·개인화", level=2)
    bullet(doc, "텍스트 상담 세션과 대화 기록을 관리하고, 사용자가 중요한 내용을 ‘중요 기억’으로 남길 수 있습니다.")
    bullet(doc, "중요 기억과 최근 대화를 RAG-lite 방식으로 찾아 프롬프트에 반영합니다.")
    bullet(doc, "프롬프트 개요와 설정 화면에서 상담 역할과 동작을 확인·조정할 수 있습니다.")
    bullet(doc, "기기 환경에 따라 로컬 Gemma/LiteRT-LM·MediaPipe 기반 실행 경로를 사용할 수 있습니다.")

    doc.add_heading("건강 데이터", level=2)
    p(doc, "Health Connect에서 걸음, 거리, 활동·총칼로리, 심박수, 안정 시 심박수, HRV, 호흡수, 체온, 혈압·혈당, 산소포화도, VO₂ max, 운동, 체성분, 영양·수분 및 수면 데이터를 읽을 수 있도록 권한과 데이터 모델이 구성되어 있습니다.")
    add_callout(doc, "수면 세션 전송", "수면을 하루 총량으로만 합치지 않고 SleepSessionRecord의 시작·종료 시각을 최대 5,000건까지 페이지 단위로 수집해 raw_sleep_sessions로 보냅니다. 0값·비현실적 구간은 품질 검증에서 제외합니다.", color="EEF7F5", accent=TEAL)

    doc.add_heading("피노타입·갤러리 분석", level=2)
    bullet(doc, "통화 기록, 앱 사용량, 일정 데이터를 개인 생활 패턴 요약으로 집계합니다.")
    bullet(doc, "갤러리 이미지는 기기 안에서 분석하여 특징·요약만 만들고 원본 이미지나 URI는 전송하지 않는 방향으로 설계했습니다.")
    bullet(doc, "음성 정서 분석은 로컬·Jetson 경로를 고려하고 있으며 최종 통합 일치 여부는 추가 검증 대상입니다.")

    add_page_break(doc)
    doc.add_heading("Android 앱의 역할·보안·동기화", level=1)
    doc.add_heading("사용자 모드와 보호자 모드", level=2)
    add_table(
        doc,
        ["모드", "주요 화면", "동작"],
        [
            ["사용자", "상담, 건강, 피노타입, 기억, 설정, IoT", "자신의 데이터 확인·동기화·상담·기기 요청"],
            ["보호자", "긴급 알림 목록, 중요도, 확인 상태", "Jetson 알림을 주기적으로 조회하고 확인(ACK)"],
        ],
        [1600, 3500, 4260],
    )
    p(doc, "보호자 서비스는 포그라운드 상태에서 약 15초 간격으로 새 알림을 확인합니다. 역할은 앱에 유지되며 개발자용 설정은 일반 사용자 흐름과 분리됩니다.")

    doc.add_heading("전송 정책", level=2)
    bullet(doc, "기본은 파생 요약 중심입니다. 원본 데이터 동기화는 명시적 수동·개발 경로로 분리합니다.")
    bullet(doc, "Jetson 접근 토큰은 Android Keystore의 AES-GCM으로 보호합니다.")
    bullet(doc, "개발 중 사설 LAN·Tailscale의 HTTP 연결을 허용하지만, 공개망 배포는 HTTPS가 전제입니다.")
    bullet(doc, "SYSTEM 범주의 SYNC_RAW_DATA 명령은 사용자 알림음을 울리지 않고 백그라운드 동기화를 요청하는 내부 제어 흐름입니다.")

    doc.add_heading("앱 권한이 필요한 이유", level=2)
    add_table(
        doc,
        ["권한군", "사용 목적", "보호 원칙"],
        [
            ["마이크", "음성 상담·정서 특징", "세션 목적에 한정"],
            ["Health Connect", "건강·운동·수면 패턴", "데이터 타입별 동의"],
            ["통화·앱 사용·일정", "생활 피노타입 요약", "원본 식별자보다 집계값 우선"],
            ["사진", "갤러리 기반 회상·분석", "원본 외부 전송 억제"],
            ["네트워크·알림", "Jetson 연동·보호자 경보", "사설망 토큰 인증"],
        ],
        [1700, 3300, 4360],
    )

    add_page_break(doc)
    doc.add_heading("4. Jetson 엣지 AI", level=1)
    add_picture(doc, voice_flow, alt_text="마이크부터 Wake word, Whisper, Gemma LLM, 행동 판단, TTS와 외부 스피커까지 이어지는 음성 파이프라인")
    add_caption(doc, "그림 2. 음성 상담은 Jetson에서 독립적으로 동작하도록 설계되어 Windows 클라이언트가 필수 구성요소가 아닙니다.")

    doc.add_heading("두 개의 핵심 서비스", level=2)
    add_table(
        doc,
        ["서비스", "대표 포트", "책임"],
        [
            ["Context / Action 서비스", "8765", "파생·원본 내보내기 수신, 개인 기준선, 정책, 알림, IoT·HA 연동"],
            ["Counseling Gateway", "8000", "상담 세션, LLM wake/sleep, 음성 이벤트, 능동 메시지, 모니터링"],
            ["Speaker Bridge", "8001", "외부 오디오 출력 선택과 재생"],
            ["Control Center", "8890", "상태 관제, 카메라·데이터셋·능동 시나리오 테스트"],
            ["Camera Aggregate Bridge", "UDP 8766, loopback", "카메라 분석 결과를 60초 단위 파생 요약으로 집계"],
        ],
        [2300, 1700, 5360],
    )

    doc.add_heading("자원 관리", level=2)
    p(doc, "대화가 없을 때 LLM을 sleep 상태로 전환하고 필요할 때 깨우는 흐름이 마련되어 있습니다. 부팅 시 음성 클라이언트와 스피커 브리지를 자동 기동하도록 서비스화했으며, 상담 중 메모리 부족 시 중요도가 낮은 프로세스를 선별적으로 내리는 운영 전략을 적용할 수 있습니다. Home Assistant는 실제 기기 제어의 핵심이므로 무조건 종료 대상이 아닙니다.")

    add_page_break(doc)
    doc.add_heading("Jetson의 개인화·능동 대화 엔진", level=1)
    doc.add_heading("컨텍스트 엔진", level=2)
    p(doc, "Jetson은 SQLite 기반으로 건강·생활 사건을 정리하고 데이터 품질을 점검한 뒤 개인 기준선, 최근 추세, 현재 상황 카드를 구성합니다. LLM은 이 구조화된 정보를 시스템 프롬프트로 받아 답변의 길이, 공감 정도, 질문 빈도, 조언의 직접성, 안정화 강도와 능동성을 조절합니다.")

    add_table(
        doc,
        ["분류", "예시", "대화 반영"],
        [
            ["정서 상태", "고각성 부정, 저각성 부정, 중립, 긍정", "위기·무기력·일상·강화 상황을 구분"],
            ["응답 전략", "공감 반영, 열린 질문, grounding, 작은 행동", "설명보다 듣기, 즉시 행동 등 우선순위 선택"],
            ["스타일 정책", "길이, 따뜻함, 질문 빈도, 건강 언급", "사용자 반응에 맞춘 작고 제한된 가중치 조정"],
            ["학습 방식", "세션 결과·암묵 피드백", "LLM 가중치가 아니라 프롬프트 정책을 야간 조정·롤백"],
        ],
        [1900, 3300, 4160],
    )

    doc.add_heading("능동 이벤트", level=2)
    p(doc, "능동 대화는 일반 상담과 다른 시스템 프롬프트를 사용합니다. 모델에게 ‘왜 지금 말을 거는지’, ‘확실하지 않은 것을 단정하지 말 것’, ‘먼저 공감하고 선택지를 줄 것’, ‘기기 동작 전 동의를 확인할 것’을 전달합니다.")
    bullet(doc, "아침 첫 인사: 기상 추정과 Home Assistant 날씨를 반영")
    bullet(doc, "수면 부족·취침 지연: 수면 패턴과 현재 조명·재실 상태를 반영")
    bullet(doc, "장시간 앉음·활동 저하·화면 과사용: 작은 행동을 제안")
    bullet(doc, "위험 징후: 대화 지원보다 보호자 경보를 우선")

    doc.add_heading("행동 도구 허용 목록", level=2)
    p(doc, "현재 행동 종류는 침실 조명 켜기·끄기, 백색소음 시작·중지, 도움 알림 전송으로 제한합니다. 모델이 임의 API를 호출하는 것이 아니라 정해진 도구 이름과 검증 로직을 통과해야 합니다.")

    add_page_break(doc)
    doc.add_heading("5. 수면 코치", level=1)
    add_picture(doc, sleep_flow, alt_text="Health Connect 수면 세션에서 평균 취침 시간 계산, 편차 판단, 조명과 재실 확인, 능동 대화, 동의 후 행동으로 이어지는 흐름")
    add_caption(doc, "그림 3. 수면 코치는 고정된 밤 9시 규칙 대신 개인 수면 패턴과 실제 환경을 결합합니다.")

    doc.add_heading("평균 취침 시각 계산", level=2)
    bullet(doc, "수면 세션 중 7분 미만 또는 24시간 초과 기록을 제거하고 중복 세션을 합칩니다.")
    bullet(doc, "저녁 18시 이후 또는 다음 날 정오 이전에 시작한 세션을 취침 후보로 봅니다.")
    bullet(doc, "최근 유효 21개 세션을 사용하고, 자정 전후의 시각을 일반 평균으로 잘못 계산하지 않도록 원형 시간(circular time) 중앙값을 사용합니다.")
    bullet(doc, "최소 5개 세션이 없으면 개인 기준선이 충분하지 않다고 판단하여 무리한 능동 개입을 하지 않습니다.")

    doc.add_heading("평소와 다른 취침 시각 판단", level=2)
    p(doc, "각 날짜의 취침 시각과 기준선 사이의 원형 거리(분)를 계산합니다. 최근 분포의 중앙값 절대편차(MAD)를 이용한 modified z-score와 절대·상대 편차 규칙을 함께 적용해, 몇 번의 극단값이 평균을 크게 흔드는 문제를 줄였습니다.")
    add_callout(doc, "현재 개발 데이터 예시", "확인된 수면 세션 69개 중 최근 유효 21개를 기준으로 평균 취침 시각은 03:03, 최신 기록의 편차는 170분으로 계산되었습니다. 이는 테스트 시점의 개인 데이터 예시이며 사용자별로 계속 달라집니다.", color="FFF6E8", accent=AMBER)

    add_page_break(doc)
    doc.add_heading("수면 코치의 대화와 실제 행동", level=1)
    doc.add_heading("개입 조건", level=2)
    add_table(
        doc,
        ["검사", "현재 기준", "이유"],
        [
            ["개인 취침창", "예상 취침 시각 -30분 ~ +120분", "고정 시간대가 아닌 개인 리듬 반영"],
            ["침실 조명", "Home Assistant 상태가 ON", "이미 어두운 방에서 불필요한 제안 방지"],
            ["재실", "대상 사용자가 집 또는 침실에 있음", "빈 공간에 말을 거는 오작동 억제"],
            ["대화 상태", "진행 중 상담과 충돌하지 않음", "중복 발화와 음성 자원 충돌 방지"],
        ],
        [2200, 3200, 3960],
    )

    doc.add_heading("대화 원칙", level=2)
    p(doc, "예: ‘평소에는 이 시간쯤 주무셨는데 오늘은 조금 늦으셨네요. 잠이 잘 안 오시나요? 이야기를 듣거나 백색소음을 작게 틀어드릴 수 있어요.’처럼 현재 맥락을 부드럽게 언급하고 사용자가 선택하도록 합니다. 문구 자체를 하드코딩하기보다 LLM이 상황에 맞게 생성합니다.")
    add_callout(doc, "동의 기반 행동 예", "온맘: ‘이제 누우시겠어요? 누우시면 불을 꺼드릴게요.’ → 사용자: ‘응, 꺼줘.’ → Jetson 허용 목록 검증 → Home Assistant의 실제 침실 조명 turn_off 실행", color="EEF7F5", accent=TEAL)

    doc.add_heading("백색소음", level=2)
    p(doc, "백색소음 파일 sleep_sound.m4a는 Jetson의 /home/iot에 준비되어 있습니다. 현재 스피커 브리지는 절차적으로 생성한 WAV 재생 경로를 사용하고 있어, 해당 m4a 파일을 직접 재생하는 최종 연결은 남은 통합 작업입니다. 출력은 내장 Analog/Digital 포트를 제외한 선택된 외부 Bluetooth/USB 스피커를 사용합니다.")

    add_page_break(doc)
    doc.add_heading("6. Home Assistant와 IoT 기기", level=1)
    p(doc, "Home Assistant는 가상 IoT 서버가 아니라 실제 기기 상태와 제어의 기준점입니다. LLM의 행동 요청은 Jetson의 검증 계층을 거쳐 Home Assistant 엔티티에 전달되고, Home Assistant가 실제 조명·센서·자동화를 실행합니다.")

    add_table(
        doc,
        ["기기·데이터", "역할", "연동 방식", "현황"],
        [
            ["침실 조명", "켜짐 상태·밝기·실제 ON/OFF", "ESPHome ↔ Home Assistant ↔ Jetson", "실기기 연동"],
            ["RFID·도어", "입실/퇴실·문 상태·무단 출입", "원본 UID 제외 이벤트 전송", "패키지/프로토타입"],
            ["날씨", "아침 첫 대화의 현재 환경", "Home Assistant weather 엔티티", "엔티티 확인"],
            ["수면 상태", "재실·기상·수면 플래그", "input_boolean 및 15분 이벤트", "자동화 구성"],
            ["외부 스피커", "TTS·백색소음", "Jetson Speaker Bridge", "외부 출력 검증"],
            ["카메라", "활동·자세·표정·rPPG 요약", "로컬 브리지의 파생 이벤트", "프로토타입/검증"],
        ],
        [1900, 2700, 3260, 1500],
    )

    doc.add_heading("조명 장치", level=2)
    p(doc, "ESP12N 기반 단색 PWM 조명은 밝기 제어, 물리 버튼, 기본 OFF 복원, OTA와 암호화 API를 제공합니다. 현재 침실 조명은 Home Assistant의 light_cimsil_esp12n_light_light 엔티티로 식별됩니다. 외부 문서에서는 설치 환경에 맞는 친숙한 이름으로 노출하는 것이 좋습니다.")

    doc.add_heading("RFID·버저 복합 장치", level=2)
    p(doc, "ESP12N 복합 프로토타입은 LED, 버저, RC522 RFID, 외출·비상 버튼을 포함합니다. 버저는 짧은 경고음과 도어벨에 적합하지만 TTS·MP3·WAV 재생 장치는 아니므로, 상담 음성과 백색소음은 Jetson 외부 스피커가 담당합니다.")

    add_page_break(doc)
    doc.add_heading("카메라·센서 데이터 처리", level=1)
    doc.add_heading("카메라 하드웨어 경로", level=2)
    p(doc, "저장소에는 ESP32-P4와 OV5647 MIPI CSI 카메라를 이용한 전송 프로토타입이 포함되어 있습니다. JPEG 전송 변형과 P4V1 청크·CRC 기반 H.264 전송 실험이 공존하므로, 이를 동시에 배포 완료된 하나의 제품으로 설명하지 않고 선택 가능한 개발 경로로 구분합니다.")

    doc.add_heading("Jetson 카메라 브리지", level=2)
    p(doc, "카메라 분석 브리지는 외부 네트워크가 아닌 Jetson loopback의 UDP 8766에서 결과를 받아 약 60초 단위로 활동량, 자세, 얼굴 정서, rPPG를 집계합니다. 원본 프레임, 얼굴 랜드마크, 임베딩, URI, base64 이미지는 컨텍스트 서비스로 전달하지 않습니다.")
    add_table(
        doc,
        ["항목", "품질 조건", "전달 결과"],
        [
            ["활동·자세", "관찰 시간 약 60초 이상", "움직임·자세 변화의 파생 요약"],
            ["얼굴 정서", "프레임별 원본 대신 구간 집계", "정서 분포·상태 버킷"],
            ["rPPG", "35~220 bpm, 품질 ≥ 0.45, 측정 ≥ 10초", "심박 추정치와 품질 메타데이터"],
        ],
        [2100, 3300, 3960],
    )

    doc.add_heading("외부 스피커 선택", level=2)
    p(doc, "Speaker Bridge는 시스템의 기본 외부 출력 장치를 사용하되, 기존 Analog output 2개와 Digital output 1개를 제외하도록 구성했습니다. 운영 시 Bluetooth나 USB 스피커가 새로 연결되어 기본 출력으로 선택되면 그 장치에서 상담 음성과 소리를 재생합니다.")

    add_page_break(doc)
    doc.add_heading("7. 안전·개인정보 보호", level=1)
    doc.add_heading("파생 데이터 우선", level=2)
    p(doc, "온맘은 ‘가능한 모든 원본을 서버에 모으는 방식’보다, 필요한 특징을 앱·카메라 브리지에서 먼저 계산하고 Jetson에는 요약을 전달하는 방식을 기본으로 합니다.")
    add_table(
        doc,
        ["원본 또는 식별 정보", "기본 처리", "Jetson 컨텍스트에 남기는 것"],
        [
            ["사진·영상", "앱/브리지에서 로컬 분석", "객체·활동·정서 등의 파생 요약"],
            ["음성", "STT·정서 특징 계산", "대화 텍스트와 필요한 특징"],
            ["RFID UID·전화번호·앱 패키지명", "식별값 제외·집계", "입실/퇴실, 통화량, 사용량 범주"],
            ["건강 원본", "기본은 요약, 명시적 내보내기 분리", "품질 플래그·기준선·추세"],
        ],
        [2800, 3000, 3560],
    )

    doc.add_heading("행동 안전", level=2)
    bullet(doc, "허용 목록 밖의 기기·명령은 LLM이 실행할 수 없습니다.")
    bullet(doc, "조명·소리 같은 생활 행동은 직접 요청 또는 명확한 동의 뒤 실행합니다.")
    bullet(doc, "사용자의 거절·부정 표현이 있으면 예정된 행동을 취소합니다.")
    bullet(doc, "위험도는 INFO, CAUTION, HIGH, CRITICAL로 구분하고 높은 위험은 보호자 알림을 우선합니다.")
    bullet(doc, "건강·정서 정보는 진단이 아니라 생활 지원과 상담 보조 목적으로 사용합니다.")

    doc.add_heading("보관과 감사", level=2)
    p(doc, "현재 설계 문서 기준으로 사건 30일, 컨텍스트 카드 90일, 감사 기록 180일, 분석 스냅샷 30일의 보관 정책을 둡니다. 실제 운영 배포에서는 기관 정책과 개인정보 동의서에 맞춰 값을 확정해야 합니다.")

    add_page_break(doc)
    doc.add_heading("8. 운영·관제·테스트", level=1)
    doc.add_heading("Control Center", level=2)
    p(doc, "Jetson의 관제 웹은 브라우저에서 서비스와 컨테이너 상태, 카메라 스트림, 출입·조명·피노타입·상담·저장 공간을 확인하고 제한된 재시작·초기화 작업을 수행하는 개발·운영 도구입니다. 능동 대화를 실제 시각까지 기다리지 않고 시험할 수 있도록 강제 시나리오 패널을 제공합니다.")

    add_table(
        doc,
        ["테스트 시나리오", "확인할 결과"],
        [
            ["morning_checkin", "Home Assistant 날씨를 포함한 아침 첫 인사"],
            ["sleep_shortage", "최근 수면 부족을 단정하지 않고 확인·지원 질문"],
            ["prolonged_sitting / inactivity", "작고 실행 가능한 움직임 제안"],
            ["screen_overuse", "휴식 제안과 사용자의 선택권"],
            ["bedtime_light", "개인 취침 시각·조명·재실 맥락, 동의 후 실제 조명 명령"],
        ],
        [3600, 5760],
    )

    doc.add_heading("권장 최종 통합 테스트", level=2)
    numbered(doc, "앱에서 최신 Health Connect 수면 세션을 Jetson으로 동기화하고 평균 취침 시각·표본 수를 확인합니다.")
    numbered(doc, "Home Assistant에서 실제 침실 조명을 켜고 기기 상태가 Jetson에 보이는지 확인합니다.")
    numbered(doc, "관제 웹에서 bedtime_light를 강제로 실행하여 능동 메시지 생성, TTS 출력, 대화 모니터 로그를 확인합니다.")
    numbered(doc, "사용자가 ‘응, 누울게. 불 꺼줘.’라고 동의했을 때 실제 Home Assistant 조명이 꺼지는지 확인합니다.")
    numbered(doc, "백색소음 요청 시 외부 스피커 선택과 sleep_sound.m4a 직접 재생 경로를 확인합니다.")
    numbered(doc, "위험 시나리오에서 보호자 앱에 심각도가 맞는 알림이 도착하고 ACK가 기록되는지 확인합니다.")

    add_page_break(doc)
    doc.add_heading("9. 구현 현황", level=1)
    p(doc, "아래 표는 ‘코드·단위 테스트 또는 서비스 상태로 확인된 것’과 ‘실제 기기 종단 간 수용 테스트가 남은 것’을 구분합니다.")
    add_table(
        doc,
        ["기능", "상태", "근거·남은 확인"],
        [
            ["Android Health Connect 수면 세션 수집·전송", "구현·빌드 확인", "v2.0.3 debug APK 생성, 단위 테스트 통과"],
            ["평균 취침 시각·이탈 계산", "구현·데이터 확인", "69개 세션, 기준 표본 21개, 03:03 계산"],
            ["능동 수면 코치 조건·프롬프트", "구현·테스트 확인", "관련 Jetson 테스트 10개 통과"],
            ["Home Assistant 실제 조명 상태", "연결 확인", "침실 조명 엔티티 가용 상태 확인"],
            ["Jetson 외부 스피커 브리지", "서비스 확인", "외부 장치 출력 선택 확인"],
            ["Wake word → STT → LLM → TTS", "통합 검증 중", "‘heard’ 로그 미표시 등 마이크 경로를 담당자가 점검 중"],
            ["LLM 동의 후 실제 조명 ON/OFF", "최종 수용 테스트 필요", "가상 서버가 아닌 Home Assistant 실기기 대상으로 확인"],
            ["sleep_sound.m4a 직접 재생", "연결 작업 남음", "파일은 준비됨; 현재 절차적 WAV 경로 사용"],
            ["보호자 긴급 푸시 종단 간", "최종 수용 테스트 필요", "API·앱 폴링은 구현, 실제 알림 수신 확인 필요"],
            ["카메라 전송·분석", "프로토타입", "하드웨어 변형과 전송 방식 중 최종 구성 확정 필요"],
        ],
        [3100, 1900, 4360],
    )

    doc.add_heading("운영상 주의점", level=2)
    bullet(doc, "관제 웹의 활성 데이터셋이 합성 시나리오라면 실제 사용자 모니터링 전에 default로 되돌립니다.")
    bullet(doc, "Tailscale IP는 바뀔 수 있으므로 앱·관제 도구에 IP를 고정 하드코딩하기보다 설정값 또는 이름 기반 연결을 사용합니다.")
    bullet(doc, "Home Assistant를 단순 메모리 확보 목적으로 종료하면 실제 기기 제어와 날씨·센서 맥락이 함께 끊깁니다.")

    add_page_break(doc)
    doc.add_heading("10. 다음 단계", level=1)
    add_table(
        doc,
        ["우선순위", "작업", "완료 기준"],
        [
            ["P0", "Jetson 마이크·Wake word 종단 간 복구", "‘마음아’ 호출부터 사용자/LLM 발화 로그와 TTS까지 반복 성공"],
            ["P0", "동의 기반 Home Assistant 실조명 제어", "켜기·끄기·거절·중복 명령 시나리오 모두 통과"],
            ["P0", "sleep_sound.m4a 외부 스피커 재생", "시작·중지·볼륨·출력 장치 전환 확인"],
            ["P1", "아침 날씨 대화와 보호자 경보 수용 테스트", "실제 weather 엔티티와 앱 알림 수신 확인"],
            ["P1", "부팅·메모리 회수 정책 안정화", "재부팅 후 자동 기동, 상담 중 핵심 서비스 유지"],
            ["P2", "카메라 하드웨어·전송 규격 확정", "한 가지 배포 경로와 품질·개인정보 기준 확정"],
            ["P2", "운영 보안 강화", "공개망 HTTPS, 키 회전, 보관 기간·동의서 확정"],
        ],
        [1200, 3900, 4260],
    )

    doc.add_heading("프로젝트의 차별점", level=2)
    add_callout(doc, "대화에서 생활 행동으로", "온맘의 핵심은 ‘좋은 말을 하는 LLM’에 머물지 않는다는 점입니다. 사용자의 평소 패턴을 기준으로 지금 필요한 도움을 제안하고, 사용자가 허락하면 실제 조명·소리·보호자 알림까지 안전하게 이어집니다.")
    bullet(doc, "개인 평균과 이탈을 사용한 능동 대화")
    bullet(doc, "로컬 LLM과 파생 데이터 우선 정책")
    bullet(doc, "Home Assistant 기반 실제 기기 제어")
    bullet(doc, "일반 상담·능동 코칭·위험 경보를 하나의 맥락 엔진으로 연결")

    add_page_break(doc)
    doc.add_heading("부록 A. 주요 API와 포트", level=1)
    add_table(
        doc,
        ["구분", "경로·포트", "용도"],
        [
            ["상담", "8000 /sessions, /chat, /chat/stream", "상담 세션·일반/스트리밍 대화"],
            ["LLM 상태", "8000 /llm/wake, /llm/status", "모델 깨우기와 상태 확인"],
            ["능동·음성", "8000 /voice/auto/events, /proactive/messages/next", "음성 이벤트와 능동 메시지"],
            ["테스트·모니터", "8000 /health-monitor/status, /health-monitor/test, /monitor/conversation", "시나리오 강제 실행·대화 관찰"],
            ["데이터", "8765 /v1/derived-insights, /v1/raw-exports", "파생 요약·명시적 원본 내보내기"],
            ["개인화", "8765 /v1/context, /v1/policy, /v1/nightly-adapt", "컨텍스트·정책·야간 적응"],
            ["알림", "8765 /v1/trigger-alert, /v1/guardian-alerts", "위험 알림 전송·조회·확인"],
            ["IoT", "8765 /v1/iot/devices, /v1/iot/commands", "Home Assistant 기기 목록과 명령"],
            ["스피커", "8001", "외부 출력 장치 재생 브리지"],
            ["관제", "8890", "Control Center 웹 서비스"],
            ["카메라 요약", "UDP 8766 (loopback)", "로컬 카메라 분석 집계 입력"],
        ],
        [1900, 4200, 3260],
    )

    doc.add_heading("부록 B. 용어", level=1)
    add_table(
        doc,
        ["용어", "뜻"],
        [
            ["Health Connect", "Android 앱과 Samsung Health 등 건강 앱 사이에서 사용자가 허용한 데이터를 공유하는 플랫폼"],
            ["피노타입", "통화량, 앱 사용량, 일정, 활동처럼 일상 행동에서 관찰되는 패턴의 요약"],
            ["Context Engine", "개인 기준선·추세·최근 사건을 LLM이 사용할 구조로 만드는 Jetson 서비스"],
            ["능동 대화", "사용자의 직접 질문 없이도 상황과 안전 규칙을 바탕으로 먼저 말을 거는 기능"],
            ["MAD", "중앙값 절대편차. 극단값의 영향을 줄이면서 평소와 다른 값을 찾는 통계량"],
            ["rPPG", "카메라 영상의 미세한 색 변화로 심박을 추정하는 비접촉 방식"],
        ],
        [2200, 7160],
    )

    doc.add_heading("부록 C. 확인한 저장소 문서", level=1)
    sources = p(doc, "README.md · Jetson/README.md · ADAPTIVE_SERVICE.md · ADAPTIVE_POLICY_GUIDE.md · ANALYSIS_SNAPSHOT.md · CAMERA_BRIDGE.md · GUARDIAN_IOT.md · jetson_api_usage.md · package_onmom.yaml.example · AndroidManifest.xml · Frontend/docs 개발 기록 · IoT_Firmware 프로토콜과 ESP12N/ESP32-P4 설정", color=MID)
    sources.paragraph_format.space_after = Pt(0)
    for run in sources.runs:
        set_font(run, 8.3, False, MID)

    core = doc.core_properties
    core.title = "온맘(OnMom) 통합 프로젝트 소개서"
    core.subject = "Android 앱, Jetson 엣지 AI, Home Assistant 및 IoT 통합 구조"
    core.author = "OnMom Project Team"
    core.keywords = "OnMom, Jetson, Home Assistant, Android, Sleep Coach, Edge AI, IoT"
    core.comments = "구현 상태와 통합 검증 필요 항목을 구분한 프로젝트 소개서"

    doc.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    print(build())
