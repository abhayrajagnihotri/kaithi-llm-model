export interface GpuConfiguration {
  id: string;
  name: string;
  provider: string;
  host: string;
  port: number;
  sshUsername: string | null;
  hasSshPassword: boolean;
  hasSshPrivateKey: boolean;
  hasApiToken: boolean;
  gpuType: string | null;
  cudaVersion: string | null;
  driverVersion: string | null;
  memoryCapacityGb: number | null;
  availableVramGb: number | null;
  gpuUtilizationPct: number | null;
  isActive: boolean;
  isDefault: boolean;
  connectionStatus: string;
  lastValidatedAt: string | null;
  lastError: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface GpuLiveStatus {
  available: boolean;
  connected: boolean;
  cudaVersion: string | null;
  driverVersion: string | null;
  gpuType: string | null;
  memoryCapacityGb: number | null;
  availableVramGb: number | null;
  gpuUtilizationPct: number | null;
  deviceCount: number;
  simulationMode: boolean;
  message: string;
}

export interface GpuConfigPayload {
  id?: string;
  name: string;
  provider: string;
  host: string;
  port?: number;
  sshUsername?: string;
  sshPassword?: string;
  sshPrivateKey?: string;
  apiToken?: string;
  gpuType?: string;
  cudaVersion?: string;
  memoryCapacityGb?: number;
  isDefault?: boolean;
}

export interface BaseModelRecord {
  id: string;
  name: string;
  huggingfaceId: string;
  version: string;
  localPath: string | null;
  storageKey: string | null;
  sizeGb: number | null;
  status: string;
  downloadProgress: number;
  errorMessage: string | null;
  verifiedAt: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface ModelDownloadPayload {
  name: string;
  baseModel: string;
  version?: string;
}
