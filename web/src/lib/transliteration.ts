import Sanscript from "@indic-transliteration/sanscript";

export function romanToDevanagari(text: string): string {
  if (!text.trim()) {
    return "";
  }

  try {
    return Sanscript.t(text.trim(), "itrans", "devanagari");
  } catch {
    return text;
  }
}
