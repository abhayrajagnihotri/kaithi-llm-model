export interface TrainingExportRecord {
  image: string | null;
  translation: string;
}

export interface ExportStatistics {
  totalApproved: number;
  totalImages: number;
  totalTranslations: number;
}

export type ExportFormat = "json" | "jsonl" | "csv";
