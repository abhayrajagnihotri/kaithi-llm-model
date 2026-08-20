export interface TrainingExportRecord {
  fileUrl: string;
  fileName: string;
  language: string;
  validationScore: number | null;
  status: string;
}

export interface ExportStatistics {
  totalReady: number;
  totalImages: number;
  totalTextFiles: number;
}

export type ExportFormat = "json" | "jsonl" | "csv";
