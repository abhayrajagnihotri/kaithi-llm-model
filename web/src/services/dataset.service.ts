import { getStorageProvider } from "@/lib/storage";
import { mapDatasetToDto, mapDatasetsToDto } from "@/lib/mappers/dataset.mapper";
import {
  bulkDeleteDatasetEntries,
  bulkUpdateDatasetStatus,
  createDatasetEntry,
  deleteDatasetEntry,
  findAllDatasets,
  findDatasetById,
  findDatasetsByIds,
  findDatasetsByUserId,
  getDatasetStats,
  updateDatasetEntry,
} from "@/repositories/dataset.repository";
import type { DatasetStatus } from "@/types/dataset";

export async function createDataset(data: {
  userId: string;
  hindiTranslation: string;
  kaithiText?: string | null;
  imageFile?: {
    buffer: Buffer;
    originalName: string;
    mimeType: string;
  };
}) {
  let kaithiImagePath: string | null = null;

  if (data.imageFile) {
    const storage = getStorageProvider();
    kaithiImagePath = await storage.upload({
      buffer: data.imageFile.buffer,
      originalName: data.imageFile.originalName,
      mimeType: data.imageFile.mimeType,
    });
  }

  const record = await createDatasetEntry({
    userId: data.userId,
    hindiTranslation: data.hindiTranslation,
    kaithiText: data.kaithiText ?? null,
    kaithiImagePath,
  });

  return mapDatasetToDto(record);
}

export async function getDatasets() {
  const records = await findAllDatasets();
  return mapDatasetsToDto(records);
}

export async function getUserDatasets(userId: string) {
  const records = await findDatasetsByUserId(userId);
  return mapDatasetsToDto(records);
}

export async function getDatasetById(id: string) {
  const record = await findDatasetById(id);
  return record ? mapDatasetToDto(record) : null;
}

export async function updateDatasetTranslation(
  id: string,
  hindiTranslation: string,
) {
  const record = await updateDatasetEntry(id, { hindiTranslation });
  return record ? mapDatasetToDto(record) : null;
}

export async function updateDatasetStatus(
  id: string,
  status: DatasetStatus,
) {
  const record = await updateDatasetEntry(id, { status });
  return record ? mapDatasetToDto(record) : null;
}

export async function deleteDataset(id: string) {
  const record = await deleteDatasetEntry(id);

  if (record?.kaithiImagePath) {
    const storage = getStorageProvider();
    await storage.delete(record.kaithiImagePath);
  }

  return Boolean(record);
}

export async function bulkDatasetAction(
  ids: string[],
  action: "approve" | "reject" | "delete",
) {
  if (action === "delete") {
    const records = await findDatasetsByIds(ids);
    const storage = getStorageProvider();

    for (const record of records) {
      if (record.kaithiImagePath) {
        await storage.delete(record.kaithiImagePath);
      }
    }

    return bulkDeleteDatasetEntries(ids);
  }

  const status: DatasetStatus = action === "approve" ? "approved" : "rejected";
  return bulkUpdateDatasetStatus(ids, status);
}

export async function getDatasetStatistics(userId?: string) {
  return getDatasetStats(userId);
}
