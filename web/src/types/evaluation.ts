export type EvaluationJobStatus = "queued" | "running" | "completed" | "failed";
export type EvaluationReportStatus = "passed" | "needs_review";

export interface EvaluationMetrics {
  model: string;
  dataset: string;
  accuracy: number;
  characterAccuracy?: number;
  exactMatchAccuracy?: number;
  bleuScore?: number;
  samples: number;
  failedSamples?: number;
  status: EvaluationReportStatus | string;
  cer?: number;
  wer?: number;
}

export interface EvaluableModel {
  id: string;
  modelName: string;
  version: string;
  path: string;
  accuracy: number;
  status: string;
  evaluationReportPath: string | null;
  createdAt: string;
}

export interface EvaluationJob {
  id: string;
  evaluationId: string;
  modelId: string;
  modelVersion: string;
  evaluationDataset: string;
  status: EvaluationJobStatus;
  progress: number;
  reportStatus: EvaluationReportStatus | null;
  reportPath: string | null;
  metrics: EvaluationMetrics | null;
  startedAt: string | null;
  completedAt: string | null;
  errorMessage: string | null;
  createdAt: string;
}

export interface StartEvaluationPayload {
  modelVersion: string;
  evaluationDataset: string;
}
