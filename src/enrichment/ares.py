"""Phase 2a: ARES REST API client for Czech business registry data."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import structlog

from src.config import settings
from src.models.schemas import AresData
from src.utils.ico_validator import normalize_ico, validate_ico

logger = structlog.get_logger()


class AresApiError(Exception):
    """Raised when ARES API returns an error."""


async def fetch_by_ico(ico: str) -> AresData:
    """Fetch company data from ARES by IČO.

    Args:
        ico: Czech company identification number (8 digits).

    Returns:
        AresData with company information.

    Raises:
        AresApiError: If API request fails or IČO is invalid.
        ValueError: If IČO format is invalid.
    """
    ico = normalize_ico(ico)

    if not validate_ico(ico):
        raise ValueError(f"Neplatné IČO: {ico}")

    url = f"{settings.ares_base_url}/{ico}"
    logger.info("ares_request", ico=ico, url=url)

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url)

        if response.status_code == 404:
            raise AresApiError(f"Subjekt s IČO {ico} nebyl nalezen v ARES")
        if response.status_code != 200:
            raise AresApiError(
                f"ARES API chyba: HTTP {response.status_code}: {response.text[:200]}"
            )

        data = response.json()

    # Respect rate limiting
    await asyncio.sleep(settings.ares_request_delay)

    return _parse_ares_response(data)


async def search_by_name(name: str, max_results: int = 5) -> list[AresData]:
    """Search for companies in ARES by name.

    Used as fallback when IČO is not available from business card.

    Args:
        name: Company name to search for.
        max_results: Maximum number of results.

    Returns:
        List of matching AresData entries.
    """
    url = f"{settings.ares_base_url}/vyhledat"
    params = {"obchodniJmeno": name, "start": 0, "pocet": max_results}

    logger.info("ares_search", name=name)

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url, params=params)

        if response.status_code != 200:
            logger.warning("ares_search_failed", status=response.status_code)
            return []

        data = response.json()

    await asyncio.sleep(settings.ares_request_delay)

    ekonomicke_subjekty = data.get("ekonomickeSubjekty", [])
    results = []
    for subject in ekonomicke_subjekty[:max_results]:
        try:
            results.append(_parse_ares_response(subject))
        except Exception as e:
            logger.warning("ares_parse_skip", error=str(e))

    return results


def _parse_ares_response(data: dict[str, Any]) -> AresData:
    """Parse ARES API JSON response into AresData model.

    Args:
        data: Raw JSON response from ARES API.

    Returns:
        Parsed AresData.
    """
    # Extract CZ-NACE codes
    cz_nace_raw = data.get("czNace", [])
    if isinstance(cz_nace_raw, list):
        cz_nace = [str(n.get("kod", "")) if isinstance(n, dict) else str(n) for n in cz_nace_raw]
        cz_nace_popis = [
            str(n.get("nazev", "")) if isinstance(n, dict) else "" for n in cz_nace_raw
        ]
    else:
        cz_nace = []
        cz_nace_popis = []

    # Extract address
    sidlo = data.get("sidlo", {})
    adresa = sidlo.get("textovaAdresa", "") if isinstance(sidlo, dict) else ""

    # Extract legal form
    pravni_forma_data = data.get("pravniForma", {})
    if isinstance(pravni_forma_data, dict):
        pravni_forma = pravni_forma_data.get("nazev", "")
        pravni_forma_kod = str(pravni_forma_data.get("kod", ""))
    else:
        pravni_forma = str(pravni_forma_data) if pravni_forma_data else None
        pravni_forma_kod = None

    return AresData(
        ico=str(data.get("ico", "")),
        obchodni_jmeno=data.get("obchodniJmeno", "Neznámý subjekt"),
        sidlo=adresa or None,
        pravni_forma=pravni_forma or None,
        pravni_forma_kod=pravni_forma_kod,
        datum_vzniku=data.get("datumVzniku"),
        cz_nace=cz_nace,
        cz_nace_popis=cz_nace_popis,
        platce_dph=None,  # Needs separate DPH registry check
        pocet_zamestnancu=data.get("pocetZamestnancu"),
        raw_response=data,
    )
