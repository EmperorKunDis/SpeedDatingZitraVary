"""FastAPI application entry point for PRAUT AI SCANNER."""

from __future__ import annotations

import os
from pathlib import Path

import structlog
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse

from src.config import settings
from src.models.schemas import ScanRequest, ScanResponse, ScanSession, ScanStatus
from src.pipeline import run_pipeline

logger = structlog.get_logger()

app = FastAPI(
    title="PRAUT AI SCANNER",
    description="Automated AI integration presentation generator from business cards",
    version="0.1.0",
)


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "version": "0.1.0"}


@app.post("/scan/ico", response_model=ScanResponse)
async def scan_by_ico(request: ScanRequest) -> ScanResponse:
    """Start a scan using a manually provided IČO.

    This is the simplest entry point — no image needed.
    """
    if not request.ico:
        return ScanResponse(
            session_id="",
            status=ScanStatus.ERROR,
            error="IČO je povinné pro tento endpoint.",
        )

    session = ScanSession(manual_ico=request.ico)
    session = await run_pipeline(session)

    return ScanResponse(
        session_id=session.id,
        status=session.status,
        firma=session.firma_nazev if session.enrichment_result else None,
        progress_percent=100 if session.status == ScanStatus.DONE else 0,
        presentation_url=(
            f"/download/{session.id}"
            if session.presentation_result
            else None
        ),
        error=session.error_message,
    )


@app.post("/scan/card", response_model=ScanResponse)
async def scan_by_card(
    image: UploadFile = File(...),
    ico_override: str | None = Form(None),
) -> ScanResponse:
    """Start a scan from a business card photo.

    Upload a photo of a business card. Optionally provide IČO
    if it's not printed on the card.
    """
    # Save uploaded image
    os.makedirs(settings.temp_dir, exist_ok=True)
    image_path = Path(settings.temp_dir) / f"card_{image.filename}"
    content = await image.read()
    image_path.write_bytes(content)

    session = ScanSession(
        image_path=str(image_path),
        manual_ico=ico_override,
    )
    session = await run_pipeline(session)

    return ScanResponse(
        session_id=session.id,
        status=session.status,
        firma=session.firma_nazev if session.enrichment_result else None,
        progress_percent=100 if session.status == ScanStatus.DONE else 0,
        presentation_url=(
            f"/download/{session.id}"
            if session.presentation_result
            else None
        ),
        error=session.error_message,
    )


@app.get("/download/{session_id}")
async def download_presentation(session_id: str) -> FileResponse:
    """Download generated presentation by session ID.

    TODO: Implement session storage lookup.
    """
    # Placeholder — needs session storage
    output_path = Path(settings.output_dir) / f"{session_id}.pptx"
    if not output_path.exists():
        return FileResponse(status_code=404)  # type: ignore[arg-type]

    return FileResponse(
        path=str(output_path),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=f"AI_Scanner_{session_id[:8]}.pptx",
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
