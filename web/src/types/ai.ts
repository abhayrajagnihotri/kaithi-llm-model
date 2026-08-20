export type TranslationInputType = "IMAGE" | "TEXT" | "BOTH";

export interface TranslateImageSuccess {
  success: true;
  input_type: TranslationInputType;
  kaithi_text?: string | null;
  ocr_text?: string | null;
  hindi_text: string;
  model_version?: string;
  error?: null;
}

export interface TranslateImageFailure {
  success: false;
  input_type?: null;
  kaithi_text?: null;
  ocr_text?: null;
  hindi_text?: null;
  error: string;
}

export type TranslateImageResponse = TranslateImageSuccess | TranslateImageFailure;

export interface TranslateImageResult {
  inputType: TranslationInputType;
  kaithiText?: string;
  ocrText?: string;
  translatedText: string;
}

export interface TranslateRequest {
  image?: File;
  kaithiText?: string;
}
