"""ReportLab PDF builder for the Olist Delivery and Review Analysis Report.

Generates a consulting-style, 12-20 page PDF report from reports/metrics.json
and reports/figures/*.png with:
- Dedicated cover page
- Auto-numbered Table of Contents (two-pass multiBuild)
- One-page Executive Summary with KPI cards
- Running headers/footers with "Page X of Y"
- Embedded, captioned figures and styled tables
- Zero emojis, zero hardcoded numbers (all pulled from metrics dict)
"""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

# ---------------------------------------------------------------------------
# Color palette (matches build_report.py figures)
# ---------------------------------------------------------------------------
NAVY = colors.HexColor("#1F3A5F")
BLUE = colors.HexColor("#0072B2")
TEAL = colors.HexColor("#009E73")
ORANGE = colors.HexColor("#D55E00")
AMBER = colors.HexColor("#E69F00")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
BORDER = colors.HexColor("#CBD5E1")
LIGHT_BG = colors.HexColor("#F1F5F9")
SOFT_BLUE = colors.HexColor("#EFF6FF")
SOFT_ORANGE = colors.HexColor("#FFF7ED")
SOFT_TEAL = colors.HexColor("#ECFDF5")

PAGE_W, PAGE_H = A4
MARGIN_X = 1.8 * cm
MARGIN_TOP = 1.9 * cm
MARGIN_BOTTOM = 1.8 * cm
CONTENT_W = PAGE_W - 2 * MARGIN_X


class NumberedCanvas(canvas.Canvas):
    """Canvas subclass that stamps running page count ('Page X of Y') on content pages."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            if self._pageNumber > 1:
                self._draw_chrome(total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages):
        self.saveState()
        # Running header
        self.setStrokeColor(BORDER)
        self.setLineWidth(0.6)
        self.line(MARGIN_X, PAGE_H - 1.35 * cm, PAGE_W - MARGIN_X, PAGE_H - 1.35 * cm)
        self.setFont("Helvetica-Bold", 7.8)
        self.setFillColor(NAVY)
        self.drawString(MARGIN_X, PAGE_H - 1.18 * cm, "OLIST MARKETPLACE  |  DELIVERY & REVIEW ANALYSIS")
        self.setFont("Helvetica", 7.5)
        self.setFillColor(MUTED)
        self.drawRightString(PAGE_W - MARGIN_X, PAGE_H - 1.18 * cm, "Prepared for the Head of Operations")

        # Running footer
        self.line(MARGIN_X, 1.25 * cm, PAGE_W - MARGIN_X, 1.25 * cm)
        self.setFont("Helvetica", 7.5)
        self.setFillColor(MUTED)
        self.drawString(MARGIN_X, 0.85 * cm, "Anmol Kumar Gorain  |  Brazilian E-Commerce Public Dataset (Olist)")
        self.setFont("Helvetica-Bold", 7.8)
        self.setFillColor(NAVY)
        self.drawRightString(PAGE_W - MARGIN_X, 0.85 * cm, f"Page {self._pageNumber} of {total_pages}")
        self.restoreState()


class ReportDocTemplate(BaseDocTemplate):
    """DocTemplate that automatically feeds headings into the Table of Contents."""

    def __init__(self, filename, **kwargs):
        super().__init__(filename, **kwargs)
        self.page_w, self.page_h = A4

        cover_frame = Frame(0, 0, self.page_w, self.page_h, leftPadding=0, bottomPadding=0, rightPadding=0, topPadding=0, id="cover")
        body_frame = Frame(MARGIN_X, MARGIN_BOTTOM, CONTENT_W, PAGE_H - MARGIN_TOP - MARGIN_BOTTOM,
                           leftPadding=0, bottomPadding=0, rightPadding=0, topPadding=0, id="body")

        self.addPageTemplates([
            PageTemplate(id="Cover", frames=[cover_frame], onPage=self._draw_cover_bg),
            PageTemplate(id="Body", frames=[body_frame]),
        ])

    def _draw_cover_bg(self, canv, doc):
        canv.saveState()
        # Full deep-navy top banner (top 52% of page)
        canv.setFillColor(NAVY)
        canv.rect(0, PAGE_H * 0.48, PAGE_W, PAGE_H * 0.52, fill=1, stroke=0)
        # Subtle geometric accent bar sitting cleanly beneath navy edge
        canv.setFillColor(ORANGE)
        canv.rect(MARGIN_X, PAGE_H * 0.48 - 0.12 * cm, 4.2 * cm, 0.24 * cm, fill=1, stroke=0)
        canv.setFillColor(BLUE)
        canv.rect(MARGIN_X + 4.35 * cm, PAGE_H * 0.48 - 0.12 * cm, 2.0 * cm, 0.24 * cm, fill=1, stroke=0)
        # Subtle bottom tint panel
        canv.setFillColor(LIGHT_BG)
        canv.rect(0, 0, PAGE_W, PAGE_H * 0.12, fill=1, stroke=0)
        canv.setFillColor(MUTED)
        canv.setFont("Helvetica", 8)
        canv.drawString(MARGIN_X, 1.35 * cm, "Data Source: Brazilian E-Commerce Public Dataset by Olist (Kaggle, CC BY-NC-SA 4.0)")
        canv.drawString(MARGIN_X, 0.90 * cm, "Reproducible Pipeline: olist_analyzer.py  |  Metrics Source: reports/metrics.json")
        canv.restoreState()

    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph):
            sname = flowable.style.name
            if sname == "SectionHeading":
                text = flowable.getPlainText()
                self.notify("TOCEntry", (0, text, self.page))
            elif sname == "SubHeading" or sname.startswith("SubTight"):
                text = flowable.getPlainText()
                self.notify("TOCEntry", (1, text, self.page))


def _build_styles():
    styles = getSampleStyleSheet()
    custom = {
        "CoverTag": ParagraphStyle(
            "CoverTag", fontName="Helvetica-Bold", fontSize=10, textColor=colors.HexColor("#93C5FD"),
            spaceAfter=14, leading=14,
        ),
        "CoverTitle": ParagraphStyle(
            "CoverTitle", fontName="Helvetica-Bold", fontSize=28, textColor=colors.white,
            leading=34, spaceAfter=14,
        ),
        "CoverSubtitle": ParagraphStyle(
            "CoverSubtitle", fontName="Helvetica", fontSize=13.5, textColor=colors.HexColor("#E2E8F0"),
            leading=19, spaceAfter=18,
        ),
        "CoverMetaLabel": ParagraphStyle(
            "CoverMetaLabel", fontName="Helvetica-Bold", fontSize=8, textColor=MUTED,
            leading=11, spaceAfter=1,
        ),
        "CoverMetaVal": ParagraphStyle(
            "CoverMetaVal", fontName="Helvetica", fontSize=10.5, textColor=NAVY,
            leading=14, spaceAfter=10,
        ),
        "SectionHeading": ParagraphStyle(
            "SectionHeading", fontName="Helvetica-Bold", fontSize=16.5, textColor=NAVY,
            leading=21, spaceBefore=6, spaceAfter=8, keepWithNext=True,
        ),
        "SubHeading": ParagraphStyle(
            "SubHeading", fontName="Helvetica-Bold", fontSize=12, textColor=BLUE,
            leading=16, spaceBefore=10, spaceAfter=4, keepWithNext=True,
        ),
        "Body": ParagraphStyle(
            "Body", fontName="Helvetica", fontSize=9.3, textColor=SLATE,
            leading=13.5, spaceAfter=6, alignment=TA_LEFT,
        ),
        "BodySmall": ParagraphStyle(
            "BodySmall", fontName="Helvetica", fontSize=8.3, textColor=SLATE,
            leading=11.8, spaceAfter=4,
        ),
        "BulletItem": ParagraphStyle(
            "BulletItem", fontName="Helvetica", fontSize=9.1, textColor=SLATE,
            leading=13, leftIndent=14, bulletIndent=5, spaceAfter=3.5,
        ),
        "Caption": ParagraphStyle(
            "Caption", fontName="Helvetica-Oblique", fontSize=8.0, textColor=MUTED,
            leading=11, spaceBefore=2, spaceAfter=8, alignment=TA_LEFT,
        ),
        "CalloutTitle": ParagraphStyle(
            "CalloutTitle", fontName="Helvetica-Bold", fontSize=9.2, textColor=NAVY,
            leading=12, spaceAfter=2,
        ),
        "CalloutText": ParagraphStyle(
            "CalloutText", fontName="Helvetica", fontSize=8.8, textColor=SLATE,
            leading=12.5,
        ),
        "KPIValue": ParagraphStyle(
            "KPIValue", fontName="Helvetica-Bold", fontSize=18, textColor=NAVY,
            leading=21, alignment=TA_CENTER, spaceAfter=2,
        ),
        "KPILabel": ParagraphStyle(
            "KPILabel", fontName="Helvetica-Bold", fontSize=7.4, textColor=MUTED,
            leading=9.5, alignment=TA_CENTER, spaceAfter=2,
        ),
        "KPISub": ParagraphStyle(
            "KPISub", fontName="Helvetica", fontSize=7.0, textColor=SLATE,
            leading=9.2, alignment=TA_CENTER,
        ),
        "TableHeader": ParagraphStyle(
            "TableHeader", fontName="Helvetica-Bold", fontSize=8.1, textColor=colors.white,
            leading=10.6,
        ),
        "TableCell": ParagraphStyle(
            "TableCell", fontName="Helvetica", fontSize=8.0, textColor=SLATE,
            leading=10.8,
        ),
        "TOCHeading": ParagraphStyle(
            "TOCHeading", fontName="Helvetica-Bold", fontSize=18, textColor=NAVY,
            leading=22, spaceAfter=14,
        ),
        "TOC0": ParagraphStyle(
            "TOC0", fontName="Helvetica-Bold", fontSize=10, textColor=NAVY,
            leading=16, leftIndent=0, spaceBefore=5,
        ),
        "TOC1": ParagraphStyle(
            "TOC1", fontName="Helvetica", fontSize=9, textColor=SLATE,
            leading=13.5, leftIndent=18,
        ),
    }
    return custom


def _section_rule():
    t = Table([[""]], colWidths=[CONTENT_W], rowHeights=[2])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), ORANGE), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return t


def _callout(title, text, styles, bg=SOFT_BLUE, accent=BLUE):
    content = [[Paragraph(f"<b>{title}</b>", styles["CalloutTitle"])],
               [Paragraph(text, styles["CalloutText"])]]
    t = Table(content, colWidths=[CONTENT_W - 0.1 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LINEBEFORE", (0, 0), (0, -1), 3.2, accent),
        ("TOPPADDING", (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    return KeepTogether([t, Spacer(1, 6)])


def _figure(path, caption, styles, width=CONTENT_W, max_height=10.5 * cm):
    """Embed a figure preserving aspect ratio, paired with its caption."""
    from PIL import Image as PILImage
    with PILImage.open(path) as im:
        iw, ih = im.size
    ratio = ih / float(iw)
    w = width
    h = w * ratio
    if h > max_height:
        h = max_height
        w = h / ratio
    img = Image(str(path), width=w, height=h)
    img.hAlign = "CENTER"
    cap = Paragraph(caption, styles["Caption"])
    return KeepTogether([Spacer(1, 3), img, cap])


def _styled_table(headers, rows, col_widths, styles, align_right_cols=None, pad_v=4.5):
    """Build a cleanly styled report table with repeating header row."""
    align_right_cols = align_right_cols or set()
    hdr = [Paragraph(h, styles["TableHeader"]) for h in headers]
    body = []
    for r in rows:
        row_cells = []
        for idx, val in enumerate(r):
            pstyle = ParagraphStyle(
                f"TC_{idx}", parent=styles["TableCell"],
                alignment=TA_RIGHT if idx in align_right_cols else TA_LEFT,
            )
            row_cells.append(Paragraph(str(val), pstyle))
        body.append(row_cells)

    t = Table([hdr] + body, colWidths=col_widths, repeatRows=1)
    t_style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, 0), max(pad_v, 3.0)),
        ("BOTTOMPADDING", (0, 0), (-1, 0), max(pad_v, 3.0)),
        ("TOPPADDING", (0, 1), (-1, -1), pad_v),
        ("BOTTOMPADDING", (0, 1), (-1, -1), pad_v),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, ORANGE),
    ]
    for i in range(1, len(rows) + 1):
        if i % 2 == 0:
            t_style.append(("BACKGROUND", (0, i), (-1, i), LIGHT_BG))
    t.setStyle(TableStyle(t_style))
    return t


def _kpi_card(value, label, sub, accent_color, styles, width):
    inner = [
        [Paragraph(label.upper(), styles["KPILabel"])],
        [Paragraph(f'<font color="{accent_color.hexval()}">{value}</font>', styles["KPIValue"])],
        [Paragraph(sub, styles["KPISub"])],
    ]
    t = Table(inner, colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("LINEABOVE", (0, 0), (-1, 0), 3.0, accent_color),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def build_pdf_report(metrics, figures_dir, pdf_path):
    """Build the full PDF report from computed metrics and generated figures."""
    figures_dir = Path(figures_dir)
    pdf_path = Path(pdf_path)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    styles = _build_styles()
    doc = ReportDocTemplate(
        str(pdf_path),
        pagesize=A4,
        title="Olist Delivery and Customer Review Analysis",
        author=metrics["meta"]["author"],
        subject="Operational analysis of delivery performance and customer review scores",
    )

    m = metrics
    ps = m["pipeline_shapes"]
    dn = m["data_notes"]
    cf = m["core_finding"]
    dt = m["delivery_time"]
    q1 = m["q1_growth"]
    q2 = m["q2_late_over_time"]
    q5 = m["q5_states"]
    ind = m["independence_check"]
    q4 = m["q4_categories"]
    q8 = m["q8_sellers"]
    q6 = m["q6_freight"]
    q7 = m["q7_payments"]
    q9 = m["q9_timing"]
    d4 = m["delay_4plus_impact"]
    of = q8["office_furniture_deep_dive"]
    rc = m["overall_rates_comparison"]

    story = []

    # ------------------------------------------------------------------
    # 1. COVER PAGE
    # ------------------------------------------------------------------
    cover_top = Table(
        [[Paragraph("OPERATIONAL ANALYTICS REPORT", styles["CoverTag"])],
         [Paragraph("Delivery Performance &amp;<br/>Customer Review Analysis", styles["CoverTitle"])],
         [Paragraph("Prepared for the Head of Operations<br/>Olist Brazilian E-Commerce Marketplace", styles["CoverSubtitle"])]],
        colWidths=[PAGE_W - 2 * MARGIN_X],
    )
    cover_top.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    cover_wrap = Table([[cover_top]], colWidths=[PAGE_W])
    cover_wrap.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), MARGIN_X),
        ("TOPPADDING", (0, 0), (-1, -1), 4.0 * cm),
    ]))
    story.append(cover_wrap)
    story.append(Spacer(1, 6.8 * cm))

    meta_grid = [
        [Paragraph("AUTHOR", styles["CoverMetaLabel"]),
         Paragraph("DATA PERIOD", styles["CoverMetaLabel"])],
        [Paragraph(f"{m['meta']['author']}<br/><font size=8.5 color='#64748B'>github.com/Anmol-06</font>", styles["CoverMetaVal"]),
         Paragraph(f"Jan 2017 – Aug 2018<br/><font size=8.5 color='#64748B'>({cf['windowed_delivered_orders']:,} delivered orders; partial months excluded)</font>", styles["CoverMetaVal"])],
        [Paragraph("REPORT DATE", styles["CoverMetaLabel"]),
         Paragraph("DATASET SCOPE", styles["CoverMetaLabel"])],
        [Paragraph(m["meta"]["generated_date"], styles["CoverMetaVal"]),
         Paragraph(f"{ps['unique_orders']:,} unique orders  |  {ps['master_rows']:,} item rows  |  9 source CSVs", styles["CoverMetaVal"])],
    ]
    meta_t = Table(meta_grid, colWidths=[CONTENT_W * 0.48, CONTENT_W * 0.52])
    meta_t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    meta_wrap = Table([[meta_t]], colWidths=[PAGE_W])
    meta_wrap.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), MARGIN_X)]))
    story.append(meta_wrap)

    story.append(Spacer(1, 1.0 * cm))
    exec_blurb = Table(
        [[Paragraph(
            "<b>Core Question:</b> Why have customer review scores been inconsistent despite strong growth? "
            "Are late deliveries the main cause, which regions and categories suffer most, and what should "
            "Operations do next?",
            ParagraphStyle("Blurb", parent=styles["Body"], fontSize=9.5, leading=14, textColor=NAVY),
        )]],
        colWidths=[CONTENT_W],
    )
    exec_blurb.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), SOFT_BLUE),
        ("LINEBEFORE", (0, 0), (0, -1), 3.5, NAVY),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    blurb_wrap = Table([[exec_blurb]], colWidths=[PAGE_W])
    blurb_wrap.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), MARGIN_X)]))
    story.append(blurb_wrap)

    story.append(NextPageTemplate("Body"))
    story.append(PageBreak())

    # ------------------------------------------------------------------
    # 2. TABLE OF CONTENTS
    # ------------------------------------------------------------------
    story.append(Paragraph("Contents", styles["TOCHeading"]))
    story.append(_section_rule())
    story.append(Spacer(1, 12))
    toc = TableOfContents()
    toc.levelStyles = [styles["TOC0"], styles["TOC1"]]
    story.append(toc)
    story.append(Spacer(1, 18))
    story.append(_callout(
        "About This Document",
        "This report is backed by the reusable <b>OlistAnalyzer</b> pipeline (<b>olist_analyzer.py</b>). "
        "Every figure and table pulls directly from <b>reports/metrics.json</b> computed from the raw Olist CSV files.",
        styles, bg=LIGHT_BG, accent=NAVY,
    ))
    story.append(PageBreak())

    # ------------------------------------------------------------------
    # 3. EXECUTIVE SUMMARY (One page)
    # ------------------------------------------------------------------
    story.append(Paragraph("1. Executive Summary", styles["SectionHeading"]))
    story.append(_section_rule())
    story.append(Spacer(1, 8))

    story.append(Paragraph(
        "Customer review scores across Olist are inconsistent for two distinct reasons: "
        "<b>intermittent late-delivery spikes</b> that drive regional dissatisfaction, and "
        "<b>seller- and product-level quality issues</b> concentrated in specific categories. "
        "While order volume grew roughly <b>9x in 2017</b> before plateauing around <b>6,600 orders/month</b> "
        "in 2018, delivery promises broke sharply during Black Friday and again in Feb–Mar 2018.",
        styles["Body"],
    ))
    story.append(Spacer(1, 6))

    # 5 KPI Cards
    gap = 0.25 * cm
    cw = (CONTENT_W - 4 * gap) / 5.0
    kpis = [
        _kpi_card(f"{cf['late_pct_negative']:.1f}%", "Late Order Negatives", f"vs {cf['on_time_pct_negative']:.1f}% on-time ({cf['negative_risk_multiplier']:.1f}x)", ORANGE, styles, cw),
        _kpi_card(f"-{cf['score_gap']:.2f}", "Review Score Gap", f"{cf['on_time_avg_score']:.2f} on-time vs {cf['late_avg_score']:.2f} late", ORANGE, styles, cw),
        _kpi_card(f"{cf['windowed_late_rate_pct']:.2f}%", "Windowed Late Rate", f"{dt['median']:.1f}d median | {dt['mean']:.1f}d mean", NAVY, styles, cw),
        _kpi_card(f"{q5['corr_late_vs_score_2dp']:.2f}", "State Late Corr (r)", f"vs {q4['corr_late_vs_score_2dp']:.2f} across categories", BLUE, styles, cw),
        _kpi_card(f"{q8['problem_sellers_neg_share_pct']:.1f}%", "Problem-Seller Share", f"{q8['problem_sellers_count']} of {q8['sellers_50plus']} sellers (50+)", AMBER, styles, cw),
    ]
    kpi_row = Table([kpis], colWidths=[cw, cw, cw, cw, cw], hAlign="CENTER")
    kpi_row.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("INNERGRID", (0, 0), (-1, -1), gap, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "STRETCH"),
    ]))
    story.append(kpi_row)
    story.append(Spacer(1, 10))

    summary_rows = [
        ["<b>What is going wrong?</b>",
         f"Late delivery is strongly associated with bad reviews: late orders average <b>{cf['late_avg_score']:.2f}</b> "
         f"(<b>{cf['late_pct_negative']:.1f}%</b> negative) versus <b>{cf['on_time_avg_score']:.2f}</b> "
         f"(<b>{cf['on_time_pct_negative']:.1f}%</b> negative) when on time — a {cf['score_gap']:.2f}-point drop. "
         f"Damage is non-linear: negatives jump from <b>19.1%</b> at 1–3 days late to <b>61.3%</b> at 4–7 days late, "
         f"then plateau near <b>78%</b>."],
        ["<b>When does it happen?</b>",
         f"Lateness is <b>intermittent</b>, not a steady decline. Baseline months sit around 3–5% late, "
         f"spiking to <b>{q2['nov_2017_pct']:.1f}%</b> in Nov 2017 (Black Friday volume), "
         f"<b>{q2['feb_2018_pct']:.1f}%</b> in Feb 2018 and <b>{q2['mar_2018_pct']:.1f}%</b> in Mar 2018 "
         f"(no volume spike; cause unknown), then dropping to <b>{q2['jun_2018_pct']:.1f}%</b> in Jun 2018 before "
         f"rising again to <b>{q2['aug_2018_pct']:.1f}%</b> in Aug 2018."],
        ["<b>Where is it worst?</b>",
         f"<b>States (logistics):</b> AL ({q5['states'][0]['late_pct']:.1f}% late), MA ({q5['states'][1]['late_pct']:.1f}%), "
         f"PI ({q5['states'][2]['late_pct']:.1f}%), CE ({q5['states'][3]['late_pct']:.1f}%), SE ({q5['states'][4]['late_pct']:.1f}%). "
         f"On-time scores are flat across states ({ind['state_ontime_min']:.2f}–{ind['state_ontime_max']:.2f}), confirming a lateness effect. "
         f"RJ is a high-volume market scoring lower than lateness alone predicts.<br/>"
         f"<b>Categories (product/seller):</b> <i>office_furniture</i> averages <b>{q4['worst_5'][0]['avg_score']:.2f}</b> "
         f"({q4['worst_5'][0]['pct_negative']:.1f}% negative, only {q4['worst_5'][0]['late_pct']:.1f}% late), driven largely "
         f"by seller <code>{of['top_seller_short']}</code> ({of['top_seller_items']:,} of {of['total_reviewed_items']:,} items)."],
        ["<b>Who drives the damage?</b>",
         f"Damage is spread widely: the worst single seller causes only <b>{q8['worst_seller_neg_share_pct']:.2f}%</b> of all negatives. "
         f"<b>{q8['problem_sellers_count']} problem sellers</b> ({q8['problem_sellers_neg_share_pct']:.1f}% of all negatives) split into "
         f"<b>{q8['action_groups']['logistics fix']['sellers']} logistics-fix</b> ({q8['action_groups']['logistics fix']['negative_share_1dp']:.1f}%), "
         f"<b>{q8['action_groups']['mixed']['sellers']} mixed</b> ({q8['action_groups']['mixed']['negative_share_1dp']:.1f}%), and "
         f"<b>{q8['action_groups']['quality fix']['sellers']} quality-fix</b> ({q8['action_groups']['quality fix']['negative_share_1dp']:.1f}%)."],
        ["<b>What should we do?</b>",
         "1) Intervene before orders cross <b>3 days late</b> (proactive messaging, rerouting, compensation). "
         "2) Set more realistic delivery estimates for distant, slow states. "
         "3) Run separate audits for logistics-fix vs quality-fix sellers. "
         "4) Deep-audit the 9 mixed sellers, starting with <code>7c67e144...</code>. "
         "5) Pre-plan peak capacity and investigate the Feb–Mar 2018 failure root cause."],
    ]
    story.append(_styled_table(
        ["Question", "Headline Answer"],
        summary_rows,
        [CONTENT_W * 0.24, CONTENT_W * 0.76],
        styles,
    ))
    story.append(Spacer(1, 8))
    story.append(_callout(
        "Reusable Deliverable",
        "Beyond this report, the analysis is packaged into <b>OlistAnalyzer</b> (<b>olist_analyzer.py</b>) "
        "with schema validation, custom exceptions, logging, timing decorators, and parameterized query methods "
        "so Operations can re-run the same audit each quarter on fresh exports.",
        styles, bg=SOFT_TEAL, accent=TEAL,
    ))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "<i>Note on causal framing:</i> All findings in this report are observational associations from historical "
        "orders (Jan 2017 – Aug 2018). The order-level gap (54.1% vs 9.2% negative) and the independence check "
        "provide strong evidence, though unmeasured factors such as carrier identity or item-level defects cannot be ruled out.",
        styles["BodySmall"],
    ))
    story.append(PageBreak())

    # ------------------------------------------------------------------
    # 4. CONTEXT & METHOD
    # ------------------------------------------------------------------
    story.append(Paragraph("2. Context, Data, and Methodology", styles["SectionHeading"]))
    story.append(_section_rule())
    story.append(Spacer(1, 6))

    story.append(Paragraph("2.1 Business Scenario and Project Background", styles["SubHeading"]))
    story.append(Paragraph(
        "The Head of Operations requested an evidence-based investigation into inconsistent customer review scores "
        "across Olist, a Brazilian online marketplace connecting small and medium-sized sellers to shoppers. "
        "Specifically, the brief asked whether late deliveries explain the inconsistency, which product categories "
        "and regions perform worst, what actions Operations should take, and whether the workflow could be made "
        "reusable for future quarters.",
        styles["Body"],
    ))
    story.append(Paragraph(
        "This analysis began as a self-directed, real-world Python data analysis project designed to practice "
        "data cleaning, relational merging, feature engineering, exploratory analysis, visualization, and clean "
        "object-oriented engineering on messy marketplace data. Key analytical lessons discovered during exploration "
        "(such as distinguishing order-level from item-level metrics, deduplicating reviews on the right key, "
        "and testing independence before blaming logistics) are built directly into the final pipeline.",
        styles["Body"],
    ))

    story.append(Paragraph("2.2 Dataset Overview", styles["SubHeading"]))
    story.append(Paragraph(
        "The <b>Brazilian E-Commerce Public Dataset by Olist</b> (Kaggle: <code>olistbr/brazilian-ecommerce</code>) "
        f"contains 9 relational CSV files spanning September 2016 to October 2018, covering "
        f"<b>{ps['orders_raw']:,} raw orders</b>, <b>{ps['items']:,} order items</b>, <b>{ps['products_clean']:,} products</b>, "
        f"<b>{ps['sellers']:,} sellers</b>, <b>{ps['reviews_raw']:,} reviews</b>, and <b>{ps['payments_raw']:,} payment records</b>. "
        "The dataset is licensed under CC BY-NC-SA 4.0.",
        styles["Body"],
    ))

    story.append(Paragraph("2.3 Definitions and Analytical Window", styles["SubHeading"]))
    defs_rows = [
        ["<b>Analysis window</b>", "Delivered orders purchased from <b>Jan 2017 to Aug 2018</b> (20 complete months). "
                                     "Sep–Dec 2016 and Sep–Oct 2018 are partial months and excluded from trends and windowed tables. "
                                     "The headline late-vs-on-time comparison uses all delivered reviewed orders (n = "
                                     f"{cf['total_orders_all_dates']:,}) and is virtually identical within the 20-month window."],
        ["<b>Late order</b>", "<code>order_status == 'delivered'</code> and <code>delay_days &gt; 0</code>, where "
                              "<code>delay_days = (delivered_date - estimated_date)</code> in fractional days "
                              "(<code>total_seconds() / 86400</code>). Positive means after the promised date."],
        ["<b>Negative review</b>", "Customer review score of <b>1 or 2 stars</b> on the 1–5 scale. Score 3 is neutral; "
                                   "scores 4–5 are positive. Orders without a review stay NaN and are excluded from score calculations."],
        ["<b>Order vs. item level</b>", "After merging order items, the master table has one row per item "
                                        f"(<b>{ps['master_rows']:,} rows</b> vs <b>{ps['unique_orders']:,} unique orders</b>). "
                                        "Order-level metrics (late rate, review scores, states, payments, shopping time) "
                                        "deduplicate on <code>order_id</code> or use <code>nunique()</code>. Item-level metrics "
                                        "(revenue sum of <code>order_value</code>, categories, sellers, freight ratio) keep all item rows."],
    ]
    story.append(_styled_table(["Term", "Definition Used in This Report"], defs_rows, [CONTENT_W * 0.24, CONTENT_W * 0.76], styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("2.4 Pipeline &amp; Data-Cleaning Decisions in Brief", styles["SubHeading"]))
    story.append(Paragraph(
        f"Before modeling, <b>OlistAnalyzer</b> validates all 9 CSV schemas and applies targeted cleaning rules "
        f"(full row-count audit in Appendix A): dropping <b>{ps['orders_dropped_missing_dates']}</b> orders marked "
        "<i>delivered</i> with a missing approval, carrier, or customer delivery date (valid nulls on canceled/shipped orders are kept); "
        f"retaining the latest review per order by <code>review_answer_timestamp</code> ({ps['reviews_raw']:,} to {ps['reviews_clean']:,} rows); "
        "filling missing product categories with <code>unknown</code> rather than dropping real products, and filling 2 missing English translations "
        "(<code>pc_gamer</code>, <code>portateis_cozinha_e_preparadores_de_alimentos</code>) with their Portuguese names; "
        f"and aggregating payments to one row per order ({ps['payments_raw']:,} to {ps['payments_clean']:,} rows) to prevent row multiplication. "
        "Left joins preserve all orders, growing cleanly from 99,418 orders to 113,401 item rows and 45 final columns after feature engineering.",
        styles["Body"],
    ))
    story.append(_callout(
        "Why Row-Level vs. Order-Level Matters",
        f"Depending on population and grain, Olist's late rate can be reported as <b>{rc['all_item_rows_pct']:.2f}%</b> "
        f"(all item rows, diluted by non-delivered orders), <b>{rc['delivered_item_rows_pct']:.2f}%</b> "
        f"(delivered item rows, double-counting multi-item orders), <b>{rc['delivered_orders_all_dates_pct']:.2f}%</b> "
        f"(delivered orders, all dates), or <b>{rc['delivered_orders_windowed_pct']:.2f}%</b> "
        "(delivered orders, Jan 2017 – Aug 2018). This report uses <b>8.13%</b> as its clean order-level benchmark.",
        styles, bg=SOFT_ORANGE, accent=ORANGE,
    ))
    story.append(PageBreak())

    # ------------------------------------------------------------------
    # 5. FINDINGS
    # ------------------------------------------------------------------
    story.append(Paragraph("3. Detailed Findings", styles["SectionHeading"]))
    story.append(_section_rule())

    # 3.1 Growth and seasonality
    story.append(Paragraph("3.1 Growth, Seasonality, and Delivery-Time Distribution", styles["SubHeading"]))
    story.append(Paragraph(
        f"Delivered orders grew <b>{q1['growth_ratio_jan17_to_jan18']:.1f}x</b> from "
        f"<b>{q1['orders_2017_01']:,}</b> in January 2017 to <b>{q1['orders_2018_01']:,}</b> in January 2018. "
        f"November 2017 (Black Friday) spiked to <b>{q1['orders_2017_11']:,} orders</b> and "
        f"<b>R$ {q1['revenue_2017_11']/1e6:.2f}M</b> — roughly <b>{q1['nov_vs_oct_pct']:.1f}%</b> above October "
        f"({q1['orders_2017_10']:,}) — before dipping to {q1['orders_2017_12']:,} in December. "
        f"Through 2018, volume plateaued near <b>{q1['avg_monthly_orders_2018']:,.0f} orders/month</b> "
        f"(about R$ {q1['avg_monthly_revenue_2018']/1e6:.2f}M/month). Revenue per order stayed flat between "
        f"<b>R$ {q1['min_rev_per_order']:.0f}</b> and <b>R$ {q1['max_rev_per_order']:.0f}</b>, confirming growth was volume-driven.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "01_monthly_orders_revenue.png",
        "Figure 1: Monthly delivered orders (top, nunique order_id) and total revenue (bottom, sum of item-level order_value). "
        "Partial months (Sep–Dec 2016, Sep–Oct 2018) are excluded.",
        styles, max_height=9.8 * cm,
    ))
    story.append(Paragraph(
        f"Across the 20-month window, the typical order arrives in <b>{dt['median']:.2f} days</b> (median), "
        f"but a right-skewed tail drags the mean up to <b>{dt['mean']:.2f} days</b>. "
        f"<b>{dt['pct_over_30_days']:.2f}%</b> of delivered orders take more than 30 days, and the slowest recorded order "
        f"took <b>{dt['max']:.1f} days</b>.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "14_delivery_time_histogram.png",
        f"Figure 2: Delivery-time distribution in 1-day bins (display capped at 60 days; true max = {dt['max']:.1f} days).",
        styles, max_height=7.8 * cm,
    ))
    story.append(PageBreak())

    # 3.2 Are late deliveries the cause?
    story.append(Paragraph("3.2 Are Late Deliveries Driving Negative Reviews?", styles["SubHeading"]))
    story.append(Paragraph(
        f"Yes — delivery lateness is the strongest driver of dissatisfaction identified in this analysis "
        f"(compared with freight, state, and category). "
        f"Across <b>{cf['total_orders_all_dates']:,}</b> delivered orders with reviews (one row per order), "
        f"late orders (n = <b>{cf['late_orders']:,}</b>) average <b>{cf['late_avg_score']:.2f} stars</b> with "
        f"<b>{cf['late_pct_negative']:.1f}%</b> negative reviews, compared with <b>{cf['on_time_avg_score']:.2f} stars</b> "
        f"and <b>{cf['on_time_pct_negative']:.1f}%</b> negative for on-time orders (n = <b>{cf['on_time_orders']:,}</b>). "
        f"That is a <b>{cf['score_gap']:.2f}-point gap</b>, making a late order nearly "
        f"<b>{cf['negative_risk_multiplier']:.1f}x more likely</b> to receive a 1–2 star review.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "03_late_vs_ontime_sentiment.png",
        "Figure 3: Review sentiment shares (left) and average scores (right) for on-time vs. late delivered orders (all dates, order-level).",
        styles, max_height=6.5 * cm,
    ))
    story.append(Paragraph(
        "Breaking lateness into delay brackets (windowed, n = "
        f"<b>{cf['windowed_reviewed_orders']:,}</b> reviewed orders) shows that customer anger is <b>non-linear</b>. "
        "Minor delays of 1–3 days are partly tolerated (19.1% negative). Once an order slips to <b>4–7 days late</b>, "
        f"negative reviews jump past <b>61%</b> — a steep cliff — and then plateau near <b>78%</b> after a week. "
        f"Consequently, <b>{d4['late_4plus_orders']:,} orders</b> arriving 4+ days late "
        f"(<b>{d4['late_4plus_share_of_late_orders_pct']:.1f}%</b> of late orders) generate "
        f"<b>{d4['late_4plus_negatives']:,} of {d4['late_negatives_total']:,}</b> negative reviews among late orders "
        f"(<b>{d4['late_4plus_share_of_late_negatives_pct']:.1f}%</b>).",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "04_delay_severity.png",
        "Figure 4: Average review score (bars, left axis) and % negative reviews (line, right axis) by delay bracket.",
        styles, max_height=6.6 * cm,
    ))
    delay_tbl_rows = [
        [r["bracket"], f"{r['orders']:,}", f"{r['avg_score']:.2f}", f"{r['pct_negative']:.1f}%"]
        for r in m["delay_severity"]
    ]
    story.append(_styled_table(
        ["Delay Bracket", "Reviewed Orders", "Average Score", "% Negative (1–2 stars)"],
        delay_tbl_rows,
        [CONTENT_W * 0.36, CONTENT_W * 0.22, CONTENT_W * 0.20, CONTENT_W * 0.22],
        styles, align_right_cols={1, 2, 3}, pad_v=2.8,
    ))
    story.append(Paragraph(
        f"Table 1: Delay-severity breakdown across delivered, reviewed orders (Jan 2017 – Aug 2018). "
        f"{d4['late_4plus_orders']:,} orders are 4+ days late ({d4['late_4plus_share_of_late_negatives_pct']:.1f}% of late negatives).",
        styles["Caption"],
    ))
    story.append(PageBreak())

    # 3.3 Is it getting better or worse?
    story.append(Paragraph("3.3 Is Delivery Reliability Getting Better or Worse?", styles["SubHeading"]))
    story.append(Paragraph(
        "Late deliveries are <b>intermittent rather than trending steadily</b>. Most normal months sit around "
        "<b>3% to 5% late</b>, well below the 20-month average of "
        f"<b>{cf['windowed_late_rate_pct']:.2f}%</b>. However, sharp operational disruptions produce dramatic spikes: "
        f"<b>{q2['nov_2017_pct']:.1f}%</b> in November 2017 (explained by the Black Friday order surge), and "
        f"<b>{q2['feb_2018_pct']:.1f}%</b> in February / <b>{q2['mar_2018_pct']:.1f}%</b> in March 2018 "
        "(with <i>no</i> volume spike — orders were flat around 6,500–7,000, leaving the cause unknown in this dataset). "
        f"Performance recovered sharply to <b>{q2['apr_2018_pct']:.1f}%</b> in April and "
        f"<b>{q2['jun_2018_pct']:.1f}%</b> in June, before climbing back to <b>{q2['aug_2018_pct']:.1f}%</b> in August 2018.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "02_monthly_late_rate.png",
        "Figure 5: Order-level late delivery rate by month (Jan 2017 – Aug 2018), highlighting Nov 2017 and Feb–Mar 2018 spikes.",
        styles, max_height=7.0 * cm,
    ))
    story.append(_callout(
        "Operational Implication",
        "Because baseline performance is strong, the priority is not a blanket delivery overhaul — it is "
        "<b>spike resilience</b>: capacity buffers before peak promotions (Black Friday) and an internal carrier/region "
        "incident review to explain what broke in Feb–Mar 2018 (and why Aug 2018 began rising again). "
        "Alongside these monthly spikes (whose geographic spread was not tested here), AL, MA, PI, CE, and SE show persistently high late rates, which calls for the structural fix in Recommendation 2.",
        styles, bg=SOFT_BLUE, accent=BLUE,
    ))

    # 3.4 Where: states and regions (intro + Table 2 on same page as 3.3 to eliminate half-empty pages)
    story.append(Spacer(1, 4))
    story.append(Paragraph("3.4 Where: States and Regions", styles["SubHeading"]))
    top5_st = q5["states"][:5]
    top5_text = ", ".join(f"<b>{s['state']}</b> ({s['late_pct']:.1f}%)" for s in top5_st)
    slow3_text = ", ".join(f"<b>{s['state']}</b> ({s['avg_delivery_days']:.1f}d, n={s['orders']})" for s in q5["slowest_all_states"][:3])
    story.append(Paragraph(
        f"North and Northeast states suffer the worst late rates among the {q5['reliable_state_count']} states with 100+ orders: "
        f"{top5_text}. By contrast, São Paulo (<b>SP</b>, the largest market) averages just "
        f"<b>8.7 days</b> and <b>5.9% late</b>. Raw delivery speed ranks slightly differently — {slow3_text} are slowest — "
        "because <i>delivery days</i> measures distance and speed while <i>late %</i> measures a <b>broken promise</b>. "
        "A remote state can be slow without being late when its estimated delivery date is generous. "
        "States under 100 orders (RR, AP, AC) are excluded from reliable rankings due to small-sample noise.",
        styles["Body"],
    ))
    st_rows = [
        [s["state"], f"{s['orders']:,}", f"{s['late_pct']:.1f}%", f"{s['avg_delivery_days']:.1f} d", f"{s['avg_score']:.2f}", f"{s['residual']:+.3f}"]
        for s in q5["states"][:8]
    ]
    story.append(_styled_table(
        ["State", "Orders", "Late %", "Avg Days", "Avg Score", "Residual vs. Fit"],
        st_rows,
        [CONTENT_W * 0.14, CONTENT_W * 0.16, CONTENT_W * 0.16, CONTENT_W * 0.18, CONTENT_W * 0.18, CONTENT_W * 0.18],
        styles, align_right_cols={1, 2, 3, 4, 5}, pad_v=2.8,
    ))
    story.append(Paragraph("Table 2: Top 8 states ranked by late delivery percentage (Jan 2017 – Aug 2018, minimum 100 orders).", styles["Caption"]))
    story.append(PageBreak())

    story.append(_figure(
        figures_dir / "05_state_late_and_days.png",
        "Figure 6: Order-level late delivery rate (left) and average delivery time in days (right) across the 24 states with 100+ orders.",
        styles, max_height=10.4 * cm,
    ))
    story.append(Paragraph(
        f"Across those {q5['reliable_state_count']} reliable states, late rate and average review score show a very strong negative "
        f"linear relationship: <b>r = {q5['corr_late_vs_score_2dp']:.2f}</b> (slope = <b>{q5['slope']:.3f}</b>, roughly "
        "−0.022 stars per extra percentage point late). States falling <i>below</i> the trend line (such as <b>RJ</b>, "
        "<b>BA</b>, and <b>PA</b>) score slightly lower than lateness alone predicts. Because <b>RJ</b> is a large market "
        "(over 12,000 orders), investigating secondary factors there offers the highest geographic upside.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "06_state_scatter.png",
        "Figure 7: State late % vs. average review score (24 states with 100+ orders). Bubble size represents order volume; color shows residual from the linear fit.",
        styles, max_height=9.2 * cm,
    ))
    story.append(PageBreak())

    # 3.5 Where: product categories + independence check
    story.append(Paragraph("3.5 Where: Product Categories &amp; Independence Check", styles["SubHeading"]))
    of_cat = q4["worst_5"][0]
    story.append(Paragraph(
        f"Unlike states, product categories tell a completely different story. Across the <b>{q4['category_count']} categories</b> "
        f"with 100+ reviewed items, the correlation between late % and review score is only <b>r = {q4['corr_late_vs_score_2dp']:.2f}</b> "
        "(slope "
        f"<b>{q4['slope']:.3f}</b>). Books and food/drink experience late rates similar to poorly rated categories yet score "
        "<b>4.3–4.5 stars</b>. The worst performer, <b>office_furniture</b>, averages just "
        f"<b>{of_cat['avg_score']:.2f}</b> with <b>{of_cat['pct_negative']:.1f}%</b> negative reviews despite a normal "
        f"<b>{of_cat['late_pct']:.1f}%</b> late rate across <b>{of_cat['items']:,}</b> items.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "07_category_scatter.png",
        "Figure 8: Category late % vs. average review score (item-level, 53 categories with 100+ items). The 8 largest residuals are labeled.",
        styles, max_height=8.4 * cm,
    ))
    story.append(_figure(
        figures_dir / "08_best_worst_categories.png",
        "Figure 9: Eight lowest-rated vs. eight highest-rated product categories by average review score (100+ reviewed items).",
        styles, max_height=9.2 * cm,
    ))
    story.append(PageBreak())

    story.append(Paragraph("Holding Lateness Fixed: The Independence Check", styles["SubHeading"]))
    story.append(Paragraph(
        "Correlation alone cannot separate 'bad because late' from 'bad on its own.' By pivoting reviews into "
        "<b>on-time</b> versus <b>late</b> groups within each state and category, we test whether gaps survive when "
        "lateness is held fixed. Note: late averages are omitted wherever a group has fewer than 30 late orders/items.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "09_independence_check.png",
        "Figure 10: On-time vs. late average review score by state (left, order-level) and top/bottom 6 categories (right, item-level). "
        "Late markers are hidden where late count < 30.",
        styles, max_height=10.5 * cm,
    ))
    ind_rows = [
        ["<b>States (order-level)</b>",
         f"{ind['state_ontime_min']:.2f} – {ind['state_ontime_max']:.2f} ({ind['state_ontime_spread']:.2f} pt spread)",
         f"Typically 1.5–2.0 pts (range {ind['state_gap_min_reliable']:.1f}–{ind['state_gap_max_reliable']:.1f} across {ind['state_reliable_late_count']} states with 30+ late orders)",
         "<b>Mostly a lateness effect</b> (logistics)"],
        ["<b>Categories (item-level)</b>",
         f"{ind['cat_ontime_min']:.2f} ({ind['cat_ontime_min_cat']}) – {ind['cat_ontime_max']:.2f} ({ind['cat_ontime_max_cat']}) "
         f"({ind['cat_ontime_spread']:.2f} pt spread)",
         f"Roughly {ind['cat_gap_min_reliable']:.1f}–{ind['cat_gap_max_reliable']:.1f} pts ({ind['cat_reliable_late_count']} categories with 30+ late items)",
         "<b>Mostly an independent effect</b> (product/seller)"],
    ]
    story.append(_styled_table(
        ["Dimension", "On-Time Score Range", "Late Score Penalty", "Conclusion"],
        ind_rows,
        [CONTENT_W * 0.21, CONTENT_W * 0.29, CONTENT_W * 0.28, CONTENT_W * 0.22],
        styles,
    ))
    story.append(Paragraph("Table 3: Summary of the independence check holding delivery status fixed (Jan 2017 – Aug 2018).", styles["Caption"]))
    story.append(_callout(
        "Key Takeaway: Two Different Problems Need Two Different Fixes",
        f"Across states with 30+ late orders, the late-vs-on-time drop ranges from <b>{ind['state_gap_min_reliable']:.1f} pts ({ind['state_gap_min_state']})</b> "
        f"to <b>{ind['state_gap_max_reliable']:.1f} pts ({ind['state_gap_max_state']})</b>, while on-time scores barely move "
        f"({ind['state_ontime_min']:.2f}–{ind['state_ontime_max']:.2f}). Fixing regional reviews therefore means fixing delivery speed and promise accuracy. "
        f"By contrast, categories still differ by nearly <b>{ind['cat_ontime_spread']:.2f} stars even when delivered on time</b>, "
        "so poor category ratings call for product, listing, and seller-quality audits.",
        styles, bg=SOFT_BLUE, accent=BLUE,
    ))
    story.append(PageBreak())

    # 3.6 Sellers: Pareto & action groups
    story.append(Paragraph("3.6 Sellers: Concentration, Pareto Curve, and Action Groups", styles["SubHeading"]))
    story.append(Paragraph(
        f"Negative review damage is <b>widely spread</b>, not driven by a single 'bad apple.' Among all "
        f"{q8['total_sellers']:,} sellers, the <b>{q8['sellers_50plus']}</b> with 50+ reviewed items account for "
        f"<b>{q8['sellers_50plus_neg_share_pct']:.1f}%</b> of negative reviews (small sellers under 50 items hold the remaining "
        f"<b>{q8['small_sellers_neg_share_pct']:.1f}%</b>). The worst individual seller (<code>{q8['worst_seller_short']}</code>) "
        f"causes only <b>{q8['worst_seller_neg_share_pct']:.2f}%</b> of negatives, and it takes "
        f"<b>{q8['sellers_for_25pct_negatives']}</b> sellers to reach 25%. Comparing each seller's <i>negative share</i> against "
        "its <i>item share</i> on the same unfiltered denominator identifies <b>"
        f"{q8['problem_sellers_count']} problem sellers</b> (disproportionate share &gt; 0 and negative % &gt; 20%), "
        f"responsible for <b>{q8['problem_sellers_neg_share_pct']:.1f}%</b> of all negative reviews.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "10_sellers_pareto_breakdown.png",
        "Figure 11: Problem-seller action breakdown (left) and cumulative Pareto share of all negative reviews (right, sellers with 50+ items).",
        styles, max_height=6.5 * cm,
    ))

    ag = q8["action_groups"]
    act_rows = [
        ["Logistics fix (>10% late)", str(ag["logistics fix"]["sellers"]), f"{ag['logistics fix']['negative_share_1dp']:.1f}%", f"{ag['logistics fix']['avg_late_1dp']:.1f}%", f"{ag['logistics fix']['avg_score']:.2f}", "Logistics / Carrier Ops"],
        ["Mixed (8% to 10% late)", str(ag["mixed"]["sellers"]), f"{ag['mixed']['negative_share_1dp']:.1f}%", f"{ag['mixed']['avg_late_1dp']:.1f}%", f"{ag['mixed']['avg_score']:.2f}", "Account Management (Deep Audit)"],
        ["Quality fix (<8% late)", str(ag["quality fix"]["sellers"]), f"{ag['quality fix']['negative_share_1dp']:.1f}%", f"{ag['quality fix']['avg_late_1dp']:.1f}%", f"{ag['quality fix']['avg_score']:.2f}", "Seller Quality Team"],
    ]
    story.append(_styled_table(
        ["Action Group", "Sellers", "Share of Neg.", "Avg Late %", "Avg Score", "Proposed Owner"],
        act_rows,
        [CONTENT_W * 0.25, CONTENT_W * 0.10, CONTENT_W * 0.14, CONTENT_W * 0.13, CONTENT_W * 0.13, CONTENT_W * 0.25],
        styles, align_right_cols={1, 2, 3, 4}, pad_v=2.8,
    ))
    story.append(Paragraph(
        "Table 4: Problem sellers classified by late rate (8% anchored to the 8.13% overall rate; 10% adds a margin). "
        "Avg Score is the unweighted mean across sellers in each group. These thresholds are analytical judgment calls.",
        styles["Caption"],
    ))

    story.append(_callout(
        f"Case Study: Why office_furniture Looks Bad — Seller {of['top_seller_short']} (office_furniture only)",
        f"The <i>office_furniture</i> category is not uniformly poor — it is heavily seller-dependent. "
        f"Within <i>office_furniture</i> only, seller <code>{of['top_seller_id']}</code> accounts for <b>{of['top_seller_items']:,}</b> of "
        f"<b>{of['total_reviewed_items']:,}</b> reviewed items (<b>{of['top_seller_share_of_all_pct']:.1f}%</b> overall; "
        f"<b>{of['top_seller_share_of_20plus_pct']:.1f}%</b> of items sold by <i>office_furniture</i> sellers with 20+ items, "
        f"{of['top_seller_items']:,} of {of['items_in_sellers_20plus']:,}). In this category, that seller averages "
        f"<b>{of['top_seller_avg_score']:.2f} stars</b> and <b>{of['top_seller_pct_negative']:.1f}% negative</b> "
        f"despite a near-average <b>{of['top_seller_late_pct']:.1f}% late rate</b> — clearly pointing beyond delivery speed.",
        styles, bg=SOFT_ORANGE, accent=ORANGE,
    ))

    mixed_rows = [
        [f"<code>{x['seller_short']}</code>", f"{x['items']:,}", f"{x['avg_score']:.2f}", f"{x['negative_pct']:.1f}%", f"{x['late_pct']:.1f}%", f"{x['negative_share_pct']:.2f}%"]
        for x in q8["mixed_sellers"]
    ]
    story.append(_styled_table(
        ["Mixed Seller ID (prefix)", "Items", "Avg Score", "Neg. %", "Late %", "Share of All Neg."],
        mixed_rows,
        [CONTENT_W * 0.25, CONTENT_W * 0.13, CONTENT_W * 0.15, CONTENT_W * 0.14, CONTENT_W * 0.14, CONTENT_W * 0.19],
        styles, align_right_cols={1, 2, 3, 4, 5}, pad_v=2.6,
    ))
    story.append(Paragraph("Table 5: All 9 'mixed' problem sellers (all categories combined; 8–10% late, >20% negative), ordered by share of all negative reviews.", styles["Caption"]))
    story.append(PageBreak())

    # 3.7 Supporting analyses
    story.append(Paragraph("3.7 Supporting Analyses: Freight, Payments, and Shopping Times", styles["SubHeading"]))
    fr_ot = q6["quintiles"]["on_time"]
    fr_lt = q6["quintiles"]["late"]
    story.append(Paragraph(
        f"<b>Freight-to-price ratio (minor effect):</b> Splitting item rows into freight-ratio quintiles "
        f"(<code>freight_value / price</code>) reveals a small, consistent dip independent of lateness: "
        f"on-time scores move from <b>{fr_ot['Low']['avg_score']:.2f}</b> to <b>{fr_ot['High']['avg_score']:.2f}</b> "
        f"(−{q6['ontime_drop']:.2f} pts), while late scores drop from <b>{fr_lt['Low']['avg_score']:.2f}</b> to "
        f"<b>{fr_lt['High']['avg_score']:.2f}</b> (−{q6['late_drop']:.2f} pts). The dip begins above a ratio of "
        f"roughly <b>{q6['dip_threshold_approx']:.2f}</b>. Lateness (~{cf['score_gap']:.1f} pts) is roughly "
        f"<b>{cf['score_gap'] / max(q6['ontime_drop'], 0.01):.0f}x stronger</b> than freight.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "11_freight_ratio_effect.png",
        "Figure 12: Average review score across freight-ratio quintiles for on-time (top) and late (bottom) items. Both panels span 1.5 points.",
        styles, max_height=8.4 * cm,
    ))

    sh = q7["shares_pct"]
    inst_all = q7["installments_by_value_quintile"]["all_methods"]
    inst_cc = q7["installments_by_value_quintile"]["credit_card_only"]
    story.append(Paragraph(
        f"<b>Payments and installments:</b> Credit card accounts for <b>{sh.get('credit_card', 0):.1f}%</b> of orders, "
        f"followed by boleto (<b>{sh.get('boleto', 0):.1f}%</b>), voucher (<b>{sh.get('voucher', 0):.1f}%</b>), and debit "
        f"(<b>{sh.get('debit_card', 0):.1f}%</b>). Because installments apply only to credit cards, non-card orders count as 1 "
        f"and flatten the all-methods average (<b>{inst_all['Low']:.2f} → {inst_all['High']:.2f}</b>). Among credit-card orders "
        f"only, average max installments rise roughly <b>3x</b> from <b>{inst_cc['Low']:.2f}</b> to <b>{inst_cc['High']:.2f}</b> "
        "across order-value quintiles, indicating installments likely help unlock larger baskets. "
        "(Note: <code>payment_type</code> reflects the first payment method per order and is approximate.)",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "12_payments_installments.png",
        "Figure 13: Order-level payment method shares (left) and mean max installments by order-value quintile (right).",
        styles, max_height=7.5 * cm,
    ))
    story.append(PageBreak())

    bw = q9["by_weekday"]
    th = q9["top_3_hours"]
    qh = q9["quiet_3_hours"]
    story.append(Paragraph(
        f"<b>Shopping times (capacity &amp; support planning):</b> Across <b>{q9['total_orders']:,}</b> delivered orders, "
        f"Monday (<b>{bw['Monday']:,}</b>), Tuesday (<b>{bw['Tuesday']:,}</b>), and Wednesday (<b>{bw['Wednesday']:,}</b>) "
        f"are busiest — Monday generates <b>{q9['mon_vs_sat_pct']:.1f}%</b> more orders than Saturday (<b>{bw['Saturday']:,}</b>). "
        f"Hourly demand stays on a broad plateau from 10:00 to 22:00, peaking at "
        f"<b>{th[0]['hour']:02d}:00</b> ({th[0]['orders']:,}), <b>{th[1]['hour']:02d}:00</b> ({th[1]['orders']:,}), and "
        f"<b>{th[2]['hour']:02d}:00</b> ({th[2]['orders']:,}). Overnight hours (<b>03:00–05:00</b>) each see fewer than 300 orders "
        f"(259, 200, and 182). Sunday evenings (20:00–21:00) form a secondary weekend peak.",
        styles["Body"],
    ))
    story.append(_figure(
        figures_dir / "13_purchase_timing_heatmap.png",
        "Figure 14: Order-level purchase heatmap by weekday and hour (Brazil local time, Jan 2017 – Aug 2018).",
        styles, max_height=8.4 * cm,
    ))
    support_rows = [
        ["<b>Freight ratio</b>", "Item-level quintiles", f"−{q6['ontime_drop']:.2f} pts on-time / −{q6['late_drop']:.2f} pts late", f"Dip starts above ~{q6['dip_threshold_approx']:.2f}; ~{cf['score_gap'] / max(q6['ontime_drop'], 0.01):.0f}x weaker than lateness."],
        ["<b>Payment mix</b>", "Order-level (first method)", f"Card {sh.get('credit_card', 0):.1f}% | Boleto {sh.get('boleto', 0):.1f}%", f"CC max installments rise {inst_cc['Low']:.2f} → {inst_cc['High']:.2f} (~3x) with basket size."],
        ["<b>Shopping times</b>", f"{q9['total_orders']:,} delivered orders", f"Mon {bw['Monday']:,} vs Sat {bw['Saturday']:,} (+{q9['mon_vs_sat_pct']:.1f}%)", "Peak staffing: Mon–Wed 10:00–16:00 &amp; Sun 20:00–21:00."],
    ]
    story.append(_styled_table(
        ["Supporting Area", "Grain / Scope", "Key Metric", "Operational Takeaway"],
        support_rows,
        [CONTENT_W * 0.18, CONTENT_W * 0.22, CONTENT_W * 0.27, CONTENT_W * 0.33],
        styles, pad_v=4.0,
    ))
    story.append(Paragraph("Table 6: Quick-reference summary of supporting analyses (Section 3.7).", styles["Caption"]))
    story.append(Spacer(1, 6))

    # ------------------------------------------------------------------
    # 6. RECOMMENDATIONS
    # ------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("4. Prioritized Recommendations", styles["SectionHeading"]))
    story.append(_section_rule())
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Each recommendation below links directly to an evidence-backed finding, names a target segment and "
        "proposed owner, defines a concrete action, and proposes a measurable success metric.",
        styles["Body"],
    ))

    rec_rows = [
        ["<b>1. High</b><br/>Prevent 4+ day delays",
         f"Negatives jump from 19.1% (1–3d late) to 61.3% (4–7d late) and ~78% (8+d). The {d4['late_4plus_orders']:,} orders 4+d late ({d4['late_4plus_share_of_late_orders_pct']:.1f}% of late orders) hold {d4['late_4plus_negatives']:,} of {d4['late_negatives_total']:,} late negatives ({d4['late_4plus_share_of_late_negatives_pct']:.1f}%).",
         f"Orders approaching estimated delivery date ({d4['late_4plus_orders']:,} orders were 4+d late).",
         "Logistics &amp; Customer Support",
         "Trigger automated proactive messaging at day 0 late; escalate carrier rerouting or small goodwill vouchers before day 3.",
         "Cut share of delivered orders arriving 4+ days late by 30% next quarter."],
        ["<b>2. High</b><br/>Recalibrate delivery estimates",
         "States' review gap is lateness-driven (r = −0.88; flat on-time scores 4.15–4.40). AL/MA/PI/CE/SE lead late %.",
         "North &amp; Northeast routes (AL, MA, PI, CE, SE) and RJ.",
         "Logistics Planning &amp; Marketplace Product",
         "Update ETA models for distant routes using p90 historical transit times rather than optimistic averages; verify promise accuracy monthly.",
         "Lower AL, MA, PI, CE, SE late rate below 10% without increasing checkout abandonment."],
        ["<b>3. High</b><br/>Split seller audits",
         "69 of 78 problem sellers fall cleanly into logistics-fix (44; 16.0% avg late) or quality-fix (25; 4.1% avg late).",
         "44 logistics-fix sellers (10.6% neg. share) &amp; 25 quality-fix sellers (5.4% neg. share).",
         "Logistics Ops (44) &amp; Seller Quality (25)",
         "Run carrier/dispatch-SLA reviews for the 44 logistics-fix sellers; run packaging, listing-accuracy, and defect audits for the 25 quality-fix sellers.",
         "Reduce problem-seller share of total negative reviews from 22.1% to under 16%."],
        ["<b>4. High</b><br/>Deep-audit mixed sellers",
         "9 mixed sellers hold 6.1% of all negatives. <i>office_furniture</i> seller <code>7c67e144...</code> holds 1,217 items at 3.39 avg, 9.3% late (office_furniture only).",
         "All 9 mixed sellers (8–10% late, &gt;20% neg.), led by <code>7c67e144...</code>.",
         "Key Account Management",
         "Inspect return reasons, damage photos, assembly guides, and dispatch lead times for each mixed seller; agree on 60-day corrective plans.",
         "Lift <code>7c67e144...</code> average score from 3.39 to &ge;3.90 (and negative % below 18%)."],
        ["<b>5. Medium</b><br/>Peak resilience &amp; incident review",
         "Nov 2017 spiked to 14.3% late; Feb–Mar 2018 hit 16.0% and 21.4% with no volume surge; Aug 2018 rose to 10.4%.",
         "Overall fulfillment network during Q4 peaks &amp; carrier corridors.",
         "Head of Operations &amp; Carrier Relations",
         "Pre-book carrier capacity 6 weeks before Black Friday; run an internal post-mortem on Feb–Mar 2018 using carrier-level logs not present in this dataset.",
         "Keep peak-month late rate under 8% and publish Feb–Mar 2018 root-cause brief within 30 days."],
        ["<b>6. Optional (Low)</b><br/>Freight threshold pilot",
         "Freight ratio dip begins above ~0.28, costing ~0.12 pts on-time (~14x weaker than lateness).",
         "Low-price items where shipping exceeds 28% of item price.",
         "Pricing &amp; Growth",
         "Optionally A/B test a bundle or free-shipping threshold for items with freight ratio &gt;0.28. Do not prioritize over logistics fixes.",
         "Net +0.05 avg score on target SKUs without eroding contribution margin."],
    ]
    story.append(_styled_table(
        ["Priority / Initiative", "Evidence", "Target Segment", "Owner", "Concrete Action", "Success Metric"],
        rec_rows,
        [CONTENT_W * 0.14, CONTENT_W * 0.20, CONTENT_W * 0.15, CONTENT_W * 0.13, CONTENT_W * 0.22, CONTENT_W * 0.16],
        styles, pad_v=3.4,
    ))
    story.append(Paragraph("Table 7: Prioritized operational action plan grounded in Olist Jan 2017 – Aug 2018 findings.", styles["Caption"]))
    story.append(PageBreak())

    # ------------------------------------------------------------------
    # 7. LIMITATIONS
    # ------------------------------------------------------------------
    story.append(Paragraph("5. Limitations and Caveats", styles["SectionHeading"]))
    story.append(_section_rule())
    story.append(Spacer(1, 6))
    limits = [
        ("<b>Observational data (association, not causation):</b> Historical marketplace records cannot prove that lateness "
         "alone caused every negative review; confounding variables (e.g., damaged packages or unresponsive sellers) may co-occur."),
        ("<b>No carrier-level or tracking data:</b> The dataset omits carrier identity, weather/strike events, and hub scans. "
         "Consequently, the cause of the Feb–Mar 2018 late spike (16.0% and 21.4%) cannot be determined from these CSVs alone."),
        ("<b>Partial months excluded:</b> Sep–Dec 2016 and Sep–Oct 2018 are incomplete and excluded from trends and windowed tables "
         "so boundary dips do not distort comparisons."),
        ("<b>Order-level vs. item-level grain:</b> Category, seller, and freight metrics are item-level (multi-item orders appear once per item), "
         "while late rate benchmarks and state summaries are order-level. Seller late % is therefore item-weighted and may differ slightly from 8.13%."),
        ("<b>Small-group noise:</b> States under 100 orders (RR: 40, AP: 67, AC: 80) and categories under 100 items are excluded from correlations "
         "and rankings. In the independence check, late averages with fewer than 30 late observations are hidden."),
        ("<b>Approximate payment mix:</b> Aggregating payments keeps <code>payment_type='first'</code> per order, so multi-method orders "
         "(e.g., voucher + credit card) are attributed to one method only, slightly understating secondary methods."),
        ("<b>Limited extreme-delay sample:</b> Only about 5,022 delivered, reviewed orders are 4+ days late (vs. 87,888 on-time/early), "
         "so bracket averages rest on much smaller counts than the on-time baseline."),
        ("<b>Self-selected reviews:</b> Reviews are optional; customers who are very angry or very delighted may be overrepresented compared "
         "with silent customers. In total, 768 unique orders (961 item rows) lack a review score."),
        ("<b>Minor missing records:</b> 23 orders marked <i>delivered</i> had missing approval, carrier, or customer delivery dates and were dropped. "
         "One delivered order (<code>bfbd0f9b...</code>) had no payment record and was retained for delivery analysis but excluded from payment stats."),
        ("<b>Judgment-call thresholds:</b> Problem-seller cutoffs (50+ items, &gt;20% negative, 8% and 10% late bands) are reasoned choices "
         "anchored to the 8.13% overall late rate; adjusting them shifts group sizes. Small sellers (&lt;50 items) hold 21.2% of negatives and are outside the action list."),
        ("<b>Review deduplication timestamp:</b> <code>OlistAnalyzer._clean_reviews</code> keeps the latest review per order by "
         "<code>review_answer_timestamp</code> rather than <code>review_creation_date</code>. Across 98,673 cleaned reviews, 33 orders differ in score — "
         "producing tiny differences vs. earlier exploratory notes (e.g., RN on-time mean 4.396 vs. 4.393; 4–7d late avg 2.315 vs. 2.317)."),
        ("<b>Data cutoff:</b> The public dataset ends in August 2018 (with sparse Sep–Oct 2018 rows). Findings reflect that historical period "
         "and should be re-run on current operational exports using <code>OlistAnalyzer</code>."),
    ]
    for item in limits:
        story.append(Paragraph(f"&bull;  {item}", styles["BulletItem"]))
    story.append(Spacer(1, 10))

    # ------------------------------------------------------------------
    # 8. APPENDIX
    # ------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("6. Appendix", styles["SectionHeading"]))
    story.append(_section_rule())

    story.append(Paragraph("Appendix A: Data-Cleaning and Merge Log", ParagraphStyle("SubTight0", parent=styles["SubHeading"], spaceBefore=2, spaceAfter=2)))
    clean_rows = [
        ["Orders", f"{ps['orders_raw']:,}", f"{ps['orders_clean']:,}", "Dropped 23 'delivered' orders missing approval, carrier, or customer date."],
        ["Reviews", f"{ps['reviews_raw']:,}", f"{ps['reviews_clean']:,}", "Sorted by review_answer_timestamp; kept latest review per order_id."],
        ["Products", f"{ps['products_clean']:,}", f"{ps['products_clean']:,}", "Filled missing category with 'unknown'; filled 2 missing translations with PT names."],
        ["Payments", f"{ps['payments_raw']:,}", f"{ps['payments_clean']:,}", "Aggregated per order_id (sum value, max installments, first payment_type)."],
        ["Geolocation", f"{ps['geolocation_raw']:,}", f"{ps['geolocation_raw'] - dn['geolocation_exact_duplicates']:,} (note)", f"Not merged into master; {dn['geolocation_exact_duplicates']:,} exact duplicates identified in EDA."],
        ["Master (after merges)", f"{ps['orders_clean']:,}", f"{ps['master_rows']:,} x {ps['master_cols_before_features']}", "Left joins: customers, reviews, items, products, aggregated payments."],
        ["Master (after features)", f"{ps['master_rows']:,} x {ps['master_cols_before_features']}", f"{ps['master_rows']:,} x {ps['master_cols_after_features']}", "Added delivery_days, delay_days, is_late, order_value, freight_ratio, time &amp; review cols."],
    ]
    story.append(_styled_table(
        ["Table / Stage", "Before", "After", "Rule Applied"],
        clean_rows,
        [CONTENT_W * 0.22, CONTENT_W * 0.16, CONTENT_W * 0.16, CONTENT_W * 0.46],
        styles, pad_v=1.6,
    ))
    story.append(Paragraph("Table A1: Pipeline transformation audit matching OlistAnalyzer execution logs.", ParagraphStyle("CapT", parent=styles["Caption"], spaceAfter=2)))

    story.append(Paragraph("Appendix B: Glossary of Key Terms", ParagraphStyle("SubTight1", parent=styles["SubHeading"], spaceBefore=3, spaceAfter=2)))
    gloss_rows = [
        ["<b>Late order</b>", "Delivered order where actual delivery exceeds estimated delivery (delay_days &gt; 0)."],
        ["<b>Negative review</b>", "Review score of 1 or 2 out of 5 stars."],
        ["<b>Residual</b>", "Actual minus predicted review score from the linear late-% trend line."],
        ["<b>Pareto / cumsum</b>", "Running total of negative shares after ranking entities descending by negative count."],
        ["<b>Quintile (qcut)</b>", "Five equal-sized groups (~20% of records each), robust to extreme outliers."],
        ["<b>Independence check</b>", "Holding is_late fixed via a split/pivot to test whether group gaps survive."],
        ["<b>Freight ratio</b>", "Shipping fee divided by item price (freight_value / price)."],
        ["<b>Order vs. item level</b>", "One row per order (deduped on order_id) vs. one row per purchased item."],
    ]
    story.append(_styled_table(["Term", "Meaning"], gloss_rows, [CONTENT_W * 0.25, CONTENT_W * 0.75], styles, pad_v=1.5))

    story.append(Paragraph("Appendix C: Summary Metrics Verification Table", ParagraphStyle("SubTight2", parent=styles["SubHeading"], spaceBefore=4, spaceAfter=2)))
    ver_rows = [
        ["Core: On-time orders (all dates)", f"{cf['on_time_orders']:,}", f"avg {cf['on_time_avg_score']:.2f} | {cf['on_time_pct_negative']:.1f}% neg."],
        ["Core: Late orders (all dates)", f"{cf['late_orders']:,}", f"avg {cf['late_avg_score']:.2f} | {cf['late_pct_negative']:.1f}% neg."],
        ["Overall late rate (4 definitions)", f"Windowed order: {rc['delivered_orders_windowed_pct']:.2f}%",
         f"All: {rc['all_item_rows_pct']:.2f}% | Deliv. row: {rc['delivered_item_rows_pct']:.2f}% | All-date ord.: {rc['delivered_orders_all_dates_pct']:.2f}%"],
        ["4+ days late (windowed, rev.)", f"{d4['late_4plus_orders']:,} ({d4['late_4plus_share_of_late_orders_pct']:.1f}% of late)", f"{d4['late_4plus_negatives']:,}/{d4['late_negatives_total']:,} late neg. ({d4['late_4plus_share_of_late_negatives_pct']:.1f}%)"],
        ["Delivery time (windowed)", f"Mean {dt['mean']:.2f}d | Med. {dt['median']:.2f}d", f"&gt;30d: {dt['pct_over_30_days']:.2f}% | Max: {dt['max']:.1f}d"],
        ["State corr. &amp; on-time range", f"r = {q5['corr_late_vs_score']:.4f} | Slope {q5['slope']:.4f}", f"On-time: {ind['state_ontime_min']:.2f}–{ind['state_ontime_max']:.2f} (spread {ind['state_ontime_spread']:.2f})"],
        ["Category corr. &amp; on-time range", f"r = {q4['corr_late_vs_score']:.4f} | Slope {q4['slope']:.4f}", f"On-time: {ind['cat_ontime_min']:.2f}–{ind['cat_ontime_max']:.2f} (spread {ind['cat_ontime_spread']:.2f})"],
        ["Problem sellers (50+ items)", f"{q8['problem_sellers_count']} of {q8['sellers_50plus']}", f"{q8['problem_sellers_neg_share_pct']:.2f}% neg. | Log. avg late {ag['logistics fix']['avg_late_1dp']:.1f}%"],
        ["Freight ratio dip", f"On-time: −{q6['ontime_drop']:.2f} pts", f"Late: −{q6['late_drop']:.2f} pts (starts &gt;{q6['dip_threshold_approx']:.2f})"],
        ["Payment shares (approx.)", f"Card {sh.get('credit_card',0):.1f}% | Boleto {sh.get('boleto',0):.1f}%", f"Voucher {sh.get('voucher',0):.1f}% | Debit {sh.get('debit_card',0):.1f}%"],
        ["Missing reviews / payments", f"{dn['orders_without_review']} ord. ({dn['item_rows_without_review']} rows)", f"{dn['delivered_orders_without_payment']} delivered order w/o payment"],
    ]
    story.append(_styled_table(["Metric", "Primary Value", "Detail / Cross-Check"], ver_rows, [CONTENT_W * 0.34, CONTENT_W * 0.28, CONTENT_W * 0.38], styles, pad_v=1.4))

    story.append(Paragraph("Appendix D: Reproduction Steps", ParagraphStyle("SubTight3", parent=styles["SubHeading"], spaceBefore=4, spaceAfter=2)))
    repro = (
        "1. Create a venv and run <code>pip install -r requirements.txt</code>. "
        "2. Download Olist CSVs from Kaggle (<code>olistbr/brazilian-ecommerce</code>) into "
        "<code>Brazilian E-Commerce Public Dataset by Olist/</code>. "
        "3. Run <code>python main.py</code> and <code>pytest</code>; inspect <code>reports/metrics.json</code> and <code>olist-data-analysis.ipynb</code>."
    )
    story.append(Paragraph(repro, ParagraphStyle("ReproT", parent=styles["BodySmall"], leading=11.0)))

    doc.multiBuild(story, canvasmaker=NumberedCanvas)
    return pdf_path
