"""OCR inference pipeline — orchestrates preprocessing and the TrOCR model.

This module exposes :class:`OCRPredictor`, the single entry point that wires
the existing OCR building blocks into one callable system:

.. code-block:: text

    Input Image
          ↓
    ImageProcessor   (denoise / resize / grayscale / normalise)
          ↓
    KaithiOCR        (TrOCR via Hugging Face)
          ↓
    Extracted Text

Design notes
------------
* This module **only orchestrates** — it never implements preprocessing or
  model logic.  Those live in
  :mod:`src.ocr.preprocessing.image_processor` and
  :mod:`src.ocr.model.ocr_model` respectively.
* :class:`ImageProcessor` returns a cleaned NumPy array, and
  :class:`~src.ocr.model.ocr_model.KaithiOCR` consumes it directly via
  :meth:`~src.ocr.model.ocr_model.KaithiOCR.extract_text_from_array` — no
  temporary files or disk round-trips.
* The model is loaded exactly once via :meth:`load_components` and reused
  across every :meth:`predict` call.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import numpy as np

from src.ocr.model.ocr_model import KaithiOCR
from src.ocr.preprocessing.image_processor import ImageProcessor

logger = logging.getLogger(__name__)

# Marker files/dirs that identify the project root when walking up the tree.
_ROOT_MARKERS: tuple[str, ...] = (".git", "pyproject.toml", "requirements.txt", "src")

# Default sub-directories searched (relative to project root / CWD) when a
# bare filename or relative path does not resolve directly.
_SEARCH_DIRS: tuple[str, ...] = (".", "data")


def _detect_project_root() -> Path:
    """Locate the project root by walking up from this file.

    Walks parent directories looking for a known marker (``.git``,
    ``pyproject.toml``, ``requirements.txt``, or a ``src`` package dir).  Falls
    back to the current working directory when no marker is found, so the
    function is always safe to call.

    Returns:
        Absolute path to the detected project root.
    """
    here = Path(__file__).resolve()
    for parent in here.parents:
        if any((parent / marker).exists() for marker in _ROOT_MARKERS):
            return parent
    return Path.cwd()


class OCRPredictor:
    """End-to-end OCR pipeline connecting preprocessing and the TrOCR model.

    The predictor is *stateful*: call :meth:`load_components` once to load the
    model weights, then call :meth:`predict` repeatedly.  Components may be
    injected for testing; sensible defaults are created otherwise.

    Args:
        processor: An :class:`~src.ocr.preprocessing.image_processor.ImageProcessor`
            instance.  A default is created when ``None``.
        ocr_model: A :class:`~src.ocr.model.ocr_model.KaithiOCR` instance.
            A default (``microsoft/trocr-base-handwritten``) is created when
            ``None``.

    Example::

        predictor = OCRPredictor()
        predictor.load_components()          # loads model weights once
        text = predictor.predict("page_01.jpg")
        print(text)
    """

    def __init__(
        self,
        processor: ImageProcessor | None = None,
        ocr_model: KaithiOCR | None = None,
    ) -> None:
        """Initialise the preprocessing and OCR-model components.

        Weights are **not** loaded here — call :meth:`load_components`
        explicitly so startup failures surface at a predictable point.

        Args:
            processor: Optional preconfigured image processor.
            ocr_model: Optional preconfigured OCR model.
        """
        self._processor: ImageProcessor = processor or ImageProcessor()
        self._ocr_model: KaithiOCR = ocr_model or KaithiOCR()
        self._project_root: Path = _detect_project_root()

        logger.debug(
            "OCRPredictor created (processor=%s, model=%s, project_root='%s'). "
            "Call load_components() to load weights.",
            type(self._processor).__name__,
            type(self._ocr_model).__name__,
            self._project_root,
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def load_components(self) -> None:
        """Load the OCR model weights once, ready for inference.

        Delegates to :meth:`KaithiOCR.load_model`, which is idempotent — the
        weights are downloaded/loaded at most once per model instance.

        Raises:
            RuntimeError: If the underlying model fails to load (network
                error, missing checkpoint, corrupt files, etc.).
        """
        logger.info("Loading OCR components …")
        try:
            self._ocr_model.load_model()
        except Exception as exc:
            logger.error("Failed to load OCR components: %s", exc, exc_info=True)
            raise RuntimeError(
                f"OCRPredictor failed to load components: {exc}"
            ) from exc

        logger.info("OCR components loaded successfully — predictor ready.")

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def predict(self, image_path: str | Path) -> str:
        """Run the full OCR pipeline on a single image and return the text.

        Steps:

        1. **Guard** — ensure :meth:`load_components` has been called.
        2. **Resolve** — robustly locate the image (CWD → project root →
           ``data/``), accepting bare filenames, relative, or absolute paths.
        3. **Preprocess** — clean the image via :class:`ImageProcessor`.
        4. **Infer** — pass the cleaned array to
           :meth:`KaithiOCR.extract_text_from_array`.
        5. **Return** — the extracted text string.

        Accepted inputs (all resolve to the same file)::

            predict("screenshot.png")          # bare filename → searched in data/
            predict("data/screenshot.png")     # relative to project root or CWD
            predict("/abs/path/screenshot.png")# absolute path

        Args:
            image_path: Absolute path, relative path, or bare filename of the
                source image.

        Returns:
            The OCR-extracted text as a plain string.

        Raises:
            RuntimeError: If components have not been loaded, or if inference
                fails unexpectedly.
            FileNotFoundError: If the image cannot be located in any of the
                searched locations.
            ValueError: If the image cannot be decoded or preprocessed.
        """
        if not self._ocr_model.is_loaded:
            raise RuntimeError(
                "OCR model is not loaded. Call load_components() before predict()."
            )

        path = self._resolve_image_path(image_path)
        logger.info("predict() — processing '%s'", path)

        processed_image = self._preprocess(path)
        text = self._infer(processed_image, source_path=path)

        logger.info("predict() complete — '%s' → %d chars", path.name, len(text))
        return text

    # ------------------------------------------------------------------
    # Path resolution
    # ------------------------------------------------------------------

    def _resolve_image_path(self, image_path: str | Path) -> Path:
        """Resolve a user-supplied path to an existing absolute image path.

        Resolution strategy, in order:

        1. **Absolute path** — used directly if it exists.
        2. **Relative to the current working directory** — supports running
           from the project root (e.g. ``"data/screenshot.png"``).
        3. **Relative to the detected project root** — works regardless of
           where the interpreter / FastAPI worker was launched from.
        4. **Project-root and CWD search dirs** (``.`` and ``data/``) — lets a
           bare filename like ``"screenshot.png"`` resolve to
           ``data/screenshot.png``.

        Args:
            image_path: Absolute path, relative path, or bare filename.

        Returns:
            Absolute, existing :class:`pathlib.Path` to the image.

        Raises:
            FileNotFoundError: If no candidate location contains the file.
        """
        raw = Path(os.path.expanduser(str(image_path)))
        cwd = Path.cwd()

        logger.debug(
            "Resolving image path '%s' (cwd='%s', project_root='%s')",
            raw,
            cwd,
            self._project_root,
        )

        # Build ordered, de-duplicated candidate list.
        candidates: list[Path] = []

        def _add(candidate: Path) -> None:
            resolved = candidate.resolve()
            if resolved not in candidates:
                candidates.append(resolved)

        if raw.is_absolute():
            _add(raw)
        else:
            _add(cwd / raw)
            _add(self._project_root / raw)
            # Bare filename / relative path searched inside known sub-dirs.
            for base in (self._project_root, cwd):
                for sub in _SEARCH_DIRS:
                    _add(base / sub / raw)

        for candidate in candidates:
            if candidate.is_file():
                logger.debug("Resolved image path → '%s'", candidate)
                return candidate

        searched = "\n  - ".join(str(c) for c in candidates)
        raise FileNotFoundError(
            f"Image '{image_path}' could not be located.\n"
            f"Working directory: {cwd}\n"
            f"Project root:      {self._project_root}\n"
            f"Searched paths:\n  - {searched}"
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _preprocess(self, path: Path) -> np.ndarray:
        """Run the image preprocessing pipeline.

        Args:
            path: Validated path to the source image.

        Returns:
            Cleaned image as a NumPy array (normalised float, grayscale).

        Raises:
            FileNotFoundError: Propagated from :class:`ImageProcessor`.
            ValueError: Propagated from :class:`ImageProcessor`.
            RuntimeError: Wraps any other preprocessing failure.
        """
        logger.debug("Preprocessing '%s'", path.name)
        try:
            return self._processor.preprocess(path)
        except (FileNotFoundError, ValueError):
            raise
        except Exception as exc:
            logger.error("Preprocessing failed for '%s': %s", path.name, exc, exc_info=True)
            raise RuntimeError(
                f"Preprocessing stage failed for '{path}': {exc}"
            ) from exc

    def _infer(self, image: np.ndarray, *, source_path: Path) -> str:
        """Pass the preprocessed array directly to the OCR model.

        Args:
            image: Preprocessed image array from :meth:`_preprocess`.
            source_path: Original path — used only for log messages.

        Returns:
            Extracted text string.

        Raises:
            ValueError: If the model rejects the array.
            RuntimeError: If the model raises any error during inference.
        """
        logger.debug("Running OCR inference on '%s'", source_path.name)
        try:
            return self._ocr_model.extract_text_from_array(image)
        except (ValueError, RuntimeError):
            raise
        except Exception as exc:
            logger.error(
                "OCR inference failed for '%s': %s", source_path.name, exc, exc_info=True
            )
            raise RuntimeError(
                f"OCR inference failed for '{source_path}': {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Status helpers
    # ------------------------------------------------------------------

    @property
    def is_ready(self) -> bool:
        """``True`` once :meth:`load_components` has loaded the model."""
        return self._ocr_model.is_loaded

    def __repr__(self) -> str:
        return f"OCRPredictor(ready={self.is_ready})"
