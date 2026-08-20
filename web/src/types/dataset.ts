export type DatasetStatus =
  | "UPLOADED"
  | "PROCESSING"
  | "READY_FOR_TRAINING"
  | "FAILED"
  | "USED_FOR_TRAINING";

export type UploadStatus = "PENDING" | "SUCCESS" | "FAILED";

export interface DatasetEntry {
  id: string;
  userId: string;
  fileName: string;
  fileUrl: string;
  fileType: string;
  language: string;
  status: DatasetStatus;
  uploadStatus?: UploadStatus | null;
  score?: number | null;
  validationScore?: number | null;
  errorMessage?: string | null;
  processingStage?: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface DatasetStats {
  total: number;
  uploaded: number;
  processing: number;
  ready: number;
  failed: number;
  usedForTraining: number;
}

export type DatasetStatusFilter = "all" | DatasetStatus;

export interface DatasetUploadResult {
  success: boolean;
  datasetId?: string | null;
  status?: string | null;
  fileUrl?: string | null;
  message?: string | null;
  error?: string | null;
}
