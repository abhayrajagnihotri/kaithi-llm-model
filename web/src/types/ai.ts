export interface TranslateImageSuccess {
  success: true;
  ocr_text: string;
  translated_text: string;
  error?: null;
}

export interface TranslateImageFailure {
  success: false;
  ocr_text?: null;
  translated_text?: null;
  error: string;
}

export type TranslateImageResponse = TranslateImageSuccess | TranslateImageFailure;

export interface TranslateImageResult {
  ocrText: string;
  translatedText: string;
}
