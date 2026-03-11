"""Phase 2b: Justice.cz Sbírka listin — financial data scraper.

TODO: Implement scraping of účetní závěrky from Justice.cz
This requires:
1. Finding the company in OR (obchodní rejstřík)
2. Navigating to Sbírka listin
3. Downloading latest účetní závěrka PDF
4. Parsing PDF to extract: tržby, provozní náklady, personální náklady, EBITDA
"""

from __future__ import annotations

import structlog

from src.models.schemas import FinancialData

logger = structlog.get_logger()


async def fetch_financial_data(ico: str) -> FinancialData:
    """Fetch financial data from Justice.cz Sbírka listin.

    Args:
        ico: Czech company IČO.

    Returns:
        FinancialData with extracted financials, or empty with is_estimated=True.
    """
    logger.info("justice_fetch", ico=ico)
    # TODO: Implement Justice.cz scraping
    logger.warning("justice_not_implemented", ico=ico)
    return FinancialData(available=False, is_estimated=True)
