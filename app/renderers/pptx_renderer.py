"""PPTX 渲染器：结构化 JSON -> .pptx (python-pptx)

设计约定：
- 深色标题页 + 浅色内容页（三明治结构），首尾页角落用深色圆做呼应装饰
- 主色 navy + 强调色 gold（要点编号、分隔线、页码），避免通篇死板项目符号
- 要点用编号色块代替 "•"；超过 4 条自动分两栏，避免文字墙
- 内容页按实际填了哪些字段（stats/paragraphs/bullets/table/chart）依次叠放，不强行套同一版式
"""
import math

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION

from ..schema import ChartBlock, DocumentContent, Section

# Midnight Executive 配色
NAVY = RGBColor(0x1E, 0x27, 0x61)
NAVY_DEEP = RGBColor(0x16, 0x1D, 0x4A)  # 装饰圆用，比 NAVY 再深一档，做层次
ICE = RGBColor(0xCA, 0xDC, 0xFC)
LIGHT = RGBColor(0xF2, 0xF5, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARK_TEXT = RGBColor(0x21, 0x21, 0x21)
MUTED = RGBColor(0x5A, 0x63, 0x7A)
ACCENT = RGBColor(0xC9, 0x8A, 0x3D)  # 强调金，用于要点编号/分隔线/页码

SLIDE_W, SLIDE_H = Inches(13.333), Inches(7.5)  # 16:9
CONTENT_LEFT = Inches(1.0)
CONTENT_W = Inches(11.3)
BODY_FONT = "Calibri"
CJK_FONT = "Microsoft YaHei"

CHART_TYPE_MAP = {
    "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "pie": XL_CHART_TYPE.PIE,
}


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


def _flat_shape(slide, shape_type, left, top, width, height, color):
    shape = slide.shapes.add_shape(shape_type, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def _corner_deco(slide, left, top, color=NAVY_DEEP, d=Inches(5.0)):
    """左上/右下角的大圆装饰，营造首尾呼应，不抢内容风头。"""
    _flat_shape(slide, MSO_SHAPE.OVAL, left, top, d, d, color)


def _accent_rule(slide, left, top, width=Inches(0.6), height=Pt(4)):
    _flat_shape(slide, MSO_SHAPE.RECTANGLE, left, top, width, height, ACCENT)


def _footer(slide, page_no, total):
    tf = _textbox(slide, SLIDE_W - Inches(1.7), SLIDE_H - Inches(0.45), Inches(1.4), Inches(0.32))
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    r = p.add_run()
    r.text = f"{page_no:02d} / {total:02d}"
    _set_font(r, 10, MUTED)


def _title_slide(prs, content: DocumentContent):
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    _bg(slide, NAVY)
    d = Inches(5.0)
    _corner_deco(slide, SLIDE_W - Emu(int(d * 0.5)), SLIDE_H - Emu(int(d * 0.5)), d=d)

    _accent_rule(slide, Inches(1.0), Inches(2.4), Inches(0.8))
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
        card = _flat_shape(slide, MSO_SHAPE.RECTANGLE, x, top, card_w, Inches(1.7), ICE)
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
            cell.fill.fore_color.rgb = WHITE if i % 2 else LIGHT
            for p in cell.text_frame.paragraphs:
                for r in p.runs:
                    _set_font(r, 12, DARK_TEXT)


def _chart(slide, chart: ChartBlock, top, height=Inches(4.2)):
    data = CategoryChartData()
    data.categories = chart.categories
    for s in chart.series:
        data.add_series(s.name, s.values)
    xl_type = CHART_TYPE_MAP.get(chart.type, XL_CHART_TYPE.COLUMN_CLUSTERED)
    frame = slide.shapes.add_chart(xl_type, Inches(1.0), top, Inches(11.3), height, data)
    gc = frame.chart
    gc.font.size = Pt(12)
    gc.font.name = CJK_FONT
    if len(chart.series) > 1 or chart.type == "pie":
        gc.has_legend = True
        gc.legend.position = XL_LEGEND_POSITION.BOTTOM
        gc.legend.include_in_layout = False
        gc.legend.font.size = Pt(11)
    else:
        gc.has_legend = False


def _bullet_chip(slide, left, top, label):
    d = Inches(0.32)
    chip = _flat_shape(slide, MSO_SHAPE.OVAL, left, top, d, d, ACCENT)
    tf = chip.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    _set_font(r, 12, WHITE, bold=True)


def _bullets_column(slide, bullets, left, top, width, start_idx):
    """一栏要点：每条前面配一个编号色块，取代死板的 "•"。"""
    row_h = Inches(0.62)
    chip_d = Inches(0.32)
    for i, b in enumerate(bullets):
        y = Emu(int(top + i * row_h))
        _bullet_chip(slide, left, Emu(int(y + Inches(0.04))), str(start_idx + i))
        tf = _textbox(
            slide, Emu(int(left + chip_d + Inches(0.18))), y,
            Emu(int(width - chip_d - Inches(0.18))), row_h,
        )
        r = tf.paragraphs[0].add_run()
        r.text = b
        _set_font(r, 15, DARK_TEXT)
    return Emu(int(row_h * len(bullets)))


def _bullets_block(slide, bullets, top):
    """要点多于 4 条自动分两栏，避免一整列文字墙。"""
    n = len(bullets)
    if n > 4:
        half = math.ceil(n / 2)
        col_w = Emu(int((CONTENT_W - Inches(0.5)) / 2))
        h_left = _bullets_column(slide, bullets[:half], CONTENT_LEFT, top, col_w, 1)
        _bullets_column(
            slide, bullets[half:], Emu(int(CONTENT_LEFT + col_w + Inches(0.5))), top, col_w, half + 1
        )
        return h_left
    return _bullets_column(slide, bullets, CONTENT_LEFT, top, CONTENT_W, 1)


def _content_slide(prs, sec: Section, page_no: int, total: int):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide, WHITE)
    _corner_deco(slide, SLIDE_W - Inches(2.6), SLIDE_H - Inches(2.6), color=LIGHT, d=Inches(4.2))

    tf = _textbox(slide, CONTENT_LEFT, Inches(0.55), CONTENT_W, Inches(0.9))
    run = tf.paragraphs[0].add_run()
    run.text = sec.heading
    _set_font(run, 32, NAVY, bold=True)
    _accent_rule(slide, CONTENT_LEFT, Inches(1.42))

    y = Inches(1.75)
    if sec.stats:
        _stat_cards(slide, sec.stats[:4], y)
        y = Emu(int(y + Inches(2.0)))

    if sec.paragraphs:
        para_h = Emu(int(Inches(0.5) * len(sec.paragraphs) + Inches(0.3)))
        body = _textbox(slide, CONTENT_LEFT, y, CONTENT_W, para_h)
        first = True
        for para in sec.paragraphs:
            p = body.paragraphs[0] if first else body.add_paragraph()
            first = False
            r = p.add_run()
            r.text = para
            _set_font(r, 15, DARK_TEXT)
            p.space_after = Pt(10)
        y = Emu(int(y + Inches(0.5) * len(sec.paragraphs) + Inches(0.3)))

    if sec.bullets:
        used_h = _bullets_block(slide, sec.bullets, y)
        y = Emu(int(y + used_h + Inches(0.25)))

    if sec.table:
        _table(slide, sec.table, y)
        y = Emu(int(y + Inches(0.4) * (len(sec.table.rows) + 1) + Inches(0.3)))

    if sec.chart:
        remaining = Emu(int(SLIDE_H - y - Inches(0.6)))
        _chart(slide, sec.chart, y, height=max(Inches(2.0), min(Inches(4.0), remaining)))

    if sec.notes:
        slide.notes_slide.notes_text_frame.text = sec.notes

    _footer(slide, page_no, total)


def _closing_slide(prs, content: DocumentContent):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide, NAVY)
    d = Inches(5.0)
    _corner_deco(slide, -Emu(int(d * 0.5)), -Emu(int(d * 0.5)), d=d)
    tf = _textbox(slide, Inches(1.0), Inches(3.2), Inches(11.3), Inches(1.2))
    r = tf.paragraphs[0].add_run()
    r.text = "Thank You"
    _set_font(r, 40, WHITE, bold=True)


def render(content: DocumentContent, out_path: str) -> str:
    prs = Presentation()
    prs.slide_width, prs.slide_height = SLIDE_W, SLIDE_H
    _title_slide(prs, content)
    total = len(content.sections) + 2  # 含首尾页
    for i, sec in enumerate(content.sections, start=2):
        _content_slide(prs, sec, i, total)
    _closing_slide(prs, content)
    prs.save(out_path)
    return out_path
