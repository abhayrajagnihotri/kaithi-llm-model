import logging
from pathlib import Path
from typing import Union

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

# Image formats PIL can decode — used only for user-facing error messages.
SUPPORTED_FORMATS: tuple[str, ...] = ("JPEG", "PNG", "TIFF", "BMP", "WebP", "GIF")


class ImageProcessor:
    """Handles image loading and preprocessing for Kaithi manuscript OCR.

    Loading is done with Pillow (robust across formats and colour modes) and
    the image is returned as an RGB NumPy array.  Downstream OpenCV/NumPy
    steps operate on that array, and the final output is consumed directly by
    :meth:`~src.ocr.model.ocr_model.KaithiOCR.extract_text_from_array`.
    """

    def load_image(self, image_path: Union[str, Path]) -> np.ndarray:
        """Load an image from disk as an RGB NumPy array using Pillow.

        Args:
            image_path: Path to the image file.

        Returns:
            Image as an RGB (H, W, 3) ``uint8`` NumPy array.

        Raises:
            FileNotFoundError: If the path does not exist.
            ValueError: If the path is not a regular file, is empty, or cannot
                be decoded as a valid image.
        """
        path = Path(image_path)

        # ── Existence / file-type / emptiness validation ────────────────
        if not path.exists():
            raise FileNotFoundError(f"Image file not found: {path}")
        if not path.is_file():
            raise ValueError(f"Not a regular file (is it a directory?): {path}")
        if path.stat().st_size == 0:
            raise ValueError(
                f"Image file is empty (0 bytes): {path}. "
                "Replace it with a valid image — an empty file cannot be decoded."
            )

        # ── Decode with Pillow ──────────────────────────────────────────
        logger.debug("Opening image '%s'", path.name)
        try:
            with Image.open(path) as pil_image:
                pil_image.load()  # force decode now so errors surface here
                logger.debug(
                    "Opened '%s' (format=%s, mode=%s, size=%s)",
                    path.name,
                    pil_image.format,
                    pil_image.mode,
                    pil_image.size,
                )
                rgb_image = pil_image.convert("RGB")
        except UnidentifiedImageError as exc:
            raise ValueError(
                f"Failed to decode image '{path}'. "
                f"Supported formats: {', '.join(SUPPORTED_FORMATS)}. "
                f"The file may be corrupt or not an image. Original error: {exc}"
            ) from exc
        except OSError as exc:
            raise ValueError(
                f"Failed to read image '{path}': {exc}. "
                "The file may be corrupt or truncated."
            ) from exc

        # PIL RGB → NumPy (H, W, 3), uint8.
        image = np.asarray(rgb_image, dtype=np.uint8)
        logger.debug("Loaded image '%s' as array with shape %s", path.name, image.shape)
        return image

    def resize(self, image: np.ndarray, max_size: int = 1024) -> np.ndarray:
        """Resize image so neither dimension exceeds max_size, preserving aspect ratio.

        Args:
            image: Input image as a NumPy array.
            max_size: Maximum allowed width or height in pixels.

        Returns:
            Resized image, or the original image if already within bounds.
        """
        h, w = image.shape[:2]
        if h <= max_size and w <= max_size:
            return image

        scale = max_size / max(h, w)
        new_w, new_h = int(w * scale), int(h * scale)
        resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)
        logger.debug("Resized image from (%d, %d) to (%d, %d)", w, h, new_w, new_h)
        return resized

    def remove_noise(self, image: np.ndarray) -> np.ndarray:
        """Apply non-local means denoising optimised for scanned manuscript images.

        Args:
            image: Input RGB or grayscale image as a NumPy array.

        Returns:
            Denoised image.
        """
        is_gray = image.ndim == 2
        if is_gray:
            denoised = cv2.fastNlMeansDenoising(
                image, h=10, templateWindowSize=7, searchWindowSize=21
            )
        else:
            denoised = cv2.fastNlMeansDenoisingColored(
                image, h=10, hColor=10, templateWindowSize=7, searchWindowSize=21
            )

        logger.debug("Applied denoising (mode=%s)", "grayscale" if is_gray else "color")
        return denoised

    def convert_grayscale(self, image: np.ndarray) -> np.ndarray:
        """Convert an RGB image to grayscale.

        Args:
            image: Input RGB image as a NumPy array.

        Returns:
            Grayscale image as a single-channel NumPy array.
        """
        if image.ndim == 2:
            return image

        # load_image() returns RGB (Pillow), so use the RGB conversion code.
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        logger.debug("Converted image to grayscale")
        return gray

    def normalize(self, image: np.ndarray) -> np.ndarray:
        """Normalize pixel values to the range [0, 1].

        Args:
            image: Input image as a NumPy array with uint8 values.

        Returns:
            Normalized image as a float32 NumPy array with values in [0, 1].
        """
        normalized = image.astype(np.float32) / 255.0
        logger.debug("Normalized image to [0, 1] range")
        return normalized

    def preprocess(self, image_path: Union[str, Path]) -> np.ndarray:
        """Execute the full preprocessing pipeline for a manuscript image.

        Pipeline: Load (RGB) -> Resize -> Remove Noise -> Grayscale -> Normalize

        The returned array is consumed directly by
        :meth:`~src.ocr.model.ocr_model.KaithiOCR.extract_text_from_array`,
        which accepts grayscale/float arrays and converts them to RGB for TrOCR.

        Args:
            image_path: Path to the source image file.

        Returns:
            Preprocessed image as a float32 NumPy array with values in [0, 1].

        Raises:
            FileNotFoundError: If the image file does not exist.
            ValueError: If the file is empty or cannot be decoded as an image.
            RuntimeError: If any preprocessing step fails unexpectedly.
        """
        logger.info("Starting preprocessing pipeline for '%s'", image_path)
        try:
            image = self.load_image(image_path)
            logger.debug("Step 1/5 load complete")
            image = self.resize(image)
            logger.debug("Step 2/5 resize complete")
            image = self.remove_noise(image)
            logger.debug("Step 3/5 denoise complete")
            image = self.convert_grayscale(image)
            logger.debug("Step 4/5 grayscale complete")
            image = self.normalize(image)
            logger.debug("Step 5/5 normalize complete")
        except (FileNotFoundError, ValueError):
            raise
        except Exception as exc:
            raise RuntimeError(
                f"Preprocessing failed for '{image_path}': {exc}"
            ) from exc

        logger.info("Preprocessing complete — output shape: %s", image.shape)
        return image
