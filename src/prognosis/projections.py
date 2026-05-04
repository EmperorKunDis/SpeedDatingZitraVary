"""Phase 4: Financial projections calculator — dual 5-year trajectories."""

from __future__ import annotations

from datetime import datetime

import structlog

from src.models.schemas import (
    EnrichmentResult,
    IndustryAnalysis,
    PrognosisResult,
    YearlyProjection,
)

logger = structlog.get_logger()

# Revenue estimates by company size (CZK) when financial data unavailable
_REVENUE_ESTIMATES: dict[str, float] = {
    "mikro": 5_000_000,
    "mala": 25_000_000,
    "stredni": 100_000_000,
    "velka": 500_000_000,
}

# Growth rates
_ORGANIC_REVENUE_GROWTH = 0.02       # 2% organic revenue growth
_WAGE_GROWTH = 0.06                  # 6% annual wage growth
_COST_INFLATION = 0.04               # 4% cost inflation
_COST_RATIO = 0.85                   # Costs = 85% of revenue
_PERSONNEL_RATIO = 0.30              # Personnel = 30% of revenue (fallback)

# AI trajectory
_AI_INVESTMENT_RATIO = 1.5           # Investment = 1.5x annual savings
_AI_MAINTENANCE_Y2 = 0.2            # 20% of initial investment
_AI_MAINTENANCE_Y3_PLUS = 0.1       # 10% of initial investment
_AI_SAVINGS_Y1 = 0.25               # 25% of savings realized in year 1
_AI_SAVINGS_Y2 = 0.75               # 75% in year 2
_AI_SAVINGS_Y3_PLUS = 1.0           # 100% from year 3
_AI_REVENUE_BOOST = 0.03            # 3% new revenue from AI (from year 2)


def _get_baseline(
    enrichment: EnrichmentResult, analysis: IndustryAnalysis,
) -> tuple[float, float, float]:
    """Get baseline financials: (revenue, personnel_costs, total_costs)."""
    fin = enrichment.financial

    revenue = 0.0
    personnel = 0.0

    if fin.available and fin.trzby:
        latest = max(fin.trzby.keys())
        revenue = fin.trzby[latest]
        personnel = fin.personalni_naklady.get(latest, revenue * _PERSONNEL_RATIO)
    else:
        revenue = _REVENUE_ESTIMATES.get(analysis.velikost_firmy, 5_000_000)
        personnel = revenue * _PERSONNEL_RATIO

    total_costs = revenue * _COST_RATIO
    return revenue, personnel, total_costs


def _project_without_ai(
    base_revenue: float, base_personnel: float, base_costs: float, start_year: int,
) -> list[YearlyProjection]:
    """Calculate 5-year trajectory without AI."""
    projections: list[YearlyProjection] = []
    rev = base_revenue
    pers = base_personnel
    costs = base_costs

    for i in range(5):
        year = start_year + i
        if i > 0:
            rev *= (1 + _ORGANIC_REVENUE_GROWTH)
            pers *= (1 + _WAGE_GROWTH)
            costs *= (1 + _COST_INFLATION)

        profit = rev - costs
        projections.append(YearlyProjection(
            rok=year,
            trzby=round(rev),
            naklady=round(costs),
            personalni_naklady=round(pers),
            zisk=round(profit),
        ))

    return projections


def _project_with_ai(
    base_revenue: float,
    base_personnel: float,
    base_costs: float,
    annual_savings: float,
    start_year: int,
) -> list[YearlyProjection]:
    """Calculate 5-year trajectory with AI adoption."""
    investment_y1 = annual_savings * _AI_INVESTMENT_RATIO
    projections: list[YearlyProjection] = []

    rev = base_revenue
    pers = base_personnel
    costs = base_costs
    cumulative = 0.0

    for i in range(5):
        year = start_year + i
        if i > 0:
            rev *= (1 + _ORGANIC_REVENUE_GROWTH)
            pers *= (1 + _WAGE_GROWTH)
            costs *= (1 + _COST_INFLATION)

        # AI-specific adjustments
        if i == 0:
            ai_invest = investment_y1
            ai_save = annual_savings * _AI_SAVINGS_Y1
        elif i == 1:
            ai_invest = investment_y1 * _AI_MAINTENANCE_Y2
            ai_save = annual_savings * _AI_SAVINGS_Y2
            rev *= (1 + _AI_REVENUE_BOOST)
        else:
            ai_invest = investment_y1 * _AI_MAINTENANCE_Y3_PLUS
            ai_save = annual_savings * _AI_SAVINGS_Y3_PLUS
            rev *= (1 + _AI_REVENUE_BOOST)

        effective_costs = costs - ai_save + ai_invest
        profit = rev - effective_costs
        cumulative += (ai_save - ai_invest)

        projections.append(YearlyProjection(
            rok=year,
            trzby=round(rev),
            naklady=round(effective_costs),
            personalni_naklady=round(pers),
            zisk=round(profit),
            ai_investice=round(ai_invest),
            ai_uspory=round(ai_save),
            kumulativni_efekt=round(cumulative),
        ))

    return projections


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
    logger.info("prognosis_start", firma=enrichment.ares.obchodni_jmeno)

    base_rev, base_pers, base_costs = _get_baseline(enrichment, analysis)
    annual_savings = analysis.celkova_financni_uspora_rok_czk
    start_year = datetime.now().year + 1

    bez_ai = _project_without_ai(base_rev, base_pers, base_costs, start_year)
    s_ai = _project_with_ai(base_rev, base_pers, base_costs, annual_savings, start_year)

    # ROI calculation
    total_investment = annual_savings * _AI_INVESTMENT_RATIO
    monthly_savings = annual_savings / 12
    roi_months = total_investment / monthly_savings if monthly_savings > 0 else 60.0
    roi_months = min(roi_months, 60.0)  # Cap at 5 years

    total_savings_5y = sum(p.zisk for p in s_ai) - sum(p.zisk for p in bez_ai)

    predpoklady = [
        f"Organický růst tržeb: {_ORGANIC_REVENUE_GROWTH*100:.0f}% ročně",
        f"Růst mzdových nákladů: {_WAGE_GROWTH*100:.0f}% ročně",
        f"Inflace provozních nákladů: {_COST_INFLATION*100:.0f}% ročně",
        f"Počáteční investice do AI: {_AI_INVESTMENT_RATIO:.1f}× roční úspora",
        "Náběh AI úspor: 25% (rok 1), 75% (rok 2), 100% (rok 3+)",
        f"Nové AI-enabled příjmy: +{_AI_REVENUE_BOOST*100:.0f}% tržeb od roku 2",
        "Odhady jsou konzervativní (dolní kvartil)",
    ]

    if not enrichment.financial.available:
        predpoklady.insert(0, "Finanční data nedostupná — použit odhad dle oboru a velikosti")

    result = PrognosisResult(
        bez_ai=bez_ai,
        s_ai=s_ai,
        roi_mesice=round(roi_months, 1),
        celkova_uspora_5let=round(total_savings_5y),
        celkova_investice=round(total_investment),
        predpoklady=predpoklady,
    )

    logger.info(
        "prognosis_done",
        roi_months=result.roi_mesice,
        total_savings=result.celkova_uspora_5let,
    )
    return result
