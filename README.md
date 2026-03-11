# PRAUT AI SCANNER

Automatizovaný systém pro generování personalizovaných AI integračních prezentací na míru.

**Vizitka → 5 minut → Profesionální prezentace s konkrétními čísly pro konkrétní firmu.**

## Jak to funguje

1. **Vyfotíš vizitku** → OCR extrahuje jméno, firmu, IČO
2. **ARES enrichment** → stáhne obchodní data, obor, velikost firmy
3. **AI analýza** → identifikuje procesy k automatizaci v daném oboru
4. **Prognózy** → dvě 5leté trajektorie (bez AI vs. s AI)
5. **PPTX generátor** → profesionální prezentace s brandingem klienta

## Quick Start

```bash
# Klonuj repo
git clone <repo-url>
cd praut-ai-scanner

# Nastav environment
cp .env.example .env
# Vyplň ANTHROPIC_API_KEY v .env

# Instalace
pip install -e ".[dev]"

# Spusť API
uvicorn src.main:app --reload

# Nebo CLI scan
python -m src.pipeline --ico 22545107 --output ./output/
```

## Tech Stack

Python 3.12 · FastAPI · Anthropic Claude API · ARES REST API · python-pptx · Celery + Redis · PostgreSQL

## Dokumentace

Viz `docs/PRAUT_AI_SCANNER_Specifikace_v1.0.md` pro kompletní technickou specifikaci.

---

© 2026 Praut s.r.o. | Důvěrné
