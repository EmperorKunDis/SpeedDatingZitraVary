"""Pipeline orchestrator — runs all phases in sequence."""

from __future__ import annotations

import structlog

from src.models.schemas import ScanSession, ScanStatus

logger = structlog.get_logger()


async def run_pipeline(session: ScanSession) -> ScanSession:
    """Execute the full scan pipeline.

    Runs all 6 phases in sequence, updating session status at each step.
    If a phase fails, the pipeline degrades gracefully where possible.

    Args:
        session: ScanSession with either image_path or manual_ico set.

    Returns:
        Updated ScanSession with all available results.
    """
    logger.info("pipeline_start", session_id=session.id)

    try:
        # === Phase 1: OCR ===
        if session.image_path and not session.manual_ico:
            session.status = ScanStatus.OCR
            logger.info("phase_1_ocr", session_id=session.id)

            from src.ocr.extractor import extract_business_card
            session.ocr_result = await extract_business_card(session.image_path)

            if not session.ico:
                logger.warning("ocr_no_ico", session_id=session.id)
                session.error_message = "IČO nebylo nalezeno na vizitce. Zadejte ručně."
                session.error_phase = "ocr"
                session.status = ScanStatus.ERROR
                return session

        # === Phase 2: Enrichment ===
        ico = session.ico
        if not ico:
            session.error_message = "Chybí IČO — nelze pokračovat."
            session.status = ScanStatus.ERROR
            return session

        session.status = ScanStatus.ENRICHMENT
        logger.info("phase_2_enrichment", session_id=session.id, ico=ico)

        from src.enrichment.ares import fetch_by_ico
        ares_data = await fetch_by_ico(ico)

        # TODO: Phase 2b — Justice.cz financial data
        from src.models.schemas import EnrichmentResult, FinancialData, WebScrapingData
        session.enrichment_result = EnrichmentResult(
            ares=ares_data,
            financial=FinancialData(),  # TODO: implement justice.py
            web=WebScrapingData(),      # TODO: implement web_scraper.py
        )

        # === Phase 3: Analysis ===
        session.status = ScanStatus.ANALYSIS
        logger.info("phase_3_analysis", session_id=session.id)
        # TODO: implement analysis/industry.py

        # === Phase 4: Prognosis ===
        session.status = ScanStatus.PROGNOSIS
        logger.info("phase_4_prognosis", session_id=session.id)
        # TODO: implement prognosis/projections.py

        # === Phase 5: Branding ===
        session.status = ScanStatus.BRANDING
        logger.info("phase_5_branding", session_id=session.id)
        # TODO: implement branding/identity.py

        # === Phase 6: PPTX Generation ===
        session.status = ScanStatus.GENERATING
        logger.info("phase_6_generating", session_id=session.id)
        # TODO: implement generator/presentation.py

        session.status = ScanStatus.DONE
        logger.info("pipeline_done", session_id=session.id)

    except Exception as e:
        logger.error("pipeline_error", session_id=session.id, error=str(e))
        session.error_message = str(e)
        session.status = ScanStatus.ERROR

    return session
