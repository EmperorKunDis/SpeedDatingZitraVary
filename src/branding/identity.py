"""Phase 5: Visual identity extraction from client website.

Extracts:
- Dominant colors from CSS and images
- Logo detection and download
- Font stack identification
"""

from __future__ import annotations

import structlog

from src.models.schemas import BrandingResult, ColorPalette

logger = structlog.get_logger()

# Praut default palette
PRAUT_DEFAULTS = ColorPalette(
    primary="#1A1F3D",
    secondary="#6C5CE7",
    accent="#00CEC9",
    text_dark="#2D3436",
    text_light="#FFFFFF",
    background="#F8F9FA",
    is_default=True,
)


async def extract_branding(
    web_url: str | None,
    firma_nazev: str,
) -> BrandingResult:
    """Extract visual identity from client website.

    Falls back to Praut defaults if website is unreachable.

    Args:
        web_url: Client website URL (may be None).
        firma_nazev: Company name for display.

    Returns:
        BrandingResult with colors and logo info.
    """
    logger.info("branding_start", url=web_url)

    if not web_url:
        logger.info("branding_fallback_default", reason="no_url")
        return BrandingResult(colors=PRAUT_DEFAULTS, firma_nazev=firma_nazev)

    # TODO: Implement color extraction from website
    logger.warning("branding_not_implemented", url=web_url)
    return BrandingResult(colors=PRAUT_DEFAULTS, firma_nazev=firma_nazev)
