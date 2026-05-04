"""Phase 5: Visual identity extraction from client website."""

from __future__ import annotations

import os
import re
from collections import Counter
from io import BytesIO

import httpx
import structlog
from bs4 import BeautifulSoup

from src.config import settings
from src.models.schemas import BrandingResult, ColorPalette

logger = structlog.get_logger()

PRAUT_DEFAULTS = ColorPalette(
    primary="#1A1F3D",
    secondary="#6C5CE7",
    accent="#00CEC9",
    text_dark="#2D3436",
    text_light="#FFFFFF",
    background="#F8F9FA",
    is_default=True,
)

_HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-fA-F])")


def _extract_colors_from_css(css_text: str) -> list[str]:
    """Extract hex colors from CSS text, ranked by frequency."""
    raw = _HEX_RE.findall(css_text)
    # Normalize 3-char hex to 6-char
    normalized: list[str] = []
    for c in raw:
        if len(c) == 4:  # #abc
            c = f"#{c[1]*2}{c[2]*2}{c[3]*2}"
        normalized.append(c.upper())

    # Filter out pure black/white/grey
    boring = {"#FFFFFF", "#000000", "#F8F9FA", "#F5F5F5", "#EEEEEE", "#333333"}
    meaningful = [c for c in normalized if c not in boring]

    counts = Counter(meaningful)
    return [color for color, _ in counts.most_common(6)]


def _pick_palette(colors: list[str]) -> ColorPalette:
    """Build a palette from extracted colors."""
    if len(colors) == 0:
        return PRAUT_DEFAULTS

    primary = colors[0]
    secondary = colors[1] if len(colors) > 1 else PRAUT_DEFAULTS.secondary
    accent = colors[2] if len(colors) > 2 else PRAUT_DEFAULTS.accent

    return ColorPalette(
        primary=primary,
        secondary=secondary,
        accent=accent,
        text_dark="#2D3436",
        text_light="#FFFFFF",
        background="#F8F9FA",
        is_default=False,
    )


def _find_logo_url(soup: BeautifulSoup, base_url: str) -> str | None:
    """Find logo image URL from HTML."""
    # Look for img tags with "logo" in src/alt/class
    for img in soup.find_all("img"):
        src = img.get("src", "")
        alt = img.get("alt", "")
        cls = " ".join(img.get("class", []))
        combined = f"{src} {alt} {cls}".lower()
        if "logo" in combined:
            url = str(src)
            if url.startswith("/"):
                url = base_url.rstrip("/") + url
            elif not url.startswith("http"):
                url = base_url.rstrip("/") + "/" + url
            return url

    # Fallback: OG image
    og = soup.find("meta", attrs={"property": "og:image"})
    if og and og.get("content"):
        return str(og["content"])

    return None


async def _download_logo(url: str, session_dir: str) -> str | None:
    """Download logo to temp directory."""
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.get(url)
            resp.raise_for_status()

        ext = ".png"
        ct = resp.headers.get("content-type", "")
        if "svg" in ct:
            ext = ".svg"
        elif "jpeg" in ct or "jpg" in ct:
            ext = ".jpg"

        path = os.path.join(session_dir, f"logo{ext}")
        with open(path, "wb") as f:
            f.write(resp.content)
        return path
    except (httpx.HTTPError, OSError) as exc:
        logger.warning("logo_download_failed", url=url, error=str(exc))
        return None


async def _try_colorthief(image_bytes: bytes) -> list[str]:
    """Extract dominant colors from an image using colorthief."""
    try:
        from colorthief import ColorThief

        ct = ColorThief(BytesIO(image_bytes))
        palette = ct.get_palette(color_count=4, quality=5)
        return [f"#{r:02X}{g:02X}{b:02X}" for r, g, b in palette]
    except Exception as exc:
        logger.debug("colorthief_failed", error=str(exc))
        return []


async def extract_branding(
    web_url: str | None,
    firma_nazev: str,
) -> BrandingResult:
    """Extract visual identity from client website.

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

    url = web_url if web_url.startswith("http") else f"https://{web_url}"

    try:
        async with httpx.AsyncClient(
            follow_redirects=True, timeout=10.0,
            headers={"User-Agent": "PrautAIScanner/1.0"},
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        logger.warning("branding_fetch_failed", url=url, error=str(exc))
        return BrandingResult(colors=PRAUT_DEFAULTS, firma_nazev=firma_nazev)

    html = resp.text
    soup = BeautifulSoup(html, "lxml")

    # 1. Collect CSS: inline styles + <style> blocks
    css_parts: list[str] = [html]  # includes inline styles
    for style_tag in soup.find_all("style"):
        css_parts.append(style_tag.get_text())

    css_text = "\n".join(css_parts)
    css_colors = _extract_colors_from_css(css_text)

    # 2. Try colorthief on OG image or first large image
    image_colors: list[str] = []
    og_img = soup.find("meta", attrs={"property": "og:image"})
    if og_img and og_img.get("content"):
        try:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
                img_resp = await client.get(str(og_img["content"]))
                if img_resp.status_code == 200:
                    image_colors = await _try_colorthief(img_resp.content)
        except httpx.HTTPError:
            pass

    all_colors = css_colors + image_colors
    palette = _pick_palette(all_colors)

    # 3. Logo detection and download
    session_dir = os.path.join(settings.temp_dir, "branding")
    os.makedirs(session_dir, exist_ok=True)

    logo_path = None
    logo_url = _find_logo_url(soup, url)
    if logo_url:
        logo_path = await _download_logo(logo_url, session_dir)

    logger.info("branding_done", url=url, is_default=palette.is_default, logo=logo_path)
    return BrandingResult(
        colors=palette,
        logo_path=logo_path,
        firma_nazev=firma_nazev,
    )
