export type TrainingJobStatus =
  | "CREATED"
  | "DATASET_PREPARATION"
  | "LOADING_MODEL"
  | "TRAINING_RUNNING"
  | "PAUSED"
  | "EVALUATION"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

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
  currentStep: number | null;
  totalSteps: number | null;
  currentEpoch: number | null;
  currentLoss: number | null;
  gpuConfigId: string | null;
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
}
