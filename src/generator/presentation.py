"""Phase 6: PPTX presentation generator — orchestrator."""

from __future__ import annotations

import os
from datetime import datetime

import structlog
from pptx import Presentation
from pptx.util import Cm

from src.config import settings
from src.models.schemas import PresentationResult, ScanSession
from src.generator.slides import (
    SLIDE_HEIGHT,
    SLIDE_WIDTH,
    add_ai_trends_slide,
    add_company_slide,
    add_comparison_slide,
    add_cta_slide,
    add_current_state_slide,
    add_industry_slide,
    add_investment_slide,
    add_opportunity_slide,
    add_prognosis_with_ai_slide,
    add_prognosis_without_ai_slide,
    add_recommendation_slide,
    add_roadmap_slide,
    add_title_slide,
    add_why_praut_slide,
)

logger = structlog.get_logger()


async def generate_presentation(session: ScanSession) -> PresentationResult:
    """Generate the final PPTX presentation from all pipeline data.

    Args:
        session: Complete ScanSession with all phase results.

    Returns:
        PresentationResult with file paths.
    """
    logger.info("pptx_start", session_id=session.id)

    analysis = session.analysis_result
    prognosis = session.prognosis_result
    branding = session.branding_result

    if not analysis or not prognosis or not branding:
        raise ValueError("Missing required pipeline results for PPTX generation")

    prs = Presentation()
    prs.slide_width = SLIDE_WIDTH
    prs.slide_height = SLIDE_HEIGHT

    # 1. Title
    add_title_slide(prs, session, branding)
    # 2. Company verification
    add_company_slide(prs, session, branding)
    # 3. Industry overview
    add_industry_slide(prs, analysis, branding)
    # 4. AI trends
    add_ai_trends_slide(prs, branding)

    # 5-7. AI opportunities (3 slides, ~3 processes each)
    processes = analysis.procesy
    chunk_size = max(1, len(processes) // 3) if processes else 1
    for i in range(3):
        start = i * chunk_size
        end = start + chunk_size if i < 2 else len(processes)
        chunk = processes[start:end]
        if chunk:
            add_opportunity_slide(prs, chunk, i + 1, branding)

    # 8. Current state
    add_current_state_slide(prs, session, analysis, branding)
    # 9. Projection without AI
    add_prognosis_without_ai_slide(prs, prognosis, branding)
    # 10. Projection with AI
    add_prognosis_with_ai_slide(prs, prognosis, branding)
    # 11. Comparison
    add_comparison_slide(prs, prognosis, branding)

    # 12-14. Top 3 recommendations
    top_procs = sorted(processes, key=lambda p: p.financni_uspora_rok_czk, reverse=True)[:3]
    for idx, proc in enumerate(top_procs, 1):
        add_recommendation_slide(prs, proc, idx, branding)

    # 15. Roadmap
    add_roadmap_slide(prs, analysis, branding)
    # 16. Investment table
    add_investment_slide(prs, prognosis, branding)
    # 17. Why Praut
    add_why_praut_slide(prs, branding)
    # 18. CTA
    add_cta_slide(prs, branding)

    # Save
    os.makedirs(settings.output_dir, exist_ok=True)
    pptx_path = os.path.join(settings.output_dir, f"{session.id}.pptx")
    prs.save(pptx_path)

    slide_count = len(prs.slides)
    logger.info("pptx_done", session_id=session.id, slides=slide_count, path=pptx_path)

    return PresentationResult(
        pptx_path=pptx_path,
        slide_count=slide_count,
        generated_at=datetime.now(),
    )
