import type { DatasetEntry, DatasetStats, DatasetUploadResult } from "@/types/dataset";

async function parseBackendJson<T>(response: Response): Promise<T> {
  const data = (await response.json()) as T & { error?: string; success?: boolean };

  if (!response.ok || data.success === false) {
    throw new Error(data.error ?? "Request failed.");
  }

  return data;
}

function mapDataset(raw: Record<string, unknown>): DatasetEntry {
  return {
    id: String(raw.id),
    userId: String(raw.user_id),
    fileName: String(raw.file_name),
    fileUrl: String(raw.file_url),
    fileType: String(raw.file_type),
    language: String(raw.language),
    status: raw.status as DatasetEntry["status"],
    uploadStatus: (raw.upload_status as DatasetEntry["uploadStatus"]) ?? null,
    score: typeof raw.score === "number" ? raw.score : null,
    validationScore:
      typeof raw.validation_score === "number" ? raw.validation_score : null,
    errorMessage:
      typeof raw.error_message === "string" ? raw.error_message : null,
    processingStage:
      typeof raw.processing_stage === "string" ? raw.processing_stage : null,
    createdAt: String(raw.created_at),
    updatedAt: String(raw.updated_at),
  };
}

export type DatasetUploadMode = "separate" | "combined";

export interface DatasetUploadPayload {
  uploadMode: DatasetUploadMode;
  /** Kaithi script file or combined Kaithi + Hindi file */
  file?: File;
  /** Hindi reference file (separate mode only) */
  hindiFile?: File;
  hindiText?: string;
  kaithiText?: string;
  language?: string;
}

export async function uploadDatasetApi({
  uploadMode,
  file,
  hindiFile,
  hindiText,
  kaithiText,
  language = "kaithi",
}: DatasetUploadPayload): Promise<DatasetUploadResult> {
  const formData = new FormData();
  formData.append("upload_mode", uploadMode);
  formData.append("language", language);

  if (file) {
    formData.append("file", file);
  }
  if (hindiFile) {
    formData.append("hindi_file", hindiFile);
  }
  if (kaithiText) {
    formData.append("kaithi_text", kaithiText);
  }
  if (hindiText) {
    formData.append("hindi_text", hindiText);
  }

  const response = await fetch("/api/datasets/upload", {
    method: "POST",
    credentials: "include",
    body: formData,
  });

  const data = await response.json();

  if (!response.ok || !data.success) {
    throw new Error(data.error ?? "Upload failed.");
  }

  return {
    success: true,
    datasetId: data.dataset_id,
    status: data.status ?? null,
    fileUrl: data.file_url ?? null,
    message: data.message,
  };
}

export async function fetchUserDatasets(): Promise<DatasetEntry[]> {
  const response = await fetch("/api/datasets", { credentials: "include" });
  const data = await parseBackendJson<{ datasets: Record<string, unknown>[] }>(response);
  return data.datasets.map(mapDataset);
}

export async function fetchDatasetById(id: string): Promise<DatasetEntry> {
  const response = await fetch(`/api/datasets/${id}`, { credentials: "include" });
  const data = await parseBackendJson<{ dataset: Record<string, unknown> }>(response);
  return mapDataset(data.dataset);
}

export async function fetchDatasetStats(): Promise<DatasetStats> {
  const response = await fetch("/api/datasets/statistics", { credentials: "include" });
  const data = await parseBackendJson<{
    total_uploaded: number;
    processing: number;
    ready_for_training: number;
    failed: number;
    used_for_training: number;
  }>(response);

  return {
    total: data.total_uploaded,
    uploaded: Math.max(0, data.total_uploaded - data.processing - data.ready_for_training - data.failed - data.used_for_training),
    processing: data.processing,
    ready: data.ready_for_training,
    failed: data.failed,
    usedForTraining: data.used_for_training,
  };
}
