"""Pydantic schemas for the OCR API endpoints."""

from pydantic import BaseModel, Field


class OCRResponse(BaseModel):
    """Response returned by POST /ocr.

    Attributes:
        extracted_text: Kaithi text extracted from the uploaded image.
        char_count: Number of characters in the extracted text.
        message: Human-readable status message.
    """

    extracted_text: str = Field(
        ...,
        description="Kaithi text extracted from the uploaded image.",
        examples=["𑂍𑂶𑂟𑂲 𑂧𑂶𑂩𑂅𑂶"],
    )
    char_count: int = Field(
        ...,
        description="Number of characters in the extracted text.",
        ge=0,
    )
    message: str = Field(
        default="OCR completed successfully.",
        description="Human-readable status message.",
    )

    model_config = {"json_schema_extra": {"example": {
        "extracted_text": "𑂍𑂶𑂟𑂲 𑂧𑂶𑂩𑂅𑂶",
        "char_count": 12,
        "message": "OCR completed successfully.",
    }}}
