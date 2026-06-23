import type {
  CloudGpuCatalogEntry,
  CloudProvider,
  GpuInstance,
  TrainingCostEstimate,
} from "@/types/cloud-gpu";

async function parse<T>(response: Response): Promise<T> {
  const data = (await response.json().catch(() => null)) as
    | (T & { error?: string; success?: boolean })
    | null;
  if (!response.ok || !data || data.success === false) {
    throw new Error((data as { error?: string })?.error ?? "Request failed.");
  }
  return data;
}

export async function fetchCloudProviders(): Promise<CloudProvider[]> {
  const response = await fetch("/api/admin/cloud/providers", { credentials: "include" });
  const data = await parse<{ providers?: Record<string, unknown>[] }>(response);
  return (data.providers ?? []).map(mapProvider);
}

export async function saveCloudProviderCredentials(payload: {
  providerName: string;
  credentials: Record<string, string>;
  configuration?: Record<string, string>;
}): Promise<CloudProvider[]> {
  const response = await fetch("/api/admin/cloud/providers/credentials", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      provider_name: payload.providerName,
      credentials: payload.credentials,
      configuration: payload.configuration,
    }),
  });
  const data = await parse<{ providers?: Record<string, unknown>[] }>(response);
  return (data.providers ?? []).map(mapProvider);
}

export async function fetchGpuCatalog(provider?: string): Promise<CloudGpuCatalogEntry[]> {
  const url = provider
    ? `/api/admin/cloud/gpu-catalog?provider=${encodeURIComponent(provider)}`
    : "/api/admin/cloud/gpu-catalog";
  const response = await fetch(url, { credentials: "include" });
  const data = await parse<{ gpus?: Record<string, unknown>[] }>(response);
  return (data.gpus ?? []).map(mapCatalogEntry);
}

export async function fetchGpuInstances(): Promise<GpuInstance[]> {
  const response = await fetch("/api/admin/cloud/instances", { credentials: "include" });
  const data = await parse<{ instances?: Record<string, unknown>[] }>(response);
  return (data.instances ?? []).map(mapInstance);
}

export async function estimateTrainingCost(
  catalogId: string,
  epochs: number,
): Promise<TrainingCostEstimate> {
  const response = await fetch(
    `/api/admin/cloud/estimate-cost?catalog_id=${encodeURIComponent(catalogId)}&epochs=${epochs}`,
    { credentials: "include" },
  );
  const data = await parse<Record<string, unknown>>(response);
  return {
    hourlyCost: Number(data.hourly_cost),
    estimatedCost: Number(data.estimated_cost),
    gpuName: String(data.gpu_name),
    providerName: String(data.provider_name),
  };
}

function mapProvider(raw: Record<string, unknown>): CloudProvider {
  return {
    id: String(raw.id),
    providerName: String(raw.provider_name),
    status: String(raw.status),
    configured: Boolean(raw.configured),
    configuration: (raw.configuration as Record<string, string>) ?? {},
    createdAt: (raw.created_at as string | null) ?? null,
  };
}

function mapCatalogEntry(raw: Record<string, unknown>): CloudGpuCatalogEntry {
  return {
    id: String(raw.id),
    providerId: String(raw.provider_id),
    providerName: String(raw.provider_name),
    gpuName: String(raw.gpu_name),
    instanceType: String(raw.instance_type),
    vramGb: Number(raw.vram_gb),
    cpuCores: Number(raw.cpu_cores),
    ramGb: Number(raw.ram_gb),
    region: String(raw.region),
    hourlyCost: Number(raw.hourly_cost),
    availability: Boolean(raw.availability),
    metadata: (raw.metadata as Record<string, string>) ?? {},
  };
}

function mapInstance(raw: Record<string, unknown>): GpuInstance {
  return {
    id: String(raw.id),
    provider: String(raw.provider),
    instanceId: String(raw.instance_id),
    gpuType: String(raw.gpu_type),
    ipAddress: (raw.ip_address as string | null) ?? null,
    region: (raw.region as string | null) ?? null,
    hourlyCost: raw.hourly_cost == null ? null : Number(raw.hourly_cost),
    status: String(raw.status),
    trainingJobId: (raw.training_job_id as string | null) ?? null,
    createdAt: (raw.created_at as string | null) ?? null,
    terminatedAt: (raw.terminated_at as string | null) ?? null,
  };
}
