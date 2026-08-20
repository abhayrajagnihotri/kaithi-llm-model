"""Convert PDF pages to high-resolution images for OCR."""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_DEFAULT_DPI = 300


@dataclass(frozen=True)
class PdfPageImage:
    page_index: int
    png_bytes: bytes
    width: int
    height: int


class PdfToImageService:
    """Render PDF pages to PNG images at configurable DPI."""

    def __init__(self, *, dpi: int = _DEFAULT_DPI) -> None:
        self._dpi = dpi

    def render_pages(self, data: bytes) -> tuple[list[PdfPageImage], int]:
        import fitz

        doc = fitz.open(stream=data, filetype="pdf")
        pages: list[PdfPageImage] = []
        try:
            for index, page in enumerate(doc):
                pix = page.get_pixmap(dpi=self._dpi)
                pages.append(
                    PdfPageImage(
                        page_index=index,
                        png_bytes=pix.tobytes("png"),
                        width=pix.width,
                        height=pix.height,
                    )
                )
            return pages, doc.page_count
        finally:
            doc.close()

    def render_page_regions(self, page_image: PdfPageImage) -> list[tuple[str, bytes]]:
        """Split a page image into Kaithi/Hindi regions for side-by-side layouts."""
        import io

        from PIL import Image

        image = Image.open(io.BytesIO(page_image.png_bytes))
        width, height = image.size
        regions: list[tuple[str, bytes]] = []

        if width > height * 1.15:
            left = image.crop((0, 0, width // 2, height))
            right = image.crop((width // 2, 0, width, height))
            for label, crop in (("kaithi", left), ("hindi", right)):
                buf = io.BytesIO()
                crop.save(buf, format="PNG")
                regions.append((label, buf.getvalue()))
        elif height > width * 1.15:
            top = image.crop((0, 0, width, height // 2))
            bottom = image.crop((0, height // 2, width, height))
            for label, crop in (("kaithi", top), ("hindi", bottom)):
                buf = io.BytesIO()
                crop.save(buf, format="PNG")
                regions.append((label, buf.getvalue()))
        else:
            regions.append(("full", page_image.png_bytes))
        return regions
