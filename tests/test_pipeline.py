"""Tests for pipeline orchestrator and PPTX generation."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.models.schemas import (
    AresData,
    AutomationPotential,
    BrandingResult,
    ColorPalette,
    EnrichmentResult,
    FinancialData,
    IndustryAnalysis,
    ProcessAnalysis,
    PrognosisResult,
    ScanSession,
    ScanStatus,
    WebScrapingData,
    YearlyProjection,
)


class TestPresentationGeneration:
    """Test PPTX generation with mock data."""

    def _make_session(self) -> ScanSession:
        """Create a fully populated ScanSession for testing."""
        session = ScanSession(manual_ico="22545107")

        session.enrichment_result = EnrichmentResult(
            ares=AresData(
                ico="22545107",
                obchodni_jmeno="Praut s.r.o.",
                sidlo="Brno",
                pravni_forma="Společnost s ručením omezeným",
                datum_vzniku="2024-01-15",
                cz_nace=["62010"],
                cz_nace_popis=["Programování"],
            ),
            financial=FinancialData(
                available=True,
                years=[2024],
                trzby={2024: 10_000_000},
                personalni_naklady={2024: 3_500_000},
                ebitda={2024: 1_500_000},
            ),
            web=WebScrapingData(url="https://praut.cz", reachable=True),
        )

        processes = [
            ProcessAnalysis(
                nazev=f"Proces {i}",
                popis=f"Popis procesu {i}",
                automation_potential=AutomationPotential.HIGH,
                ai_reseni=f"AI řešení {i}",
                casova_uspora_hod_mesic=20,
                financni_uspora_rok_czk=200_000,
                priorita="quick_win" if i <= 2 else "strategic",
                implementacni_narocnost="nizka",
            )
            for i in range(1, 6)
        ]

        session.analysis_result = IndustryAnalysis(
            obor_nazev="IT služby",
            cz_nace=["62010"],
            velikost_firmy="mala",
            procesy=processes,
            celkova_casova_uspora_hod_rok=1200,
            celkova_financni_uspora_rok_czk=1_000_000,
            top_3_quick_wins=["Proces 1", "Proces 2"],
            ai_readiness_score=6.5,
        )

        projections_bez = [
            YearlyProjection(
                rok=2026 + i,
                trzby=10_000_000 + i * 200_000,
                naklady=8_500_000 + i * 400_000,
                personalni_naklady=3_500_000 + i * 200_000,
                zisk=1_500_000 - i * 200_000,
            )
            for i in range(5)
        ]
        projections_s_ai = [
            YearlyProjection(
                rok=2026 + i,
                trzby=10_200_000 + i * 300_000,
                naklady=8_200_000 + i * 100_000,
                personalni_naklady=3_500_000 + i * 200_000,
                zisk=2_000_000 + i * 200_000,
                ai_investice=300_000 if i == 0 else 90_000,
                ai_uspory=250_000 + i * 50_000,
            )
            for i in range(5)
        ]

        session.prognosis_result = PrognosisResult(
            bez_ai=projections_bez,
            s_ai=projections_s_ai,
            roi_mesice=14,
            celkova_uspora_5let=5_000_000,
            celkova_investice=660_000,
            predpoklady=["Předpoklad 1", "Předpoklad 2"],
        )

        session.branding_result = BrandingResult(
            colors=ColorPalette(
                primary="#1A1F3D",
                secondary="#6C5CE7",
                accent="#00CEC9",
            ),
            firma_nazev="Praut s.r.o.",
        )

        return session

    @pytest.mark.asyncio
    async def test_generates_pptx(self, tmp_path: object) -> None:
        """Test that PPTX is generated successfully."""
        from src.generator.presentation import generate_presentation

        session = self._make_session()

        with patch("src.generator.presentation.settings") as mock_settings:
            mock_settings.output_dir = str(tmp_path)
            result = await generate_presentation(session)

        assert result.slide_count >= 15
        assert result.pptx_path.endswith(".pptx")

        # Verify file was created
        from pathlib import Path
        assert Path(result.pptx_path).exists()

    @pytest.mark.asyncio
    async def test_missing_data_raises(self) -> None:
        """Test that missing required data raises ValueError."""
        from src.generator.presentation import generate_presentation

        session = ScanSession(manual_ico="22545107")
        with pytest.raises(ValueError, match="Missing required data"):
            await generate_presentation(session)
