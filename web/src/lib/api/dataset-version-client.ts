import type {
  CreateDatasetVersionPayload,
  DatasetVersion,
  DatasetVersionDetail,
  DatasetVersionStats,
} from "@/types/dataset-version";

function mapVersion(raw: Record<string, unknown>): DatasetVersion {
  return {
    id: String(raw.id),
    name: String(raw.name),
    description: (raw.description as string | null) ?? null,
    version: String(raw.version),
    status: raw.status as DatasetVersion["status"],
    totalRecords: Number(raw.total_records ?? 0),
    validRecords: Number(raw.valid_records ?? 0),
    rejectedRecords: Number(raw.rejected_records ?? 0),
    duplicateRecords: Number(raw.duplicate_records ?? 0),
    qualityScore: raw.quality_score == null ? null : Number(raw.quality_score),
    storagePath: String(raw.storage_path ?? ""),
    trainCount: Number(raw.train_count ?? 0),
    validationCount: Number(raw.validation_count ?? 0),
    testCount: Number(raw.test_count ?? 0),
    createdBy: (raw.created_by as string | null) ?? null,
    createdAt: String(raw.created_at),
    updatedAt: String(raw.updated_at),
  };
}

async function parse<T>(response: Response): Promise<T> {
  const data = (await response.json().catch(() => null)) as
    | (T & { error?: string; success?: boolean })
    | null;
  if (!response.ok || !data || data.success === false) {
    throw new Error(data?.error ?? "Request failed.");
  }
  return data;
}

export async function fetchDatasetVersions(): Promise<DatasetVersion[]> {
  const response = await fetch("/api/admin/datasets/versions", { credentials: "include" });
  const data = await parse<{ versions: Record<string, unknown>[] }>(response);
  return data.versions.map(mapVersion);
}

export async function fetchDatasetVersionStats(): Promise<DatasetVersionStats> {
  const response = await fetch("/api/admin/datasets/versions/stats", { credentials: "include" });
  const data = await parse<{
    total_versions: number;
    ready_versions: number;
    draft_versions: number;
    average_quality_score: number;
  }>(response);
  return {
    totalVersions: data.total_versions,
    readyVersions: data.ready_versions,
    draftVersions: data.draft_versions,
    averageQualityScore: data.average_quality_score,
  };
}

export async function fetchDatasetVersion(id: string): Promise<DatasetVersionDetail> {
  const response = await fetch(`/api/admin/datasets/versions/${id}`, { credentials: "include" });
  const data = await parse<{
    version: Record<string, unknown>;
    source_upload_ids: string[];
    download_links: Record<string, string | null>;
  }>(response);
  return {
    ...mapVersion(data.version),
    sourceUploadIds: data.source_upload_ids ?? [],
    downloadLinks: data.download_links ?? {},
  };
}

export async function createDatasetVersion(
  payload: CreateDatasetVersionPayload,
): Promise<DatasetVersion> {
  const response = await fetch("/api/admin/datasets/versions", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await parse<{ version: Record<string, unknown> }>(response);
  return mapVersion(data.version);
}

export async function markDatasetVersionReady(id: string): Promise<DatasetVersion> {
  const response = await fetch(`/api/admin/datasets/versions/${id}/ready`, {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<{ version: Record<string, unknown> }>(response);
  return mapVersion(data.version);
}

export async function deleteDatasetVersion(id: string): Promise<void> {
  const response = await fetch(`/api/admin/datasets/versions/${id}`, {
    method: "DELETE",
    credentials: "include",
  });
  await parse<{ message: string }>(response);
}
