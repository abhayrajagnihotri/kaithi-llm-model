"""OCR service — orchestrates the image-to-Kaithi-text pipeline.

This service is the sole boundary between the API layer and the OCR
domain modules (``ImageProcessor``, ``KaithiOCR``, ``OCRPredictor``).
Routes never import domain objects directly.
"""

import logging
import tempfile
from pathlib import Path

from fastapi import UploadFile

from src.ocr.inference.predict import OCRPredictor

logger = logging.getLogger(__name__)

# Allowed MIME types for uploaded images.
_ALLOWED_CONTENT_TYPES: frozenset[str] = frozenset(
    {"image/jpeg", "image/png", "image/tiff", "image/bmp", "image/webp"}
)
# Maximum upload size: 20 MB.
_MAX_IMAGE_BYTES: int = 20 * 1024 * 1024


class OCRService:
    """Application-level service that wraps the OCR inference pipeline.

    A single instance is created at startup and shared across requests via
    FastAPI dependency injection (see ``src/api/dependencies/providers.py``).

    Args:
        predictor: An :class:`~src.ocr.inference.predict.OCRPredictor` instance.
            Defaults to a freshly constructed predictor when ``None``.
    """

    def __init__(self, predictor: OCRPredictor | None = None) -> None:
        self._predictor = predictor or OCRPredictor()
        logger.info("OCRService initialised (model not yet loaded).")

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def load(self) -> None:
        """Load the underlying OCR model weights once.

        Safe to call multiple times — :meth:`OCRPredictor.load_components`
        delegates to an idempotent loader.  Call at application startup
        (e.g. from the FastAPI lifespan hook) for fail-fast behaviour, or rely
        on lazy loading on the first :meth:`extract_text` call.

        Raises:
            RuntimeError: If the model fails to load.
        """
        if self._predictor.is_ready:
            return
        logger.info("Loading OCR model …")
        self._predictor.load_components()
        logger.info("OCR model loaded — OCRService ready.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def extract_text(self, file: UploadFile) -> str:
        """Run the full OCR pipeline on an uploaded image file.

        Lazily loads the model on first use, validates the upload, persists it
        to a temp file, runs the OCR predictor, and cleans up regardless of
        outcome.

        Args:
            file: The multipart file upload from the HTTP request.

        Returns:
            Extracted Kaithi text as a plain string.

        Raises:
            ValueError: If the file type is unsupported or the file exceeds
                the size limit.
            RuntimeError: If the model fails to load or the OCR predictor
                raises an unexpected error.
        """
        self.load()
        self._validate_upload(file)

        image_bytes = await file.read()
        self._validate_size(image_bytes)

        logger.info(
            "extract_text() called (filename='%s', bytes=%d)",
            file.filename,
            len(image_bytes),
        )

        suffix = Path(file.filename or "upload").suffix or ".jpg"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(image_bytes)
            tmp.flush()
            text = self._run_predictor(Path(tmp.name))

        logger.info(
            "extract_text() complete (filename='%s', chars=%d)",
            file.filename,
            len(text),
        )
        return text

    @property
    def is_ready(self) -> bool:
        """``True`` once the OCR model has been loaded and is ready to serve."""
        return self._predictor.is_ready

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _validate_upload(self, file: UploadFile) -> None:
        """Raise ``ValueError`` for unsupported MIME types.

        Args:
            file: The multipart upload to inspect.

        Raises:
            ValueError: If the content type is not in ``_ALLOWED_CONTENT_TYPES``.
        """
        content_type = file.content_type or ""
        if content_type not in _ALLOWED_CONTENT_TYPES:
            raise ValueError(
                f"Unsupported image format '{content_type}'. "
                f"Accepted types: {sorted(_ALLOWED_CONTENT_TYPES)}."
            )

    def _validate_size(self, data: bytes) -> None:
        """Raise ``ValueError`` if the payload exceeds ``_MAX_IMAGE_BYTES``.

        Args:
            data: Raw image bytes already read from the upload.

        Raises:
            ValueError: If the payload is too large.
        """
        if len(data) > _MAX_IMAGE_BYTES:
            raise ValueError(
                f"Image exceeds maximum allowed size of "
                f"{_MAX_IMAGE_BYTES // (1024 * 1024)} MB."
            )

    def _run_predictor(self, image_path: Path) -> str:
        """Delegate to :class:`~src.ocr.inference.predict.OCRPredictor`.

        Args:
            image_path: Path to the temporary image file on disk.

        Returns:
            Extracted text string.

        Raises:
            RuntimeError: Wraps any exception from the predictor.
        """
        try:
            return self._predictor.predict(image_path)
        except (FileNotFoundError, ValueError):
            raise
        except Exception as exc:
            raise RuntimeError(f"OCR predictor raised an unexpected error: {exc}") from exc
