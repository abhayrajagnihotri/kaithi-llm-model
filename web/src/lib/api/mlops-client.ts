import type {
  BaseModelRecord,
  GpuConfigPayload,
  GpuConfiguration,
  GpuLiveStatus,
  ModelDownloadPayload,
} from "@/types/mlops";
import type { RegistryModel } from "@/types/model-registry";
import type { TrainingJob, TrainingJobDetail } from "@/types/training";

function snakeToCamel<T>(obj: Record<string, unknown>): T {
  const result: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(obj)) {
    const camel = key.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase());
    result[camel] = value;
  }
  return result as T;
}

async function parseJson<T>(response: Response): Promise<T> {
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail ?? data.error ?? "Request failed.");
  }
  return data as T;
}

export async function fetchGpuStatus(): Promise<{
  status: GpuLiveStatus;
  configs: GpuConfiguration[];
}> {
  const response = await fetch("/api/admin/gpu/status");
  const data = await parseJson<{
    status: Record<string, unknown>;
    configs: Record<string, unknown>[];
  }>(response);
  return {
    status: snakeToCamel<GpuLiveStatus>(data.status),
    configs: data.configs.map((c) => snakeToCamel<GpuConfiguration>(c)),
  };
}

export async function saveGpuConfig(payload: GpuConfigPayload): Promise<GpuConfiguration> {
  const response = await fetch("/api/admin/gpu/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      id: payload.id,
      name: payload.name,
      provider: payload.provider,
      host: payload.host,
      port: payload.port ?? 22,
      ssh_username: payload.sshUsername,
      ssh_password: payload.sshPassword,
      ssh_private_key: payload.sshPrivateKey,
      api_token: payload.apiToken,
      gpu_type: payload.gpuType,
      cuda_version: payload.cudaVersion,
      memory_capacity_gb: payload.memoryCapacityGb,
      is_default: payload.isDefault ?? false,
    }),
  });
  const data = await parseJson<{ config: Record<string, unknown> }>(response);
  return snakeToCamel<GpuConfiguration>(data.config);
}

export async function validateGpuConnection(configId?: string): Promise<{
  status: GpuLiveStatus;
  configs: GpuConfiguration[];
}> {
  const url = configId
    ? `/api/admin/gpu/validate?config_id=${encodeURIComponent(configId)}`
    : "/api/admin/gpu/validate";
  const response = await fetch(url, { method: "POST" });
  const data = await parseJson<{
    status: Record<string, unknown>;
    configs: Record<string, unknown>[];
  }>(response);
  return {
    status: snakeToCamel<GpuLiveStatus>(data.status),
    configs: data.configs.map((c) => snakeToCamel<GpuConfiguration>(c)),
  };
}

export async function fetchGpuDetails(configId?: string): Promise<Record<string, unknown>> {
  const url = configId
    ? `/api/admin/gpu/details?config_id=${encodeURIComponent(configId)}`
    : "/api/admin/gpu/details";
  const response = await fetch(url);
  const data = await parseJson<{ details: Record<string, unknown> }>(response);
  return data.details;
}

export async function restartModelServer(): Promise<string> {
  const response = await fetch("/api/admin/gpu/restart-model-server", { method: "POST" });
  const data = await parseJson<{ message: string }>(response);
  return data.message;
}

export async function fetchBaseModels(): Promise<BaseModelRecord[]> {
  const response = await fetch("/api/admin/models/base");
  const data = await parseJson<{ models: Record<string, unknown>[] }>(response);
  return data.models.map((m) => snakeToCamel<BaseModelRecord>(m));
}

export async function downloadBaseModel(payload: ModelDownloadPayload): Promise<BaseModelRecord> {
  const response = await fetch("/api/admin/models/download", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: payload.name,
      base_model: payload.baseModel,
      version: payload.version ?? "1.0.0",
    }),
  });
  const data = await parseJson<{ model: Record<string, unknown> }>(response);
  return snakeToCamel<BaseModelRecord>(data.model);
}

export async function deployModelAdmin(modelId: string): Promise<RegistryModel> {
  const response = await fetch("/api/admin/models/deploy", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model_id: modelId }),
  });
  const data = await parseJson<{ model: Record<string, unknown> }>(response);
  return snakeToCamel<RegistryModel>(data.model);
}

export async function pauseTrainingJob(jobId: string): Promise<TrainingJobDetail> {
  const response = await fetch("/api/admin/training/pause", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_id: jobId }),
  });
  const data = await parseJson<{ job: Record<string, unknown> }>(response);
  return snakeToCamel<TrainingJobDetail>(data.job);
}

export async function resumeTrainingJob(jobId: string): Promise<TrainingJobDetail> {
  const response = await fetch("/api/admin/training/resume", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_id: jobId }),
  });
  const data = await parseJson<{ job: Record<string, unknown> }>(response);
  return snakeToCamel<TrainingJobDetail>(data.job);
}

export async function stopTrainingJob(jobId: string): Promise<TrainingJobDetail> {
  const response = await fetch("/api/admin/training/stop", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_id: jobId }),
  });
  const data = await parseJson<{ job: Record<string, unknown> }>(response);
  return snakeToCamel<TrainingJobDetail>(data.job);
}

export async function fetchTrainingLogs(jobId: string): Promise<string> {
  const response = await fetch(`/api/admin/training/logs/${encodeURIComponent(jobId)}`);
  const data = await parseJson<{ logs: string }>(response);
  return data.logs;
}

export async function fetchAdminTrainingStatus(): Promise<{
  active: boolean;
  currentJob: TrainingJob | null;
}> {
  const response = await fetch("/api/admin/training/status");
  const data = await parseJson<{
    active: boolean;
    current_job: Record<string, unknown> | null;
  }>(response);
  return {
    active: data.active,
    currentJob: data.current_job ? snakeToCamel<TrainingJob>(data.current_job) : null,
  };
}
