"""Anthropic Claude API wrapper for OCR and analysis tasks."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import anthropic
import structlog

from src.config import settings

logger = structlog.get_logger()


class ClaudeClient:
    """Wrapper around Anthropic API for scanner operations."""

    def __init__(self) -> None:
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.model = settings.anthropic_model

    async def analyze_image(
        self,
        image_path: str,
        system_prompt: str,
        user_prompt: str = "Analyzuj tento obrázek.",
    ) -> str:
        """Send image to Claude Vision for analysis.

        Args:
            image_path: Path to image file.
            system_prompt: System instructions.
            user_prompt: User message to accompany the image.

        Returns:
            Claude's text response.
        """
        path = Path(image_path)
        image_data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")

        media_type_map = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
            ".webp": "image/webp",
        }
        media_type = media_type_map.get(path.suffix.lower(), "image/jpeg")

        logger.info("claude_vision_request", image=image_path, model=self.model)

        message = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            system=system_prompt,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": image_data,
                            },
                        },
                        {"type": "text", "text": user_prompt},
                    ],
                }
            ],
        )

        response_text = message.content[0].text
        logger.info(
            "claude_vision_response",
            tokens_in=message.usage.input_tokens,
            tokens_out=message.usage.output_tokens,
        )
        return response_text

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 4096,
    ) -> str:
        """Send text prompt to Claude for analysis/generation.

        Args:
            system_prompt: System instructions.
            user_prompt: User message.
            max_tokens: Maximum response tokens.

        Returns:
            Claude's text response.
        """
        logger.info("claude_text_request", model=self.model)

        message = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )

        response_text = message.content[0].text
        logger.info(
            "claude_text_response",
            tokens_in=message.usage.input_tokens,
            tokens_out=message.usage.output_tokens,
        )
        return response_text

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """Send prompt and parse JSON response.

        The system prompt should instruct Claude to respond with valid JSON only.

        Args:
            system_prompt: System instructions (must request JSON output).
            user_prompt: User message.
            max_tokens: Maximum response tokens.

        Returns:
            Parsed JSON as dictionary.

        Raises:
            ValueError: If response is not valid JSON.
        """
        import json

        raw = await self.generate_text(system_prompt, user_prompt, max_tokens)

        # Strip markdown code fences if present
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            # Remove first and last line (fences)
            lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines)

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            logger.error("json_parse_error", raw_response=raw[:500], error=str(e))
            raise ValueError(f"Claude response is not valid JSON: {e}") from e
