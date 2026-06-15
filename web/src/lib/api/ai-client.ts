import { getTranslateImageUrl } from "@/lib/api/ai-config";
import type { TranslateImageResponse, TranslateImageResult } from "@/types/ai";

const AI_ALLOWED_TYPES = new Set([
  "image/jpeg",
  "image/jpg",
  "image/png",
  "image/webp",
  "image/tiff",
  "image/bmp",
]);

const AI_MAX_BYTES = 20 * 1024 * 1024; // matches FastAPI OCRService limit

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

export async function translateImageApi(file: File): Promise<TranslateImageResult> {
  const validationError = validateAiImageFile(file);
  if (validationError) {
    throw new Error(validationError);
  }

  const formData = new FormData();
  formData.append("image", file);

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

  if (!data.ocr_text?.trim()) {
    throw new Error("OCR did not extract any text from the image.");
  }

  return {
    ocrText: data.ocr_text,
    translatedText: data.translated_text ?? "",
  };
}
