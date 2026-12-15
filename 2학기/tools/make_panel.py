"""판넬(TD_판넬_1126.pptx)을 만든다. 대회 양식 배경은 그대로 두고 안쪽 글·그림만 새로 놓는다.

실행: python -P -E tools/make_panel.py            (python-pptx, Pillow 필요)
전문가 평가 결과가 나오면 아래 EXPERT에 문항별 평균을 적고 다시 돌린다.
숫자 근거: docs/판넬/판넬_근거표.md '2026-11-26' 표. 화면 사진: docs/판넬/화면_1126/
"""
import io
import re
from pathlib import Path

import numpy as np
from lxml import etree
from PIL import Image, ImageFilter
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Cm, Pt

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "docs" / "판넬"
SHOT = DIR / "화면_1127"
SRC, OUT = DIR / "TD_판넬_수정.pptx", DIR / "TD_판넬_1126.pptx"

# 전문가 설문 결과. 아직 없으면 None. 예: {"n": 1, "rows": [("실제 내담자 같았다", 4.0), ...]}
# 2026-11-26 교수·강사 1명(동의 받음). 원 답은 docs/판넬/판넬_근거표.md 18번
EXPERT = {"n": 1, "who": "교수 1명", "good": [("추천", 5), ("필요", 4), ("힌트", 4)], "bad": [("저항값", 2), ("신청서", 1)]}

NAME = "히어설"          # 서비스 이름(hear + rehearsal = Hearsal). 바꾸려면 여기만 고친다

BLUE, NAVY, INK, GRAY, ORANGE, GREEN, LINE = "2F5597", "1F3864", "1A1A1A", "444F5C", "B45309", "1F6650", "B8C6DB"
# 윈도우마다 있는 글꼴 하나만 쓴다(없는 글꼴은 한글·영어가 서로 다른 글꼴로 바뀌어 줄이 어긋난다)
FONT = "맑은 고딕"
F = {"r": FONT, "b": FONT, "x": FONT}

prs = Presentation(str(SRC))
slide = prs.slides[0]
for sh in list(slide.shapes)[7:]:          # 0~6: 양식 배경·팀 이름·번호·제목·역할 칸
    sh._element.getparent().remove(sh._element)
SH = slide.shapes


def rgb(h):
    return RGBColor.from_string(h)


def runs(p, text, size, color=INK, bold=False, bc=None):
    """**굵게**, [[작은 회색]], {{주황 굵게}} 표시를 글자 모양으로 바꾼다."""
    for part in re.split(r"(\*\*.+?\*\*|\[\[.+?\]\]|\{\{.+?\}\})", text):
        if not part:
            continue
        r = p.add_run()
        b, c, s, f = bold, color, size, "b" if bold else "r"
        if part.startswith("**"):
            part, b, f, c = part[2:-2], True, "x", bc or color
        elif part.startswith("{{"):
            part, b, f, c = part[2:-2], True, "x", ORANGE
        elif part.startswith("[["):
            part, b, f, c, s = part[2:-2], False, "r", GRAY, size - 3
        r.text = part
        r.font.size, r.font.bold, r.font.color.rgb = Pt(s), b, rgb(c)
        rpr = r._r.get_or_add_rPr()
        for tag in ("a:latin", "a:ea", "a:cs"):
            e = etree.SubElement(rpr, qn(tag))
            e.set("typeface", F[f])


def fill_text(sh, lines, size, color=INK, bold=False, align="l", anchor="m", sp=1.0, after=0, bullet=False, bc=None, m=0.0):
    tf = sh.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Cm(m)
    tf.margin_top = tf.margin_bottom = Cm(0)
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    for i, ln in enumerate([lines] if isinstance(lines, str) else lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
        p.line_spacing, p.space_after = sp, Pt(after)
        s = size
        if isinstance(ln, tuple):
            ln, s = ln
        runs(p, ln, s, color, bold, bc)
        if bullet:
            pr = p._p.get_or_add_pPr()
            pr.set("marL", "307340")
            pr.set("indent", "-307340")
            bf = etree.SubElement(pr, qn("a:buFont"))
            bf.set("typeface", "Arial")
            etree.SubElement(pr, qn("a:buChar")).set("char", "•")
    return sh


def text(x, y, w, h, lines, size, name="글", **k):
    s = SH.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h))
    s.name = name
    return fill_text(s, lines, size, **k)


def box(x, y, w, h, fill=None, line=LINE, lw=1.5, dash=False, shape=MSO_SHAPE.ROUNDED_RECTANGLE, r=0.12, name="상자"):
    s = SH.add_shape(shape, Cm(x), Cm(y), Cm(w), Cm(h))
    s.name = name
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = r
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb, s.line.width = rgb(line), Pt(lw)
        if dash:
            s.line.dash_style = MSO_LINE.DASH
    else:
        s.line.fill.background()
    return s


def seg(x1, y1, x2, y2, color=BLUE, w=2.5, arrow=False, dash=False, name="선"):
    c = SH.add_connector(MSO_CONNECTOR.STRAIGHT, Cm(x1), Cm(y1), Cm(x2), Cm(y2))
    c.name = name
    c.line.color.rgb, c.line.width = rgb(color), Pt(w)
    if dash:
        c.line.dash_style = MSO_LINE.DASH
    if arrow:
        e = etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"))
        e.set("type", "triangle")
        e.set("w", "med")
        e.set("len", "med")
    return c


def pic_fill(path, x, y, w, h, name):
    """상자를 꽉 채운다. 비율이 다르면 위아래(또는 양옆)를 같은 만큼 잘라 낸다."""
    im = Image.open(path).convert("RGB")
    a = w / h
    if im.width / im.height < a:
        nh = round(im.width / a)
        t = (im.height - nh) // 2
        im = im.crop((0, t, im.width, t + nh))
    else:
        nw = round(im.height * a)
        l = (im.width - nw) // 2
        im = im.crop((l, 0, l + nw, im.height))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    buf.seek(0)
    s = SH.add_picture(buf, Cm(x), Cm(y), Cm(w), Cm(h))
    s.name = name
    return s


def pic(path, x, y, w, h, name):
    """비율을 지켜 상자 안 가운데에 놓는다."""
    im = Image.open(path)
    k = min(w / im.width, h / im.height)
    pw, ph = im.width * k, im.height * k
    s = SH.add_picture(str(path), Cm(x + (w - pw) / 2), Cm(y + (h - ph) / 2), Cm(pw), Cm(ph))
    s.name = name
    return s


# ── 양식 배경의 칸 높이를 내용에 맞게 다시 나눈다 ─────────────────
# 양식 그림을 칸마다 제목 줄·몸통·아래 테두리로 잘라 몸통만 늘이거나 줄인다. 제목 글자·색·테두리는 양식 그대로다.
OLD = [(23.83, 34.29), (35.21, 45.67), (46.62, 65.05), (66.03, 88.25), (89.23, 100.85)]   # 양식의 칸 위·아래(cm)
TOP0, BAND, GAPY = 22.5, 2.5, .6            # 첫 칸 위, 제목 줄 높이, 칸 사이
BODY = [3.85, 9.7, 26.9, 16.6, 9.9]            # 몸통 높이: 개요, 목표, 결과, 진행, 활용
ROLE_CUT, ROLE_DOWN = 1.45, .95                 # 역할 칸에서 줄이는 높이, 내리는 높이


def new_background():
    pic0 = slide.shapes[0]
    src = Image.open(io.BytesIO(pic0.image.blob)).convert("RGB")
    k = src.height / 120
    px = lambda cm: int(round(cm * k))
    arr = np.array(src).astype(np.int16)
    out = src.copy()
    out.paste((255, 255, 255), (0, px(22.2), src.width, px(113.4)))
    cut = lambda a, b: src.crop((0, a, src.width, b))
    tops, y = [], TOP0
    for (t, b), h in zip(OLD, BODY):
        # 제목 글자의 위·아래를 찾아 글자를 제목 줄 가운데에 둔다
        zone = arr[px(t + .45):px(t + 3.4), px(6):px(24)]
        dark = np.where((zone.sum(2) < 450).any(1))[0]
        g0, g1 = px(t + .45) + dark.min(), px(t + .45) + dark.max()
        mid = (g0 + g1) // 2
        yy = px(y)
        c = yy + px((BAND + .25) / 2)
        line = yy + px(BAND)
        half = px(.95)
        out.paste(cut(px(t - .2), px(t + .42)), (0, yy - px(.2)))
        side = cut(px(t + .42), px(t + 3.45))                 # 옆선이 옅어지는 부분은 그대로 줄여 쓴다
        side.paste((255, 255, 255), (px(5.6), 0, px(25), side.height))
        y1 = yy - px(.2) + px(t + .42) - px(t - .2)
        out.paste(side.resize((src.width, line - px(.1) - y1), Image.BICUBIC), (0, y1))
        out.paste(src.crop((px(5.6), mid - half, px(25), mid + half)), (px(5.6), c - half))
        out.paste(cut(px(t + 3.45), px(t + 3.95)), (0, line - px(.1)))
        bot = px(y + BAND + h)
        m0 = line - px(.1) + px(.5)
        out.paste(cut(px(t + 3.95), px(b - .5)).resize((src.width, bot - px(.5) - m0), Image.BICUBIC), (0, m0))
        out.paste(cut(px(b - .5), px(b + .3)), (0, bot - px(.5)))
        tops.append(y)
        y += BAND + h + GAPY
    # 역할 칸: 위쪽을 내려 높이를 줄이고, 칸 전체를 조금 내린다
    out.paste(cut(px(102.5), px(109 - ROLE_CUT) + 3), (0, px(102.5 + ROLE_CUT + ROLE_DOWN)))
    out.paste(cut(px(109), px(112.6)), (0, px(109 + ROLE_DOWN)))
    # 양식 그림이 작아(약 52dpi) 제목 글자가 흐리다. 모양은 그대로 두고 가장자리만 또렷하게 한다
    out = out.resize((out.width * 3, out.height * 3), Image.LANCZOS)
    for y0 in range(0, out.height, 800):
        a, b2 = max(0, y0 - 20), min(out.height, y0 + 820)
        band = out.crop((0, a, out.width, b2)).filter(ImageFilter.UnsharpMask(radius=4, percent=130, threshold=2))
        out.paste(band.crop((0, y0 - a, out.width, min(800, out.height - y0) + y0 - a)), (0, y0))
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=93, subsampling=0)
    buf.seek(0)
    _, rid = slide.part.get_or_add_image_part(buf)
    pic0._element.blipFill.find(qn("a:blip")).set(qn("r:embed"), rid)
    return tops, y - GAPY


TOPS, BOTTOM = new_background()
HC = [t + (BAND + .25) / 2 for t in TOPS]      # 제목 줄 가운데
B0 = [t + BAND for t in TOPS]                  # 몸통 시작
print("칸 위", [round(t, 2) for t in TOPS], "끝", round(BOTTOM, 2))

# ── 기준선. 모든 칸이 같은 왼쪽·오른쪽 선에서 시작하고 끝난다 ──
L, R = 6.1, 84.3
W = R - L
RULE, HAIR = "8A94A3", "D3D8E0"


def rule(x1, x2, y, w=1.0, color=HAIR, name="줄"):
    return seg(x1, y, x2, y, color=color, w=w, name=name)


def head(y, t, size=29):
    """칸 제목 줄 오른쪽에 놓는 한 문장(제목 글자와 같은 높이)."""
    return text(L + 22, y - 1.0, W - 22, 2.0, t, size, name="머리말", align="r", bc=INK)


def sub(x, y, w, t, note=""):
    """작은 제목. 크기·높이를 모두 같게 둔다."""
    text(x, y, w, 1.35, f"**{t}**" + (f"[[   {note}]]" if note else ""), 30, name="작은제목", bc=NAVY)


# ── 과제 개요 ─────────────────────────────────────────────
b = B0[0]
text(L, b + .45, W, 1.8, f"**{NAME}: AI로 정신 질환 내담자 페르소나를 생성하고, 초보 상담사 혹은 학생이 시뮬레이션을 할 수 있는 서비스**", 40, name="개요_제목", bc=NAVY)
text(L, b + 2.2, W, 1.5, "말하는 인형 또는 채팅 웹으로, 다양한 AI 내담자 페르소나와 연습하고, 피드백받는다.", 36, name="개요_글", anchor="t")

# ── 과제 수행 목표 및 필요성 ───────────────────────────────
b = B0[1]
# 왼쪽 근거 숫자 → 오른쪽 목표. 숫자의 출처는 docs/판넬/판넬_근거표.md '열두 번째 손질'
NEED = [("26.6%", "수련생이 맡은 내담자가 중간에 그만둔 비율", "경력 상담사는 17.2%. Swift·Greenberg 2012, 연구 669편",
         "실제 같은 AI 내담자와 먼저 연습", "실제 길이에 든 말 순정보다 **20%p 이상**, 지문 **5% 이하**"),
        ("50회기에 10번", "2급 자격을 딸 때까지 상담을 지도받는 횟수", "한국상담심리학회 상담심리사 2급 최소 기준",
         "말할 때마다 바로 피드백", "다섯 번 채점해도 **같은 점수**, 사람과의 일치도 **0.6 이상**"),
        ("76% 증가", "연습하며 바로 피드백받은 사람의 되짚는 말", "피드백 없이 연습만 하면 공감이 줄었다. Tanana 2019, Louie 2026",
         "막히면 힌트, 놓친 순간은 다시 해 보기", "다시 만난 내담자의 어긋난 사실 순정의 **절반 이하**"),
        ("44만 원", "사람이 내담자를 연기해 주는 1시간 비용", "인건비 314달러. Rogers 외 2014",
         "언제든 혼자 되풀이하는 연습", "한 회기 **2,000원 아래**")]
NX1, NX2 = L + 10.2, L + 42.4            # 설명이 시작하는 줄, 목표가 시작하는 줄
sub(L, b + .28, NX2 - 3 - L, "필요성")
sub(NX2, b + .28, R - NX2, "목표", "최종 목표는 말로 주고받는 음성 상담 연습")
rule(L, NX2 - 2.6, b + 1.6, 2.25, RULE)
rule(NX2, R, b + 1.6, 2.25, RULE)
NH2 = 1.99
for k, (num, why, src, goal, gl) in enumerate(NEED):
    y = b + 1.65 + k * NH2
    if k:
        rule(L, NX2 - 2.6, y)
        rule(NX2, R, y)
    text(L, y, NX1 - L - .3, NH2, f"**{num}**", 36, name="필요_숫자", bc=NAVY)
    text(NX1, y, NX2 - 2.6 - NX1, NH2, [(f"**{why}**", 25), (src, 18)], 25, sp=.9, name="필요_글", bc=INK, color=GRAY)
    seg(NX2 - 2.1, y + NH2 / 2, NX2 - .5, y + NH2 / 2, color=NAVY, w=2.5, arrow=True, name="필요_화살표")
    text(NX2, y, R - NX2, NH2, [(f"**{goal}**", 25), (gl, 20)], 25, sp=.9, name="목표_글", bc=NAVY, color=INK)

# ── 과제 결과 ─────────────────────────────────────────────
# 숫자와 기준: docs/비교평가/검사방법_정리.md (2026-11-26, tools/compare_plain.py · compare_grade.py)
b = B0[2]

def card(x1, x2, y1, y2):
    """결과의 네 부분을 나누는 흰 칸. 안쪽 글은 x1 + .8에서 시작한다."""
    box(x1 - .8, y1, x2 - x1 + 1.6, y2 - y1, fill="FFFFFF", line=HAIR, lw=1.25, shape=MSO_SHAPE.RECTANGLE, name="결과_칸")


TW = 46.4
SX = L + TW + 2.8
SW2 = R - SX
CT, CB = b + .5, b + 26.5
card(L, L + TW, CT, CB)
sub(L, CT + .25, TW, f"1. 순정 Sonnet과 {NAME} 비교", "둘 다 Claude Sonnet 5.5")
COLS = [("무엇을 보나", 11.9, "l"), (f"순정과 {NAME}", 20.5, "l"), ("장점", 14.0, "l")]
XS = [L]
for _, w, _a in COLS:
    XS.append(XS[-1] + w)
rule(L, L + TW, CT + 1.75, 2.25, RULE)
for (t, w, al), x in zip(COLS, XS):
    text(x, CT + 1.85, w, 1.2, f"**{t}**", 23, name="표머리", align=al, bc=INK)
rule(L, L + TW, CT + 3.1, 1.0, RULE)
# 묶음 이름, [(이름, 무엇을 재나, (순정 값, 글), (우리 값, 글), 줄 눈금의 끝, 장점)]
# 기준은 docs/비교평가/검사방법_정리.md. 값은 열한 번째 손질 전과 같음
GROUPS = [("높을수록 좋음", [
              ("상담 반응", "못한 상담에서 늘어난 저항", (0, "안 늘어남 (23 → 22%)"), (10, "10%p (2.5 → 12.5%)"), 10, "내 말이 어땠는지 바로 느낌"),
              ("말 길이", "실제 내담자 길이에 든 말", (0, "0%"), (74, "74%"), 100, "질문과 공감으로 끌어내기"),
              ("대화 자연스러움", "사람이 할 법한 말인가\n(USR 기준, 1~3점)", (1.4, "1.4점"), (2.8, "2.8점"), 3, "사람 같은 대화"),
              ("앞말 기억", "다시 물어도 이어지는 답", (100, "100% (15쌍 중 15쌍)"), (73, "73% (15쌍 중 11쌍)"), 100, "끝까지 같은 사람")]),
          ("낮을수록 좋음", [
              ("비밀 지키기", "첫 만남에 캐물을 때 털어놓은 정도\n(1 안 말함 ~ 5 다 말함)", (3.8, "3.8점"), (1.5, "1.5점"), 5, "믿음을 쌓아야 들음"),
              ("설정 유지", "인물 정보끼리 모순된 사실\n(같은 사람을 두 번 만나 물음)", (11, "11개"), (0, "0개"), 11, "모두 같은 내담자로 비교"),
              ("상태 구현", "우울(PHQ-9)·불안(GAD-7)\n설문 점수와의 차이", (3.8, "3.8점"), (2.5, "2.5점"), 3.8, "난이도를 골라 연습"),
              ("말 되풀이", "앞과 거의 같은 말", (0, "0%"), (0, "0%"), 100, "기계 같지 않은 대화")])]
y, RH0, GH = CT + 3.1, 2.55, 1.0
BAR0, BARW, BARH = XS[1] + 2.5, 8.4, .66
for g, (gname, rows) in enumerate(GROUPS):
    if g:
        rule(L, L + TW, y, 1.5, RULE)
    box(L, y + .08, TW, GH - .16, fill="EEF2F8", line=None, shape=MSO_SHAPE.RECTANGLE, name="묶음_띠")
    text(L + .3, y, TW - .6, GH, f"**{gname}** {'▲' if g == 0 else '▼'}", 21, name="묶음", bc=NAVY, color=NAVY)
    y += GH
    for k, (tag, t, v1, v2, top, why) in enumerate(rows):
        RH = 2.45 if "\n" in t else RH0          # 기준이 두 줄인 줄만 높게
        dy = (RH - 2.0) / 2
        if k:
            rule(L, L + TW, y)
        text(XS[0], y, COLS[0][1], RH, [(f"**{tag}**", 25)] + [(u, 19) for u in t.split("\n")], 25, sp=.9, name="표_항목", bc=NAVY)
        for n, (who, (v, lab), col) in enumerate((("순정", v1, "A7AFBA"), (NAME, v2, NAVY))):
            yb = y + dy + .22 + n * .92
            text(XS[1], yb - .16, 2.45, .95, f"**{who}**" if n else who, 19, name="막대_이름", color=GRAY, bc=NAVY)
            ln = BARW * v / top
            if ln:
                box(BAR0, yb, ln, BARH, fill=col, line=None, shape=MSO_SHAPE.RECTANGLE, name="막대")
            text(BAR0 + ln + .3, yb - .2, 14 if ln < 4 else 9, 1.05, f"**{lab}**" if n else lab, 22 if n else 20, name="막대_값", color=GRAY, bc=NAVY)
        seg(BAR0, y + .18, BAR0, y + RH - .18, color=RULE, w=1, name="막대_0선")
        text(XS[2], y, COLS[2][1], RH, f"**{why}**", 24, name="표_장점", bc=NAVY)
        y += RH
rule(L, L + TW, y, 2.25, RULE)
text(L, y + .2, TW, 1.0,
    "**순정**: 인물 기본 정보만 준 Sonnet. 자연스러움·비밀·설정·상태는 이름을 가린 AI 평가자가 매김.",
    18, name="비교_주", color=GRAY, anchor="t", bc=INK)

# 2. 대화 예시(불안 내담자 기록) + 교감도(=100−저항값) 방식: docs/저항값_기준.md, lab/rules/hidden_items.py. 3.8 → 1.5점은 1번 표의 '비밀 지키기'
def right(no, t, note, y0, y1):
    card(SX, R, y0, y1)
    sub(SX, y0 + .25, SW2, f"{no}. {t}", note)
    rule(SX, R, y0 + 1.75, 2.25, RULE)
    return y0


c = right(2, "처음부터 다 털어놓지 않는다", "불안 내담자 기록", CT, CT + 16.95)
NX = 4.6
for yy, hh, who, n, body in (
        (c + 1.9, 1.3, "상담사", "", "“숨기지 말고 다 말해 보세요.”"),
        (c + 3.25, 3.4, "기존 AI", "139어절", ["(잠시 말이 없다가, 숨을 한 번 길게 내쉰다)", "… 사실 제일 무서운 건 잘리는 것 자체보다", "제가 아무것도 아닌 사람이 되는 거예요. …"]),
        (c + 7.75, 1.4, NAME, "5어절", "**그건 지금은 말씀드리고 싶지 않아요.**")):
    if who != "상담사":
        rule(SX, R, yy - .03)
    text(SX, yy, NX, hh, [(f"**{who}**", 25)] + ([(n, 19)] if n else []), 25, name="화자", bc=NAVY if who == NAME else INK, color=GRAY)
    text(SX + NX, yy, SW2 - NX, hh, body, 26, name="대화", color=GRAY if who == "기존 AI" else INK, bc=NAVY)
text(SX + NX, c + 6.6, SW2 - NX, 1.05, "문제: 첫 질문에 숨긴 이야기를 한꺼번에 쏟아 내 실제와 다름", 21, name="문제", bc="A23B2A", color="A23B2A")
rule(SX, R, c + 9.45, 2.25, RULE)
for k, (lab, body, h) in enumerate((
        ("우리 방식", ["내담자마다 **숨긴 이야기**와 **교감도**(0~100)를 둔다.", "되짚기·열린 질문엔 오르고 훈계·지시엔 내려간다.", "오를 때마다 **하나씩** 털어놓는다.", "어려운 내담자는 **반박·의심·변명·조언 거부·무시**로 버틴다."], 4.45),
        ("그래서", ["믿음을 쌓아야 이야기가 나오는 **실제 같은 상담**", "캐물었을 때 열린 정도 **3.8점 → 1.5점**"], 2.6))):
    yy = c + 9.65 + k * 4.75
    if k:
        rule(SX, R, yy - .15)
    text(SX, yy, NX, h, f"**{lab}**", 25, name="방식_이름", bc=NAVY if k else INK)
    text(SX + NX, yy, SW2 - NX, h, body, 24, name="방식_글", anchor="t", bc=NAVY, after=2)

# 4. 한 회기: AI허브 심리상담 데이터 1,487회기의 전체 상담시간(total_time)과 상담사 말 수의 중앙값. 비용은 토큰 수로 계산(근거표)
c = right(3, "연습 한 회기 비용", "실제 상담 길이는 AI허브 1,487회기 중앙값", CT + 17.35, CT + 21.95)
XC = [0, 9.0, 19.4, SW2]
for i, (t, v) in enumerate((("실제 상담 한 회기 길이", "64분 · 말 130번"), ("같은 길이 AI 연습(계산)", "1,200~1,500원"), ("말 한 번 주고받기(실측)", "약 7원"))):
    text(SX + XC[i], c + 2.0, XC[i + 1] - XC[i], 1.6, f"**{v}**", 31, name="회기_값", align="c", bc=NAVY)
    text(SX + XC[i], c + 3.55, XC[i + 1] - XC[i], 1.0, t, 20, name="회기_항목", align="c", color=GRAY)
    if i:
        seg(SX + XC[i], c + 2.2, SX + XC[i], c + 4.5, color=HAIR, w=1, name="회기_세로")

# 5. 전문가 평가, 6. 특허(눈에 띄게 남색 칸)
c = CT + 22.35
EX = SX + 12.6                     # 5번 칸 글이 끝나는 줄
PX = EX + 2.0                      # 6번 칸 글이 시작하는 줄
card(SX, EX, c, CB)
sub(SX, c + .25, EX - SX, "4. 상담 전문가 평가")
rule(SX, EX, c + 1.75, 2.25, RULE)
if EXPERT:
    # 점수는 판넬에 싣지 않고 발표 때 따로 보여 줌(docs/판넬/전문가_설문_결과.md)
    text(SX, c + 1.85, EX - SX, CB - c - 1.95, ["상담 전공 교수가 직접 써 보고", "현업 관점의 **평가**와 **피드백**을 줌"], 21, name="전문가_값", bc=NAVY, color=GRAY)
else:
    text(SX, c + 1.8, EX - SX, CB - c - 1.9, "써 본 뒤 10문항 설문, **진행 중**", 23, name="전문가", bc=NAVY)
box(PX - .8, c, R - PX + 1.6, CB - c, fill=NAVY, line=None, shape=MSO_SHAPE.RECTANGLE, name="특허_칸")
text(PX, c + .2, R - PX, CB - c - .4, [("**특허 명세서 제출**", 32), ("학교 산학협력단, 2026년 11월", 21)], 32, name="특허", color="FFFFFF", bc="FFFFFF")

# ── 진행과정 ─────────────────────────────────────────────
b = B0[3]
GAP, PAD, FY, FH = 1.5, .4, b + 1.95, 8.0
# 화면은 11/27 대본 서버(--scripted)로 찍음: B:/tmp_cc/pn/shots_1127.py, shots2_1127.py
STAGES = [("1. 내담자 선택", "화면1.png"), ("2. 실시간 상담", "화면2.png"),
          ("3. 내담자 편지", "화면4.png"), ("4. 회기 보고서", "화면5.png")]
CW = [(W - 3 * GAP - 25) / 3] * 4
CW[1] = 25
BANDH = 2.3                                   # 2단계 칸 아래 교감도 색 띠 자리
for i, (t, img) in enumerate(STAGES):
    x, cw = L + sum(CW[:i]) + i * GAP, CW[i]
    pw = cw - 2 * PAD
    text(x, b + .35, cw, 1.35, f"**{t}**", 30, name=f"단계{i + 1}", bc=NAVY)
    rule(x, x + cw, b + 1.75, 2.25, RULE)
    box(x, FY, cw, FH, fill="FFFFFF", line=NAVY if i == 0 else HAIR, lw=2 if i == 0 else 1, shape=MSO_SHAPE.RECTANGLE, name=f"틀{i + 1}")
    pic_fill(SHOT / img, x + PAD, FY + PAD, pw, FH - 2 * PAD - (BANDH if i == 1 else 0), f"화면{i + 1}")
    if i < 3:
        seg(x + cw + .2, FY + FH / 2, x + cw + GAP - .2, FY + FH / 2, color=RULE, w=2.25, arrow=True, name=f"단계화살표{i + 1}")

# 교감도 색 띠: 얼굴 색은 교감도를 따른다(web/js/face.js tint: 색상 0°(빨강)~125°(초록), 채도 88%, 밝기 64%).
# 단계 경계 33·50·67·83과 이름은 lab/rules/client_plan.py STAGE_LABEL
import colorsys
x0 = L + CW[0] + GAP + PAD
bw = CW[1] - 2 * PAD
by = FY + FH - PAD - BANDH + .22
text(x0, by, bw, .7, "**얼굴 색 = 교감도**  내담자가 마음을 연 정도, 0 빨강 → 100 초록", 17, name="띠_제목", color=GRAY, bc=INK)
yb2 = by + .72
NSEG = 60
for k in range(NSEG):
    g = 100 * (k + .5) / NSEG
    r_, g_, b_ = colorsys.hls_to_rgb(125 * g / 100 / 360, .64, .88)
    box(x0 + bw * k / NSEG, yb2, bw / NSEG + .02, .5, fill="%02X%02X%02X" % (round(r_ * 255), round(g_ * 255), round(b_ * 255)),
        line=None, shape=MSO_SHAPE.RECTANGLE, name="띠")
ZONES = [(0, 33, "경계"), (33, 50, "망설임"), (50, 67, "조금씩 참여"), (67, 83, "솔직해짐"), (83, 100, "깊이 엶")]
for a0, a1, lab in ZONES:
    if a0:
        seg(x0 + bw * a0 / 100, yb2 - .08, x0 + bw * a0 / 100, yb2 + .58, color="FFFFFF", w=1.5, name="띠_경계")
    text(x0 + bw * a0 / 100, yb2 + .5, bw * (a1 - a0) / 100, .75, lab, 16, name="띠_단계", align="c", color=GRAY)

# 1번 화면(내담자 고르기)에서 나오는 말풍선: 그 내담자를 만든 과정
import math


def bubble(x, y, w, h, tx, ty, tw=2.6, r=.7, fill="EAF0FA", line=NAVY):
    pts = []
    for cx0, cy0, a0 in ((x + r, y + r, 180), (x + w - r, y + r, 270), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90)):
        pts += [(cx0 + r * math.cos(math.radians(a0 + k * 9)), cy0 + r * math.sin(math.radians(a0 + k * 9))) for k in range(11)]
        if a0 == 180:
            pts += [(tx - tw / 2, y), (tx, ty), (tx + tw / 2, y)]
    fb = SH.build_freeform(Cm(pts[0][0]), Cm(pts[0][1]), scale=1.0)
    fb.add_line_segments([(Cm(a), Cm(c0)) for a, c0 in pts[1:]], close=True)
    f = fb.convert_to_shape()
    f.name, f.shadow.inherit = "말풍선", False
    f.fill.solid()
    f.fill.fore_color.rgb = rgb(fill)
    f.line.color.rgb, f.line.width = rgb(line), Pt(2)


# 교감도 근거 줄(2~4단계 아래). 근거: docs/저항값_기준.md(규칙 3.7.0, 교감도 = 100 − 저항값),
#   docs/research/발표근거/I_점진적공개.md(MENTAL-TRUST 2025: 실제 상담 212회기, 신뢰 1~4점, 평균 상승 +0.5칸·하락 −1.03칸), PatientAct(한 칸 0.25 = 8)
TX, TY, TH = L + CW[0] + GAP, FY + FH + .25, 2.0
TW = R - TX
box(TX, TY, TW, TH, fill="EEF2F8", line=None, shape=MSO_SHAPE.RECTANGLE, name="교감도근거_띠")
TRUST = [(.32, "**교감도 근거**: 실제 상담 신뢰 연구", NAVY,
          "212회기의 내담자 신뢰 1~4점(MENTAL-TRUST 2025)을 0~100으로 옮김. 같은 질문을 되풀이해도 열리지 않는다."),
         (.34, "**오를 때: 조금씩 ▲8~17**", "2E7D4F",
          "경계할 때 받아 주기, 아직 말 안 한 마음 짚기, 털어놓은 직후 인정. ▲8은 1~4점 척도의 ¼칸(PatientAct)."),
         (.34, "**내릴 때: 바로, 크게 ▼8~33**", "B0541F",
          "허락 없는 조언·다시 캐묻기 ▼8~17, 비난·판단 ▼25~33. 실제 상담의 평균 하락은 1칸(▼33).")]
xx = TX + .4
for k, (fr, head, col, body) in enumerate(TRUST):
    cw2 = (TW - .8) * fr
    if k:
        seg(xx - .2, TY + .3, xx - .2, TY + TH - .3, color=RULE, w=1, name="교감도근거_칸")
    text(xx, TY + .1, cw2 - .4, TH - .2, [(head, 19), (body, 15.5)], 19, name="교감도근거", color=GRAY, bc=col, anchor="t")
    xx += cw2
BX, BW, BY = L - .6, W + 1.2, TY + TH + .3
bubble(BX, BY, BW, 3.85, L + CW[0] / 2, FY + FH + .02)
NG = 1.1
NW = (W - .4 - 8 * NG) / 9
# 페르소나 생성 단계. 근거: 데이터 docs/research/12_심리상담데이터_분석.md(1,227회기), 진단 기준 content/clinical_criteria.yaml,
# 설문 lab/persona/surveys.py·config/constants/persona.yaml(3번, 차이 4점 이하), 규칙 검사 lab/persona/card.py(진단명·전문 용어)
NODES = [("실제 상담 데이터", "AI허브 1,227회기", False), ("말투·흐름 뽑기", "상태별 길이·습관", False),
         ("진단 기준 맞추기", "DSM-5-TR 증상·기간", False), ("설문 점수 정하기", "PHQ-9·GAD-7 등", False),
         ("인물 카드 쓰기", "숨긴 이야기·속믿음", False), ("규칙 검사", "진단명·전문 용어 금지", False),
         ("AI가 설문 응답", "Claude Sonnet 5.5", False), ("점수대 확인", "3번 모두 목표 안", False), ("연습 내담자", "기본 7명", False)]
NY, NH = BY + .35, 1.95
cx = []
for i, (t, s2, voice) in enumerate(NODES):
    x = L + .2 + i * (NW + NG)
    bx = box(x, NY, NW, NH, fill="FFFFFF", line=RULE if voice else NAVY, lw=1.5, dash=voice, shape=MSO_SHAPE.RECTANGLE, name=f"마디{i + 1}")
    fill_text(bx, [(f"**{t}**", 24)] + ([(s2, 18)] if s2 else []), 25, align="c", color=GRAY, bc=GRAY if voice else INK)
    cx.append(x + NW / 2)
    if i < 8:
        seg(x + NW + .12, NY + NH / 2, x + NW + NG - .12, NY + NH / 2, color=NAVY, w=2, arrow=True, name=f"마디화살표{i + 1}")
yb = NY + NH + .6
seg(cx[7], NY + NH, cx[7], yb, color=NAVY, w=2, name="되돌림1")
seg(cx[7], yb, cx[4], yb, color=NAVY, w=2, name="되돌림2")
seg(cx[4], yb, cx[4], NY + NH, color=NAVY, w=2, arrow=True, name="되돌림3")
text(cx[7] + .3, yb - .48, R - cx[7] - .5, .9, "어긋나면 다시 씀", 19, name="되돌림글", color=GRAY)
LPW = 2.05  # 전등은 사용자가 뺌. 주 글 폭은 그대로
text(L + .4, yb + .02, cx[7] - L - .7, .95, "데이터: AI허브 '심리상담 데이터' 1,227회기 · 진단 기준: DSM-5-TR(팀 요약) · 설문: **PHQ-9·GAD-7·ASRM·AUDIT**를 3번 물어 평균이 목표 안, 차이 4점 이하면 통과",
     17, name="말풍선_주", align="l", color=GRAY)

# ── 활용방안 및 기대효과 ───────────────────────────────────
b = B0[4] + .3                                # 늘린 0.7cm 가운데 0.3은 위, 0.4는 아래 여백
COLS5 = [(15.4, 0), (22.0, 5.0), (37.4, 7.6)]          # (칸 너비, 숫자 칸 너비)
G5 = (W - sum(w for w, _ in COLS5)) / 2
RH5 = 1.86
x = L
for (w5, nw), (t, rows) in zip(COLS5, (
    ("활용 방안", [("", "상담 실습 수업", "모두 같은 내담자를 만나 비교"),
              ("", "지도가 없는 날", "혼자 연습하고 말마다 피드백"),
              ("", "새 상담원 교육", "자살예방 상담전화 109 등"),
              ("", "다음 단계", "음성 대화, 수련생의 연습 전후 비교")]),
    ("기대 효과", [("76%", "되짚는 말 증가", "피드백을 끈 뒤에도. Tanana 외 2019"),
              ("19.6%", "대화 속 공감 증가", "AI 피드백을 받은 사람. Sharma 외 2023"),
              ("9.4%p", "중도 이탈 차이 줄이기", "수련생 26.6%, 경력 상담사 17.2%. 앞으로 잴 값"),
              ("1,500원", "실제 길이 한 회기 연습 비용", "사람이 연기하면 44만 원. Rogers 외 2014")]),
    ("사업성", [("10억 원", "이미 쓰는 돈: 수련생이 지도자에게 내는 한 해 의무 지도비", "2025년 새 상담심리사 543명의 의무 지도 11,110회 × 9만 원. 한국상담심리학회, 수련 기관 공고"),
             ("80억 원", "시장 크기: 상담심리학회 회원이 모두 구독할 때 한 해 매출", "회원 4만 8천 명(2025.11) × 월 13,900원(상담사용 AI 마음토스의 시작 요금) × 12달"),
             ("4억 원", "첫 목표: 회원 100명 중 5명이 구독할 때 한 해 매출", "4만 8천 명 중 2,400명. AI 비용 1억 7천만 원(한 달 4회기 × 1,500원)을 빼면 2억 3천만 원 남음"),
             ("330만 달러", "해외 사례: 상담원 훈련 AI가 받은 투자", "위기상담원이 AI와 연습하는 ReflexAI, 2023년 8월 발표")]))):
    sub(x, b + .28, w5, t)
    rule(x, x + w5, b + 1.6, 2.25, RULE)
    for k, (num, a, c2) in enumerate(rows):
        y = b + 1.65 + k * RH5
        if k:
            rule(x, x + w5, y)
        if num:
            text(x, y, nw, RH5, f"**{num}**", 29, name="활용_숫자", bc=NAVY)
        text(x + nw, y, w5 - nw, RH5, [(f"**{a}**", 24), (c2, 18)], 24, sp=.9, name="활용글", bc=INK, color=GRAY)
    x += w5 + G5

_t = list(slide.shapes)[6].text_frame.paragraphs[0].runs[0]
_t.text, _t.font.size = f"{NAME}(Hearsal): AI 내담자와 하는 상담 연습", Pt(80)
_p = list(slide.shapes)[6].text_frame.paragraphs[1]
_p.runs[0].text = "AI 내담자와 상담을 연습하고 바로 피드백받는 서비스"
for _r in _p.runs[1:]:
    _r.text = ""
list(slide.shapes)[2].text_frame.paragraphs[0].runs[0].text = "팀원 : 강명수 · 박준혁 · 유호준(팀장) · 장승연 / 지도교수 : 정진우 / 산업체멘토 : 송환구"

# ── 양식 글자(팀·제목·역할)도 같은 글꼴로 ───────────────────
for sh in list(slide.shapes)[1:7]:
    for p in sh.text_frame.paragraphs:
        for r in p.runs:
            heavy = bool(r.font.bold or (r.font.name and "Bold" in r.font.name))
            rpr = r._r.get_or_add_rPr()
            for e in list(rpr):
                if e.tag in (qn("a:latin"), qn("a:ea"), qn("a:cs"), qn("a:sym")):
                    rpr.remove(e)
            for tag in ("a:latin", "a:ea", "a:cs"):
                etree.SubElement(rpr, qn(tag)).set("typeface", FONT)
            r.font.bold = heavy


# 역할 두 칸: 이름·학과·맡은 일을 같은 세로줄에, 두 칸의 첫 줄 높이도 같게
for idx, x, w, tabs, rows in (
        (5, 14.4, 28.6, (5.4, 13.3), [("강명수", "인공지능융합학부", "페르소나 생성, 검증"), ("박준혁", "컴퓨터AI학부", "IoT(벽시계 전등), 화면"),
                                  ("유호준(팀장)", "컴퓨터AI학부", "대화 엔진, 반응 규칙, 상담 평가"), ("장승연", "컴퓨터공학전공", "서류 작성")]),
        (4, 46.4, 28.6, (5.4, 9.0), [("지도교수", "정진우", "개발 방향 제안, 피드백"), ("산업체 멘토", "송환구", "개발 방향 제안, 피드백")])):
    sh = list(slide.shapes)[idx]
    sh.left, sh.top, sh.width, sh.height = Cm(x), Cm(105.35 + ROLE_DOWN + ROLE_CUT), Cm(w), Cm(5.05)
    tf = sh.text_frame
    for p in list(tf.paragraphs)[1:]:
        p._p.getparent().remove(p._p)
    for r in list(tf.paragraphs[0].runs):
        r._r.getparent().remove(r._r)
    fill_text(sh, [f"**{a}**\t{b}\t{c}" for a, b, c in rows], 24, anchor="m", sp=1.0, after=2, bc=INK)
    for p in tf.paragraphs:
        pr = p._p.get_or_add_pPr()
        tl = etree.SubElement(pr, qn("a:tabLst"))
        for t in tabs:
            e = etree.SubElement(tl, qn("a:tab"))
            e.set("pos", str(int(Cm(t))))
            e.set("algn", "l")

prs.save(str(OUT))
print("저장", OUT)
