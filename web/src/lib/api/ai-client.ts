import { getTranslateImageUrl } from "@/lib/api/ai-config";
import type { TranslateImageResponse, TranslateImageResult, TranslateRequest } from "@/types/ai";

const AI_ALLOWED_TYPES = new Set([
  "image/jpeg",
  "image/jpg",
  "image/png",
  "image/webp",
  "image/tiff",
  "image/bmp",
]);

const AI_MAX_BYTES = 20 * 1024 * 1024; // matches FastAPI OCRService limit
const MAX_KAITHI_TEXT_LENGTH = 8000;

export function validateAiImageFile(file: File): string | null {
  if (!AI_ALLOWED_TYPES.has(file.type)) {
    return "Please upload a JPEG, PNG, WebP, TIFF, or BMP image.";
  }

  if (file.size > AI_MAX_BYTES) {
    return "Image must be 20 MB or smaller.";
  }

  if (file.size === 0) {
    return "The selected file is empty.";
  }

  return null;
}

function validateKaithiText(text: string): string | null {
  const trimmed = text.trim();
  if (!trimmed) {
    return null;
  }
  if (trimmed.length > MAX_KAITHI_TEXT_LENGTH) {
    return `Kaithi text must be ${MAX_KAITHI_TEXT_LENGTH} characters or fewer.`;
  }
  return null;
}

export async function translateApi(request: TranslateRequest): Promise<TranslateImageResult> {
  const hasImage = Boolean(request.image);
  const hasText = Boolean(request.kaithiText?.trim());

  if (!hasImage && !hasText) {
    throw new Error("Please upload an image or enter Kaithi text.");
  }

  if (request.image) {
    const imageError = validateAiImageFile(request.image);
    if (imageError) {
      throw new Error(imageError);
    }
  }

  if (request.kaithiText) {
    const textError = validateKaithiText(request.kaithiText);
    if (textError) {
      throw new Error(textError);
    }
  }

  const formData = new FormData();
  if (request.image) {
    formData.append("image", request.image);
  }
  if (request.kaithiText?.trim()) {
    formData.append("kaithi_text", request.kaithiText.trim());
  }

  let response: Response;

  try {
    response = await fetch(getTranslateImageUrl(), {
      method: "POST",
      body: formData,
      credentials: "include",
    });
  } catch {
    throw new Error(
      "Could not reach the AI server. Check that FastAPI is running and NEXT_PUBLIC_AI_API_URL is correct.",
    );
  }

  let data: TranslateImageResponse;

  try {
    data = (await response.json()) as TranslateImageResponse;
  } catch {
    throw new Error("Received an invalid response from the AI server.");
  }

  if (!data.success) {
    throw new Error(data.error ?? "Translation failed.");
  }

  if (!data.hindi_text?.trim()) {
    throw new Error("Translation did not produce any output.");
  }

  return {
    inputType: data.input_type ?? (hasImage && hasText ? "BOTH" : hasImage ? "IMAGE" : "TEXT"),
    kaithiText: data.kaithi_text ?? undefined,
    ocrText: data.ocr_text ?? undefined,
    translatedText: data.hindi_text,
  };
}

/** @deprecated Use translateApi instead */
export async function translateImageApi(file: File): Promise<TranslateImageResult> {
  return translateApi({ image: file });
}
