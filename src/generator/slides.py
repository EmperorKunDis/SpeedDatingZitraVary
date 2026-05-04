"""Individual slide generators for PPTX presentation."""

from __future__ import annotations

from pptx.presentation import Presentation
from pptx.slide import Slide
from pptx.util import Cm, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

from src.models.schemas import (
    BrandingResult,
    IndustryAnalysis,
    ProcessAnalysis,
    PrognosisResult,
    ScanSession,
)
from src.generator.charts import (
    add_bar_chart,
    add_comparison_chart,
    add_investment_table,
    add_line_chart,
    _fmt_czk,
    _hex_to_rgb,
)

# Slide dimensions (16:9)
SLIDE_WIDTH = Cm(33.867)
SLIDE_HEIGHT = Cm(19.05)


def _add_blank_slide(prs: Presentation) -> Slide:
    """Add a blank slide."""
    layout = prs.slide_layouts[6]  # Blank layout
    return prs.slides.add_slide(layout)


def _add_textbox(
    slide: Slide,
    left: float, top: float, width: float, height: float,
    text: str,
    font_size: int = 14,
    bold: bool = False,
    color: str = "#2D3436",
    alignment: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    """Add a text box to a slide."""
    txBox = slide.shapes.add_textbox(Cm(left), Cm(top), Cm(width), Cm(height))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(font_size)
    p.font.bold = bold
    p.font.color.rgb = _hex_to_rgb(color)
    p.alignment = alignment


def _set_slide_bg(slide: Slide, hex_color: str) -> None:
    """Set slide background color."""
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = _hex_to_rgb(hex_color)


def add_title_slide(prs: Presentation, session: ScanSession, br: BrandingResult) -> None:
    """Slide 1: Title with dual branding."""
    slide = _add_blank_slide(prs)
    _set_slide_bg(slide, br.colors.primary)

    _add_textbox(slide, 3, 4, 28, 3,
                 "AI SCAN — Analýza potenciálu", 32, True, br.colors.text_light, PP_ALIGN.CENTER)
    _add_textbox(slide, 3, 8, 28, 2,
                 br.firma_nazev, 24, False, br.colors.accent, PP_ALIGN.CENTER)
    _add_textbox(slide, 3, 14, 28, 1.5,
                 "Připraveno pro vás | Praut s.r.o.", 14, False, br.colors.text_light,
                 PP_ALIGN.CENTER)


def add_company_slide(prs: Presentation, session: ScanSession, br: BrandingResult) -> None:
    """Slide 2: Company verification from ARES data."""
    slide = _add_blank_slide(prs)
    enrichment = session.enrichment_result
    if not enrichment:
        return

    ares = enrichment.ares
    _add_textbox(slide, 2, 1, 30, 2, "Ověření firmy", 24, True, br.colors.primary)

    info_lines = [
        f"Obchodní jméno: {ares.obchodni_jmeno}",
        f"IČO: {ares.ico}",
        f"Sídlo: {ares.sidlo or 'Neuvedeno'}",
        f"Právní forma: {ares.pravni_forma or 'Neuvedeno'}",
        f"Datum vzniku: {ares.datum_vzniku or 'Neuvedeno'}",
    ]
    if ares.cz_nace_popis:
        info_lines.append(f"Obor: {', '.join(ares.cz_nace_popis[:2])}")
    if ares.pocet_zamestnancu:
        info_lines.append(f"Zaměstnanci: {ares.pocet_zamestnancu}")

    _add_textbox(slide, 2, 4, 30, 12, "\n".join(info_lines), 14, False, br.colors.text_dark)


def add_industry_slide(prs: Presentation, analysis: IndustryAnalysis, br: BrandingResult) -> None:
    """Slide 3: Industry in numbers."""
    slide = _add_blank_slide(prs)
    _add_textbox(slide, 2, 1, 30, 2, f"Obor: {analysis.obor_nazev}", 24, True, br.colors.primary)

    stats = [
        f"Velikost firmy: {analysis.velikost_firmy}",
        f"CZ-NACE: {', '.join(analysis.cz_nace[:2])}",
        f"Identifikováno procesů: {len(analysis.procesy)}",
        f"AI Readiness Score: {analysis.ai_readiness_score:.1f} / 10",
        f"Potenciální roční úspora: {_fmt_czk(analysis.celkova_financni_uspora_rok_czk)}",
        f"Potenciální časová úspora: {analysis.celkova_casova_uspora_hod_rok:.0f} hodin/rok",
    ]
    _add_textbox(slide, 2, 4, 30, 12, "\n".join(stats), 16, False, br.colors.text_dark)


def add_ai_trends_slide(prs: Presentation, br: BrandingResult) -> None:
    """Slide 4: The world is changing — AI adoption trends."""
    slide = _add_blank_slide(prs)
    _set_slide_bg(slide, br.colors.primary)

    _add_textbox(slide, 2, 1, 30, 2,
                 "Svět se mění", 28, True, br.colors.text_light, PP_ALIGN.CENTER)
    points = [
        "72% firem plánuje implementaci AI do 2027",
        "AI automatizace snižuje provozní náklady o 20-35%",
        "Firmy s AI rostou 2× rychleji než konkurence",
        "České firmy zaostávají — příležitost pro early adopters",
    ]
    _add_textbox(slide, 4, 5, 26, 10,
                 "\n\n".join(f"→  {p}" for p in points), 16, False, br.colors.text_light)


def add_opportunity_slide(
    prs: Presentation, processes: list[ProcessAnalysis], slide_num: int,
    br: BrandingResult,
) -> None:
    """Slides 5-7: AI opportunities (3 processes per slide)."""
    slide = _add_blank_slide(prs)
    _add_textbox(slide, 2, 1, 30, 2,
                 f"AI příležitosti ({slide_num}/3)", 24, True, br.colors.primary)

    y = 4.0
    for proc in processes:
        stars = "★" * proc.automation_potential.value + "☆" * (5 - proc.automation_potential.value)
        block = (
            f"{proc.nazev}  ({stars})\n"
            f"{proc.popis}\n"
            f"Řešení: {proc.ai_reseni}\n"
            f"Úspora: {proc.casova_uspora_hod_mesic:.0f} h/měsíc | "
            f"{_fmt_czk(proc.financni_uspora_rok_czk)}/rok | "
            f"Priorita: {proc.priorita}"
        )
        _add_textbox(slide, 2, y, 30, 4, block, 11, False, br.colors.text_dark)
        y += 4.5


def add_current_state_slide(
    prs: Presentation, session: ScanSession, analysis: IndustryAnalysis,
    br: BrandingResult,
) -> None:
    """Slide 8: Current state assessment."""
    slide = _add_blank_slide(prs)
    _add_textbox(slide, 2, 1, 30, 2, "Současný stav", 24, True, br.colors.primary)

    enrichment = session.enrichment_result
    lines = [f"AI Readiness Score: {analysis.ai_readiness_score:.1f} / 10", ""]

    if enrichment and enrichment.financial.available:
        fin = enrichment.financial
        if fin.trzby:
            latest = max(fin.trzby.keys())
            lines.append(f"Tržby ({latest}): {_fmt_czk(fin.trzby[latest])}")
        if fin.personalni_naklady:
            latest = max(fin.personalni_naklady.keys())
            lines.append(f"Osobní náklady ({latest}): {_fmt_czk(fin.personalni_naklady[latest])}")
    else:
        lines.append("Finanční data: odhadnuta dle oboru a velikosti")

    lines.extend([
        "",
        f"Quick wins: {', '.join(analysis.top_3_quick_wins)}",
    ])
    _add_textbox(slide, 2, 4, 30, 12, "\n".join(lines), 14, False, br.colors.text_dark)


def add_prognosis_without_ai_slide(
    prs: Presentation, prognosis: PrognosisResult, br: BrandingResult,
) -> None:
    """Slide 9: 5-year projection WITHOUT AI."""
    slide = _add_blank_slide(prs)
    _add_textbox(slide, 2, 1, 30, 2, "Projekce BEZ AI (5 let)", 24, True, br.colors.primary)

    years = [str(p.rok) for p in prognosis.bez_ai]
    add_bar_chart(
        slide,
        categories=years,
        series_data={
            "Tržby": [p.trzby / 1_000_000 for p in prognosis.bez_ai],
            "Náklady": [p.naklady / 1_000_000 for p in prognosis.bez_ai],
            "Zisk": [p.zisk / 1_000_000 for p in prognosis.bez_ai],
        },
        left=2, top=4, width=30, height=13,
        title="mil. Kč",
        colors=["#3498DB", "#E74C3C", "#2ECC71"],
    )


def add_prognosis_with_ai_slide(
    prs: Presentation, prognosis: PrognosisResult, br: BrandingResult,
) -> None:
    """Slide 10: 5-year projection WITH AI."""
    slide = _add_blank_slide(prs)
    _add_textbox(slide, 2, 1, 30, 2, "Projekce S AI (5 let)", 24, True, br.colors.primary)

    years = [str(p.rok) for p in prognosis.s_ai]
    add_bar_chart(
        slide,
        categories=years,
        series_data={
            "Tržby": [p.trzby / 1_000_000 for p in prognosis.s_ai],
            "Náklady": [p.naklady / 1_000_000 for p in prognosis.s_ai],
            "Zisk": [p.zisk / 1_000_000 for p in prognosis.s_ai],
        },
        left=2, top=4, width=30, height=13,
        title="mil. Kč",
        colors=["#3498DB", "#E74C3C", "#2ECC71"],
    )


def add_comparison_slide(
    prs: Presentation, prognosis: PrognosisResult, br: BrandingResult,
) -> None:
    """Slide 11: Direct comparison — scissors effect."""
    slide = _add_blank_slide(prs)
    _add_textbox(slide, 2, 1, 30, 2,
                 "Srovnání: Bez AI vs. S AI", 24, True, br.colors.primary)
    add_comparison_chart(slide, prognosis, 2, 4, 30, 13)


def add_recommendation_slide(
    prs: Presentation, process: ProcessAnalysis, index: int, br: BrandingResult,
) -> None:
    """Slides 12-14: Specific recommendation with ROI detail."""
    slide = _add_blank_slide(prs)
    _add_textbox(slide, 2, 1, 30, 2,
                 f"Doporučení #{index}: {process.nazev}", 22, True, br.colors.primary)

    details = [
        f"Popis: {process.popis}",
        "",
        f"AI řešení: {process.ai_reseni}",
        "",
        f"Automatizační potenciál: {process.automation_potential.value}/5",
        f"Implementační náročnost: {process.implementacni_narocnost}",
        f"Priorita: {process.priorita}",
        "",
        f"Časová úspora: {process.casova_uspora_hod_mesic:.0f} hodin/měsíc",
        f"Finanční úspora: {_fmt_czk(process.financni_uspora_rok_czk)}/rok",
    ]
    _add_textbox(slide, 2, 4, 30, 12, "\n".join(details), 14, False, br.colors.text_dark)


def add_roadmap_slide(prs: Presentation, analysis: IndustryAnalysis, br: BrandingResult) -> None:
    """Slide 15: 12-month implementation roadmap."""
    slide = _add_blank_slide(prs)
    _add_textbox(slide, 2, 1, 30, 2, "Implementační plán (12 měsíců)", 24, True, br.colors.primary)

    quick = [p for p in analysis.procesy if p.priorita == "quick_win"][:2]
    strategic = [p for p in analysis.procesy if p.priorita == "strategic"][:2]
    longterm = [p for p in analysis.procesy if p.priorita == "long_term"][:1]

    phases = []
    phases.append("FÁZE 1 — Měsíce 1-3: Quick wins")
    for p in quick:
        phases.append(f"  • {p.nazev} ({p.ai_reseni})")
    if not quick and analysis.procesy:
        phases.append(f"  • {analysis.procesy[0].nazev}")

    phases.append("\nFÁZE 2 — Měsíce 4-8: Strategické projekty")
    for p in strategic:
        phases.append(f"  • {p.nazev} ({p.ai_reseni})")
    if not strategic and len(analysis.procesy) > 1:
        phases.append(f"  • {analysis.procesy[1].nazev}")

    phases.append("\nFÁZE 3 — Měsíce 9-12: Dlouhodobá transformace")
    for p in longterm:
        phases.append(f"  • {p.nazev} ({p.ai_reseni})")
    if not longterm and len(analysis.procesy) > 2:
        phases.append(f"  • {analysis.procesy[2].nazev}")

    _add_textbox(slide, 2, 4, 30, 12, "\n".join(phases), 13, False, br.colors.text_dark)


def add_investment_slide(
    prs: Presentation, prognosis: PrognosisResult, br: BrandingResult,
) -> None:
    """Slide 16: Investment vs. returns table."""
    slide = _add_blank_slide(prs)
    _add_textbox(slide, 2, 1, 30, 2,
                 "Investice vs. návratnost", 24, True, br.colors.primary)
    add_investment_table(slide, prognosis, 4, 5, 26, 8)


def add_why_praut_slide(prs: Presentation, br: BrandingResult) -> None:
    """Slide 17: Why Praut."""
    slide = _add_blank_slide(prs)
    _set_slide_bg(slide, br.colors.primary)

    _add_textbox(slide, 2, 1, 30, 2,
                 "Proč Praut?", 28, True, br.colors.text_light, PP_ALIGN.CENTER)
    points = [
        "Specializace na AI automatizaci pro české firmy",
        "Měřitelné výsledky — ROI od prvního měsíce",
        "End-to-end implementace: analýza → nasazení → podpora",
        "Partnerství s předními AI poskytovateli",
        "Garance bezpečnosti a GDPR compliance",
    ]
    _add_textbox(slide, 4, 5, 26, 10,
                 "\n\n".join(f"✓  {p}" for p in points), 16, False, br.colors.text_light)


def add_cta_slide(prs: Presentation, br: BrandingResult) -> None:
    """Slide 18: Call to action."""
    slide = _add_blank_slide(prs)
    _set_slide_bg(slide, br.colors.primary)

    _add_textbox(slide, 3, 4, 28, 3,
                 "Další krok?", 36, True, br.colors.accent, PP_ALIGN.CENTER)
    _add_textbox(slide, 3, 8, 28, 2,
                 "Nezávazná 30minutová konzultace zdarma", 20, False,
                 br.colors.text_light, PP_ALIGN.CENTER)
    _add_textbox(slide, 3, 12, 28, 3,
                 "info@praut.cz  |  praut.cz  |  +420 XXX XXX XXX",
                 16, False, br.colors.text_light, PP_ALIGN.CENTER)
