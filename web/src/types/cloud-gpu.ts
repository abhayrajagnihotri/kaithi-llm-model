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
  provider: string;
  instanceId: string;
  gpuType: string;
  ipAddress: string | null;
  region: string | null;
  hourlyCost: number | null;
  status: string;
  trainingJobId: string | null;
  createdAt: string | null;
  terminatedAt: string | null;
}

export interface TrainingCostEstimate {
  hourlyCost: number;
  estimatedCost: number;
  gpuName: string;
  providerName: string;
}
