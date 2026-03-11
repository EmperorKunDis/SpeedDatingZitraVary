"""Tests for Phase 2b: Justice.cz scraper."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.enrichment.justice import (
    JusticeScraperError,
    _build_financial_data,
    _extract_first_number,
    _extract_year_from_text,
    _filter_ucetni_zaverky,
    _parse_czech_number,
    _parse_rozvaha,
    _parse_vykaz_zisku_a_ztraty,
    fetch_financial_data,
)
from src.models.schemas import FinancialData, FinancialStatement


# ---------------------------------------------------------------------------
# Czech number parsing
# ---------------------------------------------------------------------------


class TestParseCzechNumber:
    """Test Czech number format parsing."""

    def test_simple_integer(self) -> None:
        assert _parse_czech_number("1234") == 1_234_000

    def test_thousands_separator_space(self) -> None:
        assert _parse_czech_number("1 234 567") == 1_234_567_000

    def test_decimal_comma(self) -> None:
        assert _parse_czech_number("1 234,56") == 1_234_560

    def test_negative_parentheses(self) -> None:
        assert _parse_czech_number("(1 234)") == -1_234_000

    def test_negative_minus(self) -> None:
        assert _parse_czech_number("-5 678") == -5_678_000

    def test_dash_returns_none(self) -> None:
        """Single dash means zero/empty in Czech statements."""
        assert _parse_czech_number("-") is None

    def test_empty_returns_none(self) -> None:
        assert _parse_czech_number("") is None

    def test_whitespace_only_returns_none(self) -> None:
        assert _parse_czech_number("   ") is None

    def test_nbsp_separator(self) -> None:
        """Non-breaking space as thousands separator."""
        assert _parse_czech_number("1\u00a0234") == 1_234_000


class TestExtractFirstNumber:
    """Test extracting first number from text fragment."""

    def test_simple(self) -> None:
        assert _extract_first_number("  1 234  ") == 1_234_000

    def test_negative(self) -> None:
        assert _extract_first_number(" -500 ") == -500_000

    def test_no_number(self) -> None:
        assert _extract_first_number("žádné číslo") is None


# ---------------------------------------------------------------------------
# Year extraction
# ---------------------------------------------------------------------------


class TestExtractYear:
    """Test year extraction from PDF text."""

    def test_za_rok(self) -> None:
        assert _extract_year_from_text("Účetní závěrka za rok 2023") == 2023

    def test_za_ucetni_obdobi(self) -> None:
        text = "za účetní období 2022"
        assert _extract_year_from_text(text) == 2022

    def test_date_pattern(self) -> None:
        text = "ke dni 31.12.2021"
        assert _extract_year_from_text(text) == 2021

    def test_no_year(self) -> None:
        assert _extract_year_from_text("žádný rok") is None


# ---------------------------------------------------------------------------
# P&L parsing
# ---------------------------------------------------------------------------


class TestParseVZZ:
    """Test Výkaz zisku a ztráty parsing."""

    SAMPLE_VZZ = """
    VÝKAZ ZISKU A ZTRÁTY
    I. Tržby z prodeje výrobků a služeb    15 000
    II. Tržby za prodej zboží    3 500
    A.2. Výkonová spotřeba    8 200
    D. Osobní náklady    4 500
    D.1. Mzdové náklady    3 200
    E. Úpravy hodnot v provozní oblasti    1 200
    * Provozní výsledek hospodaření    4 600
    * Finanční výsledek hospodaření    (200)
    ** Výsledek hospodaření před zdaněním    4 400
    ** Výsledek hospodaření po zdanění    3 564
    """

    def test_trzby_vyrobky(self) -> None:
        result = _parse_vykaz_zisku_a_ztraty(self.SAMPLE_VZZ)
        assert result["trzby_vyrobky_sluzby"] == 15_000_000

    def test_trzby_zbozi(self) -> None:
        result = _parse_vykaz_zisku_a_ztraty(self.SAMPLE_VZZ)
        assert result["trzby_zbozi"] == 3_500_000

    def test_osobni_naklady(self) -> None:
        result = _parse_vykaz_zisku_a_ztraty(self.SAMPLE_VZZ)
        assert result["osobni_naklady"] == 4_500_000

    def test_mzdove_naklady(self) -> None:
        result = _parse_vykaz_zisku_a_ztraty(self.SAMPLE_VZZ)
        assert result["mzdove_naklady"] == 3_200_000

    def test_provozni_vysledek(self) -> None:
        result = _parse_vykaz_zisku_a_ztraty(self.SAMPLE_VZZ)
        assert result["provozni_vysledek"] == 4_600_000

    def test_financni_vysledek_negative(self) -> None:
        result = _parse_vykaz_zisku_a_ztraty(self.SAMPLE_VZZ)
        assert result["financni_vysledek"] == -200_000

    def test_vysledek_pred_zdanenim(self) -> None:
        result = _parse_vykaz_zisku_a_ztraty(self.SAMPLE_VZZ)
        assert result["vysledek_pred_zdanenim"] == 4_400_000

    def test_empty_text(self) -> None:
        result = _parse_vykaz_zisku_a_ztraty("")
        assert result == {}


# ---------------------------------------------------------------------------
# Rozvaha parsing
# ---------------------------------------------------------------------------


class TestParseRozvaha:
    """Test Rozvaha (Balance sheet) parsing."""

    SAMPLE_ROZVAHA = """
    ROZVAHA
    AKTIVA CELKEM    50 000
    A. Vlastní kapitál    25 000
    Cizí zdroje    20 000
    """

    def test_aktiva_celkem(self) -> None:
        result = _parse_rozvaha(self.SAMPLE_ROZVAHA)
        assert result["aktiva_celkem"] == 50_000_000

    def test_vlastni_kapital(self) -> None:
        result = _parse_rozvaha(self.SAMPLE_ROZVAHA)
        assert result["vlastni_kapital"] == 25_000_000

    def test_cizi_zdroje(self) -> None:
        result = _parse_rozvaha(self.SAMPLE_ROZVAHA)
        assert result["cizi_zdroje"] == 20_000_000


# ---------------------------------------------------------------------------
# Filter účetní závěrky
# ---------------------------------------------------------------------------


class TestFilterUcetniZaverky:
    """Test document filtering logic."""

    def test_filters_by_type(self) -> None:
        docs = [
            {"id": "1", "typ": "ucetni_zaverka", "rok": 2023},
            {"id": "2", "typ": "vyrocni_zprava", "rok": 2023},
            {"id": "3", "typ": "ucetni_zaverka", "rok": 2022},
        ]
        result = _filter_ucetni_zaverky(docs)
        assert len(result) == 2
        assert all(d["typ"] == "ucetni_zaverka" for d in result)

    def test_sorts_by_year_descending(self) -> None:
        docs = [
            {"id": "1", "typ": "ucetni_zaverka", "rok": 2020},
            {"id": "2", "typ": "ucetni_zaverka", "rok": 2023},
            {"id": "3", "typ": "ucetni_zaverka", "rok": 2021},
        ]
        result = _filter_ucetni_zaverky(docs)
        assert [d["rok"] for d in result] == [2023, 2021, 2020]

    def test_none_year_sorted_last(self) -> None:
        docs = [
            {"id": "1", "typ": "ucetni_zaverka", "rok": None},
            {"id": "2", "typ": "ucetni_zaverka", "rok": 2023},
        ]
        result = _filter_ucetni_zaverky(docs)
        assert result[0]["rok"] == 2023
        assert result[1]["rok"] is None

    def test_empty_list(self) -> None:
        assert _filter_ucetni_zaverky([]) == []


# ---------------------------------------------------------------------------
# FinancialStatement model
# ---------------------------------------------------------------------------


class TestFinancialStatement:
    """Test FinancialStatement computed properties."""

    def test_trzby_celkem_both(self) -> None:
        s = FinancialStatement(
            rok=2023,
            trzby_vyrobky_sluzby=10_000_000,
            trzby_zbozi=5_000_000,
        )
        assert s.trzby_celkem == 15_000_000

    def test_trzby_celkem_only_vyrobky(self) -> None:
        s = FinancialStatement(rok=2023, trzby_vyrobky_sluzby=10_000_000)
        assert s.trzby_celkem == 10_000_000

    def test_trzby_celkem_none(self) -> None:
        s = FinancialStatement(rok=2023)
        assert s.trzby_celkem is None

    def test_ebitda_calculation(self) -> None:
        s = FinancialStatement(
            rok=2023,
            provozni_vysledek=5_000_000,
            odpisy=-1_200_000,
        )
        assert s.ebitda == 5_000_000 + 1_200_000

    def test_ebitda_without_odpisy(self) -> None:
        s = FinancialStatement(rok=2023, provozni_vysledek=5_000_000)
        assert s.ebitda == 5_000_000

    def test_ebitda_none(self) -> None:
        s = FinancialStatement(rok=2023)
        assert s.ebitda is None


# ---------------------------------------------------------------------------
# Build financial data from statements
# ---------------------------------------------------------------------------


class TestBuildFinancialData:
    """Test _build_financial_data aggregation."""

    def test_builds_from_multiple_statements(self) -> None:
        statements = [
            FinancialStatement(
                rok=2023,
                trzby_vyrobky_sluzby=20_000_000,
                osobni_naklady=5_000_000,
                vykonova_spotreba=8_000_000,
                odpisy=2_000_000,
                provozni_vysledek=5_000_000,
            ),
            FinancialStatement(
                rok=2022,
                trzby_vyrobky_sluzby=18_000_000,
                osobni_naklady=4_500_000,
                provozni_vysledek=4_000_000,
                odpisy=1_800_000,
            ),
        ]
        result = _build_financial_data(statements, "12345")

        assert result.available is True
        assert result.is_estimated is False
        assert result.years == [2022, 2023]
        assert result.trzby[2023] == 20_000_000
        assert result.trzby[2022] == 18_000_000
        assert result.personalni_naklady[2023] == 5_000_000
        assert result.ebitda[2023] == 5_000_000 + 2_000_000  # provozni + odpisy
        assert "subjektId=12345" in (result.source_url or "")


# ---------------------------------------------------------------------------
# Integration: fetch_financial_data with mocked HTTP
# ---------------------------------------------------------------------------


class TestFetchFinancialData:
    """Test the main fetch_financial_data function with mocked HTTP."""

    @pytest.mark.asyncio
    async def test_returns_estimated_when_subjekt_not_found(self) -> None:
        """When no company found on Justice.cz, return estimated."""
        search_html = "<html><body>Žádné výsledky</body></html>"

        with patch("src.enrichment.justice.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.text = search_html
            mock_response.url = "https://or.justice.cz/ias/ui/rejstrik-$firma"
            mock_response.raise_for_status = MagicMock()
            mock_client.get = AsyncMock(return_value=mock_response)

            result = await fetch_financial_data("22545107")

        assert result.available is False
        assert result.is_estimated is True

    @pytest.mark.asyncio
    async def test_returns_estimated_on_http_error(self) -> None:
        """HTTP errors should be handled gracefully."""
        with patch("src.enrichment.justice.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            mock_client.get = AsyncMock(
                side_effect=httpx.ConnectError("Connection refused")
            )

            result = await fetch_financial_data("22545107")

        assert result.available is False
        assert result.is_estimated is True

    @pytest.mark.asyncio
    async def test_returns_estimated_when_no_ucetni_zaverky(self) -> None:
        """When company found but no účetní závěrky, return estimated."""
        # Search page with subjektId link
        search_html = """
        <html><body>
            <a href="/ias/ui/rejstrik-firma.vysledky?subjektId=99999&typ=PLATNY">
                Praut s.r.o.
            </a>
        </body></html>
        """
        # Sbírka listin page with no účetní závěrka documents
        sbirka_html = """
        <html><body>
            <table><tr><td>Žádné dokumenty</td></tr></table>
        </body></html>
        """

        call_count = 0

        async def mock_get(*args: object, **kwargs: object) -> MagicMock:
            nonlocal call_count
            call_count += 1
            resp = MagicMock()
            resp.status_code = 200
            resp.url = "https://or.justice.cz/ias/ui/test"
            resp.raise_for_status = MagicMock()
            resp.text = search_html if call_count == 1 else sbirka_html
            return resp

        with patch("src.enrichment.justice.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            mock_client.get = AsyncMock(side_effect=mock_get)

            result = await fetch_financial_data("22545107")

        assert result.available is False
        assert result.is_estimated is True
        assert result.source_url is not None
        assert "subjektId=99999" in result.source_url
