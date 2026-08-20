import type {
  CatalogProviderFilter,
  CloudGpuCatalogEntry,
  CloudGpuPricingEntry,
  CloudProvider,
  GpuCatalogSyncResult,
  GpuInstance,
  GpuRegionAvailability,
  GpuSizeAvailability,
  SshKeyValidationResult,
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

function catalogProviderQuery(provider?: CatalogProviderFilter | string): string {
  if (!provider || provider === "all") {
    return "all";
  }
  return provider;
}

export async function fetchGpuCatalog(
  provider: CatalogProviderFilter | string = "all",
  computeType?: string,
): Promise<CloudGpuCatalogEntry[]> {
  const query = catalogProviderQuery(provider);
  let url = `/api/admin/cloud/gpu-catalog?provider=${encodeURIComponent(query)}`;
  if (computeType && computeType !== "all") {
    url += `&compute_type=${encodeURIComponent(computeType)}`;
  }
  const response = await fetch(url, { credentials: "include" });
  const data = await parse<{ gpus?: Record<string, unknown>[] }>(response);
  return (data.gpus ?? []).map(mapCatalogEntry);
}

export async function fetchGpuPricing(
  provider: CatalogProviderFilter | string = "all",
): Promise<CloudGpuPricingEntry[]> {
  const query = catalogProviderQuery(provider);
  const url = `/api/admin/cloud/gpu-pricing?provider=${encodeURIComponent(query)}`;
  const response = await fetch(url, { credentials: "include" });
  const data = await parse<{ pricing?: Record<string, unknown>[] }>(response);
  return (data.pricing ?? []).map(mapPricingEntry);
}

export async function syncGpuCatalog(provider = "digitalocean"): Promise<GpuCatalogSyncResult> {
  const response = await fetch(
    `/api/admin/cloud/gpu-catalog/sync?provider=${encodeURIComponent(provider)}`,
    { method: "POST", credentials: "include" },
  );
  const data = await parse<{
    gpus?: Record<string, unknown>[];
    result?: Record<string, unknown>;
  }>(response);
  const result = data.result ?? {};
  return {
    gpus: (data.gpus ?? []).map(mapCatalogEntry),
    status: result.status === "warning" ? "warning" : "success",
    synced: Number(result.synced ?? 0),
    preservedExisting: Boolean(result.preserved_existing),
    message: String(
      result.message ??
        (result.status === "warning"
          ? "No new GPU data received. Existing catalog preserved."
          : "GPU catalog updated."),
    ),
  };
}

export async function fetchGpuRegions(provider = "digitalocean"): Promise<{
  regions: GpuRegionAvailability[];
  sizes: GpuSizeAvailability[];
}> {
  const response = await fetch(
    `/api/admin/cloud/gpu-regions?provider=${encodeURIComponent(provider)}`,
    { credentials: "include" },
  );
  const data = await parse<{
    regions?: Record<string, unknown>[];
    sizes?: Record<string, unknown>[];
  }>(response);
  return {
    regions: (data.regions ?? []).map(mapRegion),
    sizes: (data.sizes ?? []).map(mapSize),
  };
}

export async function validateDigitalOceanSshKey(): Promise<SshKeyValidationResult> {
  const response = await fetch("/api/admin/cloud/providers/digitalocean/validate-ssh-key", {
    method: "POST",
    credentials: "include",
  });
  const data = await parse<Record<string, unknown>>(response);
  return {
    ok: Boolean(data.ok),
    message: String(data.message ?? ""),
    details: (data.details as Record<string, unknown>) ?? {},
  };
}

export async function connectGoogleCloudProvider(payload: {
  credentials: Record<string, string>;
  configuration?: Record<string, string>;
}): Promise<CloudProvider[]> {
  const response = await fetch("/api/admin/cloud/providers/google-cloud/connect", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await parse<{ providers?: Record<string, unknown>[] }>(response);
  return (data.providers ?? []).map(mapProvider);
}

export async function fetchGoogleCloudProviderStatus(): Promise<{
  configured: boolean;
  status: string;
  validation: SshKeyValidationResult;
}> {
  const response = await fetch("/api/admin/cloud/providers/google-cloud/status", {
    credentials: "include",
  });
  const data = await parse<Record<string, unknown>>(response);
  const validation = (data.validation as Record<string, unknown>) ?? {};
  return {
    configured: Boolean(data.configured),
    status: String(data.status ?? "INACTIVE"),
    validation: {
      ok: Boolean(validation.ok),
      message: String(validation.message ?? ""),
      details: (validation.details as Record<string, unknown>) ?? {},
    },
  };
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
    externalSkuId: (raw.external_sku_id as string | null) ?? null,
    vramGb: Number(raw.vram_gb),
    cpuCores: Number(raw.cpu_cores),
    ramGb: Number(raw.ram_gb),
    region: String(raw.region),
    hourlyCost: Number(raw.hourly_cost),
    category: (String(raw.category ?? "GPU_PAID") as CloudGpuCatalogEntry["category"]),
    freeTierEligible: Boolean(raw.free_tier_eligible),
    availability: Boolean(raw.availability),
    lastSyncedAt: (raw.last_synced_at as string | null) ?? null,
    metadata: (raw.metadata as Record<string, string>) ?? {},
  };
}

function mapPricingEntry(raw: Record<string, unknown>): CloudGpuPricingEntry {
  return {
    id: String(raw.id),
    providerId: String(raw.provider_id),
    providerName: String(raw.provider_name),
    gpuName: String(raw.gpu_name),
    instanceType: String(raw.instance_type),
    region: String(raw.region),
    hourlyCost: Number(raw.hourly_cost),
    category: (String(raw.category ?? "GPU_PAID") as CloudGpuPricingEntry["category"]),
    freeTierEligible: Boolean(raw.free_tier_eligible),
    availability: Boolean(raw.availability),
    lastSyncedAt: (raw.last_synced_at as string | null) ?? null,
  };
}

function mapRegion(raw: Record<string, unknown>): GpuRegionAvailability {
  return {
    slug: String(raw.slug),
    name: String(raw.name),
    available: Boolean(raw.available),
    gpuSizes: Array.isArray(raw.gpu_sizes) ? raw.gpu_sizes.map(String) : [],
  };
}

function mapSize(raw: Record<string, unknown>): GpuSizeAvailability {
  return {
    externalSkuId: String(raw.external_sku_id ?? raw.instance_type),
    instanceType: String(raw.instance_type),
    gpuName: String(raw.gpu_name),
    vramGb: Number(raw.vram_gb),
    cpuCores: Number(raw.cpu_cores),
    ramGb: Number(raw.ram_gb),
    hourlyCost: Number(raw.hourly_cost),
    regions: Array.isArray(raw.regions) ? raw.regions.map(String) : [],
    description: raw.description != null ? String(raw.description) : undefined,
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
