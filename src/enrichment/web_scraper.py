"""Phase 2c: Client website scraper — content and metadata extraction."""

from __future__ import annotations

import re

import httpx
import structlog
from bs4 import BeautifulSoup

from src.models.schemas import WebScrapingData

logger = structlog.get_logger()

# Tags typically containing navigation/footer noise
_NOISE_TAGS = {"nav", "footer", "header", "aside", "script", "style", "noscript", "svg"}

_SOCIAL_PATTERNS: dict[str, re.Pattern[str]] = {
    "facebook": re.compile(r"https?://(?:www\.)?facebook\.com/[^\s\"']+"),
    "linkedin": re.compile(r"https?://(?:www\.)?linkedin\.com/[^\s\"']+"),
    "instagram": re.compile(r"https?://(?:www\.)?instagram\.com/[^\s\"']+"),
    "twitter": re.compile(r"https?://(?:www\.)?(?:twitter|x)\.com/[^\s\"']+"),
}


def _normalize_url(url: str) -> str:
    """Ensure URL has a scheme."""
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url


def _extract_social_links(html: str) -> dict[str, str]:
    """Find social media URLs in raw HTML."""
    links: dict[str, str] = {}
    for platform, pattern in _SOCIAL_PATTERNS.items():
        match = pattern.search(html)
        if match:
            links[platform] = match.group(0).rstrip('/"')
    return links


def _extract_main_text(soup: BeautifulSoup) -> str:
    """Extract main textual content, stripping navigation and boilerplate."""
    # Remove noise elements
    for tag in soup.find_all(_NOISE_TAGS):
        tag.decompose()

    # Prefer <main> or <article> if present
    main = soup.find("main") or soup.find("article")
    container = main if main else soup.body
    if not container:
        return ""

    text = container.get_text(separator=" ", strip=True)
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text)
    return text[:2000]


def _extract_services_products(soup: BeautifulSoup) -> tuple[list[str], list[str]]:
    """Extract services/products from headings and list items."""
    services: list[str] = []
    products: list[str] = []

    for heading in soup.find_all(["h2", "h3"]):
        heading_text = heading.get_text(strip=True).lower()
        # Collect list items following the heading
        items: list[str] = []
        sibling = heading.find_next_sibling()
        if sibling and sibling.name in ("ul", "ol"):
            items = [li.get_text(strip=True) for li in sibling.find_all("li")][:8]

        if any(kw in heading_text for kw in ("služb", "servic", "nabíd")):
            services.extend(items or [heading.get_text(strip=True)])
        elif any(kw in heading_text for kw in ("produkt", "product", "řešen")):
            products.extend(items or [heading.get_text(strip=True)])

    return services[:10], products[:10]


async def scrape_website(url: str) -> WebScrapingData:
    """Scrape client website for content and metadata.

    Args:
        url: Client website URL.

    Returns:
        WebScrapingData with extracted content.
    """
    url = _normalize_url(url)
    logger.info("web_scrape_start", url=url)

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=10.0,
            headers={"User-Agent": "PrautAIScanner/1.0"},
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        logger.warning("web_scrape_unreachable", url=url, error=str(exc))
        return WebScrapingData(url=url, reachable=False)

    html = resp.text
    soup = BeautifulSoup(html, "lxml")

    title = None
    title_tag = soup.find("title")
    if title_tag:
        title = title_tag.get_text(strip=True)

    description = None
    meta_desc = soup.find("meta", attrs={"name": "description"})
    if meta_desc and meta_desc.get("content"):
        description = str(meta_desc["content"])
    if not description:
        og_desc = soup.find("meta", attrs={"property": "og:description"})
        if og_desc and og_desc.get("content"):
            description = str(og_desc["content"])

    social_links = _extract_social_links(html)
    raw_text = _extract_main_text(BeautifulSoup(html, "lxml"))  # fresh copy
    services, products = _extract_services_products(BeautifulSoup(html, "lxml"))

    logger.info("web_scrape_done", url=url, title=title, services=len(services))
    return WebScrapingData(
        url=url,
        reachable=True,
        title=title,
        description=description,
        services=services,
        products=products,
        social_links=social_links,
        raw_text=raw_text,
    )
