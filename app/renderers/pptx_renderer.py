"""PPTX 渲染器：结构化 JSON -> .pptx (python-pptx)

设计约定（避免 AI 味模板）：
- 深色标题页 + 浅色内容页（三明治结构）
- 一种主色 + 一个强调色，不用装饰色条/标题下划线
- 大数字 stat 卡片、左对齐正文、标题 36pt+
"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

from ..schema import DocumentContent, Section

# Midnight Executive 配色
NAVY = RGBColor(0x1E, 0x27, 0x61)
ICE = RGBColor(0xCA, 0xDC, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARK_TEXT = RGBColor(0x21, 0x21, 0x21)
MUTED = RGBColor(0x5A, 0x63, 0x7A)

SLIDE_W, SLIDE_H = Inches(13.333), Inches(7.5)  # 16:9
BODY_FONT = "Calibri"
CJK_FONT = "Microsoft YaHei"


def _set_font(run, size, color, bold=False, font=BODY_FONT):
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.bold = bold
    run.font.name = font
    # 东亚字体需单独设置
    rPr = run._r.get_or_add_rPr()
    ea = rPr.makeelement(
        "{http://schemas.openxmlformats.org/drawingml/2006/main}ea", {"typeface": CJK_FONT}
    )
    rPr.append(ea)


def _bg(slide, color):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color


def _textbox(slide, left, top, width, height):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    return tf


def _title_slide(prs, content: DocumentContent):
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    _bg(slide, NAVY)
    tf = _textbox(slide, Inches(1.0), Inches(2.6), Inches(11.3), Inches(1.6))
    run = tf.paragraphs[0].add_run()
    run.text = content.title
    _set_font(run, 44, WHITE, bold=True)
    if content.subtitle:
        tf2 = _textbox(slide, Inches(1.0), Inches(4.3), Inches(11.3), Inches(0.8))
        r2 = tf2.paragraphs[0].add_run()
        r2.text = content.subtitle
        _set_font(r2, 20, ICE)
    if content.author:
        tf3 = _textbox(slide, Inches(1.0), Inches(6.5), Inches(11.3), Inches(0.5))
        r3 = tf3.paragraphs[0].add_run()
        r3.text = content.author
        _set_font(r3, 12, ICE)


def _stat_cards(slide, stats, top):
    n = len(stats)
    total_w = Inches(11.3)
    gap = Inches(0.4)
    card_w = Emu(int((total_w - gap * (n - 1)) / n))
    left = Inches(1.0)
    for i, s in enumerate(stats):
        x = Emu(int(left + i * (card_w + gap)))
        card = slide.shapes.add_shape(1, x, top, card_w, Inches(1.7))  # 1 = rectangle
        card.fill.solid()
        card.fill.fore_color.rgb = ICE
        card.line.fill.background()
        tf = card.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.15)
        p1 = tf.paragraphs[0]
        p1.alignment = PP_ALIGN.CENTER
        r1 = p1.add_run()
        r1.text = s.value
        _set_font(r1, 40, NAVY, bold=True)
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        r2 = p2.add_run()
        r2.text = s.label
        _set_font(r2, 12, MUTED)


def _table(slide, tbl, top):
    rows = len(tbl.rows) + 1
    cols = max(len(tbl.headers), 1)
    shape = slide.shapes.add_table(rows, cols, Inches(1.0), top, Inches(11.3), Inches(0.4) * rows)
    t = shape.table
    for j, h in enumerate(tbl.headers):
        cell = t.cell(0, j)
        cell.text = h
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        for p in cell.text_frame.paragraphs:
            for r in p.runs:
                _set_font(r, 13, WHITE, bold=True)
    for i, row in enumerate(tbl.rows, start=1):
        for j, val in enumerate(row[:cols]):
            cell = t.cell(i, j)
            cell.text = str(val)
            cell.fill.solid()
            cell.fill.fore_color.rgb = WHITE if i % 2 else RGBColor(0xF2, 0xF5, 0xFC)
            for p in cell.text_frame.paragraphs:
                for r in p.runs:
                    _set_font(r, 12, DARK_TEXT)


def _content_slide(prs, sec: Section):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide, WHITE)
    tf = _textbox(slide, Inches(1.0), Inches(0.55), Inches(11.3), Inches(0.9))
    run = tf.paragraphs[0].add_run()
    run.text = sec.heading
    _set_font(run, 32, NAVY, bold=True)

    y = Inches(1.7)
    if sec.stats:
        _stat_cards(slide, sec.stats[:4], y)
        y = Emu(int(y + Inches(2.0)))

    body = _textbox(slide, Inches(1.0), y, Inches(11.3), Emu(int(SLIDE_H - y - Inches(0.6))))
    first = True
    for para in sec.paragraphs:
        p = body.paragraphs[0] if first else body.add_paragraph()
        first = False
        r = p.add_run()
        r.text = para
        _set_font(r, 15, DARK_TEXT)
        p.space_after = Pt(10)
    for b in sec.bullets:
        p = body.paragraphs[0] if first else body.add_paragraph()
        first = False
        r = p.add_run()
        r.text = "•  " + b
        _set_font(r, 16, DARK_TEXT)
        p.space_after = Pt(12)

    if sec.table:
        rows_used = len(sec.paragraphs) + len(sec.bullets)
        t_top = Emu(int(y + Inches(0.45) * max(rows_used, 0) + (Inches(0.2) if rows_used else 0)))
        _table(slide, sec.table, t_top)

    if sec.notes:
        slide.notes_slide.notes_text_frame.text = sec.notes


def _closing_slide(prs, content: DocumentContent):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide, NAVY)
    tf = _textbox(slide, Inches(1.0), Inches(3.2), Inches(11.3), Inches(1.2))
    r = tf.paragraphs[0].add_run()
    r.text = "Thank You"
    _set_font(r, 40, WHITE, bold=True)


def render(content: DocumentContent, out_path: str) -> str:
    prs = Presentation()
    prs.slide_width, prs.slide_height = SLIDE_W, SLIDE_H
    _title_slide(prs, content)
    for sec in content.sections:
        _content_slide(prs, sec)
    _closing_slide(prs, content)
    prs.save(out_path)
    return out_path
