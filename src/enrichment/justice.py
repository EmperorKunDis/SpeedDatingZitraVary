"""Phase 2b: Justice.cz Sbírka listin — financial data scraper.

Scrapes účetní závěrky (financial statements) from the Czech Justice.cz
public registry. Extracts key financial metrics from Výkaz zisku a ztráty
(P&L) and Rozvaha (Balance sheet) PDF documents.

Flow:
1. Search or.justice.cz by IČO → find subjektId
2. Fetch Sbírka listin page → list documents
3. Filter for účetní závěrka type documents
4. Download PDF documents
5. Parse financial data using pdfplumber
"""

from __future__ import annotations

import asyncio
import re
import tempfile
from pathlib import Path
from typing import Any

import httpx
import pdfplumber
import structlog
from bs4 import BeautifulSoup, Tag

from src.config import settings
from src.models.schemas import FinancialData, FinancialStatement

logger = structlog.get_logger()


class JusticeScraperError(Exception):
    """Raised when Justice.cz scraping fails."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def fetch_financial_data(ico: str) -> FinancialData:
    """Fetch financial data from Justice.cz Sbírka listin.

    Args:
        ico: Czech company IČO (8 digits).

    Returns:
        FinancialData with extracted financials, or empty with is_estimated=True.
    """
    logger.info("justice_fetch_start", ico=ico)

    try:
        subjekt_id = await _find_subjekt_id(ico)
        if not subjekt_id:
            logger.warning("justice_subjekt_not_found", ico=ico)
            return FinancialData(available=False, is_estimated=True)

        documents = await _fetch_sbírka_listin(subjekt_id)
        ucetni_docs = _filter_ucetni_zaverky(documents)

        if not ucetni_docs:
            logger.warning("justice_no_ucetni_zaverky", ico=ico)
            return FinancialData(
                available=False,
                is_estimated=True,
                source_url=f"{settings.justice_base_url}/vypis-sl-firma?subjektId={subjekt_id}",
            )

        # Download and parse up to N most recent documents
        ucetni_docs = ucetni_docs[: settings.justice_max_documents]
        statements: list[FinancialStatement] = []

        for doc in ucetni_docs:
            try:
                statement = await _download_and_parse(doc)
                if statement:
                    statements.append(statement)
            except (httpx.HTTPError, JusticeScraperError, OSError) as exc:
                logger.warning(
                    "justice_doc_parse_failed",
                    doc_id=doc.get("id"),
                    error=str(exc),
                )
            await asyncio.sleep(settings.justice_request_delay)

        if not statements:
            logger.warning("justice_no_parseable_statements", ico=ico)
            return FinancialData(
                available=False,
                is_estimated=True,
                source_url=f"{settings.justice_base_url}/vypis-sl-firma?subjektId={subjekt_id}",
            )

        return _build_financial_data(statements, subjekt_id)

    except httpx.HTTPError as exc:
        logger.error("justice_http_error", ico=ico, error=str(exc))
        return FinancialData(available=False, is_estimated=True)
    except JusticeScraperError as exc:
        logger.error("justice_scraper_error", ico=ico, error=str(exc))
        return FinancialData(available=False, is_estimated=True)


# ---------------------------------------------------------------------------
# Step 1: Find subjektId by IČO
# ---------------------------------------------------------------------------


async def _find_subjekt_id(ico: str) -> str | None:
    """Search or.justice.cz for a company by IČO and return subjektId.

    The search page at /rejstrik-$firma returns HTML with result rows.
    Each row links to a company detail page containing the subjektId.
    """
    url = f"{settings.justice_base_url}/rejstrik-$firma"
    params = {
        "jenPlatne": "PLATNE",
        "ico": ico,
        "polession": "0",
    }

    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (compatible; PrautScanner/1.0)"},
    ) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()

    await asyncio.sleep(settings.justice_request_delay)

    soup = BeautifulSoup(response.text, "lxml")

    # The search results contain links with subjektId parameter
    # Pattern: /ias/ui/rejstrik-firma.vysledky?subjektId=XXXXX
    # or: /ias/ui/vypis-sl-firma?subjektId=XXXXX
    for link in soup.find_all("a", href=True):
        href = str(link["href"])
        match = re.search(r"subjektId=(\d+)", href)
        if match:
            subjekt_id = match.group(1)
            logger.info("justice_found_subjekt", ico=ico, subjekt_id=subjekt_id)
            return subjekt_id

    # Alternative: look for direct detail page redirect
    # Some IČO searches redirect directly to the company page
    current_url = str(response.url)
    match = re.search(r"subjektId=(\d+)", current_url)
    if match:
        return match.group(1)

    return None


# ---------------------------------------------------------------------------
# Step 2: Fetch Sbírka listin (document collection)
# ---------------------------------------------------------------------------


async def _fetch_sbírka_listin(subjekt_id: str) -> list[dict[str, Any]]:
    """Fetch the list of documents from Sbírka listin.

    Returns a list of document dicts with keys: id, typ, popis, datum, rok, url.
    """
    url = f"{settings.justice_base_url}/vypis-sl-firma?subjektId={subjekt_id}"

    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (compatible; PrautScanner/1.0)"},
    ) as client:
        response = await client.get(url)
        response.raise_for_status()

    await asyncio.sleep(settings.justice_request_delay)

    soup = BeautifulSoup(response.text, "lxml")
    documents: list[dict[str, Any]] = []

    # The Sbírka listin page lists documents in a table or structured divs.
    # Each document row contains: type, description, date, and a link to the PDF.
    # Look for document listing sections
    rows = soup.select("table.result-details tr, div.document-row, tr.aunp-content")

    if not rows:
        # Try alternative selectors for the document list
        rows = soup.find_all("tr")

    for row in rows:
        doc = _parse_document_row(row)
        if doc:
            documents.append(doc)

    # Also look for links directly to PDF documents in the page
    if not documents:
        documents = _extract_documents_from_links(soup)

    logger.info(
        "justice_documents_found",
        subjekt_id=subjekt_id,
        total=len(documents),
    )

    return documents


def _parse_document_row(row: Tag) -> dict[str, Any] | None:
    """Parse a single document row from the Sbírka listin table."""
    cells = row.find_all(["td", "div"])
    if len(cells) < 2:
        return None

    text = row.get_text(separator=" ", strip=True).lower()

    # Look for links to document detail/download
    doc_link = None
    doc_id = None
    for link in row.find_all("a", href=True):
        href = str(link["href"])
        # Document detail: /ias/ui/vypis-sl-detail?dokument=XXXXX
        match = re.search(r"dokument=(\w+)", href)
        if match:
            doc_id = match.group(1)
            if href.startswith("http"):
                doc_link = href
            else:
                doc_link = f"https://or.justice.cz{href}"
            break

    if not doc_id:
        return None

    # Extract year from text (look for 4-digit year)
    year_match = re.search(r"20[0-2]\d", text)
    rok = int(year_match.group()) if year_match else None

    # Determine document type
    typ = "unknown"
    if any(kw in text for kw in ["účetní závěrka", "ucetni zaverka", "účetní záv"]):
        typ = "ucetni_zaverka"
    elif "výroční zpráva" in text or "vyrocni zprava" in text:
        typ = "vyrocni_zprava"
    elif "rozvaha" in text:
        typ = "rozvaha"
    elif "zahajovací" in text:
        typ = "zahajovaci_rozvaha"

    return {
        "id": doc_id,
        "typ": typ,
        "popis": row.get_text(separator=" ", strip=True)[:200],
        "rok": rok,
        "url": doc_link,
    }


def _extract_documents_from_links(soup: BeautifulSoup) -> list[dict[str, Any]]:
    """Fallback: extract document info directly from page links."""
    documents: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for link in soup.find_all("a", href=True):
        href = str(link["href"])
        match = re.search(r"dokument=(\w+)", href)
        if not match:
            continue

        doc_id = match.group(1)
        if doc_id in seen_ids:
            continue
        seen_ids.add(doc_id)

        text = link.get_text(strip=True).lower()
        # Get surrounding context
        parent_text = ""
        if link.parent:
            parent_text = link.parent.get_text(separator=" ", strip=True).lower()

        full_text = f"{text} {parent_text}"

        typ = "unknown"
        if any(kw in full_text for kw in ["účetní závěrka", "ucetni", "závěrka"]):
            typ = "ucetni_zaverka"
        elif "výroční" in full_text:
            typ = "vyrocni_zprava"

        year_match = re.search(r"20[0-2]\d", full_text)
        rok = int(year_match.group()) if year_match else None

        if href.startswith("http"):
            doc_url = href
        else:
            doc_url = f"https://or.justice.cz{href}"

        documents.append({
            "id": doc_id,
            "typ": typ,
            "popis": full_text[:200],
            "rok": rok,
            "url": doc_url,
        })

    return documents


# ---------------------------------------------------------------------------
# Step 3: Filter for účetní závěrky
# ---------------------------------------------------------------------------


def _filter_ucetni_zaverky(
    documents: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Filter and sort documents to get účetní závěrky, most recent first."""
    # Prefer explicit účetní závěrka type, but also accept unknown with year
    zaverky = [d for d in documents if d["typ"] == "ucetni_zaverka"]

    # Sort by year descending (most recent first), None years last
    zaverky.sort(key=lambda d: d.get("rok") or 0, reverse=True)

    return zaverky


# ---------------------------------------------------------------------------
# Step 4: Download and parse PDF
# ---------------------------------------------------------------------------


async def _download_and_parse(
    doc: dict[str, Any],
) -> FinancialStatement | None:
    """Download a document PDF and extract financial data."""
    doc_url = doc.get("url")
    if not doc_url:
        return None

    logger.info("justice_download_pdf", doc_id=doc.get("id"), rok=doc.get("rok"))

    # First fetch the document detail page to find the actual PDF link
    pdf_url = await _resolve_pdf_url(doc_url)
    if not pdf_url:
        logger.warning("justice_no_pdf_url", doc_id=doc.get("id"))
        return None

    # Download PDF to temp file
    async with httpx.AsyncClient(
        timeout=settings.justice_pdf_timeout,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (compatible; PrautScanner/1.0)"},
    ) as client:
        response = await client.get(pdf_url)
        response.raise_for_status()

        if "pdf" not in response.headers.get("content-type", "").lower():
            # Might be an HTML page, not a PDF
            logger.warning(
                "justice_not_pdf",
                content_type=response.headers.get("content-type"),
            )
            return None

    # Write to temp file and parse
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=True) as tmp:
        tmp.write(response.content)
        tmp.flush()
        statement = _parse_pdf(Path(tmp.name), doc)

    return statement


async def _resolve_pdf_url(detail_url: str) -> str | None:
    """Resolve the actual PDF download URL from a document detail page.

    The detail page at /vypis-sl-detail?dokument=XXX contains a link
    to the actual PDF file, or sometimes embeds it directly.
    """
    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (compatible; PrautScanner/1.0)"},
    ) as client:
        response = await client.get(detail_url)
        response.raise_for_status()

    # Check if the response itself is a PDF
    if "pdf" in response.headers.get("content-type", "").lower():
        return detail_url

    soup = BeautifulSoup(response.text, "lxml")

    # Look for PDF download links on the detail page
    for link in soup.find_all("a", href=True):
        href = str(link["href"])
        link_text = link.get_text(strip=True).lower()

        # Look for download/PDF links
        if any(kw in href.lower() for kw in [".pdf", "priloha", "soubor"]):
            if href.startswith("http"):
                return href
            return f"https://or.justice.cz{href}"

        if any(kw in link_text for kw in ["stáhnout", "pdf", "zobrazit", "soubor"]):
            if href.startswith("http"):
                return href
            return f"https://or.justice.cz{href}"

    # Look for embedded PDF (iframe or object)
    for tag_name in ("iframe", "object", "embed"):
        tag = soup.find(tag_name, src=True)
        if tag:
            src = str(tag["src"])
            if src.startswith("http"):
                return src
            return f"https://or.justice.cz{src}"

    return None


# ---------------------------------------------------------------------------
# Step 5: Parse PDF — extract financial figures
# ---------------------------------------------------------------------------


def _parse_pdf(
    pdf_path: Path, doc: dict[str, Any]
) -> FinancialStatement | None:
    """Parse an účetní závěrka PDF and extract key financial metrics.

    Czech financial statements follow standardized formats:
    - Výkaz zisku a ztráty (P&L / Income statement)
    - Rozvaha (Balance sheet)

    We extract text and use pattern matching on the standardized line items.
    """
    try:
        with pdfplumber.open(pdf_path) as pdf:
            full_text = ""
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    full_text += page_text + "\n"
    except Exception as exc:
        logger.warning("justice_pdf_open_failed", error=str(exc))
        return None

    if not full_text.strip():
        logger.warning("justice_pdf_empty", doc_id=doc.get("id"))
        return None

    rok = doc.get("rok") or _extract_year_from_text(full_text)
    if not rok:
        logger.warning("justice_no_year", doc_id=doc.get("id"))
        return None

    # Parse P&L (Výkaz zisku a ztráty)
    vzz = _parse_vykaz_zisku_a_ztraty(full_text)

    # Parse Balance sheet (Rozvaha)
    rozvaha = _parse_rozvaha(full_text)

    # Need at least some data to be useful
    if not vzz and not rozvaha:
        logger.warning("justice_no_financial_data", doc_id=doc.get("id"))
        return None

    statement = FinancialStatement(
        rok=rok,
        trzby_vyrobky_sluzby=vzz.get("trzby_vyrobky_sluzby"),
        trzby_zbozi=vzz.get("trzby_zbozi"),
        vykonova_spotreba=vzz.get("vykonova_spotreba"),
        osobni_naklady=vzz.get("osobni_naklady"),
        mzdove_naklady=vzz.get("mzdove_naklady"),
        odpisy=vzz.get("odpisy"),
        provozni_vysledek=vzz.get("provozni_vysledek"),
        financni_vysledek=vzz.get("financni_vysledek"),
        vysledek_pred_zdanenim=vzz.get("vysledek_pred_zdanenim"),
        vysledek_po_zdaneni=vzz.get("vysledek_po_zdaneni"),
        aktiva_celkem=rozvaha.get("aktiva_celkem"),
        vlastni_kapital=rozvaha.get("vlastni_kapital"),
        cizi_zdroje=rozvaha.get("cizi_zdroje"),
        dokument_id=doc.get("id"),
    )

    logger.info(
        "justice_statement_parsed",
        rok=rok,
        trzby=statement.trzby_celkem,
        provozni_vysledek=statement.provozni_vysledek,
    )

    return statement


def _extract_year_from_text(text: str) -> int | None:
    """Extract the accounting year from PDF text."""
    # Look for patterns like "za rok 2023", "období 2023", "rok: 2023"
    patterns = [
        r"za\s+(?:účetní\s+)?(?:období|rok)\s+(\d{4})",
        r"účetní\s+období[:\s]+\d{1,2}\.\s*\d{1,2}\.\s*(\d{4})",
        r"(?:31|30)\.\s*(?:12|06)\.\s*(20[0-2]\d)",
        r"rok[:\s]+(\d{4})",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            year = int(match.group(1))
            if 2000 <= year <= 2030:
                return year
    return None


def _parse_vykaz_zisku_a_ztraty(text: str) -> dict[str, float]:
    """Extract values from Výkaz zisku a ztráty (P&L statement).

    Czech P&L uses standardized line labels. We search for these patterns
    and extract the associated numeric values (in thousands CZK).
    """
    results: dict[str, float] = {}

    # Define patterns: (field_name, regex_pattern)
    # Numbers can be negative (in parentheses or with minus sign)
    patterns: list[tuple[str, str]] = [
        (
            "trzby_vyrobky_sluzby",
            r"I\.\s*Tržby z prodeje výrobků a služeb\s+([-\d\s()]+)",
        ),
        (
            "trzby_zbozi",
            r"II\.\s*Tržby za prodej zboží\s+([-\d\s()]+)",
        ),
        (
            "vykonova_spotreba",
            r"A\.\s*2\.\s*Výkonová spotřeba\s+([-\d\s()]+)",
        ),
        (
            "osobni_naklady",
            r"D\.\s*Osobní náklady\s+([-\d\s()]+)",
        ),
        (
            "mzdove_naklady",
            r"D\.\s*1\.\s*Mzdové náklady\s+([-\d\s()]+)",
        ),
        (
            "odpisy",
            r"E\.\s*Úpravy hodnot v provozní oblasti\s+([-\d\s()]+)",
        ),
        (
            "provozni_vysledek",
            r"\*\s*Provozní výsledek hospodaření\s+([-\d\s()]+)",
        ),
        (
            "financni_vysledek",
            r"\*\s*Finanční výsledek hospodaření\s+([-\d\s()]+)",
        ),
        (
            "vysledek_pred_zdanenim",
            r"\*{2}\s*Výsledek hospodaření před zdaněním\s+([-\d\s()]+)",
        ),
        (
            "vysledek_po_zdaneni",
            r"\*{2}\s*Výsledek hospodaření po zdanění\s+([-\d\s()]+)",
        ),
    ]

    for field_name, pattern in patterns:
        value = _extract_number(text, pattern)
        if value is not None:
            results[field_name] = value

    # If strict patterns didn't work, try looser matching
    if not results:
        results = _parse_vzz_loose(text)

    return results


def _parse_vzz_loose(text: str) -> dict[str, float]:
    """Looser P&L parsing for non-standard PDF layouts."""
    results: dict[str, float] = {}

    loose_patterns: list[tuple[str, str]] = [
        ("trzby_vyrobky_sluzby", r"[Tt]ržby\s+z\s+prodeje\s+výrobků"),
        ("trzby_zbozi", r"[Tt]ržby\s+za\s+prodej\s+zboží"),
        ("osobni_naklady", r"[Oo]sobní\s+náklady"),
        ("mzdove_naklady", r"[Mm]zdové\s+náklady"),
        ("provozni_vysledek", r"[Pp]rovozní\s+výsledek\s+hospodaření"),
        ("vysledek_pred_zdanenim", r"[Vv]ýsledek\s+hospodaření\s+před\s+zdaněním"),
        ("vysledek_po_zdaneni", r"[Vv]ýsledek\s+hospodaření\s+po\s+zdanění"),
    ]

    for field_name, pattern in loose_patterns:
        match = re.search(pattern, text)
        if match:
            # Extract numbers following the match
            remaining = text[match.end() : match.end() + 100]
            value = _extract_first_number(remaining)
            if value is not None:
                results[field_name] = value

    return results


def _parse_rozvaha(text: str) -> dict[str, float]:
    """Extract values from Rozvaha (Balance sheet)."""
    results: dict[str, float] = {}

    patterns: list[tuple[str, str]] = [
        ("aktiva_celkem", r"AKTIVA\s+CELKEM\s+([-\d\s()]+)"),
        ("vlastni_kapital", r"A\.\s*Vlastní kapitál\s+([-\d\s()]+)"),
        ("cizi_zdroje", r"(?:B\.\s*\+?\s*C\.\s*)?Cizí\s+zdroje\s+([-\d\s()]+)"),
    ]

    for field_name, pattern in patterns:
        value = _extract_number(text, pattern)
        if value is not None:
            results[field_name] = value

    # Looser fallback
    if not results:
        loose_patterns: list[tuple[str, str]] = [
            ("aktiva_celkem", r"[Aa]ktiva\s+celkem"),
            ("vlastni_kapital", r"[Vv]lastní\s+kapitál"),
        ]
        for field_name, pattern in loose_patterns:
            match = re.search(pattern, text)
            if match:
                remaining = text[match.end() : match.end() + 100]
                value = _extract_first_number(remaining)
                if value is not None:
                    results[field_name] = value

    return results


# ---------------------------------------------------------------------------
# Number extraction helpers
# ---------------------------------------------------------------------------


def _extract_number(text: str, pattern: str) -> float | None:
    """Extract a numeric value following a regex pattern.

    Handles Czech number formatting: spaces as thousands separators,
    comma as decimal separator, parentheses for negative numbers.
    """
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None

    raw = match.group(1).strip()
    return _parse_czech_number(raw)


def _extract_first_number(text: str) -> float | None:
    """Extract the first numeric value from a text fragment."""
    # Match numbers with optional negative sign, spaces, and Czech formatting
    # Require at least one digit (\d) to avoid matching whitespace-only
    match = re.search(
        r"(-\s*\d[\d\s]*(?:,\d+)?|\d[\d\s]*(?:,\d+)?|\(\d[\d\s]*(?:,\d+)?\))", text
    )
    if not match:
        return None
    return _parse_czech_number(match.group(1))


def _parse_czech_number(raw: str) -> float | None:
    """Parse a Czech-formatted number string into a float.

    Handles:
    - Space as thousands separator: "1 234 567" -> 1234567
    - Comma as decimal separator: "1 234,56" -> 1234.56
    - Parentheses for negative: "(1 234)" -> -1234
    - Dash for zero: "-" -> 0 (common in Czech statements)

    Values are typically in thousands CZK (tis. Kč), so we multiply by 1000.
    """
    raw = raw.strip()
    if not raw or raw == "-":
        return None

    negative = False
    if raw.startswith("(") and raw.endswith(")"):
        negative = True
        raw = raw[1:-1]

    if raw.startswith("-"):
        negative = True
        raw = raw[1:]

    # Remove spaces (thousands separator)
    raw = raw.replace(" ", "").replace("\u00a0", "")

    # Replace comma with dot for decimal
    raw = raw.replace(",", ".")

    # Remove any remaining non-numeric chars except dot and minus
    raw = re.sub(r"[^\d.]", "", raw)

    if not raw:
        return None

    try:
        value = float(raw)
        # Czech financial statements typically report in thousands CZK
        value *= 1000
        return -value if negative else value
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Build final result
# ---------------------------------------------------------------------------


def _build_financial_data(
    statements: list[FinancialStatement], subjekt_id: str
) -> FinancialData:
    """Build FinancialData from parsed statements."""
    # Sort by year
    statements.sort(key=lambda s: s.rok)

    years = [s.rok for s in statements]
    trzby: dict[int, float] = {}
    provozni_naklady: dict[int, float] = {}
    personalni_naklady: dict[int, float] = {}
    ebitda: dict[int, float] = {}

    for s in statements:
        if s.trzby_celkem is not None:
            trzby[s.rok] = s.trzby_celkem

        # Provozní náklady = výkonová spotřeba + osobní náklady + odpisy
        costs: list[float] = []
        if s.vykonova_spotreba is not None:
            costs.append(abs(s.vykonova_spotreba))
        if s.osobni_naklady is not None:
            costs.append(abs(s.osobni_naklady))
        if s.odpisy is not None:
            costs.append(abs(s.odpisy))
        if costs:
            provozni_naklady[s.rok] = sum(costs)

        if s.osobni_naklady is not None:
            personalni_naklady[s.rok] = abs(s.osobni_naklady)

        if s.ebitda is not None:
            ebitda[s.rok] = s.ebitda

    return FinancialData(
        available=True,
        years=years,
        trzby=trzby,
        provozni_naklady=provozni_naklady,
        personalni_naklady=personalni_naklady,
        ebitda=ebitda,
        is_estimated=False,
        statements=statements,
        source_url=f"{settings.justice_base_url}/vypis-sl-firma?subjektId={subjekt_id}",
    )
