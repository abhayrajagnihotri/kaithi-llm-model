import type {
  BootstrapLogEntry,
  GpuHealth,
  GpuInstance,
  GpuLifecycleProvider,
  GpuMetrics,
  GpuPurpose,
} from "@/types/cloud-gpu";

async function parse<T>(response: Response): Promise<T> {
  const data = (await response.json().catch(() => null)) as
    | (T & { error?: string; detail?: string; success?: boolean })
    | null;
  if (!response.ok || !data || data.success === false) {
    throw new Error(
      (data as { error?: string; detail?: string })?.error ??
        (data as { detail?: string })?.detail ??
        "Request failed.",
    );
  }
  return data;
}

export interface CreateGpuPayload {
  provider: string;
  catalogId?: string;
  instanceType?: string;
  region?: string;
  gpuType?: string;
  name?: string;
  purpose?: GpuPurpose;
}

export async function listGpus(includeTerminated = false): Promise<GpuInstance[]> {
  const response = await fetch(
    `/api/gpu/list?include_terminated=${includeTerminated ? "true" : "false"}`,
    { credentials: "include" },
  );
  const data = await parse<{ instances?: Record<string, unknown>[] }>(response);
  return (data.instances ?? []).map(mapInstance);
}

export interface ProviderValidation {
  ok: boolean;
  message: string;
  details: Record<string, unknown>;
}

export async function validateProvider(provider: string): Promise<ProviderValidation> {
  const response = await fetch(
    `/api/gpu/providers/${encodeURIComponent(provider)}/validate`,
    { method: "POST", credentials: "include" },
  );
  const data = await parse<{ ok: boolean; message: string; details: Record<string, unknown> }>(
    response,
  );
  return { ok: Boolean(data.ok), message: String(data.message), details: data.details ?? {} };
}

export async function listGpuProviders(): Promise<GpuLifecycleProvider[]> {
  const response = await fetch("/api/gpu/providers", { credentials: "include" });
  const data = await parse<{ providers?: Record<string, unknown>[] }>(response);
  return (data.providers ?? []).map((p) => ({
    provider: String(p.provider),
    configured: Boolean(p.configured),
  }));
}

export async function createGpu(payload: CreateGpuPayload): Promise<GpuInstance> {
  const response = await fetch("/api/gpu/create", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      provider: payload.provider,
      catalog_id: payload.catalogId,
      instance_type: payload.instanceType,
      region: payload.region,
      gpu_type: payload.gpuType,
      name: payload.name,
      purpose: payload.purpose ?? "TRAINING",
    }),
  });
  const data = await parse<{ instance: Record<string, unknown> }>(response);
  return mapInstance(data.instance);
}

export async function getGpu(id: string): Promise<GpuInstance> {
  const response = await fetch(`/api/gpu/${encodeURIComponent(id)}`, {
    credentials: "include",
  });
  const data = await parse<{ instance: Record<string, unknown> }>(response);
  return mapInstance(data.instance);
}

async function lifecycleAction(id: string, action: "start" | "stop" | "restart"): Promise<GpuInstance> {
  const response = await fetch(`/api/gpu/${encodeURIComponent(id)}/${action}`, {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<{ instance: Record<string, unknown> }>(response);
  return mapInstance(data.instance);
}

export const startGpu = (id: string) => lifecycleAction(id, "start");
export const stopGpu = (id: string) => lifecycleAction(id, "stop");
export const restartGpu = (id: string) => lifecycleAction(id, "restart");

export async function deleteGpu(id: string): Promise<GpuInstance> {
  const response = await fetch(`/api/gpu/${encodeURIComponent(id)}`, {
    method: "DELETE",
    credentials: "include",
  });
  const data = await parse<{ instance: Record<string, unknown> }>(response);
  return mapInstance(data.instance);
}

export async function gpuMetrics(id: string): Promise<GpuMetrics> {
  const response = await fetch(`/api/gpu/${encodeURIComponent(id)}/metrics`, {
    credentials: "include",
  });
  const data = await parse<{ metrics: Record<string, unknown> }>(response);
  const m = data.metrics;
  return {
    available: Boolean(m.available),
    message: m.message ? String(m.message) : undefined,
    gpuUtilizationPct: m.gpu_utilization_pct == null ? null : Number(m.gpu_utilization_pct),
    memoryUsedMb: m.memory_used_mb == null ? null : Number(m.memory_used_mb),
    memoryTotalMb: m.memory_total_mb == null ? null : Number(m.memory_total_mb),
    temperatureC: m.temperature_c == null ? null : Number(m.temperature_c),
    powerWatts: m.power_watts == null ? null : Number(m.power_watts),
    capturedAt: (m.captured_at as string | null) ?? null,
  };
}

export async function gpuHealth(id: string): Promise<GpuHealth> {
  const response = await fetch(`/api/gpu/${encodeURIComponent(id)}/health`, {
    credentials: "include",
  });
  const data = await parse<{ health: Record<string, unknown> }>(response);
  const h = data.health;
  return {
    status: String(h.status ?? "unknown"),
    gpu: h.gpu != null ? String(h.gpu) : undefined,
    cuda: h.cuda == null ? undefined : Boolean(h.cuda),
    docker: h.docker == null ? undefined : Boolean(h.docker),
    worker: h.worker == null ? undefined : Boolean(h.worker),
    ssh: h.ssh == null ? undefined : Boolean(h.ssh),
    bootstrapStatus: (h.bootstrap_status as string | null) ?? null,
    bootstrapStep: (h.bootstrap_step as string | null) ?? null,
    bootstrapProgress:
      h.bootstrap_progress == null ? undefined : Number(h.bootstrap_progress),
    message: h.message != null ? String(h.message) : undefined,
    checkedAt: (h.checked_at as string | null) ?? undefined,
  };
}

export async function fetchBootstrapLogs(id: string): Promise<BootstrapLogEntry[]> {
  const response = await fetch(`/api/gpu/${encodeURIComponent(id)}/bootstrap/logs`, {
    credentials: "include",
  });
  const data = await parse<{ logs?: Record<string, unknown>[] }>(response);
  return (data.logs ?? []).map((entry) => ({
    ts: entry.ts != null ? String(entry.ts) : undefined,
    step: entry.step != null ? String(entry.step) : undefined,
    level: entry.level != null ? String(entry.level) : undefined,
    message: entry.message != null ? String(entry.message) : undefined,
  }));
}

export async function retryBootstrap(id: string): Promise<GpuInstance> {
  const response = await fetch(`/api/gpu/${encodeURIComponent(id)}/bootstrap/retry`, {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<{ instance: Record<string, unknown> }>(response);
  return mapInstance(data.instance);
}

export async function syncGpu(id: string): Promise<GpuInstance> {
  const response = await fetch(`/api/gpu/${encodeURIComponent(id)}/sync`, {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<{ instance: Record<string, unknown> }>(response);
  return mapInstance(data.instance);
}

function mapInstance(raw: Record<string, unknown>): GpuInstance {
  return {
    id: String(raw.id),
    name: (raw.name as string | null) ?? null,
    purpose: (raw.purpose as string | null) ?? null,
    provider: String(raw.provider),
    providerId: (raw.provider_id as string | null) ?? null,
    providerInstanceId: (raw.provider_instance_id as string | null) ?? null,
    catalogId: (raw.catalog_id as string | null) ?? null,
    instanceId: String(raw.instance_id ?? ""),
    gpuType: String(raw.gpu_type ?? ""),
    ipAddress: (raw.ip_address as string | null) ?? null,
    region: (raw.region as string | null) ?? null,
    hourlyCost: raw.hourly_cost == null ? null : Number(raw.hourly_cost),
    status: String(raw.status),
    bootstrapStatus: (raw.bootstrap_status as string | null) ?? null,
    bootstrapStep: (raw.bootstrap_step as string | null) ?? null,
    bootstrapProgress:
      raw.bootstrap_progress == null ? undefined : Number(raw.bootstrap_progress),
    gpuReadyAt: (raw.gpu_ready_at as string | null) ?? null,
    lastHealthCheck: (raw.last_health_check as string | null) ?? null,
    lastSyncedAt: (raw.last_synced_at as string | null) ?? null,
    healthStatus: (raw.health_status as string | null) ?? null,
    displayStatus: (raw.display_status as string | null) ?? undefined,
    runningTimeDisplay: raw.running_time_display != null ? String(raw.running_time_display) : undefined,
    estimatedCost: raw.estimated_cost == null ? undefined : Number(raw.estimated_cost),
    destroyReason: (raw.destroy_reason as string | null) ?? null,
    destroyedAt: (raw.destroyed_at as string | null) ?? null,
    failureReason: (raw.failure_reason as string | null) ?? null,
    gpuDetails: (raw.gpu_details as Record<string, unknown>) ?? {},
    trainingJobId: (raw.training_job_id as string | null) ?? null,
    readyForTraining: raw.ready_for_training == null ? undefined : Boolean(raw.ready_for_training),
    createdBy: (raw.created_by as string | null) ?? null,
    errorMessage: (raw.error_message as string | null) ?? null,
    createdAt: (raw.created_at as string | null) ?? null,
    updatedAt: (raw.updated_at as string | null) ?? null,
    terminatedAt: (raw.terminated_at as string | null) ?? null,
  };
}
