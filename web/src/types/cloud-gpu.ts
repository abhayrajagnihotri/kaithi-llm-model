export interface CloudProvider {
  id: string;
  providerName: string;
  status: string;
  configured: boolean;
  configuration: Record<string, string>;
  createdAt: string | null;
}

export type ComputeCategory = "CPU_FREE_TIER" | "CPU_PAID" | "GPU_PAID";

export type ComputeType = "cpu_free_tier" | "gpu";

export interface CloudGpuCatalogEntry {
  id: string;
  providerId: string;
  providerName: string;
  gpuName: string;
  instanceType: string;
  externalSkuId?: string | null;
  vramGb: number;
  cpuCores: number;
  ramGb: number;
  region: string;
  hourlyCost: number;
  category: ComputeCategory;
  freeTierEligible: boolean;
  availability: boolean;
  lastSyncedAt?: string | null;
  metadata: Record<string, string>;
}

export interface GpuRegionAvailability {
  slug: string;
  name: string;
  available: boolean;
  gpuSizes: string[];
}

export interface GpuSizeAvailability {
  externalSkuId: string;
  instanceType: string;
  gpuName: string;
  vramGb: number;
  cpuCores: number;
  ramGb: number;
  hourlyCost: number;
  regions: string[];
  description?: string;
}

export interface SshKeyValidationResult {
  ok: boolean;
  message: string;
  details: Record<string, unknown>;
}

export interface GpuInstance {
  id: string;
  name?: string | null;
  purpose?: string | null;
  provider: string;
  providerId?: string | null;
  providerInstanceId?: string | null;
  catalogId?: string | null;
  instanceId: string;
  gpuType: string;
  ipAddress: string | null;
  region: string | null;
  hourlyCost: number | null;
  status: string;
  bootstrapStatus?: string | null;
  bootstrapStep?: string | null;
  bootstrapProgress?: number;
  gpuReadyAt?: string | null;
  lastHealthCheck?: string | null;
  lastSyncedAt?: string | null;
  healthStatus?: string | null;
  displayStatus?: string | null;
  runningTimeDisplay?: string;
  estimatedCost?: number;
  destroyReason?: string | null;
  destroyedAt?: string | null;
  failureReason?: string | null;
  gpuDetails?: Record<string, unknown>;
  trainingJobId: string | null;
  readyForTraining?: boolean;
  createdBy?: string | null;
  errorMessage?: string | null;
  createdAt: string | null;
  updatedAt?: string | null;
  terminatedAt: string | null;
}

export interface GpuHealth {
  status: string;
  gpu?: string;
  cuda?: boolean;
  docker?: boolean;
  worker?: boolean;
  ssh?: boolean;
  bootstrapStatus?: string | null;
  bootstrapStep?: string | null;
  bootstrapProgress?: number;
  message?: string;
  checkedAt?: string;
}

export interface BootstrapLogEntry {
  ts?: string;
  step?: string;
  level?: string;
  message?: string;
}

export interface GpuLifecycleProvider {
  provider: string;
  configured: boolean;
}

export interface GpuMetrics {
  available: boolean;
  message?: string;
  gpuUtilizationPct?: number | null;
  memoryUsedMb?: number | null;
  memoryTotalMb?: number | null;
  temperatureC?: number | null;
  powerWatts?: number | null;
  capturedAt?: string | null;
}

export type GpuPurpose = "TRAINING" | "INFERENCE";

export interface TrainingCostEstimate {
  hourlyCost: number;
  estimatedCost: number;
  gpuName: string;
  providerName: string;
}

export interface GpuCatalogSyncResult {
  gpus: CloudGpuCatalogEntry[];
  status: "success" | "warning";
  synced: number;
  preservedExisting: boolean;
  message: string;
}

export interface CloudGpuPricingEntry {
  id: string;
  providerId: string;
  providerName: string;
  gpuName: string;
  instanceType: string;
  region: string;
  hourlyCost: number;
  category: ComputeCategory;
  freeTierEligible: boolean;
  availability: boolean;
  lastSyncedAt?: string | null;
}

export type CatalogProviderFilter = "all" | "aws" | "digitalocean" | "google_cloud" | "runpod" | "local";
