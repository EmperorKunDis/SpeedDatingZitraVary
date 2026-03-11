"""Tests for IČO validation and ARES API client."""

import pytest

from src.utils.ico_validator import normalize_ico, validate_ico


class TestIcoValidator:
    """Tests for Czech IČO validation."""

    def test_valid_ico_praut(self) -> None:
        """Praut s.r.o. IČO should be valid."""
        assert validate_ico("22545107") is True

    def test_valid_ico_google_cz(self) -> None:
        """Google Czech Republic IČO should be valid."""
        assert validate_ico("27604977") is True

    def test_invalid_ico_wrong_checksum(self) -> None:
        """IČO with wrong check digit should fail."""
        assert validate_ico("22545108") is False

    def test_invalid_ico_too_short(self) -> None:
        assert validate_ico("123456") is False

    def test_invalid_ico_too_long(self) -> None:
        assert validate_ico("123456789") is False

    def test_invalid_ico_letters(self) -> None:
        assert validate_ico("2254510A") is False

    def test_invalid_ico_empty(self) -> None:
        assert validate_ico("") is False

    def test_normalize_ico_padding(self) -> None:
        """Short IČO should be zero-padded to 8 digits."""
        assert normalize_ico("1234") == "00001234"

    def test_normalize_ico_strip_whitespace(self) -> None:
        assert normalize_ico(" 22545107 ") == "22545107"


class TestAresApi:
    """Tests for ARES API client.

    These tests call the real ARES API — run sparingly.
    Mark with @pytest.mark.integration for CI exclusion.
    """

    @pytest.mark.asyncio
    async def test_fetch_praut(self) -> None:
        """Fetch Praut s.r.o. data from ARES."""
        from src.enrichment.ares import fetch_by_ico

        result = await fetch_by_ico("22545107")
        assert result.ico == "22545107"
        assert "Praut" in result.obchodni_jmeno or "praut" in result.obchodni_jmeno.lower()

    @pytest.mark.asyncio
    async def test_fetch_invalid_ico_raises(self) -> None:
        """Invalid IČO should raise ValueError."""
        from src.enrichment.ares import fetch_by_ico

        with pytest.raises(ValueError, match="Neplatné IČO"):
            await fetch_by_ico("00000000")

    @pytest.mark.asyncio
    async def test_fetch_nonexistent_ico_raises(self) -> None:
        """Non-existent but valid-format IČO should raise AresApiError."""
        from src.enrichment.ares import AresApiError, fetch_by_ico

        with pytest.raises(AresApiError):
            await fetch_by_ico("99999999")
