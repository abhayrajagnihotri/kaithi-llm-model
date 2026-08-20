export type ModelRegistryStatus =
  | "TRAINED"
  | "EVALUATION_PENDING"
  | "EVALUATION_RUNNING"
  | "EVALUATION_COMPLETED"
  | "APPROVED"
  | "NEEDS_REVIEW"
  | "DEPLOYED"
  | "PRODUCTION"
  | "ARCHIVED"
  | "STAGING";

export interface RegistryModel {
  id: string;
  modelName: string;
  version: string;
  trainingJobId: string | null;
  datasetVersion: string | null;
  baseModel: string | null;
  trainingStatus: string | null;
  checkpointPath: string | null;
  gpuUsed: string | null;
  trainingLogs: string | null;
  deploymentStatus: string | null;
  path: string;
  accuracy: number;
  evaluationReportPath: string | null;
  status: ModelRegistryStatus;
  createdAt: string;
  updatedAt: string;
  deployedAt: string | null;
}
