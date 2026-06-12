import type { DatasetWithUser } from "@/repositories/dataset.repository";
import type { DatasetEntry } from "@/types/dataset";

export function mapDatasetToDto(record: DatasetWithUser): DatasetEntry {
  return {
    id: record.id,
    userId: record.userId,
    uploadedBy: record.userId,
    userName: record.user.name,
    userEmail: record.user.email,
    role: record.user.role,
    kaithiImagePath: record.kaithiImagePath,
    kaithiImage: record.kaithiImagePath,
    kaithiText: record.kaithiText,
    hindiTranslation: record.hindiTranslation,
    status: record.status,
    createdAt: record.createdAt.toISOString(),
    updatedAt: record.updatedAt.toISOString(),
  };
}

export function mapDatasetsToDto(records: DatasetWithUser[]): DatasetEntry[] {
  return records.map(mapDatasetToDto);
}
