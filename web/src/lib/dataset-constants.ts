export const MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024; // 5 MB

export const ALLOWED_IMAGE_TYPES = [
  "image/jpeg",
  "image/jpg",
  "image/png",
  "image/webp",
] as const;

export const ALLOWED_IMAGE_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp"];

export const ALLOWED_TEXT_EXTENSIONS = [".txt", ".json", ".jsonl"];

export const ALLOWED_COMBINED_EXTENSIONS = [".txt", ".json", ".jsonl", ".pdf"];

export const DATASET_PAGE_SIZE = 8;
