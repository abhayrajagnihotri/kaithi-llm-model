import {
  findApprovedDatasets,
  getApprovedExportStats,
} from "@/repositories/dataset.repository";
import type { ExportStatistics, TrainingExportRecord } from "@/types/export";

function toExportRecords(
  datasets: { kaithiImagePath: string | null; hindiTranslation: string }[],
): TrainingExportRecord[] {
  return datasets.map((dataset) => ({
    image: dataset.kaithiImagePath,
    translation: dataset.hindiTranslation,
  }));
}

function escapeCsvField(value: string): string {
  if (/[",\n\r]/.test(value)) {
    return `"${value.replace(/"/g, '""')}"`;
  }

  return value;
}

function buildExportFilename(format: string): string {
  const date = new Date().toISOString().slice(0, 10);
  return `kaithi-approved-dataset-${date}.${format}`;
}

export async function getApprovedDataset(): Promise<TrainingExportRecord[]> {
  const datasets = await findApprovedDatasets();
  return toExportRecords(datasets);
}

export async function getExportStatistics(): Promise<ExportStatistics> {
  const stats = await getApprovedExportStats();

  return {
    totalApproved: stats.totalApproved,
    totalImages: stats.totalImages,
    totalTranslations: stats.totalTranslations,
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
  const lines = records.map((record) =>
    JSON.stringify({
      image: record.image ?? "",
      translation: record.translation,
    }),
  );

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
  const header = "image,translation";
  const rows = records.map(
    (record) =>
      `${escapeCsvField(record.image ?? "")},${escapeCsvField(record.translation)}`,
  );

  return {
    content: [header, ...rows].join("\n"),
    filename: buildExportFilename("csv"),
    contentType: "text/csv; charset=utf-8",
  };
}
