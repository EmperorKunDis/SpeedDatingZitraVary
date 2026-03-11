"""Phase 4: Financial projections calculator.

Generates dual 5-year trajectories:
- WITHOUT AI: compound cost growth, competitive pressure
- WITH AI: investment + savings ramp-up + new revenue
"""

from __future__ import annotations

import structlog

from src.models.schemas import EnrichmentResult, IndustryAnalysis, PrognosisResult

logger = structlog.get_logger()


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
    # TODO: Implement projection calculator
    raise NotImplementedError("Phase 4 not yet implemented")
