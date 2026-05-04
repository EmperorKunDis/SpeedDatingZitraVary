"""Phase 3: AI-powered industry analysis via Claude API."""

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

_COMPANY_SIZE_MAP: dict[str | None, str] = {
    None: "mikro",
    "Neuvedeno": "mikro",
    "Bez zaměstnanců": "mikro",
    "1 - 5 zaměstnanců": "mikro",
    "6 - 9 zaměstnanců": "mikro",
    "10 - 19 zaměstnanců": "mala",
    "20 - 24 zaměstnanců": "mala",
    "25 - 49 zaměstnanců": "stredni",
    "50 - 99 zaměstnanců": "stredni",
    "100 - 149 zaměstnanců": "velka",
    "150 - 199 zaměstnanců": "velka",
    "200 - 249 zaměstnanců": "velka",
    "250 a více zaměstnanců": "velka",
}

SYSTEM_PROMPT = """Jsi expert na AI automatizaci v českém podnikovém prostředí.
Analyzuješ firmu a identifikuješ podnikové procesy, které lze automatizovat pomocí AI.

Odpovídej POUZE validním JSON objektem (bez markdown, bez komentářů).
Výstup v češtině. Používej konzervativní odhady (dolní kvartil).

Struktura JSON odpovědi:
{
  "obor_nazev": "Název oboru firmy",
  "procesy": [
    {
      "nazev": "Název procesu",
      "popis": "Stručný popis procesu",
      "automation_potential": 1-5,
      "ai_reseni": "Konkrétní AI řešení/nástroj",
      "casova_uspora_hod_mesic": 10.0,
      "financni_uspora_rok_czk": 120000,
      "priorita": "quick_win|strategic|long_term",
      "implementacni_narocnost": "nizka|stredni|vysoka"
    }
  ],
  "ai_readiness_score": 5.0
}

Vygeneruj 5-10 procesů. Zaměř se na reálné procesy pro daný obor a velikost firmy.
Finanční úspory odhaduj konzervativně s ohledem na velikost firmy."""


def _get_company_size(ares_category: str | None) -> str:
    """Map ARES employee count category to size label."""
    return _COMPANY_SIZE_MAP.get(ares_category, "mikro")


def _build_user_prompt(enrichment: EnrichmentResult) -> str:
    """Build analysis prompt from enrichment data."""
    ares = enrichment.ares
    fin = enrichment.financial
    web = enrichment.web

    size = _get_company_size(ares.pocet_zamestnancu)
    nace_info = ""
    if ares.cz_nace:
        nace_codes = ", ".join(ares.cz_nace)
        nace_descs = ", ".join(ares.cz_nace_popis) if ares.cz_nace_popis else ""
        nace_info = f"CZ-NACE: {nace_codes} ({nace_descs})"

    fin_info = ""
    if fin.available and fin.trzby:
        latest_year = max(fin.trzby.keys())
        trzby = fin.trzby[latest_year]
        osobni = fin.personalni_naklady.get(latest_year, 0)
        fin_info = (
            f"Finanční data ({latest_year}): "
            f"tržby {trzby/1_000_000:.1f} mil. Kč, "
            f"osobní náklady {osobni/1_000_000:.1f} mil. Kč"
        )

    web_info = ""
    if web.reachable and web.raw_text:
        web_info = f"Z webu firmy: {web.raw_text[:800]}"

    services_info = ""
    if web.services:
        services_info = f"Služby: {', '.join(web.services[:5])}"

    return f"""Analyzuj firmu pro AI automatizaci:

Firma: {ares.obchodni_jmeno}
IČO: {ares.ico}
Velikost: {size}
{nace_info}
Právní forma: {ares.pravni_forma or 'Neuvedeno'}
{fin_info}
{web_info}
{services_info}

Identifikuj 5-10 klíčových podnikových procesů typických pro tento obor a velikost,
které lze automatizovat pomocí AI. Pro každý proces uveď konkrétní AI řešení."""


def _parse_response(
    data: dict, enrichment: EnrichmentResult,
) -> IndustryAnalysis:
    """Parse Claude response into IndustryAnalysis model."""
    size = _get_company_size(enrichment.ares.pocet_zamestnancu)

    procesy: list[ProcessAnalysis] = []
    for p in data.get("procesy", []):
        potential_val = int(p.get("automation_potential", 3))
        potential_val = max(1, min(5, potential_val))
        procesy.append(ProcessAnalysis(
            nazev=p["nazev"],
            popis=p.get("popis", ""),
            automation_potential=AutomationPotential(potential_val),
            ai_reseni=p.get("ai_reseni", ""),
            casova_uspora_hod_mesic=float(p.get("casova_uspora_hod_mesic", 0)),
            financni_uspora_rok_czk=float(p.get("financni_uspora_rok_czk", 0)),
            priorita=p.get("priorita", "strategic"),
            implementacni_narocnost=p.get("implementacni_narocnost", "stredni"),
        ))

    total_hours = sum(p.casova_uspora_hod_mesic * 12 for p in procesy)
    total_money = sum(p.financni_uspora_rok_czk for p in procesy)

    quick_wins = [
        p.nazev for p in procesy if p.priorita == "quick_win"
    ][:3]
    if len(quick_wins) < 3:
        # Fill from highest automation_potential
        remaining = sorted(
            [p for p in procesy if p.nazev not in quick_wins],
            key=lambda p: p.automation_potential.value,
            reverse=True,
        )
        for p in remaining:
            if len(quick_wins) >= 3:
                break
            quick_wins.append(p.nazev)

    score = float(data.get("ai_readiness_score", 5.0))
    score = max(0.0, min(10.0, score))

    return IndustryAnalysis(
        obor_nazev=data.get("obor_nazev", "Neznámý obor"),
        cz_nace=enrichment.ares.cz_nace,
        velikost_firmy=size,
        procesy=procesy,
        celkova_casova_uspora_hod_rok=total_hours,
        celkova_financni_uspora_rok_czk=total_money,
        top_3_quick_wins=quick_wins,
        ai_readiness_score=score,
    )


async def analyze_industry(enrichment: EnrichmentResult) -> IndustryAnalysis:
    """Generate industry analysis using Claude API.

    Args:
        enrichment: Complete enrichment data (ARES + financial + web).

    Returns:
        IndustryAnalysis with process-level recommendations.
    """
    logger.info("analysis_start", firma=enrichment.ares.obchodni_jmeno)

    client = ClaudeClient()
    user_prompt = _build_user_prompt(enrichment)

    data = await client.generate_json(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        max_tokens=4096,
    )

    result = _parse_response(data, enrichment)
    logger.info(
        "analysis_done",
        firma=enrichment.ares.obchodni_jmeno,
        procesy_count=len(result.procesy),
        total_savings_czk=result.celkova_financni_uspora_rok_czk,
    )
    return result
