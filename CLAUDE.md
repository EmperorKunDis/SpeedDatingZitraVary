# PRAUT AI SCANNER

## Project Overview

Automated system that generates personalized AI integration presentations for businesses based on a single input — a photo of a business card. The pipeline: OCR → Data Enrichment → Industry Analysis → Prognosis → Branding → PPTX Generation.

**Owner:** Praut s.r.o. (IČO: 22545107), Martin — CEO  
**Stack:** Python 3.12, FastAPI, Celery, Redis, PostgreSQL, python-pptx  
**Language:** Czech (all UI, outputs, comments in Czech where user-facing; code in English)

## Architecture

```
[Business Card Photo]
        │
        ▼
┌─── Phase 1: OCR ──────────────┐
│ Claude Vision API              │
│ → JSON: name, company, ICO... │
└───────────┬────────────────────┘
            ▼
┌─── Phase 2: Enrichment ───────┐
│ ARES API (free, no auth)       │
│ Justice.cz (financial data)    │
│ Web scraping (content, colors) │
└───────────┬────────────────────┘
            ▼
┌─── Phase 3: Analysis ─────────┐
│ Claude API (Sonnet)            │
│ → Industry profile, processes  │
│ → Automation potential scores  │
└───────────┬────────────────────┘
            ▼
┌─── Phase 4: Prognosis ────────┐
│ Computation module             │
│ → 5yr projection WITHOUT AI   │
│ → 5yr projection WITH AI      │
└───────────┬────────────────────┘
            ▼
┌─── Phase 5: Branding ─────────┐
│ Color extraction from web      │
│ Logo detection                 │
│ → Client visual identity       │
└───────────┬────────────────────┘
            ▼
┌─── Phase 6: PPTX Generator ───┐
│ python-pptx                    │
│ → 15-20 slide presentation     │
└────────────────────────────────┘
```

## Directory Structure

```
praut-ai-scanner/
├── CLAUDE.md                    # This file
├── pyproject.toml               # Project config & dependencies
├── .env.example                 # Environment variables template
├── src/
│   ├── __init__.py
│   ├── main.py                  # FastAPI app entry point
│   ├── pipeline.py              # Orchestrator — runs all phases
│   ├── ocr/
│   │   ├── __init__.py
│   │   └── extractor.py         # Phase 1: Business card OCR via Claude Vision
│   ├── enrichment/
│   │   ├── __init__.py
│   │   ├── ares.py              # Phase 2a: ARES API client
│   │   ├── justice.py           # Phase 2b: Justice.cz financial data scraper
│   │   └── web_scraper.py       # Phase 2c: Client website scraping
│   ├── analysis/
│   │   ├── __init__.py
│   │   └── industry.py          # Phase 3: AI industry analysis via Claude
│   ├── prognosis/
│   │   ├── __init__.py
│   │   └── projections.py       # Phase 4: Financial projections calculator
│   ├── branding/
│   │   ├── __init__.py
│   │   └── identity.py          # Phase 5: Visual identity extraction
│   ├── generator/
│   │   ├── __init__.py
│   │   └── presentation.py      # Phase 6: PPTX generation
│   ├── models/
│   │   ├── __init__.py
│   │   └── schemas.py           # Pydantic models for all data
│   └── utils/
│       ├── __init__.py
│       ├── claude_client.py     # Anthropic API wrapper
│       └── ico_validator.py     # Czech IČO validation (modular checksum)
├── templates/
│   └── base_presentation.pptx   # Master PPTX template (if needed)
├── tests/
│   ├── __init__.py
│   ├── test_ocr.py
│   ├── test_ares.py
│   ├── test_analysis.py
│   ├── test_projections.py
│   └── test_pipeline.py
└── docs/
    └── PRAUT_AI_SCANNER_Specifikace_v1.0.md
```

## Tech Decisions & Constraints

### MUST use
- **Python 3.12+** — entire backend
- **FastAPI** — API framework
- **PostgreSQL** — database (NEVER SQLite in production)
- **Celery + Redis** — async task queue
- **python-pptx** — PPTX generation
- **httpx** — async HTTP client (for ARES, scraping)
- **Pydantic v2** — data validation and schemas
- **Anthropic SDK** — Claude API calls

### NEVER use
- Supabase, Firebase — banned from Praut stack
- SQLite in production
- Yarn — use npm only
- Synchronous requests library — use httpx async

### API Endpoints
- **ARES REST API:** `https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/{ICO}`
  - Free, no auth, returns JSON
  - Rate limit: be respectful, add 1s delay between requests
- **Anthropic API:** Use `claude-sonnet-4-20250514` for Vision OCR and analysis
- **Justice.cz:** Web scraping, no official API — be gentle with requests

## Coding Standards

### Python Style
- Type hints on ALL functions (parameters + return types)
- Docstrings in Czech for user-facing, English for internal
- Use `async/await` everywhere possible
- Pydantic models for ALL data transfer between phases
- Never bare `except:` — always catch specific exceptions
- Logging via `structlog` with context

### Error Handling
- Each phase must handle failures gracefully
- If ARES data is incomplete → use industry averages, mark as estimated
- If OCR fails → return structured error with confidence scores
- If website is unreachable → skip branding phase, use Praut defaults
- Never crash the pipeline — degrade gracefully

### Testing
- pytest for all tests
- Each phase independently testable with mock data
- Integration test with real ARES API call (IČO: 22545107 = Praut s.r.o.)
- Test fixtures in `tests/fixtures/` with sample ARES responses

## Key Implementation Details

### IČO Validation (Czech specific)
```python
def validate_ico(ico: str) -> bool:
    """Validate Czech IČO using weighted checksum (modulo 11)."""
    if len(ico) != 8 or not ico.isdigit():
        return False
    weights = [8, 7, 6, 5, 4, 3, 2]
    checksum = sum(int(ico[i]) * weights[i] for i in range(7))
    remainder = checksum % 11
    expected = 0 if remainder <= 1 else 11 - remainder
    return int(ico[7]) == expected
```

### ARES API Response Structure (key fields)
```json
{
  "ico": "22545107",
  "obchodniJmeno": "Praut s.r.o.",
  "sidlo": { "textovaAdresa": "..." },
  "pravniForma": "112",
  "datumVzniku": "2024-01-15",
  "czNace": ["62010"],
  "seznamRegistraci": { ... },
  "financniUdaje": { ... }
}
```

### Prognosis Calculation Logic
- **Without AI trajectory:** compound personnel cost growth 5-7% YoY, flat revenue growth from industry avg, increasing operational inefficiency factor
- **With AI trajectory:** initial investment in month 0, savings ramp-up months 3-12 (linear), full savings from month 13, new revenue streams from month 6
- All projections use CONSERVATIVE estimates (lower quartile)
- Every number must cite its source

### Presentation Structure (15-20 slides)
1. Title (client + Praut dual branding)
2. Company verification (ARES data)
3. Industry in numbers
4. The world is changing (AI adoption data)
5-7. AI opportunities in [industry] (3 slides)
8. Current state assessment
9. Projection WITHOUT AI (5yr graph)
10. Projection WITH AI (5yr graph)
11. Direct comparison ("scissors" effect)
12-14. Specific recommendations (3 priority projects with ROI)
15. Implementation roadmap (12 months)
16. Investment vs. returns table
17. Why Praut
18. Next step (CTA)

### Color/Branding Extraction
- Extract dominant colors from client website CSS and images
- Use `colorthief` for image-based extraction
- Fallback: Praut purple (#6C5CE7) + navy (#1A1F3D)
- Always dual-brand: client colors for headers, Praut for CTA elements

## Development Workflow

1. Start with Phase 1 (OCR) — get it working end-to-end with a test image
2. Phase 2 (ARES) — test with real IČO: 22545107
3. Phase 3 (Analysis) — test with Praut's own CZ-NACE data
4. Phase 4 (Prognosis) — validate math with spreadsheet cross-check
5. Phase 5 (Branding) — test with praut.cz
6. Phase 6 (PPTX) — generate sample presentation
7. Integration test — full pipeline from card photo to PPTX

## Commands

```bash
# Run API server
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Run single scan (CLI)
python -m src.pipeline --ico 22545107 --output ./output/

# Run tests
pytest tests/ -v

# Run specific phase test
pytest tests/test_ares.py -v

# Type checking
mypy src/ --strict
```
