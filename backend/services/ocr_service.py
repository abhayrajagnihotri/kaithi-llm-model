"""Production OCR service wrapper."""

from __future__ import annotations

from typing import Any

from fastapi import UploadFile


class ProductionOCRService:
    """Thin wrapper around the core OCR pipeline for production APIs."""

    def __init__(self, core: Any | None = None) -> None:
        if core is None:
            from src.api.services.ocr_service import OCRService as CoreOCRService

            core = CoreOCRService()
        self._core = core

    def load(self) -> None:
        self._core.load()

    async def extract_text(self, file: UploadFile) -> str:
        return await self._core.extract_text(file)

    @property
    def is_ready(self) -> bool:
        return self._core.is_ready
