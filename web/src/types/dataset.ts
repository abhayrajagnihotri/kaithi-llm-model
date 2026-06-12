export type DatasetStatus = "pending" | "approved" | "rejected";

export interface DatasetEntry {
  id: string;
  userId: string;
  uploadedBy: string;
  userName: string;
  userEmail: string;
  role: "user" | "admin";
  kaithiImagePath?: string | null;
  kaithiImage?: string | null;
  kaithiText?: string | null;
  hindiTranslation: string;
  status: DatasetStatus;
  createdAt: string;
  updatedAt: string;
}

export interface CreateDatasetInput {
  kaithiText?: string;
  hindiTranslation: string;
}

export interface UpdateDatasetInput {
  hindiTranslation?: string;
  status?: DatasetStatus;
}

export interface DatasetStats {
  total: number;
  pending: number;
  approved: number;
  rejected: number;
}

export type DatasetStatusFilter = "all" | DatasetStatus;

export interface BulkDatasetAction {
  ids: string[];
  action: "approve" | "reject" | "delete";
}
