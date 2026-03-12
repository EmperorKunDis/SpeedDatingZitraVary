"""Pydantic models for all pipeline data transfer between phases."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# === Enums ===

class ScanStatus(str, Enum):
    PENDING = "pending"
    OCR = "ocr"
    ENRICHMENT = "enrichment"
    ANALYSIS = "analysis"
    PROGNOSIS = "prognosis"
    BRANDING = "branding"
    GENERATING = "generating"
    DONE = "done"
    ERROR = "error"


class AutomationPotential(int, Enum):
    """1 = low, 5 = high automation potential."""
    VERY_LOW = 1
    LOW = 2
    MEDIUM = 3
    HIGH = 4
    VERY_HIGH = 5


# === Phase 1: OCR ===

class BusinessCardData(BaseModel):
    """Extracted data from business card photo."""
    jmeno: str | None = None
    prijmeni: str | None = None
    firma: str | None = None
    pozice: str | None = None
    ico: str | None = None
    dic: str | None = None
    web: str | None = None
    email: str | None = None
    telefon: str | None = None
    adresa: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


# === Phase 2: Enrichment ===

class AresData(BaseModel):
    """Data from ARES registry."""
    ico: str
    obchodni_jmeno: str
    sidlo: str | None = None
    pravni_forma: str | None = None
    pravni_forma_kod: str | None = None
    datum_vzniku: str | None = None
    cz_nace: list[str] = Field(default_factory=list)
    cz_nace_popis: list[str] = Field(default_factory=list)
    platce_dph: bool | None = None
    pocet_zamestnancu: str | None = None  # ARES returns category, not exact number
    raw_response: dict[str, Any] = Field(default_factory=dict)


class FinancialStatement(BaseModel):
    """Single year financial statement from účetní závěrka."""
    rok: int
    trzby_vyrobky_sluzby: float | None = None  # I. Tržby z prodeje výrobků a služeb
    trzby_zbozi: float | None = None  # II. Tržby za prodej zboží
    vykonova_spotreba: float | None = None  # A.2. Výkonová spotřeba
    osobni_naklady: float | None = None  # D. Osobní náklady
    mzdove_naklady: float | None = None  # D.1. Mzdové náklady
    odpisy: float | None = None  # E. Úpravy hodnot v provozní oblasti (odpisy)
    provozni_vysledek: float | None = None  # * Provozní výsledek hospodaření
    financni_vysledek: float | None = None  # * Finanční výsledek hospodaření
    vysledek_pred_zdanenim: float | None = None  # ** VH před zdaněním
    vysledek_po_zdaneni: float | None = None  # ** VH po zdanění
    aktiva_celkem: float | None = None  # AKTIVA CELKEM
    vlastni_kapital: float | None = None  # A. Vlastní kapitál
    cizi_zdroje: float | None = None  # B+C. Cizí zdroje
    dokument_id: str | None = None  # Justice.cz document reference

    @property
    def trzby_celkem(self) -> float | None:
        """Celkové tržby (výrobky+služby + zboží)."""
        parts = [self.trzby_vyrobky_sluzby, self.trzby_zbozi]
        available = [p for p in parts if p is not None]
        return sum(available) if available else None

    @property
    def ebitda(self) -> float | None:
        """EBITDA = provozní výsledek + odpisy."""
        if self.provozni_vysledek is not None and self.odpisy is not None:
            return self.provozni_vysledek + abs(self.odpisy)
        return self.provozni_vysledek


class FinancialData(BaseModel):
    """Financial data from Justice.cz účetní závěrky."""
    available: bool = False
    years: list[int] = Field(default_factory=list)
    trzby: dict[int, float] = Field(default_factory=dict)  # year -> CZK
    provozni_naklady: dict[int, float] = Field(default_factory=dict)
    personalni_naklady: dict[int, float] = Field(default_factory=dict)
    ebitda: dict[int, float] = Field(default_factory=dict)
    is_estimated: bool = False  # True if using industry averages
    statements: list[FinancialStatement] = Field(default_factory=list)
    source_url: str | None = None  # Justice.cz URL for reference


class WebScrapingData(BaseModel):
    """Extracted data from client website."""
    url: str | None = None
    reachable: bool = False
    title: str | None = None
    description: str | None = None
    services: list[str] = Field(default_factory=list)
    products: list[str] = Field(default_factory=list)
    social_links: dict[str, str] = Field(default_factory=dict)
    raw_text: str | None = None  # Truncated main content for AI analysis


class EnrichmentResult(BaseModel):
    """Combined enrichment data from all sources."""
    ares: AresData
    financial: FinancialData
    web: WebScrapingData


# === Phase 3: Analysis ===

class ProcessAnalysis(BaseModel):
    """Single business process analysis."""
    nazev: str  # Process name in Czech
    popis: str  # Brief description
    automation_potential: AutomationPotential
    ai_reseni: str  # Recommended AI solution
    casova_uspora_hod_mesic: float  # Estimated hours saved per month
    financni_uspora_rok_czk: float  # Estimated CZK saved per year
    priorita: str  # "quick_win" | "strategic" | "long_term"
    implementacni_narocnost: str  # "nizka" | "stredni" | "vysoka"


class IndustryAnalysis(BaseModel):
    """Complete industry analysis result."""
    obor_nazev: str  # Industry name
    cz_nace: list[str]
    velikost_firmy: str  # "mikro" | "mala" | "stredni" | "velka"
    procesy: list[ProcessAnalysis]
    celkova_casova_uspora_hod_rok: float
    celkova_financni_uspora_rok_czk: float
    top_3_quick_wins: list[str]  # Names of top 3 quick win processes
    ai_readiness_score: float = Field(ge=0.0, le=10.0)  # 0-10


# === Phase 4: Prognosis ===

class YearlyProjection(BaseModel):
    """Single year financial projection."""
    rok: int
    trzby: float
    naklady: float
    personalni_naklady: float
    zisk: float
    ai_investice: float = 0.0  # Only in "with AI" trajectory
    ai_uspory: float = 0.0     # Only in "with AI" trajectory
    kumulativni_efekt: float = 0.0


class PrognosisResult(BaseModel):
    """Dual trajectory prognosis."""
    bez_ai: list[YearlyProjection]  # 5 years without AI
    s_ai: list[YearlyProjection]    # 5 years with AI
    roi_mesice: float               # Months to ROI
    celkova_uspora_5let: float      # Total 5-year savings
    celkova_investice: float        # Total investment needed
    predpoklady: list[str]          # List of assumptions (Czech)


# === Phase 5: Branding ===

class ColorPalette(BaseModel):
    """Client color palette."""
    primary: str = "#1A1F3D"      # Hex color
    secondary: str = "#6C5CE7"
    accent: str = "#00CEC9"
    text_dark: str = "#2D3436"
    text_light: str = "#FFFFFF"
    background: str = "#F8F9FA"
    is_default: bool = True  # True if using Praut defaults


class BrandingResult(BaseModel):
    """Visual identity for presentation."""
    colors: ColorPalette
    logo_path: str | None = None  # Path to downloaded logo
    font_primary: str = "Calibri"
    font_secondary: str = "Calibri Light"
    firma_nazev: str  # For display in presentation


# === Phase 6: Output ===

class PresentationResult(BaseModel):
    """Generated presentation info."""
    pptx_path: str
    pdf_path: str | None = None
    slide_count: int
    generated_at: datetime


# === Master Session ===

class ScanSession(BaseModel):
    """Complete scan session tracking all phases."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    status: ScanStatus = ScanStatus.PENDING

    # Input
    image_path: str | None = None
    manual_ico: str | None = None

    # Phase results
    ocr_result: BusinessCardData | None = None
    enrichment_result: EnrichmentResult | None = None
    analysis_result: IndustryAnalysis | None = None
    prognosis_result: PrognosisResult | None = None
    branding_result: BrandingResult | None = None
    presentation_result: PresentationResult | None = None

    # Error tracking
    error_message: str | None = None
    error_phase: str | None = None

    @property
    def ico(self) -> str | None:
        """Get IČO from OCR result or manual input."""
        if self.manual_ico:
            return self.manual_ico
        if self.ocr_result and self.ocr_result.ico:
            return self.ocr_result.ico
        return None

    @property
    def firma_nazev(self) -> str:
        """Get company name from best available source."""
        if self.enrichment_result:
            return self.enrichment_result.ares.obchodni_jmeno
        if self.ocr_result and self.ocr_result.firma:
            return self.ocr_result.firma
        return "Neznámá firma"


# === API Request/Response ===

class ScanRequest(BaseModel):
    """API request to start a scan."""
    ico: str | None = None  # Manual IČO input (alternative to image)
    # Image is uploaded as multipart form data


class ScanResponse(BaseModel):
    """API response for scan status."""
    session_id: str
    status: ScanStatus
    firma: str | None = None
    progress_percent: int = 0
    presentation_url: str | None = None
    error: str | None = None
