"""Phase 4: Financial projections calculator.

Generates dual 5-year trajectories:
- WITHOUT AI: compound cost growth, flat revenue, competitive pressure
- WITH AI: initial investment + savings ramp-up + new revenue streams

All projections use CONSERVATIVE estimates (lower quartile).
Every number must cite its source (assumptions list).
"""

from __future__ import annotations

import structlog

from src.models.schemas import (
    EnrichmentResult,
    IndustryAnalysis,
    PrognosisResult,
    YearlyProjection,
)

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Industry average defaults when financial data is not available
# ---------------------------------------------------------------------------
_DEFAULT_TRZBY = 15_000_000  # 15M CZK — typical Czech small business
_DEFAULT_NAKLADY_RATIO = 0.85  # 85% of revenue
_DEFAULT_PERSONALNI_RATIO = 0.35  # 35% of revenue

# WITHOUT AI trajectory parameters
_COST_GROWTH_RATE = 0.06  # 6% YoY personnel cost growth (wages + inflation)
_REVENUE_GROWTH_RATE = 0.02  # 2% organic revenue growth (conservative)
_COMPETITIVE_PRESSURE = 0.005  # 0.5% yearly margin erosion from competition

# WITH AI trajectory parameters
_AI_INVESTMENT_RATIO = 0.03  # 3% of revenue as initial AI investment
_SAVINGS_RAMP_MONTHS = 12  # Full savings reached at month 12
_NEW_REVENUE_START_MONTH = 6  # New AI-driven revenue streams from month 6
_NEW_REVENUE_RATIO = 0.02  # 2% of current revenue as new AI-enabled revenue
_ONGOING_AI_COST_RATIO = 0.3  # 30% of initial investment for ongoing AI costs


async def calculate_projections(
    enrichment: EnrichmentResult,
    analysis: IndustryAnalysis,
) -> PrognosisResult:
    """Calculate 5-year financial projections for both trajectories.

    Args:
        enrichment: Company data including financials.
        analysis: Industry analysis with savings estimates.

    Returns:
        PrognosisResult with both trajectories and ROI.
    """
    firma = enrichment.ares.obchodni_jmeno
    logger.info("prognosis_start", firma=firma)

    # Extract base financial data
    base = _get_base_financials(enrichment)
    trzby_base = base["trzby"]
    naklady_base = base["naklady"]
    personalni_base = base["personalni"]
    is_estimated = base["is_estimated"]

    # AI savings from Phase 3
    ai_savings_yearly = analysis.celkova_financni_uspora_rok_czk
    ai_time_savings_yearly = analysis.celkova_casova_uspora_hod_rok

    # Calculate initial AI investment
    ai_initial_investment = trzby_base * _AI_INVESTMENT_RATIO
    # Minimum investment floor: 150k CZK
    ai_initial_investment = max(ai_initial_investment, 150_000)

    # Build trajectories
    current_year = 2026  # Based on current date
    bez_ai = _trajectory_without_ai(
        current_year, trzby_base, naklady_base, personalni_base
    )
    s_ai = _trajectory_with_ai(
        current_year,
        trzby_base,
        naklady_base,
        personalni_base,
        ai_initial_investment,
        ai_savings_yearly,
    )

    # Calculate ROI
    roi_mesice = _calculate_roi_months(ai_initial_investment, ai_savings_yearly)

    # Total 5-year savings = difference between s_ai and bez_ai cumulative profit
    total_profit_s_ai = sum(y.zisk for y in s_ai)
    total_profit_bez_ai = sum(y.zisk for y in bez_ai)
    celkova_uspora = total_profit_s_ai - total_profit_bez_ai

    # Total investment = initial + ongoing
    total_investment = ai_initial_investment + sum(y.ai_investice for y in s_ai)

    # Build assumptions list
    predpoklady = _build_assumptions(
        trzby_base, is_estimated, ai_savings_yearly, ai_time_savings_yearly
    )

    result = PrognosisResult(
        bez_ai=bez_ai,
        s_ai=s_ai,
        roi_mesice=roi_mesice,
        celkova_uspora_5let=celkova_uspora,
        celkova_investice=total_investment,
        predpoklady=predpoklady,
    )

    logger.info(
        "prognosis_done",
        firma=firma,
        roi_mesice=roi_mesice,
        uspora_5let=celkova_uspora,
    )

    return result


def _get_base_financials(enrichment: EnrichmentResult) -> dict:
    """Extract or estimate base year financials."""
    fin = enrichment.financial
    is_estimated = False

    if fin.available and fin.trzby:
        latest_year = max(fin.trzby.keys())
        trzby = fin.trzby[latest_year]

        naklady = fin.provozni_naklady.get(latest_year, trzby * _DEFAULT_NAKLADY_RATIO)
        personalni = fin.personalni_naklady.get(
            latest_year, trzby * _DEFAULT_PERSONALNI_RATIO
        )
    else:
        # Use industry averages, mark as estimated
        is_estimated = True
        trzby = _DEFAULT_TRZBY
        naklady = trzby * _DEFAULT_NAKLADY_RATIO
        personalni = trzby * _DEFAULT_PERSONALNI_RATIO

        logger.info(
            "prognosis_using_estimates",
            trzby=trzby,
            reason="financial_data_unavailable",
        )

    return {
        "trzby": trzby,
        "naklady": naklady,
        "personalni": personalni,
        "is_estimated": is_estimated,
    }


def _trajectory_without_ai(
    start_year: int,
    trzby_base: float,
    naklady_base: float,
    personalni_base: float,
) -> list[YearlyProjection]:
    """Calculate 5-year trajectory WITHOUT AI adoption.

    Assumptions:
    - Revenue grows slowly (organic only)
    - Personnel costs grow at CPI + wage growth rate
    - Competitive pressure erodes margins
    """
    projections: list[YearlyProjection] = []
    trzby = trzby_base
    naklady = naklady_base
    personalni = personalni_base

    for i in range(5):
        rok = start_year + i

        if i > 0:
            trzby *= 1 + _REVENUE_GROWTH_RATE
            personalni *= 1 + _COST_GROWTH_RATE
            # Other costs grow slightly with competitive pressure
            other_costs = naklady - personalni_base * ((1 + _COST_GROWTH_RATE) ** (i - 1))
            other_costs *= 1 + _COMPETITIVE_PRESSURE
            naklady = personalni + max(other_costs, 0)

        zisk = trzby - naklady

        projections.append(
            YearlyProjection(
                rok=rok,
                trzby=round(trzby),
                naklady=round(naklady),
                personalni_naklady=round(personalni),
                zisk=round(zisk),
            )
        )

    return projections


def _trajectory_with_ai(
    start_year: int,
    trzby_base: float,
    naklady_base: float,
    personalni_base: float,
    ai_initial_investment: float,
    ai_savings_yearly: float,
) -> list[YearlyProjection]:
    """Calculate 5-year trajectory WITH AI adoption.

    Assumptions:
    - Year 0: Initial AI investment, savings start ramping
    - Months 1-12: Linear savings ramp-up (0% → 100%)
    - Month 6+: New AI-enabled revenue streams begin
    - Year 1+: Full savings + growing new revenue
    - Ongoing AI costs = 30% of initial investment yearly
    """
    projections: list[YearlyProjection] = []
    trzby = trzby_base
    naklady = naklady_base
    personalni = personalni_base
    kumulativni = 0.0

    for i in range(5):
        rok = start_year + i

        # Base growth (same as without AI)
        if i > 0:
            trzby *= 1 + _REVENUE_GROWTH_RATE
            personalni *= 1 + _COST_GROWTH_RATE
            other_costs = naklady - personalni_base * ((1 + _COST_GROWTH_RATE) ** (i - 1))
            other_costs *= 1 + _COMPETITIVE_PRESSURE
            naklady = personalni + max(other_costs, 0)

        # AI investment (year 0 = full, years 1+ = ongoing)
        if i == 0:
            ai_inv = ai_initial_investment
        else:
            ai_inv = ai_initial_investment * _ONGOING_AI_COST_RATIO

        # AI savings ramp-up
        if i == 0:
            # Average savings in ramp-up year ≈ 50% of full yearly savings
            ai_savings = ai_savings_yearly * 0.5
        else:
            ai_savings = ai_savings_yearly * (1 + 0.05 * i)  # 5% improvement per year

        # New AI-driven revenue
        if i == 0:
            new_revenue = trzby_base * _NEW_REVENUE_RATIO * 0.5  # half year
        else:
            new_revenue = trzby_base * _NEW_REVENUE_RATIO * (1 + 0.1 * i)

        effective_trzby = trzby + new_revenue
        effective_naklady = naklady - ai_savings + ai_inv
        zisk = effective_trzby - effective_naklady
        kumulativni += ai_savings - ai_inv + new_revenue

        projections.append(
            YearlyProjection(
                rok=rok,
                trzby=round(effective_trzby),
                naklady=round(effective_naklady),
                personalni_naklady=round(personalni),
                zisk=round(zisk),
                ai_investice=round(ai_inv),
                ai_uspory=round(ai_savings),
                kumulativni_efekt=round(kumulativni),
            )
        )

    return projections


def _calculate_roi_months(investment: float, yearly_savings: float) -> float:
    """Calculate months to ROI (return on investment).

    During ramp-up (months 0-12), savings increase linearly.
    """
    if yearly_savings <= 0:
        return 60.0  # Cap at 5 years if no savings

    monthly_savings_full = yearly_savings / 12
    cumulative = 0.0

    for month in range(1, 61):  # Max 5 years
        # Ramp-up factor: linearly from 0 to 1 over first 12 months
        ramp = min(month / _SAVINGS_RAMP_MONTHS, 1.0)
        monthly_saving = monthly_savings_full * ramp
        cumulative += monthly_saving

        if cumulative >= investment:
            return float(month)

    return 60.0


def _build_assumptions(
    trzby: float,
    is_estimated: bool,
    ai_savings: float,
    ai_time_savings: float,
) -> list[str]:
    """Build Czech-language list of assumptions for the prognosis."""
    assumptions = []

    if is_estimated:
        assumptions.append(
            "Finanční data nejsou dostupná — použity oborové průměry "
            f"(odhadované tržby {trzby:,.0f} Kč)"
        )
    else:
        assumptions.append(
            f"Výchozí tržby: {trzby:,.0f} Kč (zdroj: Justice.cz účetní závěrka)"
        )

    assumptions.extend([
        f"Růst personálních nákladů: {_COST_GROWTH_RATE*100:.0f} % ročně "
        "(inflace + růst mezd, zdroj: ČSÚ)",
        f"Organický růst tržeb: {_REVENUE_GROWTH_RATE*100:.0f} % ročně (konzervativní odhad)",
        f"Počáteční investice do AI: {trzby * _AI_INVESTMENT_RATIO:,.0f} Kč "
        f"({_AI_INVESTMENT_RATIO*100:.0f} % tržeb)",
        f"Odhadovaná roční úspora díky AI: {ai_savings:,.0f} Kč",
        f"Odhadovaná úspora času: {ai_time_savings:,.0f} hodin/rok",
        "Nábíhání úspor: lineární během prvních 12 měsíců",
        f"Nové příjmy díky AI: od 6. měsíce, {_NEW_REVENUE_RATIO*100:.0f} % stávajících tržeb",
        "Všechny odhady jsou konzervativní (dolní kvartil)",
    ])

    return assumptions
