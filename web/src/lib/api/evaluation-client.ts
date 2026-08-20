import type {
  EvaluableModel,
  EvaluationJob,
  EvaluationMetrics,
  StartEvaluationPayload,
} from "@/types/evaluation";

function mapMetrics(raw: Record<string, unknown> | null | undefined): EvaluationMetrics | null {
  if (!raw) return null;
  return {
    model: String(raw.model ?? ""),
    dataset: String(raw.dataset ?? ""),
    accuracy: Number(raw.accuracy ?? 0),
    characterAccuracy:
      raw.character_accuracy == null ? undefined : Number(raw.character_accuracy),
    exactMatchAccuracy:
      raw.exact_match_accuracy == null ? undefined : Number(raw.exact_match_accuracy),
    bleuScore: raw.bleu_score == null ? undefined : Number(raw.bleu_score),
    samples: Number(raw.samples ?? 0),
    failedSamples: raw.failed_samples == null ? undefined : Number(raw.failed_samples),
    status: String(raw.status ?? ""),
    cer: raw.cer == null ? undefined : Number(raw.cer),
    wer: raw.wer == null ? undefined : Number(raw.wer),
  };
}

function mapModel(raw: Record<string, unknown>): EvaluableModel {
  return {
    id: String(raw.id),
    modelName: String(raw.model_name ?? ""),
    version: String(raw.version ?? ""),
    path: String(raw.path ?? ""),
    accuracy: Number(raw.accuracy ?? 0),
    status: String(raw.status ?? ""),
    evaluationReportPath: (raw.evaluation_report_path as string | null) ?? null,
    createdAt: String(raw.created_at ?? ""),
  };
}

function mapJob(raw: Record<string, unknown>): EvaluationJob {
  return {
    id: String(raw.id),
    evaluationId: String(raw.evaluation_id),
    modelId: String(raw.model_id),
    modelVersion: String(raw.model_version ?? ""),
    evaluationDataset: String(raw.evaluation_dataset ?? ""),
    status: raw.status as EvaluationJob["status"],
    progress: Number(raw.progress ?? 0),
    reportStatus: (raw.report_status as EvaluationJob["reportStatus"]) ?? null,
    reportPath: (raw.report_path as string | null) ?? null,
    metrics: mapMetrics(raw.metrics as Record<string, unknown> | null),
    startedAt: (raw.started_at as string | null) ?? null,
    completedAt: (raw.completed_at as string | null) ?? null,
    errorMessage: (raw.error_message as string | null) ?? null,
    createdAt: String(raw.created_at ?? ""),
  };
}

async function parse<T>(response: Response): Promise<T> {
  const data = (await response.json().catch(() => null)) as
    | (T & { error?: string; success?: boolean; detail?: string })
    | null;
  if (!response.ok || !data || data.success === false) {
    throw new Error(data?.error ?? data?.detail ?? "Request failed.");
  }
  return data;
}

export async function fetchEvaluableModels(): Promise<EvaluableModel[]> {
  const response = await fetch("/api/admin/evaluation/models", { credentials: "include" });
  const data = await parse<{ models: Record<string, unknown>[] }>(response);
  return data.models.map(mapModel);
}

export async function fetchEvaluationJobs(): Promise<EvaluationJob[]> {
  const response = await fetch("/api/admin/evaluation/jobs", { credentials: "include" });
  const data = await parse<{ jobs: Record<string, unknown>[] }>(response);
  return data.jobs.map(mapJob);
}

export async function fetchEvaluationJob(id: string): Promise<EvaluationJob> {
  const response = await fetch(`/api/admin/evaluation/jobs/${id}`, { credentials: "include" });
  const data = await parse<{ job: Record<string, unknown> }>(response);
  return mapJob(data.job);
}

export async function startEvaluation(
  payload: StartEvaluationPayload,
): Promise<EvaluationJob> {
  const response = await fetch("/api/admin/evaluation/start", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model_version: payload.modelVersion,
      evaluation_dataset: payload.evaluationDataset,
    }),
  });
  const data = await parse<{ evaluation_id: string; status: string }>(response);
  return fetchEvaluationJob(data.evaluation_id);
}
