import type { RegistryModel } from "@/types/model-registry";

function mapModel(raw: Record<string, unknown>): RegistryModel {
  return {
    id: String(raw.id),
    modelName: String(raw.model_name ?? ""),
    version: String(raw.version ?? ""),
    trainingJobId: (raw.training_job_id as string | null) ?? null,
    datasetVersion: (raw.dataset_version as string | null) ?? null,
    baseModel: (raw.base_model as string | null) ?? null,
    trainingStatus: (raw.training_status as string | null) ?? null,
    checkpointPath: (raw.checkpoint_path as string | null) ?? null,
    gpuUsed: (raw.gpu_used as string | null) ?? null,
    trainingLogs: (raw.training_logs as string | null) ?? null,
    deploymentStatus: (raw.deployment_status as string | null) ?? null,
    path: String(raw.path ?? ""),
    accuracy: Number(raw.accuracy ?? 0),
    evaluationReportPath: (raw.evaluation_report_path as string | null) ?? null,
    status: raw.status as RegistryModel["status"],
    createdAt: String(raw.created_at ?? ""),
    updatedAt: String(raw.updated_at ?? ""),
    deployedAt: (raw.deployed_at as string | null) ?? null,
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

export async function fetchRegistryModels(): Promise<RegistryModel[]> {
  const response = await fetch("/api/admin/models", { credentials: "include" });
  const data = await parse<{ models: Record<string, unknown>[] }>(response);
  return data.models.map(mapModel);
}

export async function fetchRegistryModel(id: string): Promise<RegistryModel> {
  const response = await fetch(`/api/admin/models/${id}`, { credentials: "include" });
  const data = await parse<{ model: Record<string, unknown> }>(response);
  return mapModel(data.model);
}

export async function fetchActiveModel(): Promise<RegistryModel | null> {
  const response = await fetch("/api/admin/models/active", { credentials: "include" });
  const data = await parse<{ model: Record<string, unknown> | null }>(response);
  return data.model ? mapModel(data.model) : null;
}

export async function approveModel(id: string): Promise<RegistryModel> {
  const response = await fetch(`/api/admin/models/${id}/approve`, {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<{ model: Record<string, unknown> }>(response);
  return mapModel(data.model);
}

export async function deployModel(id: string): Promise<RegistryModel> {
  const response = await fetch(`/api/admin/models/${id}/deploy`, {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<{ model: Record<string, unknown> }>(response);
  return mapModel(data.model);
}

export async function archiveModel(id: string): Promise<RegistryModel> {
  const response = await fetch(`/api/admin/models/${id}/archive`, {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<{ model: Record<string, unknown> }>(response);
  return mapModel(data.model);
}
