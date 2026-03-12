"""Tests for Phase 4: Financial projections calculator."""

from __future__ import annotations

import pytest

from src.models.schemas import (
    AresData,
    EnrichmentResult,
    FinancialData,
    IndustryAnalysis,
    ProcessAnalysis,
    AutomationPotential,
    WebScrapingData,
)
from src.prognosis.projections import (
    _calculate_roi_months,
    _get_base_financials,
    _trajectory_with_ai,
    _trajectory_without_ai,
    calculate_projections,
)


def _make_enrichment(trzby: float | None = None) -> EnrichmentResult:
    """Create a test EnrichmentResult."""
    fin = FinancialData()
    if trzby is not None:
        fin = FinancialData(
            available=True,
            years=[2024],
            trzby={2024: trzby},
            provozni_naklady={2024: trzby * 0.85},
            personalni_naklady={2024: trzby * 0.35},
        )
    return EnrichmentResult(
        ares=AresData(ico="22545107", obchodni_jmeno="Test s.r.o."),
        financial=fin,
        web=WebScrapingData(),
    )


def _make_analysis() -> IndustryAnalysis:
    """Create a test IndustryAnalysis."""
    return IndustryAnalysis(
        obor_nazev="IT služby",
        cz_nace=["62010"],
        velikost_firmy="mala",
        procesy=[
            ProcessAnalysis(
                nazev="Support",
                popis="Zákaznická podpora",
                automation_potential=AutomationPotential.HIGH,
                ai_reseni="Chatbot",
                casova_uspora_hod_mesic=20,
                financni_uspora_rok_czk=200_000,
                priorita="quick_win",
                implementacni_narocnost="nizka",
            ),
        ],
        celkova_casova_uspora_hod_rok=240,
        celkova_financni_uspora_rok_czk=200_000,
        top_3_quick_wins=["Support"],
        ai_readiness_score=6.0,
    )


class TestGetBaseFinancials:
    def test_with_real_data(self) -> None:
        enrichment = _make_enrichment(trzby=20_000_000)
        base = _get_base_financials(enrichment)
        assert base["trzby"] == 20_000_000
        assert base["is_estimated"] is False

    def test_without_data_uses_defaults(self) -> None:
        enrichment = _make_enrichment()
        base = _get_base_financials(enrichment)
        assert base["trzby"] == 15_000_000  # default
        assert base["is_estimated"] is True


class TestTrajectoryWithoutAi:
    def test_returns_5_years(self) -> None:
        result = _trajectory_without_ai(2026, 10_000_000, 8_500_000, 3_500_000)
        assert len(result) == 5
        assert result[0].rok == 2026
        assert result[4].rok == 2030

    def test_costs_grow(self) -> None:
        result = _trajectory_without_ai(2026, 10_000_000, 8_500_000, 3_500_000)
        # Personnel costs should grow each year
        assert result[1].personalni_naklady > result[0].personalni_naklady

    def test_first_year_matches_base(self) -> None:
        result = _trajectory_without_ai(2026, 10_000_000, 8_500_000, 3_500_000)
        assert result[0].trzby == 10_000_000
        assert result[0].naklady == 8_500_000
        assert result[0].zisk == 1_500_000


class TestTrajectoryWithAi:
    def test_returns_5_years(self) -> None:
        result = _trajectory_with_ai(2026, 10_000_000, 8_500_000, 3_500_000, 300_000, 500_000)
        assert len(result) == 5

    def test_first_year_has_investment(self) -> None:
        result = _trajectory_with_ai(2026, 10_000_000, 8_500_000, 3_500_000, 300_000, 500_000)
        assert result[0].ai_investice == 300_000

    def test_subsequent_years_lower_investment(self) -> None:
        result = _trajectory_with_ai(2026, 10_000_000, 8_500_000, 3_500_000, 300_000, 500_000)
        assert result[1].ai_investice < result[0].ai_investice

    def test_savings_ramp_up(self) -> None:
        result = _trajectory_with_ai(2026, 10_000_000, 8_500_000, 3_500_000, 300_000, 500_000)
        # Year 0 gets 50% savings, year 1 gets full
        assert result[0].ai_uspory < result[1].ai_uspory


class TestCalculateRoiMonths:
    def test_quick_roi(self) -> None:
        # 100k investment, 200k/year savings = fast ROI
        months = _calculate_roi_months(100_000, 200_000)
        assert months <= 12

    def test_slow_roi(self) -> None:
        # Large investment, small savings
        months = _calculate_roi_months(1_000_000, 50_000)
        assert months > 24

    def test_no_savings_caps_at_60(self) -> None:
        months = _calculate_roi_months(100_000, 0)
        assert months == 60.0


class TestCalculateProjections:
    @pytest.mark.asyncio
    async def test_full_calculation(self) -> None:
        enrichment = _make_enrichment(trzby=20_000_000)
        analysis = _make_analysis()
        result = await calculate_projections(enrichment, analysis)

        assert len(result.bez_ai) == 5
        assert len(result.s_ai) == 5
        assert result.roi_mesice > 0
        assert result.celkova_investice > 0
        assert len(result.predpoklady) > 0

    @pytest.mark.asyncio
    async def test_with_estimated_data(self) -> None:
        enrichment = _make_enrichment()  # No financial data
        analysis = _make_analysis()
        result = await calculate_projections(enrichment, analysis)

        assert len(result.bez_ai) == 5
        # Should mention estimated data in assumptions
        assert any("odhadované" in p.lower() or "oborové" in p.lower() for p in result.predpoklady)
