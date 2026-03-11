"""Phase 1: Business card OCR via Claude Vision API."""

from __future__ import annotations

import structlog

from src.models.schemas import BusinessCardData
from src.utils.claude_client import ClaudeClient

logger = structlog.get_logger()

SYSTEM_PROMPT = """Jsi expert na extrakci dat z vizitek. Analyzuj fotografii vizitky a extrahuj
všechny dostupné údaje. Odpověz POUZE validním JSON objektem bez jakéhokoli dalšího textu.

Formát odpovědi:
{
  "jmeno": "křestní jméno nebo null",
  "prijmeni": "příjmení nebo null",
  "firma": "název firmy nebo null",
  "pozice": "pracovní pozice nebo null",
  "ico": "IČO (8 číslic) nebo null",
  "dic": "DIČ nebo null",
  "web": "webová adresa nebo null",
  "email": "email nebo null",
  "telefon": "telefon nebo null",
  "adresa": "adresa nebo null"
}

Pravidla:
- Pokud údaj není na vizitce přítomen, nastav null
- IČO musí být přesně 8 číslic, jinak null
- Web normalizuj bez http/https prefixu
- Telefon normalizuj do formátu +420 XXX XXX XXX
- Pokud je na vizitce více telefonů, vyber hlavní (mobil preferuj)
"""


async def extract_business_card(image_path: str) -> BusinessCardData:
    """Extract structured data from a business card photo.

    Args:
        image_path: Path to the business card image file.

    Returns:
        BusinessCardData with extracted fields.
    """
    client = ClaudeClient()

    logger.info("ocr_starting", image=image_path)

    try:
        data = await client.generate_json(
            system_prompt=SYSTEM_PROMPT,
            user_prompt="Extrahuj všechny údaje z této vizitky.",
        )
        # For Vision, we need analyze_image instead
        raw = await client.analyze_image(
            image_path=image_path,
            system_prompt=SYSTEM_PROMPT,
            user_prompt="Extrahuj všechny údaje z této vizitky. Odpověz POUZE JSON.",
        )

        import json
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines)

        parsed = json.loads(cleaned)
        result = BusinessCardData(**parsed, confidence=0.9)

        logger.info("ocr_success", firma=result.firma, ico=result.ico)
        return result

    except Exception as e:
        logger.error("ocr_failed", error=str(e))
        return BusinessCardData(confidence=0.0)
