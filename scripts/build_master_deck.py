"""Generate the ultra-crisp 10-Slide Executive Master Deck with 2 Native Visual Flowcharts.

100% native editable shapes (`python-pptx`) styled in Direction C (Warm Clinical Command).
Enforces strict automated editorial checks: 0 dashes, 0 technical jargon, 0 embedded images,
and Tricity mentioned ONLY on Slide 9.

Output: c:\\Users\\rohit\\Documents\\Projects\\AI\\Patient_Transport\\_docs\\pitch-sales-ministry\\AarogyaVahan_ShravnCare_Master_Deck.pptx
"""

from __future__ import annotations

import re
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# ── Direction C: Warm Clinical Command Palette ────────────────────────────────
IVORY = RGBColor(0xFB, 0xF8, 0xF3)
SAND = RGBColor(0xF4, 0xEF, 0xE6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
HAIRLINE = RGBColor(0xE2, 0xDD, 0xD5)

EMERALD = RGBColor(0x0F, 0x51, 0x32)
EMERALD_DARK = RGBColor(0x0B, 0x3D, 0x26)
EMERALD_MID = RGBColor(0x06, 0x76, 0x47)
SAGE_TINT = RGBColor(0xE8, 0xF3, 0xEC)

TERRACOTTA = RGBColor(0xC2, 0x41, 0x0C)
TERRACOTTA_TINT = RGBColor(0xFF, 0xF1, 0xEB)

CRIMSON = RGBColor(0xB4, 0x23, 0x18)
CRIMSON_TINT = RGBColor(0xFE, 0xF2, 0xF2)
COBALT = RGBColor(0x17, 0x5C, 0xD3)
COBALT_TINT = RGBColor(0xEF, 0xF6, 0xFF)
AMBER = RGBColor(0xB5, 0x47, 0x08)
AMBER_TINT = RGBColor(0xFF, 0xFA, 0xEB)
SLATE_DARK = RGBColor(0x57, 0x53, 0x4E)
SLATE_TINT = RGBColor(0xF5, 0xF5, 0xF4)

INK = RGBColor(0x1B, 0x24, 0x20)
SLATE = RGBColor(0x3F, 0x4A, 0x45)
MUTED = RGBColor(0x66, 0x70, 0x6A)

FONT = "Segoe UI"
TOTAL_SLIDES = 10

OUT_PATH = Path(
    r"c:\Users\rohit\Documents\Projects\AI\Patient_Transport\_docs\pitch-sales-ministry\AarogyaVahan_ShravnCare_Master_Deck.pptx"
)

BANNED_TERMS: tuple[str, ...] = (
    "Phase",
    "ADR",
    "Migration",
    "Boardroom",
    "Blueprint",
    "Locked",
    "Unconditional",
    "PostgreSQL",
    "Postgres",
    "RLS",
    "Redis",
    "FOR UPDATE",
    "Hexagonal",
    "ENABLED_MODULES",
    "RPS",
    "Visual Jury",
    "sloplint",
    "Restart",
    "BigInt",
    "Paise",
    "HMAC",
    "AWS",
    "Terraform",
    "Uvicorn",
    "Celery",
    "OpenAPI",
    "FastAPI",
    "Flutter",
    "React",
    "Monorepo",
    "Scope",
    "Live-Ready",
    "Vertical 1",
    "Vertical 2",
    "medicine delivery",
    "pharmacy",
    "chemist",
)


def new_prs() -> Presentation:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    return prs


def set_bg(slide, color: RGBColor = IVORY) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: RGBColor = WHITE,
    border: RGBColor | None = HAIRLINE,
    border_pt: float = 1.0,
    rounded: bool = True,
    radius: float = 0.04,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if border is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = border
        shp.line.width = Pt(border_pt)
    shp.shadow.inherit = False
    return shp


def add_arrow(
    slide,
    shape_type: MSO_SHAPE,
    x: float,
    y: float,
    w: float,
    h: float,
    color: RGBColor,
):
    arr = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    arr.fill.solid()
    arr.fill.fore_color.rgb = color
    arr.line.fill.background()
    arr.shadow.inherit = False
    return arr


def add_text(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    *,
    size: float = 12.0,
    bold: bool = False,
    color: RGBColor = SLATE,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.18,
    margin: tuple[float, float, float, float] = (0.04, 0.04, 0.02, 0.02),
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(margin[0])
    tf.margin_right = Inches(margin[1])
    tf.margin_top = Inches(margin[2])
    tf.margin_bottom = Inches(margin[3])
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return tb


def add_bullets(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    items: list[tuple[str, str]],
    *,
    size: float = 11.8,
    lead_color: RGBColor = INK,
    body_color: RGBColor = SLATE,
    bullet_char: str = "• ",
    space_after: float = 7.0,
    line_spacing: float = 1.18,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = line_spacing
        if bullet_char:
            r0 = p.add_run()
            r0.text = bullet_char
            r0.font.name = FONT
            r0.font.size = Pt(size)
            r0.font.bold = True
            r0.font.color.rgb = EMERALD
        if lead:
            r1 = p.add_run()
            r1.text = lead
            r1.font.name = FONT
            r1.font.size = Pt(size)
            r1.font.bold = True
            r1.font.color.rgb = lead_color
        if body:
            r2 = p.add_run()
            r2.text = body
            r2.font.name = FONT
            r2.font.size = Pt(size)
            r2.font.bold = False
            r2.font.color.rgb = body_color
    return tb


def add_pill(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    label: str,
    *,
    fill: RGBColor = SAGE_TINT,
    text_color: RGBColor = EMERALD,
    border: RGBColor | None = None,
    size: float = 9.2,
    bold: bool = True,
):
    shp = add_rect(slide, x, y, w, h, fill=fill, border=border, border_pt=0.75, rounded=True, radius=0.45)
    tf = shp.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.10)
    tf.margin_right = Inches(0.10)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.name = FONT
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = text_color
    return shp


def add_chrome(
    slide,
    slide_num: int,
    eyebrow: str,
    title: str,
    subtitle: str | None = None,
    *,
    accent: RGBColor = EMERALD,
) -> None:
    set_bg(slide, IVORY)
    add_rect(slide, 0, 0, 13.333, 0.08, fill=accent, border=None, rounded=False)
    ew = max(2.2, min(7.2, len(eyebrow) * 0.098 + 0.55))
    pill_fill = TERRACOTTA_TINT if accent == TERRACOTTA else SAGE_TINT
    add_pill(slide, 0.60, 0.24, ew, 0.28, eyebrow.upper(), fill=pill_fill, text_color=accent, size=8.8)
    add_text(slide, 0.60, 0.56, 12.13, 0.48, title, size=24.0, bold=True, color=INK, margin=(0, 0, 0, 0))
    if subtitle:
        add_text(slide, 0.60, 1.03, 12.13, 0.30, subtitle, size=11.8, color=MUTED, margin=(0, 0, 0, 0))
    add_rect(slide, 0.60, 1.36, 12.13, 0.015, fill=HAIRLINE, border=None, rounded=False)
    add_rect(slide, 0.60, 7.02, 12.13, 0.012, fill=HAIRLINE, border=None, rounded=False)
    add_text(
        slide,
        0.60,
        7.08,
        9.4,
        0.28,
        "Aarogya Vahan & ShravnCare  |  India's Connected Patient Transport & Home-Care Platform",
        size=8.8,
        color=MUTED,
        margin=(0, 0, 0, 0),
    )
    add_text(
        slide,
        11.20,
        7.08,
        1.53,
        0.28,
        f"{slide_num:02d} / {TOTAL_SLIDES:02d}",
        size=9.2,
        bold=True,
        color=EMERALD,
        align=PP_ALIGN.RIGHT,
        margin=(0, 0, 0, 0),
    )


def add_card(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: RGBColor = WHITE,
    top_bar: RGBColor | None = None,
    border: RGBColor = HAIRLINE,
    radius: float = 0.04,
):
    shp = add_rect(slide, x, y, w, h, fill=fill, border=border, border_pt=1.0, rounded=True, radius=radius)
    if top_bar is not None:
        add_rect(slide, x + 0.04, y + 0.01, w - 0.08, 0.07, fill=top_bar, border=None, rounded=False)
    return shp


def style_table(
    tbl,
    col_widths: list[float],
    headers: list[str],
    rows: list[list[str]],
    *,
    header_fill: RGBColor = EMERALD,
    font_size: float = 10.0,
    highlight_row: int | None = None,
) -> None:
    for ci, w in enumerate(col_widths):
        tbl.columns[ci].width = Inches(w)

    for ci, htext in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = header_fill
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.10)
        cell.margin_right = Inches(0.08)
        cell.margin_top = Inches(0.06)
        cell.margin_bottom = Inches(0.06)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        r = p.add_run()
        r.text = htext
        r.font.name = FONT
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = WHITE

    for ri, rdata in enumerate(rows, start=1):
        is_hi = highlight_row == ri - 1
        bg = SAGE_TINT if is_hi else (WHITE if ri % 2 == 1 else IVORY)
        for ci, val in enumerate(rdata):
            cell = tbl.cell(ri, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.10)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.05)
            cell.margin_bottom = Inches(0.05)
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT
            p.line_spacing = 1.14
            r = p.add_run()
            r.text = val
            r.font.name = FONT
            r.font.size = Pt(font_size - 0.2)
            r.font.bold = (ci == 0) or is_hi
            r.font.color.rgb = EMERALD_DARK if (is_hi and ci == 0) else (INK if ci == 0 else SLATE)


# ── 10 EXECUTIVE SLIDES ───────────────────────────────────────────────────────


def slide_01_cover(prs: Presentation) -> None:
    s = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(s, IVORY)
    add_rect(s, 0, 0, 8.20, 7.5, fill=EMERALD, border=None, rounded=False)
    add_rect(s, 8.20, 0, 0.09, 7.5, fill=TERRACOTTA, border=None, rounded=False)

    add_pill(
        s, 0.72, 0.80, 4.30, 0.34,
        "AVAILABLE IN ENGLISH & हिन्दी  ·  PAN-INDIA",
        fill=EMERALD_DARK, text_color=WHITE, border=RGBColor(0x3B, 0x82, 0x60), size=9.5,
    )
    add_text(
        s, 0.72, 1.48, 7.0, 1.38,
        "Aarogya Vahan &\nShravnCare",
        size=43.0, bold=True, color=WHITE, line_spacing=1.08, margin=(0, 0, 0, 0),
    )
    add_text(
        s, 0.72, 3.06, 6.9, 0.92,
        "India's Connected Patient Transport &\nTrusted Home-Care Platform",
        size=19.5, color=RGBColor(0xD1, 0xE7, 0xDD), line_spacing=1.24, margin=(0, 0, 0, 0),
    )
    add_rect(s, 0.72, 4.24, 2.2, 0.05, fill=TERRACOTTA, border=None, rounded=False)
    add_text(
        s, 0.72, 4.52, 6.8, 1.10,
        "Built for hospitals, charitable trusts, ambulance fleets, and families across India. Bringing hospital-grade reliability to patient transport and senior home care.",
        size=13.5, color=RGBColor(0xE8, 0xF3, 0xEC), line_spacing=1.34, margin=(0, 0, 0, 0),
    )
    add_text(
        s, 0.72, 6.62, 6.8, 0.40,
        "Executive Overview for Hospital Directors, Institutions & Investors  |  2026",
        size=10.5, color=RGBColor(0xA3, 0xC9, 0xB5), margin=(0, 0, 0, 0),
    )

    add_text(s, 8.76, 0.85, 4.0, 0.34, "ONE CONNECTED ECOSYSTEM", size=10.5, bold=True, color=EMERALD)

    cards = [
        ("PATIENT TRANSPORT", "Aarogya Vahan", "Reliable ambulance dispatch for hospitals, trusts, NGOs, and families. Six vehicle types, live tracking, and automatic GST billing.", EMERALD),
        ("SENIOR & HOME NURSING", "ShravnCare", "Trusted hospital-trained nurses at your doorstep for elderly parents and post-surgery recovery, with live WhatsApp family updates.", TERRACOTTA),
        ("SHARED CLINICAL TRUST", "Built for India's Reality", "Verified clinical staff, strict safety checks, simple English and Hindi workflows, and seamless handover between home and hospital.", COBALT),
    ]
    y = 1.38
    for tag, heading, desc, bar in cards:
        add_card(s, 8.76, y, 4.02, 1.66, fill=WHITE, top_bar=bar)
        add_text(s, 8.94, y + 0.16, 3.66, 0.24, tag, size=8.8, bold=True, color=bar, margin=(0, 0, 0, 0))
        add_text(s, 8.94, y + 0.42, 3.66, 0.34, heading, size=15.0, bold=True, color=INK, margin=(0, 0, 0, 0))
        add_text(s, 8.94, y + 0.80, 3.66, 0.76, desc, size=10.5, color=SLATE, line_spacing=1.22, margin=(0, 0, 0, 0))
        y += 1.84


def slide_02_two_gaps(prs: Presentation) -> None:
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(
        s, 2, "The Two Gaps We Solve",
        "Care Breaks Down Outside the Hospital Walls",
        "Every Indian family and hospital faces two daily struggles: getting patients safely to care, and caring for seniors safely at home.",
    )

    add_card(s, 0.60, 1.56, 5.88, 4.32, fill=WHITE, top_bar=TERRACOTTA)
    add_pill(s, 0.84, 1.80, 2.85, 0.28, "PATIENT TRANSPORT GAP", fill=TERRACOTTA_TINT, text_color=TERRACOTTA, size=9.0)
    add_text(s, 0.84, 2.18, 5.40, 0.38, "Unreliable Dispatch & Zero Live Visibility", size=17.0, bold=True, color=INK, margin=(0, 0, 0, 0))
    add_bullets(
        s, 0.84, 2.68, 5.40, 3.00,
        [
            ("Manual Phone Chaos: ", "Hospitals and trusts still coordinate ambulances over phone calls and chat groups, causing costly delays."),
            ("Families Left in the Dark: ", "Emergency rooms and relatives have no live ETA, no verified crew check, and no pickup confirmation."),
            ("Billing & Cash Leakage: ", "Informal pricing, missing GST tax invoices, and manual registers create daily accounting headaches."),
            ("No Flexible Institutional Rules: ", "Charitable trusts struggle to offer free community rides alongside standard public rides cleanly."),
        ],
        size=11.8, space_after=10.0,
    )

    add_card(s, 6.85, 1.56, 5.88, 4.32, fill=WHITE, top_bar=EMERALD)
    add_pill(s, 7.09, 1.80, 3.15, 0.28, "SENIOR & HOME NURSING GAP", fill=SAGE_TINT, text_color=EMERALD, size=9.0)
    add_text(s, 7.09, 2.18, 5.40, 0.38, "Senior Parents Alone While Children Live Away", size=17.0, bold=True, color=INK, margin=(0, 0, 0, 0))
    add_bullets(
        s, 7.09, 2.68, 5.40, 3.00,
        [
            ("Distance & Daily Worry: ", "Millions of elderly parents live independently while children work in other Indian cities or abroad."),
            ("Hard to Trust Strangers: ", "Local agencies send rotating, unverified attendants without ICU training, police checks, or sterile kits."),
            ("App Barriers for Elders: ", "Senior citizens dislike complex apps, while distant children want clear updates after every visit."),
            ("Post-Surgery Drop-Off: ", "Families discharged after surgery struggle to arrange punctual wound dressings, injections, or blood tests."),
        ],
        size=11.8, space_after=10.0,
    )

    add_rect(s, 0.60, 6.10, 12.13, 0.74, fill=EMERALD, border=None, rounded=True, radius=0.14)
    add_text(
        s, 0.85, 6.22, 11.65, 0.50,
        "OUR SOLUTION:  One connected healthcare platform that bridges emergency transport and trusted clinical care at home.",
        size=12.6, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=(0, 0, 0, 0),
    )


def slide_03_system_flowchart(prs: Presentation) -> None:
    """NEW Visual System Flowchart: How Both Services Operate, Differ, Share & Connect."""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(
        s, 3, "Visual System Flowchart",
        "How Both Services Operate, Differ, Share & Connect",
        "Two focused daily workflows linked by seamless clinical handovers and powered by one shared platform foundation.",
    )

    # ── TOP SWIMLANE: AAROGYA VAHAN ───────────────────────────────────────────
    add_rect(s, 0.60, 1.50, 12.13, 1.60, fill=SAGE_TINT, border=EMERALD, border_pt=1.2, rounded=True, radius=0.04)
    add_pill(s, 0.78, 1.62, 4.95, 0.28, "AAROGYA VAHAN: URGENT & INSTITUTIONAL TRANSPORT", fill=EMERALD, text_color=WHITE, size=8.8)

    vahan_nodes = [
        ("1. Hospital Desk or\nFamily Request", "Phone desk, app, or scheduled transfer"),
        ("2. Nearest Verified\nAmbulance Match", "Right vehicle category & verified crew"),
        ("3. PIN Pickup &\nLive Tracking Link", "Zero-app map link for family & ER"),
        ("4. Safe Hospital Drop\n& Auto GST Invoice", "Transparent fare & instant receipt"),
    ]
    nx = 0.78
    nw = 2.66
    for idx, (heading, sub) in enumerate(vahan_nodes):
        add_rect(s, nx, 2.00, nw, 0.96, fill=WHITE, border=EMERALD, border_pt=0.9, rounded=True, radius=0.08)
        add_text(s, nx + 0.12, 2.06, nw - 0.24, 0.52, heading, size=10.8, bold=True, color=INK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.10, margin=(0, 0, 0, 0))
        add_text(s, nx + 0.10, 2.60, nw - 0.20, 0.30, sub, size=8.9, color=MUTED, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=(0, 0, 0, 0))
        if idx < 3:
            add_arrow(s, MSO_SHAPE.RIGHT_ARROW, nx + nw + 0.08, 2.34, 0.22, 0.28, EMERALD)
        nx += nw + 0.38

    # ── CENTER CROSS-LANE CONNECTORS (DOWN & UP ARROWS) ───────────────────────
    # Left: Downward Arrow (Aarogya Vahan -> ShravnCare)
    add_arrow(s, MSO_SHAPE.DOWN_ARROW, 0.96, 3.20, 0.42, 0.80, EMERALD)
    add_rect(s, 1.50, 3.24, 4.95, 0.72, fill=WHITE, border=EMERALD, border_pt=1.2, rounded=True, radius=0.14)
    add_text(s, 1.66, 3.30, 4.65, 0.24, "AAROGYA VAHAN TO SHRAVNCARE", size=8.4, bold=True, color=EMERALD, margin=(0, 0, 0, 0))
    add_text(s, 1.66, 3.54, 4.65, 0.36, "Hospital Discharge feeds Post-Surgery Recovery & Senior Care", size=10.6, bold=True, color=INK, margin=(0, 0, 0, 0))

    # Right: Upward Arrow (ShravnCare -> Aarogya Vahan)
    add_arrow(s, MSO_SHAPE.UP_ARROW, 6.86, 3.20, 0.42, 0.80, TERRACOTTA)
    add_rect(s, 7.40, 3.24, 5.15, 0.72, fill=WHITE, border=TERRACOTTA, border_pt=1.2, rounded=True, radius=0.14)
    add_text(s, 7.56, 3.30, 4.85, 0.24, "SHRAVNCARE TO AAROGYA VAHAN", size=8.4, bold=True, color=TERRACOTTA, margin=(0, 0, 0, 0))
    add_text(s, 7.56, 3.54, 4.85, 0.36, "Red-Flag Vitals trigger 1-Tap ALS Ambulance + Clinical Handover", size=10.4, bold=True, color=INK, margin=(0, 0, 0, 0))

    # ── BOTTOM SWIMLANE: SHRAVNCARE ─────────────────────────────────────────
    add_rect(s, 0.60, 4.10, 12.13, 1.60, fill=TERRACOTTA_TINT, border=TERRACOTTA, border_pt=1.2, rounded=True, radius=0.04)
    add_pill(s, 0.78, 4.22, 4.60, 0.28, "SHRAVNCARE: PLANNED SENIOR & HOME NURSING", fill=TERRACOTTA, text_color=WHITE, size=8.8)

    shravan_nodes = [
        ("1. Family / NRI Child\nPicks Care Plan", "WhatsApp setup & monthly AutoPay"),
        ("2. Fixed Hospital-Trained\nNurse Visits Parent", "Zero app needed for elderly parent"),
        ("3. OTP Consent, Vitals,\nLabs & Safe Waste", "QR sterile kits & sealed disposal"),
        ("4. Live WhatsApp Vitals\n& Doctor Review", "30-min MBBS call on abnormal readings"),
    ]
    nx = 0.78
    for idx, (heading, sub) in enumerate(shravan_nodes):
        add_rect(s, nx, 4.60, nw, 0.96, fill=WHITE, border=TERRACOTTA, border_pt=0.9, rounded=True, radius=0.08)
        add_text(s, nx + 0.12, 4.66, nw - 0.24, 0.52, heading, size=10.8, bold=True, color=INK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.10, margin=(0, 0, 0, 0))
        add_text(s, nx + 0.10, 5.20, nw - 0.20, 0.30, sub, size=8.9, color=MUTED, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=(0, 0, 0, 0))
        if idx < 3:
            add_arrow(s, MSO_SHAPE.RIGHT_ARROW, nx + nw + 0.08, 4.94, 0.22, 0.28, TERRACOTTA)
        nx += nw + 0.38

    # ── SHARED FOUNDATION BAR ─────────────────────────────────────────────────
    add_rect(s, 0.60, 5.88, 12.13, 0.98, fill=EMERALD, border=None, rounded=True, radius=0.08)
    add_text(
        s, 0.80, 5.96, 11.73, 0.26,
        "WHAT BOTH SHARE: ONE UNIFIED HEALTHCARE PLATFORM FOUNDATION",
        size=9.2, bold=True, color=RGBColor(0xA3, 0xC9, 0xB5), margin=(0, 0, 0, 0),
    )
    shared = [
        "Verified Clinical Network",
        "Single Billing & GST",
        "Safety, Consent & DPDP",
        "English & Regional",
        "Organic City Expansion",
    ]
    sx = 0.80
    sw = 2.22
    for label in shared:
        add_pill(
            s, sx, 6.30, sw, 0.40,
            label, fill=EMERALD_DARK, text_color=WHITE, border=RGBColor(0x3B, 0x82, 0x60), size=9.4,
        )
        sx += sw + 0.16


def slide_04_journey_flowchart(prs: Presentation) -> None:
    """NEW Visual Customer Journey Flowchart: End-to-End Customer & Family Journey."""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(
        s, 4, "Visual Customer Journey",
        "End-to-End Customer & Family Journey",
        "Clear, low-friction flows for hospital transfers, NRI senior care, and safety-first expansion in new cities.",
    )

    # ── JOURNEY A: EMERGENCY OR HOSPITAL TRANSFER ─────────────────────────────
    add_rect(s, 0.60, 1.50, 12.13, 1.88, fill=SAGE_TINT, border=EMERALD, border_pt=1.1, rounded=True, radius=0.04)
    add_pill(s, 0.78, 1.62, 4.20, 0.28, "JOURNEY A: EMERGENCY OR HOSPITAL TRANSFER", fill=EMERALD, text_color=WHITE, size=8.8)

    j_a = [
        ("1. Call Desk or\nTap App", "1-click phone desk or mobile booking"),
        ("2. Rate or Free\nCommunity Check", "Standard govt rate or free beneficiary"),
        ("3. Family & ER\nGet Live Link", "Browser map with zero app download"),
        ("4. PIN Pickup &\nSafe Arrival", "Verified pickup & AIS-140 GPS"),
        ("5. Optional\nRecovery Offer", "Post-surgery home care via WhatsApp"),
    ]
    bx = 0.78
    bw = 2.08
    for idx, (heading, sub) in enumerate(j_a):
        add_rect(s, bx, 2.02, bw, 1.20, fill=WHITE, border=EMERALD, border_pt=0.85, rounded=True, radius=0.08)
        add_text(s, bx + 0.10, 2.08, bw - 0.20, 0.56, heading, size=10.6, bold=True, color=INK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.10, margin=(0, 0, 0, 0))
        add_text(s, bx + 0.08, 2.66, bw - 0.16, 0.46, sub, size=8.8, color=MUTED, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.12, margin=(0, 0, 0, 0))
        if idx < 4:
            add_arrow(s, MSO_SHAPE.RIGHT_ARROW, bx + bw + 0.07, 2.48, 0.20, 0.26, EMERALD)
        bx += bw + 0.345

    # ── JOURNEY B: SENIOR PARENT CARE FROM ANYWHERE ───────────────────────────
    add_rect(s, 0.60, 3.56, 12.13, 1.88, fill=TERRACOTTA_TINT, border=TERRACOTTA, border_pt=1.1, rounded=True, radius=0.04)
    add_pill(s, 0.78, 3.68, 4.35, 0.28, "JOURNEY B: SENIOR PARENT CARE FROM ANYWHERE", fill=TERRACOTTA, text_color=WHITE, size=8.8)

    j_b = [
        ("1. Child Subscribes\n(Monthly AutoPay)", "Simple WhatsApp setup from any city"),
        ("2. Fixed Primary &\nBackup Nurse", "Familiar hospital-trained nurse team"),
        ("3. Home Visit\n(Zero App)", "Phone call & paper Health File for parent"),
        ("4. Live WhatsApp\nVitals & Labs", "BP, sugar, wound photos & NABL report"),
        ("5. Doctor Review\nor 1-Tap ALS", "30-min MBBS call or instant ambulance"),
    ]
    bx = 0.78
    for idx, (heading, sub) in enumerate(j_b):
        add_rect(s, bx, 4.08, bw, 1.20, fill=WHITE, border=TERRACOTTA, border_pt=0.85, rounded=True, radius=0.08)
        add_text(s, bx + 0.10, 4.14, bw - 0.20, 0.56, heading, size=10.6, bold=True, color=INK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.10, margin=(0, 0, 0, 0))
        add_text(s, bx + 0.08, 4.72, bw - 0.16, 0.46, sub, size=8.8, color=MUTED, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.12, margin=(0, 0, 0, 0))
        if idx < 4:
            add_arrow(s, MSO_SHAPE.RIGHT_ARROW, bx + bw + 0.07, 4.54, 0.20, 0.26, TERRACOTTA)
        bx += bw + 0.345

    # ── COMPACT BOTTOM BRANCH: WHEN A CITY IS NOT YET ACTIVE ──────────────────
    add_rect(s, 0.60, 5.64, 12.13, 1.22, fill=SAND, border=HAIRLINE, border_pt=1.0, rounded=True, radius=0.06)
    add_rect(s, 0.60, 5.64, 0.12, 1.22, fill=CRIMSON, border=None, rounded=False)
    add_text(
        s, 0.86, 5.72, 11.70, 0.26,
        "WHEN A CITY IS NOT YET ACTIVE: SAFETY FIRST, THEN DEMAND-LED ORGANIC EXPANSION",
        size=9.0, bold=True, color=CRIMSON, margin=(0, 0, 0, 0),
    )

    branch = [
        ("1-Tap Call 108 / 112 First", CRIMSON_TINT, CRIMSON),
        ("Local Demand Logged", WHITE, EMERALD),
        ("Recommend Hospital / Trust", WHITE, AMBER),
        ("Warm Lead Queue (Zero Spam)", WHITE, EMERALD_DARK),
    ]
    cx = 0.86
    cw = 2.64
    for idx, (label, bg, col) in enumerate(branch):
        add_rect(s, cx, 6.08, cw, 0.62, fill=bg, border=col, border_pt=1.0, rounded=True, radius=0.14)
        add_text(s, cx + 0.08, 6.12, cw - 0.16, 0.54, label, size=10.2, bold=True, color=col, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=(0, 0, 0, 0))
        if idx < 3:
            add_arrow(s, MSO_SHAPE.RIGHT_ARROW, cx + cw + 0.08, 6.26, 0.20, 0.26, SLATE_DARK)
        cx += cw + 0.365


def slide_05_vahan_institutions(prs: Presentation) -> None:
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(
        s, 5, "Aarogya Vahan: Built for Institutions",
        "Six Vehicle Types & Six Practical Tools for Hospitals, Trusts & NGOs",
        "Built directly around how Indian hospital desks, charitable trusts, NGOs, and corporate medical teams operate daily.",
    )

    # Compact 6-Vehicle Modality Strip at Top
    add_text(s, 0.60, 1.46, 2.30, 0.30, "6 VEHICLE TYPES:", size=9.4, bold=True, color=EMERALD, valign=MSO_ANCHOR.MIDDLE, margin=(0, 0, 0, 0))
    mods = [
        ("PTV (Patient)", COBALT, COBALT_TINT),
        ("BLS (Basic Life)", AMBER, AMBER_TINT),
        ("ALS (ICU Ready)", CRIMSON, CRIMSON_TINT),
        ("Hearse: Basic", SLATE_DARK, SLATE_TINT),
        ("Hearse: AC", SLATE_DARK, SLATE_TINT),
        ("Hearse: Deep Freeze", SLATE_DARK, SLATE_TINT),
    ]
    mx = 2.15
    mw = 1.68
    for label, col, tint in mods:
        add_pill(s, mx, 1.46, mw, 0.32, label, fill=tint, text_color=col, border=col, size=8.6)
        mx += mw + 0.10

    # 3x2 Institutional Tools Grid
    cards = [
        ("01", "Flexible 3-Mode Pricing", EMERALD,
         "Run government-mandated rates for all, free rides for all, or free rides for your own community/staff and standard rates for the public using an approved beneficiary list."),
        ("02", "1-Click Phone Desk Booking", COBALT,
         "When a caller cannot use a smartphone, your desk books an ambulance in seconds and automatically sends them an SMS with their PIN and live tracking link."),
        ("03", "No-App Live Tracking Link", EMERALD_MID,
         "Share a private, time-limited live map link with anxious family members or the receiving Hospital ER. Opens in any browser while protecting patient privacy."),
        ("04", "Scheduled Transfers", AMBER,
         "Book routine discharges, dialysis runs, and inter-hospital transfers up to 30 days ahead. The platform dispatches automatically 30 minutes before pickup."),
        ("05", "Readiness & Sanitization Hold", TERRACOTTA,
         "Drivers confirm oxygen, stretcher, AED, or cooling readiness before every shift. A 1-tap sanitization hold keeps vehicles off duty after infectious or hearse trips."),
        ("06", "Auto GST Invoices", SLATE_DARK,
         "Every completed trip and monthly institutional account generates compliant Indian GST tax invoices and clean downloadable monthly statements for effortless audits."),
    ]
    cw = 3.88
    ch = 2.34
    for idx, (num, title, col, body) in enumerate(cards):
        row = idx // 3
        col_i = idx % 3
        x = 0.60 + col_i * (cw + 0.245)
        y = 1.94 + row * (ch + 0.24)
        add_card(s, x, y, cw, ch, fill=WHITE, top_bar=col)
        add_pill(s, x + 0.18, y + 0.20, 0.48, 0.28, num, fill=col, text_color=WHITE, size=10.0)
        add_text(s, x + 0.76, y + 0.18, cw - 0.92, 0.32, title, size=13.2, bold=True, color=INK, valign=MSO_ANCHOR.MIDDLE, margin=(0, 0, 0, 0))
        add_text(s, x + 0.18, y + 0.64, cw - 0.36, 1.56, body, size=10.6, color=SLATE, line_spacing=1.22, margin=(0, 0, 0, 0))


def slide_06_shravan_services(prs: Presentation) -> None:
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(
        s, 6, "ShravnCare: Clinical Services & Nurse Model",
        "15 All-Inclusive Home Clinical Services & Punctual Nurse Matching",
        "Every visit includes sealed, single-use sterile kits and safe bio-waste carry-back at 20% to 30% below hospital home-care rates.",
        accent=TERRACOTTA,
    )

    add_text(s, 0.60, 1.48, 7.20, 0.26, "ALL-INCLUSIVE CLINICAL MENU & POST-SURGERY PACKS (STERILE KIT INCLUDED)", size=9.2, bold=True, color=EMERALD, margin=(0, 0, 0, 0))
    tbl_shape = s.shapes.add_table(9, 4, Inches(0.60), Inches(1.78), Inches(7.20), Inches(5.02))
    style_table(
        tbl_shape.table,
        [2.75, 1.85, 1.30, 1.30],
        ["Clinical Service / Recovery Pack", "Customer Price", "Nurse Payout", "Net Margin"],
        [
            ["Vitals & Senior Wellness Check", "₹349 / ₹499 (Couple ₹569+)", "₹150 to ₹220", "52% to 53%"],
            ["12-Lead Portable Home ECG", "₹649 (Couple ₹1,049)", "₹280 / ₹390", "53% to 58%"],
            ["NABL Blood & Urine Lab Panels", "₹1,299 / ₹2,199", "₹220 to ₹280", "55% to 56%"],
            ["Injection / Home Nebulization", "₹449 / ₹499", "₹180 to ₹200", "53% to 57%"],
            ["Wound Dressing / Stitch Removal", "₹649 to ₹899", "₹260 to ₹360", "50% to 53%"],
            ["IV Drip / Catheter / Feeding Tube", "₹749 to ₹999", "₹300 to ₹420", "48% to 51%"],
            ["Post-Surgery 5-Visit Recovery Pack", "₹2,999 (Saves ₹346)", "₹1,340 total", "₹1,424 (47%)"],
            ["5-Day Injection Course Pack", "₹1,999 (₹399 / visit)", "₹900 total", "₹1,024 (51%)"],
        ],
        header_fill=EMERALD,
        font_size=9.5,
        highlight_row=6,
    )

    add_card(s, 8.02, 1.54, 4.71, 2.48, fill=WHITE, top_bar=TERRACOTTA)
    add_text(s, 8.20, 1.72, 4.35, 0.30, "Verified Hospital & Freelance Nurses", size=13.8, bold=True, color=INK, margin=(0, 0, 0, 0))
    add_bullets(
        s, 8.20, 2.08, 4.35, 1.84,
        [
            ("Right Skill for Every Task: ", "Lab techs for draws/ECG, registered GNM/B.Sc nurses for dressings/injections, and ICU nurses for IV/catheter care."),
            ("Independent Practitioners: ", "Private-hospital, retired, and freelance nurses work ethically off-duty with zero government-staff conflict."),
            ("3× Hourly Earnings: ", "Short 20 to 40 minute visits let nurses earn meaningful supplemental income safely."),
        ],
        size=10.2, space_after=5.0,
    )

    add_card(s, 8.02, 4.20, 4.71, 2.60, fill=WHITE, top_bar=COBALT)
    add_text(s, 8.20, 4.38, 4.35, 0.30, "Daily Commute Matching & Punctuality", size=13.8, bold=True, color=INK, margin=(0, 0, 0, 0))
    add_bullets(
        s, 8.20, 4.74, 4.35, 1.98,
        [
            ("3 Smart Zones: ", "Visits are matched near home, along daily commute roads, or near workplaces to avoid traffic delays."),
            ("45-Minute Shift Buffer: ", "Schedules keep a 45-minute buffer after hospital duty so late handovers never delay families."),
            ("Automatic Backup Handover: ", "If a primary nurse is delayed 30 minutes before a visit, the fixed backup nurse steps in automatically."),
        ],
        size=10.2, space_after=5.0,
    )


def slide_07_safety_privacy(prs: Presentation) -> None:
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(
        s, 7, "Safety, Clinical Standards & Privacy",
        "Hospital-Grade Safety Built Into Every Home Visit & Ambulance Trip",
        "Designed to protect elderly patients, visiting female nurses, and partner institutions under Indian medical and privacy laws.",
    )

    quads = [
        ("2-STAGE POLICE VERIFICATION & AIS-140 GPS", EMERALD, [
            ("2-Stage Nurse Verification: ", "Instant digital Aadhaar, nursing council, and court/FIR checks before Day 1, followed by official local police verification after Visit 3."),
            ("AIS-140 Dual GPS Tracking: ", "Live driver phone GPS with automatic 15-second failover to government-compliant AIS-140 vehicle hardware."),
        ]),
        ("FEMALE NURSE SAFETY PROTOCOL", TERRACOTTA, [
            ("Daytime-Only Solo Visits: ", "Solo female nurses visit verified households only between 7:00 AM and 7:00 PM with a family member present."),
            ("Live Check-In Timer & Silent SOS: ", "A 20-minute arrival safety timer and 1-tap silent SOS alert connect directly to our operations desk."),
        ]),
        ("CLINICAL GUARDRAILS & MBBS REVIEW", CRIMSON, [
            ("PIN/OTP Consent & Limits: ", "Mandatory patient PIN before ambulance start, 4-digit OTP + prescription for home procedures, and zero first-dose IV antibiotics at home."),
            ("Allergy Kit & 30-Min Doctor Call: ", "Nurses carry emergency kits, wait 15 minutes after injections, and escalate abnormal readings to an on-call MBBS doctor."),
        ]),
        ("BIO-MEDICAL WASTE & DPDP PRIVACY", COBALT, [
            ("Certified Bio-Waste Disposal: ", "Used needles and dressings leave in sealed sharps boxes (photo-verified before payout) to certified bio-waste hubs."),
            ("India DPDP Privacy Protection: ", "Explicit patient consent records, encrypted data storage, and zero personal details exposed on shareable tracking links."),
        ]),
    ]
    qw = 5.92
    qh = 2.02
    for idx, (title, col, bullets) in enumerate(quads):
        row = idx // 2
        ci = idx % 2
        x = 0.60 + ci * (qw + 0.29)
        y = 1.54 + row * (qh + 0.20)
        add_card(s, x, y, qw, qh, fill=WHITE, top_bar=col)
        add_text(s, x + 0.18, y + 0.16, qw - 0.36, 0.26, title, size=10.3, bold=True, color=col, margin=(0, 0, 0, 0))
        add_bullets(s, x + 0.18, y + 0.48, qw - 0.36, 1.44, bullets, size=10.3, space_after=5.5)

    add_rect(s, 0.60, 5.94, 12.13, 0.88, fill=EMERALD, border=None, rounded=True, radius=0.10)
    add_text(
        s, 0.86, 6.06, 11.60, 0.30,
        "GROUP MEDICAL INDEMNITY INSURANCE & QUALITY ASSURANCE",
        size=10.2, bold=True, color=RGBColor(0xA3, 0xC9, 0xB5), margin=(0, 0, 0, 0),
    )
    add_text(
        s, 0.86, 6.38, 11.60, 0.34,
        "Every clinical visit is backed by Group Medical Indemnity Insurance, sealed QR-tracked sterile kits, and 90-minute cold-chain NABL lab delivery.",
        size=11.0, color=WHITE, margin=(0, 0, 0, 0),
    )


def slide_08_business_model(prs: Presentation) -> None:
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(
        s, 8, "Business Model & Strong Unit Economics",
        "Predictable Institutional Subscriptions Paired With High-Margin Senior Care",
        "Two complementary revenue engines running on one unified billing, GST invoicing, and transparent bank-settlement backbone.",
    )

    add_text(s, 0.60, 1.46, 12.13, 0.26, "AAROGYA VAHAN: THREE INSTITUTIONAL & FLEET REVENUE STREAMS", size=9.5, bold=True, color=EMERALD, margin=(0, 0, 0, 0))
    vahan_rev = [
        ("Per-Ambulance Onboarding Fee", "One-time fee tiered by vehicle category at registration, backed by a clean 7-day refund guarantee.", EMERALD),
        ("Flexible Monthly Subscription", "Per-vehicle monthly subscription with optional configurable trial period and smooth UPI AutoPay billing.", COBALT),
        ("12% Per-Trip Fee & Settlements", "Transparent 12% platform fee on paid rides (0% on free trust rides) with clean, scheduled bank settlements.", TERRACOTTA),
    ]
    vx = 0.60
    vw = 3.88
    for title, desc, col in vahan_rev:
        add_card(s, vx, 1.76, vw, 1.24, fill=WHITE, top_bar=col)
        add_text(s, vx + 0.16, 1.92, vw - 0.32, 0.28, title, size=12.4, bold=True, color=INK, margin=(0, 0, 0, 0))
        add_text(s, vx + 0.16, 2.24, vw - 0.32, 0.68, desc, size=10.0, color=SLATE, line_spacing=1.18, margin=(0, 0, 0, 0))
        vx += vw + 0.245

    add_text(s, 0.60, 3.20, 12.13, 0.26, "SHRAVNCARE: RECURRING SENIOR PLANS (MONTHLY AUTOPAY · QUARTERLY 5% OFF · ANNUAL 10% OFF)", size=9.5, bold=True, color=TERRACOTTA, margin=(0, 0, 0, 0))
    tbl_shape = s.shapes.add_table(4, 6, Inches(0.60), Inches(3.50), Inches(12.13), Inches(2.58))
    style_table(
        tbl_shape.table,
        [1.75, 1.65, 1.65, 1.75, 3.58, 1.75],
        [
            "Shravan Plan",
            "1 Parent / Mo",
            "Couple / Mo",
            "Visits / Month",
            "Included NABL Labs & Family Care Benefits",
            "Net Margin",
        ],
        [
            ["Essential", "₹1,999", "₹3,299", "2 Nurse Visits", "Monthly sugar, urine & kidney check + quarterly HbA1c/lipid + pill-box audit + live WhatsApp updates.", "60% to 61%"],
            ["Gold (Hero)", "₹3,299", "₹5,499", "4 Weekly Visits", "Monthly vitals & labs + quarterly full panel + home 12-lead ECG + doctor review + priority ambulance.", "57% to 59%"],
            ["Platinum", "₹4,999", "₹8,299", "6 Visits + 1 Procedure", "Monthly CBC/KFT/electrolytes + 6-month full check + ECG every 6 weeks + Dedicated NRI Care Manager.", "57% to 58%"],
        ],
        header_fill=EMERALD,
        font_size=9.5,
        highlight_row=1,
    )

    add_rect(s, 0.60, 6.24, 12.13, 0.60, fill=SAGE_TINT, border=EMERALD, border_pt=1.0, rounded=True, radius=0.14)
    add_text(
        s, 0.84, 6.32, 11.65, 0.44,
        "RECOVERY PACK UPSIDE:  Post-Surgery 5-Visit Pack (₹2,999 · 47% net margin) & 5-Day Injection Pack (₹1,999 · 51% net margin) convert smoothly into recurring ShravnCare plans.",
        size=10.8, bold=True, color=EMERALD_DARK, valign=MSO_ANCHOR.MIDDLE, margin=(0, 0, 0, 0),
    )


def slide_09_national_rollout(prs: Presentation) -> None:
    """Dedicated 3-stage India expansion timeline (ONLY mention of Chandigarh Tricity in the deck)."""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(
        s, 9, "National Rollout Plan",
        "Disciplined 3-Stage Expansion Across India",
        "Prove high-density operations in our anchor hub, expand across North India corridors, and scale nationwide via real demand.",
    )

    # Horizontal connector bar with nodes
    add_rect(s, 1.50, 1.98, 10.30, 0.08, fill=EMERALD, border=None, rounded=False)

    stages = [
        (
            "STAGE 1  ·  ANCHOR LAUNCH",
            "Chandigarh Tricity Network",
            EMERALD,
            [
                ("Anchor Institutional Partners: ", "Onboard hospitals, charitable trusts, and ambulance fleets across Chandigarh Tricity."),
                ("Verified Nursing Density: ", "Activate hospital-trained home nurses, NABL lab drop-points, and certified bio-waste hubs."),
                ("Connected Proof: ", "Validate hospital discharge-to-home recovery conversion and NRI senior family adoption."),
            ],
        ),
        (
            "STAGE 2  ·  NORTH INDIA",
            "Punjab, Haryana, Himachal & Uttarakhand",
            TERRACOTTA,
            [
                ("High-Demand Corridors: ", "Expand into Ambala, Ludhiana, Jalandhar, Patiala, Shimla, and Dehradun."),
                ("Warm Partner Pipeline: ", "Use hospital referrals and unserviced-area demand data to open cities with immediate volume."),
                ("Multi-City Families: ", "Enable children in metro cities and abroad to manage care for parents across North India."),
            ],
        ),
        (
            "STAGE 3  ·  PAN-INDIA SCALE",
            "Demand-Led National Network",
            COBALT,
            [
                ("Data-Guided City Launches: ", "Enter Tier 1 and Tier 2 cities nationwide where real patient searches cluster first."),
                ("Enterprise Hospital Chains: ", "Deploy unified transport and post-discharge nursing across multi-state hospital networks."),
                ("NRI & Corporate Portfolios: ", "Scale nationwide elder-care subscriptions and corporate employee parent-care programs."),
            ],
        ),
    ]
    sx = 0.60
    sw = 3.88
    for idx, (tag, title, col, bullets) in enumerate(stages):
        dot = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(sx + sw / 2 - 0.17), Inches(1.85), Inches(0.34), Inches(0.34))
        dot.fill.solid()
        dot.fill.fore_color.rgb = col
        dot.line.color.rgb = WHITE
        dot.line.width = Pt(2.5)

        add_card(s, sx, 2.34, sw, 3.40, fill=WHITE, top_bar=col)
        add_pill(s, sx + 0.18, 2.52, 2.35, 0.26, tag, fill=col, text_color=WHITE, size=8.5)
        add_text(s, sx + 0.18, 2.86, sw - 0.36, 0.48, title, size=13.5, bold=True, color=INK, line_spacing=1.12, margin=(0, 0, 0, 0))
        add_bullets(s, sx + 0.18, 3.42, sw - 0.36, 2.22, bullets, size=10.4, space_after=6.5)

        if idx < 2:
            add_arrow(s, MSO_SHAPE.RIGHT_ARROW, sx + sw + 0.03, 3.88, 0.19, 0.28, col)
        sx += sw + 0.245

    add_rect(s, 0.60, 5.96, 12.13, 0.86, fill=EMERALD, border=None, rounded=True, radius=0.10)
    add_text(
        s, 0.86, 6.08, 11.60, 0.62,
        "CAPITAL-EFFICIENT GROWTH:  Asset-light fleet & nursing partnerships + organic unserviced-area demand capture = zero wasted expansion spend.",
        size=11.8, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, margin=(0, 0, 0, 0),
    )


def slide_10_why_cta(prs: Presentation) -> None:
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_chrome(
        s, 10, "Why Aarogya & Next Steps",
        "Built for Institutional Trust, Recurring Margins & National Scale",
        "One unified healthcare platform ready to serve hospitals, charitable trusts, families, and investors across India.",
    )

    pillars = [
        ("01", "Institutional-First Trust", EMERALD,
         "Purpose-built for Indian hospitals, charitable trusts, and NGOs with 3-mode pricing, phone-desk booking, shareable ER tracking, and automatic GST invoicing."),
        ("02", "High-Margin Recurring Care", TERRACOTTA,
         "ShravnCare delivers 57% to 61% net margins on predictable monthly, quarterly, and annual senior plans paid by out-of-city and NRI children."),
        ("03", "Safety & Privacy by Design", CRIMSON,
         "2-stage police checks, daytime female nurse safeguards, mandatory PIN/OTP consent, certified bio-waste tracking, indemnity insurance, and DPDP compliance."),
        ("04", "Unified Pan-India Platform", COBALT,
         "One shared clinical network, English and Hindi workflows, zero-spam demand-led city launches, and seamless handover from hospital discharge to home."),
    ]
    pw = 5.92
    ph = 1.92
    for idx, (num, title, col, desc) in enumerate(pillars):
        row = idx // 2
        ci = idx % 2
        x = 0.60 + ci * (pw + 0.29)
        y = 1.56 + row * (ph + 0.22)
        add_card(s, x, y, pw, ph, fill=WHITE, top_bar=col)
        add_pill(s, x + 0.18, y + 0.22, 0.50, 0.30, num, fill=col, text_color=WHITE, size=10.5)
        add_text(s, x + 0.78, y + 0.20, pw - 0.96, 0.34, title, size=14.8, bold=True, color=INK, valign=MSO_ANCHOR.MIDDLE, margin=(0, 0, 0, 0))
        add_text(s, x + 0.18, y + 0.68, pw - 0.36, 1.12, desc, size=11.0, color=SLATE, line_spacing=1.24, margin=(0, 0, 0, 0))

    add_rect(s, 0.60, 5.76, 12.13, 1.08, fill=EMERALD, border=None, rounded=True, radius=0.08)
    add_text(
        s, 0.90, 5.90, 8.20, 0.38,
        "Partner With Us to Transform Patient Transport & Senior Care",
        size=16.2, bold=True, color=WHITE, margin=(0, 0, 0, 0),
    )
    add_text(
        s, 0.90, 6.32, 8.20, 0.36,
        "For Hospital Directors & Trusts: Book a 15-min walkthrough.   |   For Investors: Request our financial model.",
        size=10.8, color=RGBColor(0xD1, 0xE7, 0xDD), margin=(0, 0, 0, 0),
    )
    add_pill(s, 9.35, 6.06, 3.10, 0.48, "LET'S CONNECT", fill=TERRACOTTA, text_color=WHITE, size=11.8)


def audit_deck(pptx_path: Path) -> None:
    """Automated editorial & native-shape verification gate."""
    prs = Presentation(str(pptx_path))
    assert len(prs.slides) == TOTAL_SLIDES, f"Expected {TOTAL_SLIDES} slides, got {len(prs.slides)}"

    em_dashes = 0
    en_dashes = 0
    backticks = 0
    ascii_arrows = 0
    embedded_images = 0
    total_shapes = 0
    banned_hits: list[tuple[int, str]] = []
    tricity_slides: list[int] = []

    for s_idx, slide in enumerate(prs.slides, start=1):
        slide_texts: list[str] = []
        for shp in slide.shapes:
            total_shapes += 1
            if shp.shape_type == MSO_SHAPE_TYPE.PICTURE:
                embedded_images += 1
            if shp.has_text_frame:
                slide_texts.append(shp.text_frame.text)
            if shp.has_table:
                for row in shp.table.rows:
                    for cell in row.cells:
                        slide_texts.append(cell.text)
        joined = "\n".join(slide_texts)
        em_dashes += joined.count("—")
        en_dashes += joined.count("–")
        backticks += joined.count("`")
        ascii_arrows += joined.count("->")

        if re.search(r"\b(tricity|chandigarh)\b", joined, flags=re.IGNORECASE):
            tricity_slides.append(s_idx)

        for term in BANNED_TERMS:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", joined, flags=re.IGNORECASE):
                banned_hits.append((s_idx, term))

    print(
        f"EDITORIAL_AUDIT: slides={len(prs.slides)} shapes={total_shapes} "
        f"embedded_images={embedded_images} em_dashes={em_dashes} en_dashes={en_dashes} "
        f"backticks={backticks} ascii_arrows={ascii_arrows} "
        f"banned_hits={banned_hits} tricity_slides={tricity_slides}"
    )

    errors: list[str] = []
    if em_dashes > 0 or en_dashes > 0:
        errors.append(f"Found dashes: em={em_dashes}, en={en_dashes}")
    if backticks > 0 or ascii_arrows > 0:
        errors.append(f"Found raw markdown/arrows: backticks={backticks}, ascii_arrows={ascii_arrows}")
    if embedded_images > 0:
        errors.append(f"Found {embedded_images} embedded images (must be 0)")
    if banned_hits:
        errors.append(f"Found banned terms: {banned_hits}")
    if tricity_slides != [9]:
        errors.append(f"Expected Tricity/Chandigarh ONLY on slide [9], found on {tricity_slides}")
    if errors:
        raise SystemExit("EDITORIAL AUDIT FAILED: " + " | ".join(errors))
    print("EDITORIAL_AUDIT_STATUS=PASS")


def build_deck() -> Path:
    prs = new_prs()
    slide_01_cover(prs)
    slide_02_two_gaps(prs)
    slide_03_system_flowchart(prs)
    slide_04_journey_flowchart(prs)
    slide_05_vahan_institutions(prs)
    slide_06_shravan_services(prs)
    slide_07_safety_privacy(prs)
    slide_08_business_model(prs)
    slide_09_national_rollout(prs)
    slide_10_why_cta(prs)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUT_PATH))
    return OUT_PATH


if __name__ == "__main__":
    out = build_deck()
    print(f"SAVED_DECK={out} ({out.stat().st_size} bytes, {TOTAL_SLIDES} slides)")
    audit_deck(out)
