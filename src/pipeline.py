"""Pipeline orchestrator — runs all 6 phases in sequence.

Phase 1: OCR (business card → structured data)
Phase 2: Enrichment (ARES + Justice.cz + web scraping)
Phase 3: Industry analysis (Claude AI)
Phase 4: Financial projections (5-year dual trajectory)
Phase 5: Branding (color extraction from client website)
Phase 6: PPTX generation (15-18 slide presentation)
"""

from __future__ import annotations

import structlog

from src.models.schemas import EnrichmentResult, FinancialData, ScanSession, ScanStatus, WebScrapingData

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

        # Phase 2a: ARES
        from src.enrichment.ares import fetch_by_ico
        ares_data = await fetch_by_ico(ico)

        # Phase 2b: Justice.cz financial data
        financial_data = FinancialData()
        try:
            from src.enrichment.justice import fetch_financial_data
            financial_data = await fetch_financial_data(ico)
            logger.info(
                "phase_2b_done",
                available=financial_data.available,
                years=financial_data.years,
            )
        except Exception as exc:
            logger.warning("phase_2b_failed", error=str(exc))
            financial_data = FinancialData(available=False, is_estimated=True)

        # Phase 2c: Web scraping
        web_data = WebScrapingData()
        web_url = (
            ares_data.raw_response.get("weboveAdresy", [None])[0]
            if ares_data.raw_response.get("weboveAdresy")
            else None
        )
        # Also try OCR result website
        if not web_url and session.ocr_result and session.ocr_result.web:
            web_url = session.ocr_result.web

        if web_url:
            try:
                from src.enrichment.web_scraper import scrape_website
                web_data = await scrape_website(web_url)
                logger.info("phase_2c_done", reachable=web_data.reachable)
            except Exception as exc:
                logger.warning("phase_2c_failed", error=str(exc))

        session.enrichment_result = EnrichmentResult(
            ares=ares_data,
            financial=financial_data,
            web=web_data,
        )

        # === Phase 3: Analysis ===
        session.status = ScanStatus.ANALYSIS
        logger.info("phase_3_analysis", session_id=session.id)

        from src.analysis.industry import analyze_industry
        session.analysis_result = await analyze_industry(session.enrichment_result)

        logger.info(
            "phase_3_done",
            procesy=len(session.analysis_result.procesy),
            uspora=session.analysis_result.celkova_financni_uspora_rok_czk,
        )

        # === Phase 4: Prognosis ===
        session.status = ScanStatus.PROGNOSIS
        logger.info("phase_4_prognosis", session_id=session.id)

        from src.prognosis.projections import calculate_projections
        session.prognosis_result = await calculate_projections(
            session.enrichment_result,
            session.analysis_result,
        )

        logger.info(
            "phase_4_done",
            roi_mesice=session.prognosis_result.roi_mesice,
            uspora_5let=session.prognosis_result.celkova_uspora_5let,
        )

        # === Phase 5: Branding ===
        session.status = ScanStatus.BRANDING
        logger.info("phase_5_branding", session_id=session.id)

        from src.branding.identity import extract_branding
        session.branding_result = await extract_branding(
            web_url=web_url,
            firma_nazev=session.firma_nazev,
        )

        logger.info(
            "phase_5_done",
            is_default=session.branding_result.colors.is_default,
        )

        # === Phase 6: PPTX Generation ===
        session.status = ScanStatus.GENERATING
        logger.info("phase_6_generating", session_id=session.id)

        from src.generator.presentation import generate_presentation
        session.presentation_result = await generate_presentation(session)

        logger.info(
            "phase_6_done",
            slides=session.presentation_result.slide_count,
            path=session.presentation_result.pptx_path,
        )

        session.status = ScanStatus.DONE
        logger.info("pipeline_done", session_id=session.id)

    except Exception as e:
        logger.error(
            "pipeline_error",
            session_id=session.id,
            phase=session.status.value,
            error=str(e),
        )
        session.error_message = str(e)
        session.error_phase = session.status.value
        session.status = ScanStatus.ERROR

    return session
