export type TrainingJobStatus =
  | "CREATED"
  | "PROVISIONING_GPU"
  | "CONFIGURING_ENVIRONMENT"
  | "DATASET_PREPARATION"
  | "LOADING_MODEL"
  | "STARTING_TRAINING"
  | "TRAINING_RUNNING"
  | "UPLOADING_MODEL"
  | "PAUSED"
  | "EVALUATION"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED"
  | "CLEANING_RESOURCE";

export interface TrainingConfig {
  epochs?: number;
  batchSize?: number;
  learningRate?: number;
  maxSeqLength?: number;
  loraRank?: number;
  loraAlpha?: number;
  loraDropout?: number;
  useQlora?: boolean;
  baseModel?: string;
  checkpointFrequency?: number;
}

export interface TrainingJob {
  id: string;
  jobId: string;
  datasetCount: number;
  datasetVersion: string;
  datasetVersionId: string | null;
  status: TrainingJobStatus;
  progress: number;
  modelVersion: string;
  modelName: string | null;
  trainingType: string | null;
  accuracyScore: number | null;
  createdBy: string | null;
  checkpointPath: string | null;
  modelOutputPath: string | null;
  gpuInstanceId: string | null;
  displayStatus: string | null;
  failureReason: string | null;
  retryCount: number | null;
  lastError: string | null;
  gpuUtilizationPct: number | null;
  memoryUsedMb: number | null;
  durationSeconds: number | null;
  currentStep: number | null;
  totalSteps: number | null;
  currentEpoch: number | null;
  currentLoss: number | null;
  gpuConfigId: string | null;
  cloudProviderId: string | null;
  gpuCatalogId: string | null;
  provider: string | null;
  gpuType: string | null;
  estimatedCostUsd: number | null;
  totalEpochs: number | null;
  estimatedCompletionAt: string | null;
  createdAt: string | null;
  startedAt: string | null;
  completedAt: string | null;
  errorMessage: string | null;
}

export interface TrainingJobDetail extends TrainingJob {
  trainingLogs: string | null;
  datasetIds: string[];
}

export interface StartTrainingPayload {
  modelName: string;
  datasetVersion: string;
  trainingConfig?: TrainingConfig;
  cloudProviderId?: string;
  gpuCatalogId?: string;
  gpuInstanceId?: string;
}
