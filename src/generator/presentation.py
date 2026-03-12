"""Phase 6: PPTX presentation generator.

Generates 15-18 slide professional presentation using python-pptx.
Dual-branded with client colors (headers) and Praut identity (CTA).

Slide structure:
1.  Title (client + Praut dual branding)
2.  Company verification (ARES data)
3.  Industry in numbers
4.  The world is changing (AI adoption data)
5-7. AI opportunities in [industry] (3 slides, one per top process)
8.  Current state assessment
9.  Projection WITHOUT AI (5yr)
10. Projection WITH AI (5yr)
11. Direct comparison ("scissors" effect)
12-14. Specific recommendations (3 priority projects with ROI)
15. Implementation roadmap (12 months)
16. Investment vs. returns table
17. Why Praut
18. Next step (CTA)
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

import structlog
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Cm, Emu, Inches, Pt

from src.config import settings
from src.models.schemas import (
    BrandingResult,
    ColorPalette,
    IndustryAnalysis,
    PresentationResult,
    ProcessAnalysis,
    PrognosisResult,
    ScanSession,
    YearlyProjection,
)

logger = structlog.get_logger()

# Slide dimensions (widescreen 16:9)
SLIDE_WIDTH = Cm(33.867)
SLIDE_HEIGHT = Cm(19.05)


async def generate_presentation(session: ScanSession) -> PresentationResult:
    """Generate the final PPTX presentation from all pipeline data.

    Args:
        session: Complete ScanSession with all phase results.

    Returns:
        PresentationResult with file paths.
    """
    logger.info("pptx_start", session_id=session.id)

    prs = Presentation()
    prs.slide_width = SLIDE_WIDTH
    prs.slide_height = SLIDE_HEIGHT

    branding = session.branding_result
    analysis = session.analysis_result
    prognosis = session.prognosis_result
    enrichment = session.enrichment_result

    if not branding or not analysis or not prognosis or not enrichment:
        raise ValueError("Missing required data for presentation generation")

    colors = branding.colors
    firma = branding.firma_nazev

    # Build all slides
    _slide_title(prs, firma, colors)
    _slide_company_info(prs, session, colors)
    _slide_industry_numbers(prs, analysis, colors)
    _slide_world_changing(prs, colors)

    # Top 3 AI opportunities (slides 5-7)
    top_processes = sorted(
        analysis.procesy,
        key=lambda p: p.financni_uspora_rok_czk,
        reverse=True,
    )[:3]
    for i, process in enumerate(top_processes, 1):
        _slide_ai_opportunity(prs, process, i, analysis.obor_nazev, colors)

    _slide_current_state(prs, analysis, colors)
    _slide_projection_without_ai(prs, prognosis, colors)
    _slide_projection_with_ai(prs, prognosis, colors)
    _slide_comparison(prs, prognosis, colors)

    # Top 3 recommendations (slides 12-14)
    quick_wins = [p for p in analysis.procesy if p.priorita == "quick_win"][:2]
    strategic = [p for p in analysis.procesy if p.priorita == "strategic"][:1]
    recommendations = (quick_wins + strategic)[:3]
    if not recommendations:
        recommendations = top_processes[:3]

    for i, rec in enumerate(recommendations, 1):
        _slide_recommendation(prs, rec, i, colors)

    _slide_roadmap(prs, recommendations, colors)
    _slide_investment_returns(prs, prognosis, analysis, colors)
    _slide_why_praut(prs, colors)
    _slide_next_step(prs, firma, colors)

    # Save
    os.makedirs(settings.output_dir, exist_ok=True)
    output_path = Path(settings.output_dir) / f"{session.id}.pptx"
    prs.save(str(output_path))

    slide_count = len(prs.slides)

    logger.info(
        "pptx_done",
        session_id=session.id,
        slides=slide_count,
        path=str(output_path),
    )

    return PresentationResult(
        pptx_path=str(output_path),
        slide_count=slide_count,
        generated_at=datetime.now(),
    )


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def _hex_to_rgb(hex_color: str) -> RGBColor:
    """Convert hex color string to pptx RGBColor."""
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = h[0] * 2 + h[1] * 2 + h[2] * 2
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _add_slide(prs: Presentation) -> Any:
    """Add a blank slide."""
    blank_layout = prs.slide_layouts[6]  # Blank layout
    return prs.slides.add_slide(blank_layout)


def _add_background(slide: Any, hex_color: str) -> None:
    """Set solid background color on a slide."""
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = _hex_to_rgb(hex_color)


def _add_textbox(
    slide: Any,
    left: int,
    top: int,
    width: int,
    height: int,
    text: str,
    font_size: int = 18,
    font_color: str = "#2D3436",
    bold: bool = False,
    alignment: PP_ALIGN = PP_ALIGN.LEFT,
    font_name: str = "Calibri",
) -> Any:
    """Add a text box to a slide."""
    txbox = slide.shapes.add_textbox(left, top, width, height)
    tf = txbox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(font_size)
    p.font.color.rgb = _hex_to_rgb(font_color)
    p.font.bold = bold
    p.font.name = font_name
    p.alignment = alignment
    return txbox


def _add_bullet_list(
    slide: Any,
    left: int,
    top: int,
    width: int,
    height: int,
    items: list[str],
    font_size: int = 14,
    font_color: str = "#2D3436",
) -> Any:
    """Add a bulleted list text box."""
    txbox = slide.shapes.add_textbox(left, top, width, height)
    tf = txbox.text_frame
    tf.word_wrap = True

    for i, item in enumerate(items):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = f"  \u2022  {item}"
        p.font.size = Pt(font_size)
        p.font.color.rgb = _hex_to_rgb(font_color)
        p.font.name = "Calibri"
        p.space_after = Pt(6)

    return txbox


def _add_header_bar(
    slide: Any,
    colors: ColorPalette,
    title: str,
    subtitle: str | None = None,
) -> None:
    """Add a colored header bar at top of slide with title."""
    # Header bar
    shape = slide.shapes.add_shape(
        1,  # Rectangle
        Cm(0), Cm(0), SLIDE_WIDTH, Cm(3.5),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = _hex_to_rgb(colors.primary)
    shape.line.fill.background()

    # Title text
    _add_textbox(
        slide, Cm(2), Cm(0.5), Cm(28), Cm(2),
        title, font_size=28, font_color=colors.text_light,
        bold=True, font_name="Calibri",
    )

    if subtitle:
        _add_textbox(
            slide, Cm(2), Cm(2.2), Cm(28), Cm(1.2),
            subtitle, font_size=14, font_color=colors.text_light,
            font_name="Calibri Light",
        )


def _format_czk(value: float) -> str:
    """Format number as Czech CZK currency."""
    if abs(value) >= 1_000_000:
        return f"{value/1_000_000:,.1f} mil. Kč"
    if abs(value) >= 1_000:
        return f"{value/1_000:,.0f} tis. Kč"
    return f"{value:,.0f} Kč"


# ---------------------------------------------------------------------------
# Slide builders
# ---------------------------------------------------------------------------


def _slide_title(prs: Presentation, firma: str, colors: ColorPalette) -> None:
    """Slide 1: Title slide with dual branding."""
    slide = _add_slide(prs)
    _add_background(slide, colors.primary)

    # Main title
    _add_textbox(
        slide, Cm(3), Cm(4), Cm(28), Cm(3),
        "AI Integrace pro Vaši Firmu",
        font_size=40, font_color=colors.text_light,
        bold=True, alignment=PP_ALIGN.CENTER,
    )

    # Company name
    _add_textbox(
        slide, Cm(3), Cm(7.5), Cm(28), Cm(2),
        firma,
        font_size=32, font_color=colors.accent if not colors.is_default else "#00CEC9",
        bold=True, alignment=PP_ALIGN.CENTER,
    )

    # Subtitle
    _add_textbox(
        slide, Cm(3), Cm(10.5), Cm(28), Cm(2),
        "Personalizovaná analýza příležitostí pro automatizaci\na zvýšení efektivity pomocí umělé inteligence",
        font_size=16, font_color=colors.text_light,
        alignment=PP_ALIGN.CENTER, font_name="Calibri Light",
    )

    # Praut branding footer
    _add_textbox(
        slide, Cm(3), Cm(15), Cm(28), Cm(1.5),
        "Připraveno společností Praut s.r.o.  |  praut.cz",
        font_size=12, font_color="#AAAAAA",
        alignment=PP_ALIGN.CENTER, font_name="Calibri Light",
    )


def _slide_company_info(
    prs: Presentation, session: ScanSession, colors: ColorPalette
) -> None:
    """Slide 2: Company verification from ARES data."""
    slide = _add_slide(prs)
    enrichment = session.enrichment_result
    if not enrichment:
        return

    ares = enrichment.ares
    _add_header_bar(slide, colors, "Ověření společnosti", "Data z veřejných rejstříků (ARES, Justice.cz)")

    info_items = [
        f"Obchodní jméno: {ares.obchodni_jmeno}",
        f"IČO: {ares.ico}",
    ]
    if ares.sidlo:
        info_items.append(f"Sídlo: {ares.sidlo}")
    if ares.pravni_forma:
        info_items.append(f"Právní forma: {ares.pravni_forma}")
    if ares.datum_vzniku:
        info_items.append(f"Datum vzniku: {ares.datum_vzniku}")
    if ares.cz_nace_popis:
        info_items.append(f"Obor (CZ-NACE): {ares.cz_nace_popis[0]}")
    if ares.pocet_zamestnancu:
        info_items.append(f"Počet zaměstnanců: {ares.pocet_zamestnancu}")

    _add_bullet_list(
        slide, Cm(3), Cm(4.5), Cm(28), Cm(10),
        info_items, font_size=16,
    )

    # Financial data summary
    fin = enrichment.financial
    if fin.available and fin.trzby:
        latest = max(fin.trzby.keys())
        fin_items = [
            f"Finanční data ({latest}):",
            f"  Tržby: {_format_czk(fin.trzby[latest])}",
        ]
        if latest in fin.personalni_naklady:
            fin_items.append(
                f"  Personální náklady: {_format_czk(fin.personalni_naklady[latest])}"
            )
        if latest in fin.ebitda:
            fin_items.append(f"  EBITDA: {_format_czk(fin.ebitda[latest])}")

        _add_bullet_list(
            slide, Cm(3), Cm(12), Cm(28), Cm(5),
            fin_items, font_size=14, font_color="#636E72",
        )


def _slide_industry_numbers(
    prs: Presentation, analysis: IndustryAnalysis, colors: ColorPalette
) -> None:
    """Slide 3: Industry in numbers."""
    slide = _add_slide(prs)
    _add_header_bar(slide, colors, f"Obor: {analysis.obor_nazev}", "Klíčová čísla a kontext")

    # Key metrics in boxes
    metrics = [
        ("Identifikované procesy", str(len(analysis.procesy))),
        ("AI Readiness Score", f"{analysis.ai_readiness_score:.1f}/10"),
        ("Potenciální úspora/rok", _format_czk(analysis.celkova_financni_uspora_rok_czk)),
        ("Úspora času/rok", f"{analysis.celkova_casova_uspora_hod_rok:,.0f} hodin"),
    ]

    for i, (label, value) in enumerate(metrics):
        x = Cm(2 + i * 7.8)
        y = Cm(5)

        # Metric box
        box = slide.shapes.add_shape(1, x, y, Cm(7), Cm(5))
        box.fill.solid()
        box.fill.fore_color.rgb = _hex_to_rgb(colors.background)
        box.line.color.rgb = _hex_to_rgb(colors.secondary)
        box.line.width = Pt(2)

        # Value
        _add_textbox(
            slide, x + Cm(0.5), y + Cm(0.8), Cm(6), Cm(2.5),
            value, font_size=28, font_color=colors.secondary,
            bold=True, alignment=PP_ALIGN.CENTER,
        )
        # Label
        _add_textbox(
            slide, x + Cm(0.5), y + Cm(3), Cm(6), Cm(1.5),
            label, font_size=12, font_color="#636E72",
            alignment=PP_ALIGN.CENTER,
        )

    # Quick wins
    if analysis.top_3_quick_wins:
        _add_textbox(
            slide, Cm(2), Cm(11.5), Cm(28), Cm(1),
            "Top Quick Wins:", font_size=16, bold=True,
            font_color=colors.primary,
        )
        _add_bullet_list(
            slide, Cm(2), Cm(12.8), Cm(28), Cm(4),
            analysis.top_3_quick_wins, font_size=14,
        )


def _slide_world_changing(prs: Presentation, colors: ColorPalette) -> None:
    """Slide 4: The world is changing — AI adoption context."""
    slide = _add_slide(prs)
    _add_header_bar(slide, colors, "Svět se mění", "Adopce AI v podnikání roste exponenciálně")

    stats = [
        "72 % firem v EU plánuje investovat do AI do roku 2027 (Eurostat)",
        "Firmy s AI mají o 23 % vyšší produktivitu (McKinsey 2024)",
        "Český trh AI řešení roste o 35 % ročně (IDC)",
        "40 % rutinních úkolů je automatizovatelných pomocí AI (Gartner)",
        "Průměrná návratnost AI investice: 3,5× během 3 let (Accenture)",
    ]

    _add_bullet_list(
        slide, Cm(3), Cm(5), Cm(28), Cm(10),
        stats, font_size=16,
    )

    _add_textbox(
        slide, Cm(3), Cm(14), Cm(28), Cm(2),
        "Otázka není JESTLI implementovat AI, ale KDY a JAK.",
        font_size=20, font_color=colors.secondary,
        bold=True, alignment=PP_ALIGN.CENTER,
    )


def _slide_ai_opportunity(
    prs: Presentation,
    process: ProcessAnalysis,
    index: int,
    industry: str,
    colors: ColorPalette,
) -> None:
    """Slides 5-7: Individual AI opportunity."""
    slide = _add_slide(prs)
    _add_header_bar(
        slide, colors,
        f"AI příležitost #{index}: {process.nazev}",
        industry,
    )

    # Description
    _add_textbox(
        slide, Cm(2), Cm(4.5), Cm(20), Cm(2),
        process.popis, font_size=16, font_color="#636E72",
        font_name="Calibri Light",
    )

    # AI solution
    _add_textbox(
        slide, Cm(2), Cm(7), Cm(20), Cm(1),
        "Navrhované AI řešení:", font_size=14, bold=True,
        font_color=colors.primary,
    )
    _add_textbox(
        slide, Cm(2), Cm(8), Cm(20), Cm(2),
        process.ai_reseni, font_size=16,
    )

    # Metrics on right side
    metric_items = [
        f"Automatizační potenciál: {'★' * process.automation_potential.value}{'☆' * (5 - process.automation_potential.value)}",
        f"Úspora času: {process.casova_uspora_hod_mesic:.0f} hod/měsíc",
        f"Finanční úspora: {_format_czk(process.financni_uspora_rok_czk)}/rok",
        f"Priorita: {_priority_label(process.priorita)}",
        f"Náročnost: {_difficulty_label(process.implementacni_narocnost)}",
    ]

    _add_bullet_list(
        slide, Cm(2), Cm(10.5), Cm(28), Cm(6),
        metric_items, font_size=14,
    )


def _slide_current_state(
    prs: Presentation, analysis: IndustryAnalysis, colors: ColorPalette
) -> None:
    """Slide 8: Current state assessment."""
    slide = _add_slide(prs)
    _add_header_bar(slide, colors, "Aktuální stav", "Hodnocení připravenosti na AI transformaci")

    # AI readiness gauge (text-based)
    score = analysis.ai_readiness_score
    bar_filled = int(score)
    bar_empty = 10 - bar_filled
    gauge = "█" * bar_filled + "░" * bar_empty

    _add_textbox(
        slide, Cm(3), Cm(5), Cm(28), Cm(2),
        f"AI Readiness Score: {score:.1f}/10",
        font_size=24, bold=True, font_color=colors.secondary,
    )
    _add_textbox(
        slide, Cm(3), Cm(7), Cm(28), Cm(1.5),
        gauge, font_size=32, font_color=colors.secondary,
    )

    # Summary by priority
    quick_wins = [p for p in analysis.procesy if p.priorita == "quick_win"]
    strategic = [p for p in analysis.procesy if p.priorita == "strategic"]
    long_term = [p for p in analysis.procesy if p.priorita == "long_term"]

    summary_items = [
        f"Quick wins (do 3 měsíců): {len(quick_wins)} procesů",
        f"Strategické projekty (3-12 měsíců): {len(strategic)} procesů",
        f"Dlouhodobé iniciativy (12+ měsíců): {len(long_term)} procesů",
        "",
        f"Celková potenciální úspora: {_format_czk(analysis.celkova_financni_uspora_rok_czk)}/rok",
        f"Celková úspora času: {analysis.celkova_casova_uspora_hod_rok:,.0f} hodin/rok",
    ]

    _add_bullet_list(
        slide, Cm(3), Cm(9.5), Cm(28), Cm(7),
        summary_items, font_size=16,
    )


def _slide_projection_without_ai(
    prs: Presentation, prognosis: PrognosisResult, colors: ColorPalette
) -> None:
    """Slide 9: 5-year projection WITHOUT AI."""
    slide = _add_slide(prs)
    _add_header_bar(slide, colors, "Projekce BEZ AI", "5letý výhled bez implementace AI")

    _add_projection_table(slide, prognosis.bez_ai, Cm(2), Cm(4.5), colors)

    # Warning
    last = prognosis.bez_ai[-1]
    first = prognosis.bez_ai[0]
    margin_change = (last.zisk / last.trzby - first.zisk / first.trzby) * 100

    _add_textbox(
        slide, Cm(2), Cm(14), Cm(28), Cm(2),
        f"⚠ Bez AI se marže sníží o {abs(margin_change):.1f} p.b. za 5 let "
        "kvůli růstu nákladů a konkurenčnímu tlaku.",
        font_size=14, font_color="#D63031", bold=True,
    )


def _slide_projection_with_ai(
    prs: Presentation, prognosis: PrognosisResult, colors: ColorPalette
) -> None:
    """Slide 10: 5-year projection WITH AI."""
    slide = _add_slide(prs)
    _add_header_bar(slide, colors, "Projekce S AI", "5letý výhled s implementací AI řešení")

    _add_projection_table(slide, prognosis.s_ai, Cm(2), Cm(4.5), colors, show_ai=True)

    _add_textbox(
        slide, Cm(2), Cm(14), Cm(28), Cm(2),
        f"✓ Návratnost investice: {prognosis.roi_mesice:.0f} měsíců  |  "
        f"Celková úspora za 5 let: {_format_czk(prognosis.celkova_uspora_5let)}",
        font_size=14, font_color="#00B894", bold=True,
    )


def _slide_comparison(
    prs: Presentation, prognosis: PrognosisResult, colors: ColorPalette
) -> None:
    """Slide 11: Direct comparison — 'scissors' effect."""
    slide = _add_slide(prs)
    _add_header_bar(slide, colors, "Přímé srovnání", 'Efekt "nůžek" — rozdíl narůstá každým rokem')

    # Comparison table
    headers = ["Rok", "Zisk BEZ AI", "Zisk S AI", "Rozdíl"]
    rows: list[list[str]] = []
    for bez, s_ai in zip(prognosis.bez_ai, prognosis.s_ai):
        diff = s_ai.zisk - bez.zisk
        rows.append([
            str(bez.rok),
            _format_czk(bez.zisk),
            _format_czk(s_ai.zisk),
            f"+{_format_czk(diff)}" if diff > 0 else _format_czk(diff),
        ])

    _add_simple_table(slide, headers, rows, Cm(3), Cm(5), Cm(26), colors)

    # Total
    total_diff = sum(s.zisk for s in prognosis.s_ai) - sum(b.zisk for b in prognosis.bez_ai)
    _add_textbox(
        slide, Cm(3), Cm(14), Cm(26), Cm(2),
        f"Celkový rozdíl za 5 let: {_format_czk(total_diff)}",
        font_size=20, font_color=colors.secondary, bold=True,
        alignment=PP_ALIGN.CENTER,
    )


def _slide_recommendation(
    prs: Presentation,
    process: ProcessAnalysis,
    index: int,
    colors: ColorPalette,
) -> None:
    """Slides 12-14: Specific recommendation with ROI."""
    slide = _add_slide(prs)
    _add_header_bar(
        slide, colors,
        f"Doporučení #{index}: {process.nazev}",
        _priority_label(process.priorita),
    )

    items = [
        f"Řešení: {process.ai_reseni}",
        f"Implementační náročnost: {_difficulty_label(process.implementacni_narocnost)}",
        "",
        f"Měsíční úspora času: {process.casova_uspora_hod_mesic:.0f} hodin",
        f"Roční finanční úspora: {_format_czk(process.financni_uspora_rok_czk)}",
        f"Automatizační potenciál: {process.automation_potential.value}/5",
        "",
        f"Popis: {process.popis}",
    ]

    _add_bullet_list(
        slide, Cm(3), Cm(5), Cm(28), Cm(11),
        items, font_size=16,
    )


def _slide_roadmap(
    prs: Presentation,
    recommendations: list[ProcessAnalysis],
    colors: ColorPalette,
) -> None:
    """Slide 15: 12-month implementation roadmap."""
    slide = _add_slide(prs)
    _add_header_bar(slide, colors, "Implementační plán", "12měsíční roadmap")

    phases = [
        ("Měsíc 1-2", "Analýza a příprava", [
            "Audit současných procesů",
            "Výběr AI nástrojů a partnerů",
            "Příprava datové infrastruktury",
        ]),
        ("Měsíc 3-4", "Quick Wins", [
            r.nazev for r in recommendations if r.priorita == "quick_win"
        ] or ["Implementace prvních AI nástrojů"]),
        ("Měsíc 5-8", "Strategické projekty", [
            r.nazev for r in recommendations if r.priorita in ("strategic", "long_term")
        ] or ["Rozšíření AI do klíčových procesů"]),
        ("Měsíc 9-12", "Optimalizace a škálování", [
            "Vyhodnocení výsledků a ROI",
            "Škálování úspěšných řešení",
            "Plánování dalšího rozvoje",
        ]),
    ]

    y_pos = Cm(4.5)
    for period, title, items in phases:
        # Period label
        _add_textbox(
            slide, Cm(2), y_pos, Cm(5), Cm(1),
            period, font_size=14, bold=True, font_color=colors.secondary,
        )
        # Phase title
        _add_textbox(
            slide, Cm(7), y_pos, Cm(8), Cm(1),
            title, font_size=14, bold=True, font_color=colors.primary,
        )
        # Items
        _add_textbox(
            slide, Cm(16), y_pos, Cm(16), Cm(2.5),
            " | ".join(items[:3]),
            font_size=12, font_color="#636E72",
        )
        y_pos += Cm(3)


def _slide_investment_returns(
    prs: Presentation,
    prognosis: PrognosisResult,
    analysis: IndustryAnalysis,
    colors: ColorPalette,
) -> None:
    """Slide 16: Investment vs. returns table."""
    slide = _add_slide(prs)
    _add_header_bar(slide, colors, "Investice vs. Výnosy", "Přehled finanční efektivity AI transformace")

    headers = ["Ukazatel", "Hodnota"]
    rows = [
        ["Celková investice (5 let)", _format_czk(prognosis.celkova_investice)],
        ["Celková úspora (5 let)", _format_czk(prognosis.celkova_uspora_5let)],
        ["Návratnost investice (ROI)", f"{prognosis.roi_mesice:.0f} měsíců"],
        ["Roční úspora času", f"{analysis.celkova_casova_uspora_hod_rok:,.0f} hodin"],
        ["Roční finanční úspora", _format_czk(analysis.celkova_financni_uspora_rok_czk)],
        [
            "Poměr výnosů k investici",
            f"{prognosis.celkova_uspora_5let / prognosis.celkova_investice:.1f}×"
            if prognosis.celkova_investice > 0 else "N/A",
        ],
    ]

    _add_simple_table(slide, headers, rows, Cm(5), Cm(5), Cm(22), colors)

    # Assumptions
    if prognosis.predpoklady:
        _add_textbox(
            slide, Cm(2), Cm(14.5), Cm(28), Cm(1),
            "Předpoklady:", font_size=10, bold=True, font_color="#636E72",
        )
        assumptions_text = " • ".join(prognosis.predpoklady[:4])
        _add_textbox(
            slide, Cm(2), Cm(15.3), Cm(28), Cm(2),
            assumptions_text, font_size=8, font_color="#B2BEC3",
        )


def _slide_why_praut(prs: Presentation, colors: ColorPalette) -> None:
    """Slide 17: Why Praut."""
    slide = _add_slide(prs)
    _add_background(slide, "#1A1F3D")  # Praut navy

    _add_textbox(
        slide, Cm(3), Cm(2), Cm(28), Cm(2),
        "Proč Praut?",
        font_size=36, font_color="#FFFFFF", bold=True,
        alignment=PP_ALIGN.CENTER,
    )

    reasons = [
        "Specializace na AI transformaci českých firem",
        "Individuální přístup — žádná šablonovitá řešení",
        "Měřitelné výsledky s jasnými KPI",
        "Kompletní podpora od analýzy po implementaci",
        "Zkušenosti s firmami od mikro po střední",
        "Transparentní cenotvorba bez skrytých nákladů",
    ]

    _add_bullet_list(
        slide, Cm(5), Cm(5), Cm(24), Cm(10),
        reasons, font_size=18, font_color="#FFFFFF",
    )

    _add_textbox(
        slide, Cm(3), Cm(15), Cm(28), Cm(2),
        "praut.cz  |  IČO: 22545107",
        font_size=14, font_color="#6C5CE7",
        alignment=PP_ALIGN.CENTER,
    )


def _slide_next_step(
    prs: Presentation, firma: str, colors: ColorPalette
) -> None:
    """Slide 18: CTA — next step."""
    slide = _add_slide(prs)
    _add_background(slide, "#6C5CE7")  # Praut purple

    _add_textbox(
        slide, Cm(3), Cm(4), Cm(28), Cm(2),
        "Další krok",
        font_size=40, font_color="#FFFFFF", bold=True,
        alignment=PP_ALIGN.CENTER,
    )

    _add_textbox(
        slide, Cm(3), Cm(7), Cm(28), Cm(3),
        f"Pojďme společně naplánovat AI transformaci\npro {firma}",
        font_size=22, font_color="#FFFFFF",
        alignment=PP_ALIGN.CENTER, font_name="Calibri Light",
    )

    steps = [
        "1.  Nezávazná konzultace (30 min) — zdarma",
        "2.  Detailní audit procesů a návrh řešení",
        "3.  Pilotní projekt s měřitelnými výsledky",
    ]

    _add_bullet_list(
        slide, Cm(6), Cm(10.5), Cm(22), Cm(5),
        steps, font_size=18, font_color="#FFFFFF",
    )

    _add_textbox(
        slide, Cm(3), Cm(15.5), Cm(28), Cm(2),
        "info@praut.cz  |  praut.cz",
        font_size=16, font_color="#FFFFFF", bold=True,
        alignment=PP_ALIGN.CENTER,
    )


# ---------------------------------------------------------------------------
# Table helpers
# ---------------------------------------------------------------------------


def _add_projection_table(
    slide: Any,
    projections: list[YearlyProjection],
    left: int,
    top: int,
    colors: ColorPalette,
    show_ai: bool = False,
) -> None:
    """Add a financial projection table to a slide."""
    headers = ["Rok", "Tržby", "Náklady", "Zisk"]
    if show_ai:
        headers.extend(["AI invest.", "AI úspory"])

    rows: list[list[str]] = []
    for p in projections:
        row = [
            str(p.rok),
            _format_czk(p.trzby),
            _format_czk(p.naklady),
            _format_czk(p.zisk),
        ]
        if show_ai:
            row.extend([
                _format_czk(p.ai_investice),
                _format_czk(p.ai_uspory),
            ])
        rows.append(row)

    _add_simple_table(slide, headers, rows, left, top, Cm(30), colors)


def _add_simple_table(
    slide: Any,
    headers: list[str],
    rows: list[list[str]],
    left: int,
    top: int,
    width: int,
    colors: ColorPalette,
) -> None:
    """Add a simple formatted table to a slide."""
    n_rows = len(rows) + 1  # +1 for header
    n_cols = len(headers)

    table_shape = slide.shapes.add_table(n_rows, n_cols, left, top, width, Cm(1.2 * n_rows))
    table = table_shape.table

    # Style header row
    for j, header in enumerate(headers):
        cell = table.cell(0, j)
        cell.text = header
        cell.fill.solid()
        cell.fill.fore_color.rgb = _hex_to_rgb(colors.primary)
        for paragraph in cell.text_frame.paragraphs:
            paragraph.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            paragraph.font.size = Pt(11)
            paragraph.font.bold = True
            paragraph.font.name = "Calibri"

    # Data rows
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            cell = table.cell(i + 1, j)
            cell.text = value
            if i % 2 == 0:
                cell.fill.solid()
                cell.fill.fore_color.rgb = _hex_to_rgb(colors.background)
            for paragraph in cell.text_frame.paragraphs:
                paragraph.font.size = Pt(11)
                paragraph.font.name = "Calibri"
                paragraph.font.color.rgb = _hex_to_rgb(colors.text_dark)


# ---------------------------------------------------------------------------
# Label helpers
# ---------------------------------------------------------------------------


def _priority_label(priorita: str) -> str:
    """Convert priority code to Czech label."""
    labels = {
        "quick_win": "⚡ Quick Win (do 3 měsíců)",
        "strategic": "🎯 Strategický projekt (3-12 měsíců)",
        "long_term": "🔮 Dlouhodobá iniciativa (12+ měsíců)",
    }
    return labels.get(priorita, priorita)


def _difficulty_label(narocnost: str) -> str:
    """Convert difficulty code to Czech label."""
    labels = {
        "nizka": "Nízká — rychlá implementace",
        "stredni": "Střední — vyžaduje přípravu",
        "vysoka": "Vysoká — komplexní projekt",
    }
    return labels.get(narocnost, narocnost)
