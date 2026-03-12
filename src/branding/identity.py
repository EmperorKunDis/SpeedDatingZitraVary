"""Phase 5: Visual identity extraction from client website.

Extracts:
- Dominant colors from CSS and inline styles
- Logo/favicon URL detection
- Builds client-specific color palette for presentation dual-branding
"""

from __future__ import annotations

import re
from collections import Counter
from urllib.parse import urljoin

import httpx
import structlog
from bs4 import BeautifulSoup

from src.models.schemas import BrandingResult, ColorPalette

logger = structlog.get_logger()

# Praut default palette — used as fallback and for CTA elements
PRAUT_DEFAULTS = ColorPalette(
    primary="#1A1F3D",
    secondary="#6C5CE7",
    accent="#00CEC9",
    text_dark="#2D3436",
    text_light="#FFFFFF",
    background="#F8F9FA",
    is_default=True,
)

_USER_AGENT = "Mozilla/5.0 (compatible; PrautScanner/1.0)"
_TIMEOUT = 15.0

# Colors to ignore (too generic / browser defaults)
_IGNORED_COLORS = {
    "#FFFFFF", "#FFF", "#000000", "#000", "#TRANSPARENT",
    "#INHERIT", "#INITIAL", "#UNSET",
}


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

    url = web_url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    try:
        async with httpx.AsyncClient(
            timeout=_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT},
        ) as client:
            response = await client.get(url)
            response.raise_for_status()

        html = response.text
        soup = BeautifulSoup(html, "lxml")

        # Extract colors from CSS
        colors = _extract_colors_from_html(html)
        palette = _build_palette(colors)

        # Extract logo
        logo_url = _find_logo_url(soup, url)

        result = BrandingResult(
            colors=palette,
            logo_path=logo_url,
            firma_nazev=firma_nazev,
        )

        logger.info(
            "branding_done",
            url=url,
            is_default=palette.is_default,
            primary=palette.primary,
        )
        return result

    except (httpx.HTTPError, Exception) as exc:
        logger.warning("branding_error", url=url, error=str(exc))
        return BrandingResult(colors=PRAUT_DEFAULTS, firma_nazev=firma_nazev)


def _extract_colors_from_html(html: str) -> list[str]:
    """Extract all hex colors from HTML/CSS, ranked by frequency."""
    # Match #RGB and #RRGGBB
    hex_pattern = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
    raw_colors = hex_pattern.findall(html)

    # Normalize to uppercase 6-digit hex
    normalized: list[str] = []
    for c in raw_colors:
        upper = c.upper()
        if upper in _IGNORED_COLORS:
            continue
        # Expand 3-digit to 6-digit
        if len(upper) == 4:  # #RGB
            upper = f"#{upper[1]*2}{upper[2]*2}{upper[3]*2}"
        normalized.append(upper)

    # Rank by frequency
    counter = Counter(normalized)
    return [color for color, _ in counter.most_common(20)]


def _build_palette(colors: list[str]) -> ColorPalette:
    """Build a ColorPalette from extracted colors.

    Strategy:
    - Primary = most frequent non-white/black color
    - Secondary = second most frequent, preferably contrasting
    - Accent = third color or Praut accent as fallback
    """
    if len(colors) < 2:
        return PRAUT_DEFAULTS

    # Filter out very light and very dark colors
    usable = [c for c in colors if _is_usable_color(c)]
    if len(usable) < 2:
        return PRAUT_DEFAULTS

    primary = usable[0]
    secondary = usable[1] if len(usable) > 1 else PRAUT_DEFAULTS.secondary
    accent = usable[2] if len(usable) > 2 else PRAUT_DEFAULTS.accent

    # Determine text colors based on primary background luminance
    text_dark = "#2D3436"
    text_light = "#FFFFFF"
    background = "#F8F9FA"

    return ColorPalette(
        primary=primary,
        secondary=secondary,
        accent=accent,
        text_dark=text_dark,
        text_light=text_light,
        background=background,
        is_default=False,
    )


def _is_usable_color(hex_color: str) -> bool:
    """Check if a color is usable (not too light or too dark)."""
    try:
        r, g, b = _hex_to_rgb(hex_color)
    except ValueError:
        return False

    # Calculate relative luminance (simplified)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255

    # Reject very light (>0.9) and very dark (<0.1) colors
    return 0.1 < luminance < 0.9


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Convert hex color to RGB tuple."""
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = h[0] * 2 + h[1] * 2 + h[2] * 2
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _find_logo_url(soup: BeautifulSoup, base_url: str) -> str | None:
    """Try to find the company logo URL from the page.

    Checks: OG image, logo class/id, favicon, header images.
    """
    # 1. OG image (often the logo or brand image)
    og_image = soup.find("meta", property="og:image")
    if og_image and og_image.get("content"):
        return _resolve_url(str(og_image["content"]), base_url)

    # 2. Look for img with "logo" in class, id, alt, or src
    for img in soup.find_all("img", src=True):
        attrs_text = " ".join([
            str(img.get("class", "")),
            str(img.get("id", "")),
            str(img.get("alt", "")),
            str(img.get("src", "")),
        ]).lower()
        if "logo" in attrs_text:
            return _resolve_url(str(img["src"]), base_url)

    # 3. Favicon
    for link in soup.find_all("link", rel=True):
        rels = link.get("rel", [])
        if isinstance(rels, list):
            rels_str = " ".join(rels).lower()
        else:
            rels_str = str(rels).lower()

        if "icon" in rels_str and link.get("href"):
            return _resolve_url(str(link["href"]), base_url)

    return None


def _resolve_url(url: str, base_url: str) -> str:
    """Resolve a potentially relative URL against a base URL."""
    if url.startswith(("http://", "https://", "//")):
        if url.startswith("//"):
            return f"https:{url}"
        return url
    return urljoin(base_url, url)
