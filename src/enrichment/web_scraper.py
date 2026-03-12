"""Phase 2c: Client website scraper — content and visual identity extraction.

Fetches the client website, extracts metadata, main content,
services/products keywords, social links, and dominant colors for branding.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

import httpx
import structlog
from bs4 import BeautifulSoup

from src.models.schemas import WebScrapingData

logger = structlog.get_logger()

_TIMEOUT = 20.0
_MAX_TEXT_LENGTH = 5000  # Truncate raw text for AI analysis
_USER_AGENT = "Mozilla/5.0 (compatible; PrautScanner/1.0)"


async def scrape_website(url: str) -> WebScrapingData:
    """Scrape client website for content and metadata.

    Args:
        url: Client website URL.

    Returns:
        WebScrapingData with extracted content.
    """
    if not url:
        return WebScrapingData(url=url, reachable=False)

    url = _normalize_url(url)
    logger.info("web_scrape_start", url=url)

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

        title = _extract_title(soup)
        description = _extract_description(soup)
        services, products = _extract_offerings(soup)
        social_links = _extract_social_links(soup, url)
        raw_text = _extract_main_text(soup)
        css_colors = _extract_css_colors(html)

        result = WebScrapingData(
            url=url,
            reachable=True,
            title=title,
            description=description,
            services=services,
            products=products,
            social_links=social_links,
            raw_text=raw_text[:_MAX_TEXT_LENGTH] if raw_text else None,
        )

        logger.info(
            "web_scrape_done",
            url=url,
            title=title,
            services_count=len(services),
            colors_count=len(css_colors),
        )
        return result

    except httpx.HTTPError as exc:
        logger.warning("web_scrape_http_error", url=url, error=str(exc))
        return WebScrapingData(url=url, reachable=False)
    except Exception as exc:
        logger.warning("web_scrape_error", url=url, error=str(exc))
        return WebScrapingData(url=url, reachable=False)


def _normalize_url(url: str) -> str:
    """Ensure URL has a scheme."""
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url


def _extract_title(soup: BeautifulSoup) -> str | None:
    """Extract page title."""
    # Try OG title first, then <title>
    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        return str(og["content"]).strip()
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    return None


def _extract_description(soup: BeautifulSoup) -> str | None:
    """Extract page description from meta tags."""
    for attr in [
        {"property": "og:description"},
        {"name": "description"},
        {"name": "Description"},
    ]:
        tag = soup.find("meta", attrs=attr)
        if tag and tag.get("content"):
            return str(tag["content"]).strip()
    return None


def _extract_offerings(soup: BeautifulSoup) -> tuple[list[str], list[str]]:
    """Extract services and products from page content.

    Looks for common Czech section headings and list items.
    """
    services: list[str] = []
    products: list[str] = []

    service_keywords = [
        "služby", "sluzby", "nabídka", "nabidka", "co děláme",
        "co nabízíme", "naše služby", "services",
    ]
    product_keywords = [
        "produkty", "products", "řešení", "reseni", "solutions",
    ]

    for heading in soup.find_all(["h1", "h2", "h3", "h4"]):
        heading_text = heading.get_text(strip=True).lower()

        target_list = None
        if any(kw in heading_text for kw in service_keywords):
            target_list = services
        elif any(kw in heading_text for kw in product_keywords):
            target_list = products

        if target_list is not None:
            # Collect items from sibling lists or next elements
            sibling = heading.find_next_sibling()
            while sibling and sibling.name not in ["h1", "h2", "h3", "h4"]:
                if sibling.name in ["ul", "ol"]:
                    for li in sibling.find_all("li"):
                        text = li.get_text(strip=True)
                        if text and len(text) < 200:
                            target_list.append(text)
                elif sibling.name in ["p", "div"]:
                    text = sibling.get_text(strip=True)
                    if text and 5 < len(text) < 200:
                        target_list.append(text)
                sibling = sibling.find_next_sibling()
                if len(target_list) >= 10:
                    break

    return services[:10], products[:10]


def _extract_social_links(soup: BeautifulSoup, base_url: str) -> dict[str, str]:
    """Extract social media links."""
    social_domains = {
        "facebook.com": "facebook",
        "fb.com": "facebook",
        "instagram.com": "instagram",
        "linkedin.com": "linkedin",
        "twitter.com": "twitter",
        "x.com": "twitter",
        "youtube.com": "youtube",
        "tiktok.com": "tiktok",
    }

    results: dict[str, str] = {}
    for link in soup.find_all("a", href=True):
        href = str(link["href"])
        if not href.startswith("http"):
            continue
        parsed = urlparse(href)
        domain = parsed.netloc.lower().removeprefix("www.")
        for social_domain, platform in social_domains.items():
            if social_domain in domain and platform not in results:
                results[platform] = href

    return results


def _extract_main_text(soup: BeautifulSoup) -> str | None:
    """Extract main textual content, stripped of navigation/footer noise."""
    # Remove nav, footer, header, script, style elements
    for tag in soup.find_all(["nav", "footer", "header", "script", "style", "noscript"]):
        tag.decompose()

    # Try <main> or <article> first
    main = soup.find("main") or soup.find("article")
    if main:
        text = main.get_text(separator="\n", strip=True)
        if len(text) > 50:
            return text

    body = soup.find("body")
    if body:
        return body.get_text(separator="\n", strip=True)

    return None


def _extract_css_colors(html: str) -> list[str]:
    """Extract hex colors from inline CSS and style blocks.

    Returns deduplicated list of hex colors found in the HTML.
    """
    # Match #RRGGBB and #RGB patterns
    hex_pattern = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
    colors = hex_pattern.findall(html)

    # Deduplicate preserving order, normalize to uppercase
    seen: set[str] = set()
    unique: list[str] = []
    for c in colors:
        upper = c.upper()
        if upper not in seen and upper not in {"#FFFFFF", "#FFF", "#000000", "#000"}:
            seen.add(upper)
            unique.append(upper)

    return unique[:20]
