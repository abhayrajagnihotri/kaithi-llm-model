"""Kaithi OCR model — TrOCR-based manuscript text extraction.

This module provides :class:`KaithiOCR`, a production-ready wrapper around
Microsoft's ``TrOCRProcessor`` + ``VisionEncoderDecoderModel`` for extracting
text from Kaithi script manuscript images.

Typical usage::

    from src.ocr.model.ocr_model import KaithiOCR

    ocr = KaithiOCR()
    ocr.load_model()
    text = ocr.extract_text("manuscripts/page_01.jpg")
    print(text)

Design notes
------------
* ``load_model()`` and ``extract_text()`` are intentionally separated so that
  the expensive model download happens once at startup while ``extract_text()``
  can be called repeatedly without reloading weights.
* All public methods raise specific, descriptive exceptions so callers can
  distinguish between a missing model, a bad image file, and a runtime
  inference failure.
* TrOCR is used as a *baseline* OCR engine.  For production-quality Kaithi
  recognition, fine-tune on a Kaithi-labelled dataset and pass the checkpoint
  path to ``model_name_or_path``.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

logger = logging.getLogger(__name__)


class KaithiOCR:
    """Production-ready TrOCR wrapper for Kaithi manuscript OCR.

    The class is *stateful*: weights are loaded once via :meth:`load_model`
    and reused across every :meth:`extract_text` call.

    Args:
        model_name_or_path: HuggingFace model ID **or** a local directory
            path that contains the model artefacts.  Defaults to
            ``"microsoft/trocr-base-handwritten"``.

    Example::

        ocr = KaithiOCR()           # use default checkpoint
        ocr.load_model()            # download / load weights once
        text = ocr.extract_text("page_01.jpg")
        print(text)

        # Custom fine-tuned checkpoint:
        ocr = KaithiOCR(model_name_or_path="./checkpoints/kaithi-trocr")
        ocr.load_model()
        text = ocr.extract_text("page_01.jpg")
    """

    #: Default HuggingFace model used when no checkpoint is specified.
    DEFAULT_MODEL: str = "microsoft/trocr-base-handwritten"

    #: Image formats PIL can decode — used only for user-facing messages.
    SUPPORTED_FORMATS: tuple[str, ...] = ("JPEG", "PNG", "TIFF", "BMP", "WebP")

    def __init__(self, model_name_or_path: str = DEFAULT_MODEL) -> None:
        """Initialise config and internal state without loading weights.

        Weights are **not** loaded here; call :meth:`load_model` explicitly
        so startup failures surface at a predictable point.

        Args:
            model_name_or_path: HuggingFace model ID or local path.
        """
        self._model_name: str = model_name_or_path

        # Populated by load_model(); None until then.
        self.processor: TrOCRProcessor | None = None
        self.model: VisionEncoderDecoderModel | None = None

        logger.debug(
            "KaithiOCR created (model='%s'). Call load_model() to load weights.",
            self._model_name,
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def load_model(self) -> None:
        """Download (or load from cache) the TrOCR processor and model.

        Loads :attr:`processor` (a :class:`~transformers.TrOCRProcessor`) and
        :attr:`model` (a
        :class:`~transformers.VisionEncoderDecoderModel`) from HuggingFace
        Hub or a local directory.

        Calling this method again after a successful load is a no-op — the
        weights are loaded exactly once per instance.

        Raises:
            RuntimeError: If either the processor or the model fails to load
                for any reason (network error, missing files, corrupt
                checkpoint, etc.).
        """
        if self.is_loaded:
            logger.debug("load_model() called but weights already loaded — skipping.")
            return

        logger.info("Loading TrOCR processor from '%s' …", self._model_name)
        try:
            self.processor = TrOCRProcessor.from_pretrained(self._model_name)
        except Exception as exc:
            self.processor = None
            raise RuntimeError(
                f"Failed to load TrOCRProcessor from '{self._model_name}': {exc}. "
                "Check your internet connection or verify the model path."
            ) from exc

        logger.info("Loading VisionEncoderDecoderModel from '%s' …", self._model_name)
        try:
            self.model = VisionEncoderDecoderModel.from_pretrained(self._model_name)
        except Exception as exc:
            # Roll back partial state so is_loaded stays consistent.
            self.processor = None
            self.model = None
            raise RuntimeError(
                f"Failed to load VisionEncoderDecoderModel from '{self._model_name}': {exc}. "
                "Check your internet connection or verify the model path."
            ) from exc

        logger.info(
            "Model loaded successfully — KaithiOCR ready (model='%s')",
            self._model_name,
        )

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def extract_text(self, image_path: str | Path) -> str:
        """Extract text from a Kaithi manuscript image using TrOCR.

        Executes the full OCR inference pipeline in seven steps:

        1. **Guard** — verify :meth:`load_model` has been called.
        2. **Path validation** — confirm the file exists and is a regular file.
        3. **Image load** — open the image with :func:`PIL.Image.open`.
        4. **RGB conversion** — normalise colour mode for TrOCR.
        5. **Pre-processing** — build a pixel-value tensor via
           :attr:`processor`.
        6. **Inference** — call :meth:`model.generate` to produce token IDs.
        7. **Decoding** — convert token IDs to a plain string via
           :meth:`processor.batch_decode`.

        Args:
            image_path: Absolute or relative path to the manuscript image.
                Supported formats: JPEG, PNG, TIFF, BMP, WebP (any format
                that :func:`PIL.Image.open` can decode).

        Returns:
            OCR-extracted text as a plain :class:`str`.  Returns an empty
            string when the model generates no tokens.

        Raises:
            RuntimeError: If :meth:`load_model` has not been called (i.e.
                :attr:`processor` or :attr:`model` is ``None``).
            FileNotFoundError: If *image_path* does not point to an existing
                file on disk.
            ValueError: If the path exists but is not a regular file, if PIL
                cannot decode the file as a valid image, or if the TrOCR
                processor rejects the image.
            RuntimeError: If :meth:`model.generate` or
                :meth:`processor.batch_decode` raises an unexpected error
                during inference.
        """
        # ── Step 1 · Guard: model must be loaded ────────────────────────
        if self.processor is None or self.model is None:
            raise RuntimeError(
                "KaithiOCR is not ready. "
                "Call load_model() before extract_text()."
            )

        path = Path(image_path)
        logger.info("extract_text() — processing '%s'", path.name)

        # ── Step 2 · Validate the file path ─────────────────────────────
        if not path.exists():
            raise FileNotFoundError(
                f"Image file not found: '{path}'. "
                "Please supply the path to an existing image file."
            )
        if not path.is_file():
            raise ValueError(
                f"'{path}' is not a regular file. "
                "Please supply a file path, not a directory."
            )

        # ── Step 3 · Load image with PIL ─────────────────────────────────
        logger.debug("Opening image '%s'", path.name)
        try:
            pil_image: Image.Image = Image.open(path)
        except UnidentifiedImageError as exc:
            raise ValueError(
                f"PIL could not identify '{path}' as a valid image. "
                f"Supported formats: {', '.join(self.SUPPORTED_FORMATS)}. "
                f"Original error: {exc}"
            ) from exc
        except OSError as exc:
            raise ValueError(
                f"Failed to open image '{path}': {exc}. "
                "The file may be corrupt or in an unsupported format."
            ) from exc

        logger.debug(
            "Image '%s' opened — size=%s, mode='%s'",
            path.name,
            pil_image.size,
            pil_image.mode,
        )

        # ── Step 4 · Convert to RGB ──────────────────────────────────────
        if pil_image.mode != "RGB":
            logger.debug(
                "Converting image '%s' from mode '%s' to RGB",
                path.name,
                pil_image.mode,
            )
            try:
                pil_image = pil_image.convert("RGB")
            except Exception as exc:
                raise ValueError(
                    f"Failed to convert image '{path}' to RGB mode: {exc}"
                ) from exc

        # ── Steps 5-7 · Pre-process → infer → decode ─────────────────────
        text = self._run_ocr(pil_image, label=path.name)

        logger.info(
            "extract_text() complete — '%s' → %d chars extracted",
            path.name,
            len(text),
        )
        return text

    def extract_text_from_array(self, image: np.ndarray) -> str:
        """Extract text from an in-memory image array (no disk round-trip).

        This is the array-based counterpart to :meth:`extract_text`, intended
        for callers that have already loaded/preprocessed an image (e.g. the
        :class:`~src.ocr.inference.predict.OCRPredictor` pipeline).  It accepts
        either a ``uint8`` array or a normalised float array in ``[0, 1]``, and
        either grayscale (``H×W``) or colour (``H×W×3``) layouts.

        Args:
            image: Image as a NumPy array.  Float arrays are assumed to be
                normalised to ``[0, 1]`` and are rescaled to ``uint8``.

        Returns:
            OCR-extracted text as a plain string.

        Raises:
            RuntimeError: If :meth:`load_model` has not been called.
            ValueError: If *image* is not a valid 2-D/3-D image array, or if
                the TrOCR processor rejects it.
            RuntimeError: If inference or decoding fails unexpectedly.
        """
        if self.processor is None or self.model is None:
            raise RuntimeError(
                "KaithiOCR is not ready. "
                "Call load_model() before extract_text_from_array()."
            )

        if not isinstance(image, np.ndarray) or image.ndim not in (2, 3):
            raise ValueError(
                "extract_text_from_array() expects a 2-D (grayscale) or "
                f"3-D (colour) NumPy array, got "
                f"{type(image).__name__} with ndim="
                f"{getattr(image, 'ndim', 'n/a')}."
            )

        logger.info("extract_text_from_array() — array shape=%s", image.shape)

        pil_image = self._array_to_pil(image)
        text = self._run_ocr(pil_image, label="<array>")

        logger.info(
            "extract_text_from_array() complete — %d chars extracted", len(text)
        )
        return text

    # ------------------------------------------------------------------
    # Inference core (shared by both public extract methods)
    # ------------------------------------------------------------------

    def _run_ocr(self, pil_image: Image.Image, *, label: str) -> str:
        """Run the TrOCR pipeline on a prepared RGB PIL image.

        Implements the processor → ``generate`` → ``batch_decode`` core shared
        by :meth:`extract_text` and :meth:`extract_text_from_array`.

        Args:
            pil_image: An RGB :class:`PIL.Image.Image`.
            label: Short identifier (filename or ``"<array>"``) for log/error
                messages.

        Returns:
            Decoded, stripped text string.

        Raises:
            ValueError: If the TrOCR processor rejects the image.
            RuntimeError: If generation or decoding fails.
        """
        logger.debug("Running TrOCR processor on '%s'", label)
        try:
            pixel_values = self.processor(
                images=pil_image,
                return_tensors="pt",
            ).pixel_values
        except Exception as exc:
            raise ValueError(
                f"TrOCR processor failed on image '{label}': {exc}"
            ) from exc

        logger.debug(
            "Pixel tensor ready — shape=%s, dtype=%s",
            tuple(pixel_values.shape),
            pixel_values.dtype,
        )

        logger.info("Running model.generate() for '%s' …", label)
        try:
            generated_ids = self.model.generate(pixel_values)
        except Exception as exc:
            raise RuntimeError(
                f"model.generate() failed for image '{label}': {exc}"
            ) from exc

        logger.debug(
            "model.generate() produced %d sequence(s), first length=%d tokens",
            len(generated_ids),
            generated_ids.shape[-1],
        )

        logger.debug("Decoding generated token IDs …")
        try:
            decoded: list[str] = self.processor.batch_decode(
                generated_ids,
                skip_special_tokens=True,
            )
        except Exception as exc:
            raise RuntimeError(
                f"processor.batch_decode() failed for image '{label}': {exc}"
            ) from exc

        # We always send a single image, so take the first decoded string.
        return decoded[0].strip() if decoded else ""

    @staticmethod
    def _array_to_pil(image: np.ndarray) -> Image.Image:
        """Convert a NumPy image array to an RGB PIL image.

        Handles normalised float arrays (rescaled from ``[0, 1]`` to ``uint8``)
        and both grayscale and colour layouts.  The result is always RGB, as
        expected by TrOCR.

        Args:
            image: 2-D or 3-D image array.

        Returns:
            An RGB :class:`PIL.Image.Image`.

        Raises:
            ValueError: If the array cannot be converted to a PIL image.
        """
        arr = image
        if np.issubdtype(arr.dtype, np.floating):
            arr = np.clip(arr * 255.0, 0, 255).astype(np.uint8)
        elif arr.dtype != np.uint8:
            arr = arr.astype(np.uint8)

        try:
            return Image.fromarray(arr).convert("RGB")
        except Exception as exc:
            raise ValueError(
                f"Failed to convert NumPy array (shape={image.shape}, "
                f"dtype={image.dtype}) to a PIL image: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Status helpers
    # ------------------------------------------------------------------

    @property
    def is_loaded(self) -> bool:
        """``True`` if :meth:`load_model` completed successfully."""
        return self.processor is not None and self.model is not None

    def __repr__(self) -> str:
        return (
            f"KaithiOCR("
            f"model='{self._model_name}', "
            f"loaded={self.is_loaded})"
        )


# ---------------------------------------------------------------------------
# Quick smoke-test (run directly: python -m src.ocr.model.ocr_model)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    if len(sys.argv) < 2:
        print("Usage: python ocr_model.py <image_path>")
        sys.exit(1)

    ocr = KaithiOCR()
    ocr.load_model()
    result = ocr.extract_text(sys.argv[1])
    print("Extracted text:", result)