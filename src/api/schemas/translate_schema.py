"""Pydantic schemas for the translation API endpoints."""

from pydantic import BaseModel, Field, field_validator

from src.translation.prompts.prompt_manager import PromptStrategy


class TranslateRequest(BaseModel):
    """Request body for POST /translate.

    Attributes:
        kaithi_text: Raw Kaithi script text to translate.
        strategy: Prompt strategy to use for translation.
        max_tokens: Optional override for the model's max_new_tokens setting.
        temperature: Optional sampling temperature override.
    """

    kaithi_text: str = Field(
        ...,
        min_length=1,
        description="Raw Kaithi script text to translate into Hindi.",
        examples=["𑂍𑂶𑂟𑂲 𑂧𑂶𑂩𑂅𑂶"],
    )
    strategy: PromptStrategy = Field(
        default=PromptStrategy.ZERO_SHOT,
        description="Prompt strategy used during translation.",
    )
    max_tokens: int | None = Field(
        default=None,
        ge=1,
        le=2048,
        description="Override max tokens generated. Uses model default when null.",
    )
    temperature: float | None = Field(
        default=None,
        ge=0.0,
        le=2.0,
        description="Override sampling temperature. Uses model default when null.",
    )

    @field_validator("kaithi_text")
    @classmethod
    def text_must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("kaithi_text must not be empty or whitespace-only.")
        return v.strip()

    model_config = {"json_schema_extra": {"example": {
        "kaithi_text": "𑂍𑂶𑂟𑂲 𑂧𑂶𑂩𑂅𑂶",
        "strategy": "zero_shot",
        "max_tokens": None,
        "temperature": None,
    }}}


class TranslateResponse(BaseModel):
    """Response returned by POST /translate."""

    hindi_text: str = Field(
        ...,
        description="Hindi translation produced by the model.",
        examples=["कैथी लिपि"],
    )
    source_text: str = Field(
        ...,
        description="Original Kaithi input text.",
    )
    strategy_used: str = Field(
        ...,
        description="Name of the prompt strategy applied.",
    )
    message: str = Field(
        default="Translation completed successfully.",
        description="Human-readable status message.",
    )


class TranslateImageResponse(BaseModel):
    """Response returned by POST /translate-image on success.

    Attributes:
        success: Whether the pipeline completed successfully.
        ocr_text: Kaithi text extracted by TrOCR.
        translated_text: Hindi translation from the Llama model.
        error: Populated only when ``success`` is ``False``.
    """

    success: bool = Field(
        ...,
        description="True when OCR and translation both succeeded.",
    )
    ocr_text: str | None = Field(
        default=None,
        description="Kaithi text extracted from the uploaded image.",
    )
    translated_text: str | None = Field(
        default=None,
        description="Hindi translation of the OCR output.",
    )
    error: str | None = Field(
        default=None,
        description="Error message when success is False.",
    )

    model_config = {"json_schema_extra": {"examples": [
        {
            "success": True,
            "ocr_text": "𑂍𑂶𑂟𑂲 𑂧𑂶𑂩𑂅𑂶",
            "translated_text": "कैथी लिपि",
            "error": None,
        },
        {
            "success": False,
            "ocr_text": None,
            "translated_text": None,
            "error": "Unsupported image format 'application/pdf'.",
        },
    ]}}
