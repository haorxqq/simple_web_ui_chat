"""PDF 渲染器：结构化 JSON -> .pdf (reportlab / Platypus)

中文支持：优先内嵌 TTF/TTC 字体（PDF 自包含，任何阅读器都能正确显示），
通过 DOCGEN_PDF_FONT 指定字体文件路径，否则在常见系统路径中自动探测；
全部失败时回退到 CID 字体 STSong-Light（不内嵌，依赖阅读器字体包，仅兜底）。
部署建议：镜像里 COPY 一个开源中文字体（如 NotoSansCJK / 阿里巴巴普惠体）。
"""
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ..schema import DocumentContent

_FONT_CANDIDATES = [
    os.getenv("DOCGEN_PDF_FONT", ""),
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "C:/Windows/Fonts/msyh.ttc",
]


def _register_font() -> str:
    for path in _FONT_CANDIDATES:
        if path and os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont("CJK", path, subfontIndex=0))
                return "CJK"
            except Exception:
                continue
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light"


FONT = _register_font()

NAVY = colors.HexColor("#1E2761")
MUTED = colors.HexColor("#5A637A")
LIGHT = colors.HexColor("#F2F5FC")

S_TITLE = ParagraphStyle("t", fontName=FONT, fontSize=26, leading=34, textColor=NAVY)
S_SUB = ParagraphStyle("s", fontName=FONT, fontSize=13, leading=18, textColor=MUTED)
S_H2 = ParagraphStyle("h2", fontName=FONT, fontSize=16, leading=22, textColor=NAVY, spaceBefore=14, spaceAfter=6)
S_BODY = ParagraphStyle("b", fontName=FONT, fontSize=10.5, leading=17)
S_BULLET = ParagraphStyle("bl", fontName=FONT, fontSize=10.5, leading=16)
S_STAT_V = ParagraphStyle("sv", fontName=FONT, fontSize=20, leading=24, textColor=NAVY, alignment=1)
S_STAT_L = ParagraphStyle("sl", fontName=FONT, fontSize=8.5, leading=12, textColor=MUTED, alignment=1)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render(content: DocumentContent, out_path: str) -> str:
    doc = SimpleDocTemplate(
        out_path, pagesize=A4,
        leftMargin=22 * mm, rightMargin=22 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
        title=content.title, author=content.author or "",
    )
    story = [Paragraph(_esc(content.title), S_TITLE)]
    if content.subtitle:
        story += [Spacer(1, 4), Paragraph(_esc(content.subtitle), S_SUB)]
    if content.author:
        story += [Spacer(1, 2), Paragraph(_esc(content.author), S_SUB)]
    story += [Spacer(1, 8), HRFlowable(width="100%", thickness=1, color=NAVY), Spacer(1, 6)]

    for sec in content.sections:
        if sec.heading:
            story.append(Paragraph(_esc(sec.heading), S_H2))
        if sec.stats:
            cells = [[Paragraph(_esc(s.value), S_STAT_V) for s in sec.stats[:4]],
                     [Paragraph(_esc(s.label), S_STAT_L) for s in sec.stats[:4]]]
            t = Table(cells, colWidths=[(doc.width) / min(len(sec.stats), 4)] * min(len(sec.stats), 4))
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                ("TOPPADDING", (0, 0), (-1, 0), 10),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 10),
            ]))
            story += [t, Spacer(1, 8)]
        for para in sec.paragraphs:
            story += [Paragraph(_esc(para), S_BODY), Spacer(1, 5)]
        if sec.bullets:
            story.append(ListFlowable(
                [ListItem(Paragraph(_esc(b), S_BULLET)) for b in sec.bullets],
                bulletType="bullet", bulletFontName=FONT, leftIndent=14,
            ))
            story.append(Spacer(1, 5))
        if sec.table and sec.table.headers:
            data = [[Paragraph(_esc(h), ParagraphStyle("th", parent=S_BODY, textColor=colors.white)) for h in sec.table.headers]]
            data += [[Paragraph(_esc(str(c)), S_BODY) for c in row] for row in sec.table.rows]
            t = Table(data, colWidths=[doc.width / len(sec.table.headers)] * len(sec.table.headers))
            style = [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9CEDD")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
            for i in range(1, len(data)):
                if i % 2 == 0:
                    style.append(("BACKGROUND", (0, i), (-1, i), LIGHT))
            t.setStyle(TableStyle(style))
            story += [Spacer(1, 3), t, Spacer(1, 8)]

    doc.build(story)
    return out_path
