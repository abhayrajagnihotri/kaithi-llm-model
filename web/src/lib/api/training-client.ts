import type {
  StartTrainingPayload,
  TrainingJob,
  TrainingJobDetail,
} from "@/types/training";

function mapJob(raw: Record<string, unknown>): TrainingJob {
  return {
    id: String(raw.id),
    jobId: String(raw.job_id),
    datasetCount: Number(raw.dataset_count ?? 0),
    datasetVersion: String(raw.dataset_version ?? ""),
    datasetVersionId: (raw.dataset_version_id as string | null) ?? null,
    status: raw.status as TrainingJob["status"],
    progress: Number(raw.progress ?? 0),
    modelVersion: String(raw.model_version ?? ""),
    modelName: (raw.model_name as string | null) ?? null,
    trainingType: (raw.training_type as string | null) ?? null,
    accuracyScore: raw.accuracy_score == null ? null : Number(raw.accuracy_score),
    createdBy: (raw.created_by as string | null) ?? null,
    checkpointPath: (raw.checkpoint_path as string | null) ?? null,
    modelOutputPath: (raw.model_output_path as string | null) ?? null,
    gpuInstanceId: (raw.gpu_instance_id as string | null) ?? null,
    displayStatus: (raw.display_status as string | null) ?? null,
    failureReason: (raw.failure_reason as string | null) ?? null,
    retryCount: raw.retry_count == null ? null : Number(raw.retry_count),
    lastError: (raw.last_error as string | null) ?? null,
    gpuUtilizationPct:
      raw.gpu_utilization_pct == null ? null : Number(raw.gpu_utilization_pct),
    memoryUsedMb: raw.memory_used_mb == null ? null : Number(raw.memory_used_mb),
    durationSeconds:
      raw.duration_seconds == null ? null : Number(raw.duration_seconds),
    currentStep: raw.current_step == null ? null : Number(raw.current_step),
    totalSteps: raw.total_steps == null ? null : Number(raw.total_steps),
    currentEpoch: raw.current_epoch == null ? null : Number(raw.current_epoch),
    currentLoss: raw.current_loss == null ? null : Number(raw.current_loss),
    gpuConfigId: (raw.gpu_config_id as string | null) ?? null,
    cloudProviderId: (raw.cloud_provider_id as string | null) ?? null,
    gpuCatalogId: (raw.gpu_catalog_id as string | null) ?? null,
    provider: (raw.provider as string | null) ?? null,
    gpuType: (raw.gpu_type as string | null) ?? null,
    estimatedCostUsd: raw.estimated_cost_usd == null ? null : Number(raw.estimated_cost_usd),
    totalEpochs: raw.total_epochs == null ? null : Number(raw.total_epochs),
    estimatedCompletionAt: (raw.estimated_completion_at as string | null) ?? null,
    createdAt: (raw.created_at as string | null) ?? null,
    startedAt: (raw.started_at as string | null) ?? null,
    completedAt: (raw.completed_at as string | null) ?? null,
    errorMessage: (raw.error_message as string | null) ?? null,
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

export async function fetchTrainingJobs(): Promise<TrainingJob[]> {
  const response = await fetch("/api/admin/training/jobs", { credentials: "include" });
  const data = await parse<{ jobs: Record<string, unknown>[] }>(response);
  return data.jobs.map(mapJob);
}

export async function fetchTrainingJob(id: string): Promise<TrainingJobDetail> {
  const response = await fetch(`/api/admin/training/jobs/${id}`, { credentials: "include" });
  const data = await parse<{ job: Record<string, unknown> }>(response);
  const job = mapJob(data.job);
  return {
    ...job,
    trainingLogs: (data.job.training_logs as string | null) ?? null,
    datasetIds: (data.job.dataset_ids as string[]) ?? [],
  };
}

export async function startModelTraining(
  payload: StartTrainingPayload,
): Promise<TrainingJob> {
  const trainingConfig = payload.trainingConfig
    ? {
        epochs: payload.trainingConfig.epochs,
        batch_size: payload.trainingConfig.batchSize,
        learning_rate: payload.trainingConfig.learningRate,
        max_seq_length: payload.trainingConfig.maxSeqLength,
        lora_rank: payload.trainingConfig.loraRank,
        lora_alpha: payload.trainingConfig.loraAlpha,
        lora_dropout: payload.trainingConfig.loraDropout,
        use_qlora: payload.trainingConfig.useQlora,
        base_model: payload.trainingConfig.baseModel,
      }
    : undefined;

  const response = await fetch("/api/admin/training/start", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model_name: payload.modelName,
      dataset_version: payload.datasetVersion,
      training_config: trainingConfig,
      cloud_provider_id: payload.cloudProviderId,
      gpu_catalog_id: payload.gpuCatalogId,
      gpu_instance_id: payload.gpuInstanceId,
    }),
  });
  const data = await parse<{ job: Record<string, unknown> }>(response);
  return mapJob(data.job);
}

export async function createTrainingJob(
  payload: StartTrainingPayload,
): Promise<TrainingJob> {
  return startModelTraining(payload);
}

export async function fetchTrainingJobLogs(id: string): Promise<string> {
  const response = await fetch(`/api/admin/training/jobs/${id}/logs`, {
    credentials: "include",
  });
  const data = await parse<{ logs: string }>(response);
  return data.logs;
}

export async function downloadTrainingModel(id: string): Promise<string> {
  const response = await fetch(`/api/admin/training/jobs/${id}/model/download`, {
    credentials: "include",
  });
  const data = await parse<{ download_url: string }>(response);
  return data.download_url;
}

export async function resumeTrainingJobApi(id: string): Promise<TrainingJob> {
  const response = await fetch(`/api/admin/training/jobs/${id}/resume`, {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<{ job: Record<string, unknown> }>(response);
  return mapJob(data.job);
}

export async function cancelTrainingJob(id: string): Promise<TrainingJob> {
  const response = await fetch(`/api/admin/training/jobs/${id}/cancel`, {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<{ job: Record<string, unknown> }>(response);
  return mapJob(data.job);
}
