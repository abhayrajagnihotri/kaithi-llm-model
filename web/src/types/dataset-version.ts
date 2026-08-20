export type DatasetVersionStatus = "DRAFT" | "READY" | "ARCHIVED";

export interface DatasetVersion {
  id: string;
  name: string;
  description: string | null;
  version: string;
  status: DatasetVersionStatus;
  totalRecords: number;
  validRecords: number;
  rejectedRecords: number;
  duplicateRecords: number;
  qualityScore: number | null;
  storagePath: string;
  trainCount: number;
  validationCount: number;
  testCount: number;
  createdBy: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface DatasetVersionDetail extends DatasetVersion {
  sourceUploadIds: string[];
  downloadLinks: Record<string, string | null>;
}

export interface DatasetVersionStats {
  totalVersions: number;
  readyVersions: number;
  draftVersions: number;
  averageQualityScore: number;
}

export interface CreateDatasetVersionPayload {
  name: string;
  description?: string;
  version?: string;
}
