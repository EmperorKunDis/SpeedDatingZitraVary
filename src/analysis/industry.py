"""Phase 3: AI-powered industry analysis via Claude API.

Generates:
- Business process identification for the industry
- Automation potential scoring (1-5)
- Specific AI tool recommendations
- Time and cost savings estimates
- Prioritization matrix (quick_win / strategic / long_term)
"""

from __future__ import annotations

import json

import structlog

from src.models.schemas import (
    AutomationPotential,
    EnrichmentResult,
    IndustryAnalysis,
    ProcessAnalysis,
)
from src.utils.claude_client import ClaudeClient

logger = structlog.get_logger()

SYSTEM_PROMPT = """Jsi expert na AI transformaci českých firem. Analyzuješ firmu na základě
jejího oboru (CZ-NACE), velikosti a dostupných finančních dat.

Tvým úkolem je identifikovat klíčové obchodní procesy firmy a navrhnout,
kde a jak může AI přinést úspory a nové příjmy.

Odpověz POUZE validním JSON objektem bez jakéhokoli dalšího textu.

Formát odpovědi:
{
  "obor_nazev": "Název oboru česky (např. 'Vývoj software a IT služby')",
  "velikost_firmy": "mikro|mala|stredni|velka",
  "procesy": [
    {
      "nazev": "Název procesu česky",
      "popis": "Stručný popis procesu (1-2 věty)",
      "automation_potential": 1-5,
      "ai_reseni": "Konkrétní AI řešení/nástroj (např. 'Chatbot pro zákaznickou podporu')",
      "casova_uspora_hod_mesic": číslo,
      "financni_uspora_rok_czk": číslo,
      "priorita": "quick_win|strategic|long_term",
      "implementacni_narocnost": "nizka|stredni|vysoka"
    }
  ],
  "ai_readiness_score": 0.0-10.0
}

Pravidla:
- Identifikuj 5-8 klíčových procesů
- automation_potential: 1=velmi nízký, 5=velmi vysoký potenciál pro AI automatizaci
- Úspory odhaduj KONZERVATIVNĚ (dolní kvartil odhadu)
- Finanční úspory počítej v CZK za rok
- Časové úspory v hodinách za měsíc
- quick_win = implementace do 3 měsíců, strategic = 3-12 měsíců, long_term = 12+ měsíců
- Vždy zahrň alespoň 2 quick_win procesy
- ai_readiness_score: 0 = žádná připravenost, 10 = plně digitalizovaná firma
- Velikost firmy odhadni z finančních dat (tržby < 10M = mikro, < 50M = malá, < 250M = střední)
- Pokud nemáš finanční data, odhadni z oboru a počtu zaměstnanců
"""


async def analyze_industry(enrichment: EnrichmentResult) -> IndustryAnalysis:
    """Generate industry analysis using Claude API.

    Args:
        enrichment: Complete enrichment data (ARES + financial + web).

    Returns:
        IndustryAnalysis with process-level recommendations.
    """
    firma = enrichment.ares.obchodni_jmeno
    logger.info("analysis_start", firma=firma)

    client = ClaudeClient()
    user_prompt = _build_prompt(enrichment)

    try:
        data = await client.generate_json(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            max_tokens=4096,
        )
        result = _parse_analysis(data)
        logger.info(
            "analysis_done",
            firma=firma,
            procesy_count=len(result.procesy),
            ai_readiness=result.ai_readiness_score,
        )
        return result

    except (ValueError, KeyError, TypeError) as exc:
        logger.error("analysis_parse_error", firma=firma, error=str(exc))
        # Return a minimal fallback analysis
        return _fallback_analysis(enrichment)


def _build_prompt(enrichment: EnrichmentResult) -> str:
    """Build user prompt with all available company data."""
    ares = enrichment.ares
    fin = enrichment.financial
    web = enrichment.web

    parts = [
        f"Analyzuj firmu: {ares.obchodni_jmeno}",
        f"IČO: {ares.ico}",
    ]

    if ares.cz_nace:
        nace_info = ", ".join(
            f"{code} ({popis})" if popis else code
            for code, popis in zip(ares.cz_nace, ares.cz_nace_popis or [], strict=False)
        )
        parts.append(f"CZ-NACE: {nace_info}")

    if ares.pravni_forma:
        parts.append(f"Právní forma: {ares.pravni_forma}")

    if ares.datum_vzniku:
        parts.append(f"Datum vzniku: {ares.datum_vzniku}")

    if ares.pocet_zamestnancu:
        parts.append(f"Počet zaměstnanců: {ares.pocet_zamestnancu}")

    if ares.sidlo:
        parts.append(f"Sídlo: {ares.sidlo}")

    # Financial data
    if fin.available and fin.trzby:
        latest_year = max(fin.trzby.keys())
        parts.append(f"\nFinanční data (rok {latest_year}):")
        parts.append(f"  Tržby: {fin.trzby[latest_year]:,.0f} Kč")
        if latest_year in fin.personalni_naklady:
            parts.append(
                f"  Personální náklady: {fin.personalni_naklady[latest_year]:,.0f} Kč"
            )
        if latest_year in fin.ebitda:
            parts.append(f"  EBITDA: {fin.ebitda[latest_year]:,.0f} Kč")

        if len(fin.trzby) > 1:
            years_sorted = sorted(fin.trzby.keys())
            trend_parts = [f"  Trend tržeb: "]
            trend_parts.extend(
                f"{y}: {fin.trzby[y]:,.0f}" for y in years_sorted
            )
            parts.append(" → ".join(trend_parts))

    elif fin.is_estimated:
        parts.append("\nFinanční data: nejsou k dispozici (použij oborové průměry)")

    # Website info
    if web.reachable and web.raw_text:
        parts.append(f"\nWebová prezentace ({web.url}):")
        if web.title:
            parts.append(f"  Titulek: {web.title}")
        if web.description:
            parts.append(f"  Popis: {web.description}")
        if web.services:
            parts.append(f"  Služby: {', '.join(web.services[:5])}")
        # Add truncated web content for context
        parts.append(f"\n  Obsah webu (zkrácený):\n  {web.raw_text[:2000]}")

    return "\n".join(parts)


def _parse_analysis(data: dict) -> IndustryAnalysis:
    """Parse Claude JSON response into IndustryAnalysis model."""
    procesy = []
    for proc in data.get("procesy", []):
        procesy.append(
            ProcessAnalysis(
                nazev=proc["nazev"],
                popis=proc["popis"],
                automation_potential=AutomationPotential(
                    min(max(int(proc.get("automation_potential", 3)), 1), 5)
                ),
                ai_reseni=proc["ai_reseni"],
                casova_uspora_hod_mesic=float(proc.get("casova_uspora_hod_mesic", 0)),
                financni_uspora_rok_czk=float(proc.get("financni_uspora_rok_czk", 0)),
                priorita=proc.get("priorita", "strategic"),
                implementacni_narocnost=proc.get("implementacni_narocnost", "stredni"),
            )
        )

    total_time = sum(p.casova_uspora_hod_mesic for p in procesy) * 12
    total_money = sum(p.financni_uspora_rok_czk for p in procesy)

    quick_wins = [
        p.nazev for p in procesy if p.priorita == "quick_win"
    ][:3]

    return IndustryAnalysis(
        obor_nazev=data.get("obor_nazev", "Neznámý obor"),
        cz_nace=data.get("cz_nace", []),
        velikost_firmy=data.get("velikost_firmy", "mala"),
        procesy=procesy,
        celkova_casova_uspora_hod_rok=total_time,
        celkova_financni_uspora_rok_czk=total_money,
        top_3_quick_wins=quick_wins,
        ai_readiness_score=float(data.get("ai_readiness_score", 5.0)),
    )


def _fallback_analysis(enrichment: EnrichmentResult) -> IndustryAnalysis:
    """Generate minimal fallback analysis when Claude fails."""
    logger.warning("analysis_using_fallback", firma=enrichment.ares.obchodni_jmeno)

    default_processes = [
        ProcessAnalysis(
            nazev="Zákaznický servis",
            popis="Zpracování dotazů a požadavků od zákazníků",
            automation_potential=AutomationPotential.HIGH,
            ai_reseni="AI chatbot pro automatizaci odpovědí na časté dotazy",
            casova_uspora_hod_mesic=20,
            financni_uspora_rok_czk=120_000,
            priorita="quick_win",
            implementacni_narocnost="nizka",
        ),
        ProcessAnalysis(
            nazev="Administrativa a dokumentace",
            popis="Tvorba a správa interních dokumentů, reportů, zápisů",
            automation_potential=AutomationPotential.VERY_HIGH,
            ai_reseni="Generativní AI pro tvorbu dokumentů a automatizaci reportingu",
            casova_uspora_hod_mesic=15,
            financni_uspora_rok_czk=90_000,
            priorita="quick_win",
            implementacni_narocnost="nizka",
        ),
        ProcessAnalysis(
            nazev="Analýza dat a reporting",
            popis="Sběr, zpracování a vizualizace obchodních dat",
            automation_potential=AutomationPotential.HIGH,
            ai_reseni="AI-powered business intelligence a automatický reporting",
            casova_uspora_hod_mesic=10,
            financni_uspora_rok_czk=150_000,
            priorita="strategic",
            implementacni_narocnost="stredni",
        ),
        ProcessAnalysis(
            nazev="Marketing a obsah",
            popis="Tvorba marketingových materiálů a obsahu pro sociální sítě",
            automation_potential=AutomationPotential.HIGH,
            ai_reseni="AI generování obsahu, copywriting, personalizace kampaní",
            casova_uspora_hod_mesic=12,
            financni_uspora_rok_czk=100_000,
            priorita="quick_win",
            implementacni_narocnost="nizka",
        ),
        ProcessAnalysis(
            nazev="Řízení procesů a workflow",
            popis="Optimalizace interních procesů a automatizace workflow",
            automation_potential=AutomationPotential.MEDIUM,
            ai_reseni="AI orchestrace procesů s prediktivní optimalizací",
            casova_uspora_hod_mesic=8,
            financni_uspora_rok_czk=200_000,
            priorita="long_term",
            implementacni_narocnost="vysoka",
        ),
    ]

    total_time = sum(p.casova_uspora_hod_mesic for p in default_processes) * 12
    total_money = sum(p.financni_uspora_rok_czk for p in default_processes)

    return IndustryAnalysis(
        obor_nazev=enrichment.ares.cz_nace_popis[0] if enrichment.ares.cz_nace_popis else "Obecný obor",
        cz_nace=enrichment.ares.cz_nace,
        velikost_firmy="mala",
        procesy=default_processes,
        celkova_casova_uspora_hod_rok=total_time,
        celkova_financni_uspora_rok_czk=total_money,
        top_3_quick_wins=["Zákaznický servis", "Administrativa a dokumentace", "Marketing a obsah"],
        ai_readiness_score=4.0,
    )
