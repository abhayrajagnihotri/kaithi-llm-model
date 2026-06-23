export interface CloudProvider {
  id: string;
  providerName: string;
  status: string;
  configured: boolean;
  configuration: Record<string, string>;
  createdAt: string | null;
}

export interface CloudGpuCatalogEntry {
  id: string;
  providerId: string;
  providerName: string;
  gpuName: string;
  instanceType: string;
  vramGb: number;
  cpuCores: number;
  ramGb: number;
  region: string;
  hourlyCost: number;
  availability: boolean;
  metadata: Record<string, string>;
}

export interface GpuInstance {
  id: string;
  name?: string | null;
  purpose?: string | null;
  provider: string;
  providerId?: string | null;
  catalogId?: string | null;
  instanceId: string;
  gpuType: string;
  ipAddress: string | null;
  region: string | null;
  hourlyCost: number | null;
  status: string;
  gpuDetails?: Record<string, unknown>;
  trainingJobId: string | null;
  createdBy?: string | null;
  errorMessage?: string | null;
  createdAt: string | null;
  updatedAt?: string | null;
  terminatedAt: string | null;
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
