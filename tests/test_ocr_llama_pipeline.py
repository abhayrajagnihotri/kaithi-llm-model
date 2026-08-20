"""End-to-end OCR → Llama translation pipeline integration test.

Pipeline exercised::

    Image
      ↓
    OCRPredictor
      ↓
    Kaithi Text
      ↓
    LlamaTranslator.translate()
      ↓
    Hindi Output

Run directly::

    python -m tests.test_ocr_llama_pipeline

Or with pytest::

    pytest tests/test_ocr_llama_pipeline.py -s
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from src.ocr.inference.predict import OCRPredictor
from src.translation.config.loader import load_translation_configs
from src.translation.model.llama_translator import LlamaTranslator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SAMPLE_IMAGE = PROJECT_ROOT / "data" / "sample_handwriting.png"


def ensure_sample_image(path: Path = DEFAULT_SAMPLE_IMAGE) -> Path:
    """Create a minimal handwriting-style sample image when none exists."""
    if path.is_file():
        return path

    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (512, 128), color="white")
    draw = ImageDraw.Draw(image)
    draw.text((24, 44), "hello world", fill="black")
    image.save(path)
    logger.info("Created sample image at '%s'", path)
    return path


def run_pipeline(image_path: Path | None = None) -> dict[str, str]:
    """Execute OCR → translation on a sample image.

    Args:
        image_path: Optional override for the input image path.

    Returns:
        Dict with ``ocr_text`` and ``hindi_text`` keys.
    """
    resolved_image = ensure_sample_image(image_path or DEFAULT_SAMPLE_IMAGE)

    logger.info("Step 1/4 — Loading OCR components …")
    ocr_predictor = OCRPredictor()
    ocr_predictor.load_components()

    logger.info("Step 2/4 — Running OCR on '%s' …", resolved_image)
    ocr_text = ocr_predictor.predict(resolved_image)
    print("\n=== OCR Output (Kaithi/Latin extracted text) ===")
    print(ocr_text or "<empty>")

    if not ocr_text.strip():
        raise RuntimeError(
            "OCR returned empty text — cannot run translation. "
            "Try a different sample image."
        )

    logger.info("Step 3/4 — Loading Llama translator …")
    model_config, inference_config = load_translation_configs()
    translator = LlamaTranslator(
        model_config=model_config,
        inference_config=inference_config,
    )
    translator.load()

    logger.info("Step 4/4 — Translating OCR text …")
    hindi_text = translator.translate(ocr_text)
    print("\n=== Hindi Translation ===")
    print(hindi_text or "<empty>")

    result = {
        "ocr_text": ocr_text,
        "hindi_text": hindi_text,
        "image_path": str(resolved_image),
        "model": model_config.resolved_model_name(),
        "device": str(translator.device),
    }

    print("\n=== Pipeline Summary ===")
    for key, value in result.items():
        print(f"{key}: {value}")

    return result


def test_ocr_llama_pipeline() -> None:
    """Pytest entry point for the OCR → Llama integration pipeline."""
    result = run_pipeline()
    assert result["ocr_text"].strip()
    assert isinstance(result["hindi_text"], str)


if __name__ == "__main__":
    try:
        run_pipeline(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    except Exception as exc:
        logger.error("Pipeline failed: %s", exc, exc_info=True)
        raise SystemExit(1) from exc
