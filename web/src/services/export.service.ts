import { backendFetch } from "@/lib/api/backend-proxy";
import type { ExportStatistics, TrainingExportRecord } from "@/types/export";

interface BackendExportRecord {
  file_url: string;
  file_name: string;
  language: string;
  validation_score: number | null;
  status: string;
}

function escapeCsvField(value: string): string {
  if (/[",\n\r]/.test(value)) {
    return `"${value.replace(/"/g, '""')}"`;
  }

  return value;
}

function buildExportFilename(format: string): string {
  const date = new Date().toISOString().slice(0, 10);
  return `kaithi-training-dataset-${date}.${format}`;
}

function toExportRecords(records: BackendExportRecord[]): TrainingExportRecord[] {
  return records.map((record) => ({
    fileUrl: record.file_url,
    fileName: record.file_name,
    language: record.language,
    validationScore: record.validation_score,
    status: record.status,
  }));
}

async function fetchExportRecords(): Promise<TrainingExportRecord[]> {
  const response = await backendFetch("/api/datasets/admin/export-records");

  if (!response.ok) {
    const data = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new Error(data?.error ?? "Failed to load export records.");
  }

  const data = (await response.json()) as {
    success: boolean;
    records: BackendExportRecord[];
  };

  return toExportRecords(data.records);
}

export async function getApprovedDataset(): Promise<TrainingExportRecord[]> {
  return fetchExportRecords();
}

export async function getExportStatistics(): Promise<ExportStatistics> {
  const response = await backendFetch("/api/datasets/admin/export-stats");

  if (!response.ok) {
    const data = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new Error(data?.error ?? "Failed to load export statistics.");
  }

  const data = (await response.json()) as {
    success: boolean;
    stats: {
      total_ready: number;
      total_images: number;
      total_text_files: number;
    };
  };

  return {
    totalReady: data.stats.total_ready,
    totalImages: data.stats.total_images,
    totalTextFiles: data.stats.total_text_files,
  };
}

export async function generateJSON(): Promise<{
  content: string;
  filename: string;
  contentType: string;
}> {
  const records = await getApprovedDataset();

  return {
    content: JSON.stringify(records, null, 2),
    filename: buildExportFilename("json"),
    contentType: "application/json; charset=utf-8",
  };
}

export async function generateJSONL(): Promise<{
  content: string;
  filename: string;
  contentType: string;
}> {
  const records = await getApprovedDataset();
  const lines = records.map((record) => JSON.stringify(record));

  return {
    content: lines.join("\n"),
    filename: buildExportFilename("jsonl"),
    contentType: "application/x-ndjson; charset=utf-8",
  };
}

export async function generateCSV(): Promise<{
  content: string;
  filename: string;
  contentType: string;
}> {
  const records = await getApprovedDataset();
  const header = "file_url,file_name,language,validation_score,status";
  const rows = records.map(
    (record) =>
      [
        escapeCsvField(record.fileUrl),
        escapeCsvField(record.fileName),
        escapeCsvField(record.language),
        escapeCsvField(String(record.validationScore ?? "")),
        escapeCsvField(record.status),
      ].join(","),
  );

  return {
    content: [header, ...rows].join("\n"),
    filename: buildExportFilename("csv"),
    contentType: "text/csv; charset=utf-8",
  };
}
