"""Tests for Phase 2c: Web scraper."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.enrichment.web_scraper import (
    _extract_css_colors,
    _extract_description,
    _extract_main_text,
    _extract_offerings,
    _extract_social_links,
    _extract_title,
    _normalize_url,
    scrape_website,
)


class TestNormalizeUrl:
    def test_adds_https(self) -> None:
        assert _normalize_url("praut.cz") == "https://praut.cz"

    def test_keeps_https(self) -> None:
        assert _normalize_url("https://praut.cz") == "https://praut.cz"

    def test_keeps_http(self) -> None:
        assert _normalize_url("http://praut.cz") == "http://praut.cz"

    def test_strips_whitespace(self) -> None:
        assert _normalize_url("  praut.cz  ") == "https://praut.cz"


class TestExtractTitle:
    def test_og_title(self) -> None:
        from bs4 import BeautifulSoup
        html = '<html><head><meta property="og:title" content="Praut - AI"/></head></html>'
        soup = BeautifulSoup(html, "lxml")
        assert _extract_title(soup) == "Praut - AI"

    def test_title_tag(self) -> None:
        from bs4 import BeautifulSoup
        html = "<html><head><title>My Company</title></head></html>"
        soup = BeautifulSoup(html, "lxml")
        assert _extract_title(soup) == "My Company"

    def test_no_title(self) -> None:
        from bs4 import BeautifulSoup
        html = "<html><head></head></html>"
        soup = BeautifulSoup(html, "lxml")
        assert _extract_title(soup) is None


class TestExtractDescription:
    def test_meta_description(self) -> None:
        from bs4 import BeautifulSoup
        html = '<html><head><meta name="description" content="Test desc"/></head></html>'
        soup = BeautifulSoup(html, "lxml")
        assert _extract_description(soup) == "Test desc"


class TestExtractCssColors:
    def test_extracts_hex_colors(self) -> None:
        html = "body { color: #FF5733; background: #3498DB; }"
        colors = _extract_css_colors(html)
        assert "#FF5733" in colors
        assert "#3498DB" in colors

    def test_ignores_white_black(self) -> None:
        html = "body { color: #FFFFFF; background: #000000; border: #FF5733; }"
        colors = _extract_css_colors(html)
        assert "#FFFFFF" not in colors
        assert "#000000" not in colors
        assert "#FF5733" in colors

    def test_deduplicates(self) -> None:
        html = "a { color: #FF5733; } b { color: #FF5733; }"
        colors = _extract_css_colors(html)
        assert colors.count("#FF5733") == 1


class TestExtractSocialLinks:
    def test_finds_facebook(self) -> None:
        from bs4 import BeautifulSoup
        html = '<html><body><a href="https://facebook.com/praut">FB</a></body></html>'
        soup = BeautifulSoup(html, "lxml")
        links = _extract_social_links(soup, "https://praut.cz")
        assert "facebook" in links

    def test_finds_linkedin(self) -> None:
        from bs4 import BeautifulSoup
        html = '<html><body><a href="https://www.linkedin.com/company/praut">LI</a></body></html>'
        soup = BeautifulSoup(html, "lxml")
        links = _extract_social_links(soup, "https://praut.cz")
        assert "linkedin" in links


class TestScrapeWebsite:
    @pytest.mark.asyncio
    async def test_empty_url_returns_unreachable(self) -> None:
        result = await scrape_website("")
        assert result.reachable is False

    @pytest.mark.asyncio
    async def test_http_error_returns_unreachable(self) -> None:
        with patch("src.enrichment.web_scraper.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            mock_client.get = AsyncMock(
                side_effect=httpx.ConnectError("refused")
            )
            result = await scrape_website("https://nonexistent.example.com")
        assert result.reachable is False

    @pytest.mark.asyncio
    async def test_successful_scrape(self) -> None:
        html = """
        <html>
        <head>
            <title>Test Company</title>
            <meta name="description" content="We do things"/>
        </head>
        <body>
            <main><p>Hello world</p></main>
            <a href="https://facebook.com/test">FB</a>
        </body>
        </html>
        """
        with patch("src.enrichment.web_scraper.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            mock_response = MagicMock()
            mock_response.text = html
            mock_response.raise_for_status = MagicMock()
            mock_client.get = AsyncMock(return_value=mock_response)

            result = await scrape_website("https://test.cz")

        assert result.reachable is True
        assert result.title == "Test Company"
        assert result.description == "We do things"
        assert "facebook" in result.social_links
