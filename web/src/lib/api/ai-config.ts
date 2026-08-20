const FALLBACK_AI_API_URL = "http://localhost:8000";

/**
 * Base URL for the FastAPI AI backend (OCR + translation).
 * Set via NEXT_PUBLIC_AI_API_URL in .env.local / deployment env.
 */
export function getAiApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_AI_API_URL?.trim();

  if (!configured) {
    if (process.env.NODE_ENV === "production") {
      console.warn(
        "NEXT_PUBLIC_AI_API_URL is not set. AI features may fail in production.",
      );
    }
    return FALLBACK_AI_API_URL;
  }

  return configured.replace(/\/+$/, "");
}

export function getTranslateImageUrl(): string {
  return "/api/translate/image";
}

export function getTranslateTextUrl(): string {
  return "/api/translate/text";
}
