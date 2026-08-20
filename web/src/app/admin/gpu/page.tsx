"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  Cloud,
  Cpu,
  FileText,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Square,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";

import { CloudProviderCredentialsForm } from "@/components/admin/CloudProviderCredentialsForm";
import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { fetchCloudProviders, fetchGpuCatalog, fetchGpuPricing, syncGpuCatalog, validateDigitalOceanSshKey } from "@/lib/api/cloud-gpu-client";
import {
  createGpu,
  deleteGpu,
  fetchBootstrapLogs,
  gpuHealth,
  gpuMetrics,
  listGpus,
  restartGpu,
  retryBootstrap,
  startGpu,
  stopGpu,
  syncGpu,
  validateProvider,
} from "@/lib/api/gpu-lifecycle-client";
import type {
  BootstrapLogEntry,
  CatalogProviderFilter,
  CloudGpuCatalogEntry,
  CloudGpuPricingEntry,
  CloudProvider,
  ComputeType,
  GpuHealth,
  GpuInstance,
  GpuMetrics,
  GpuPurpose,
} from "@/types/cloud-gpu";

const COMPUTE_TYPE_OPTIONS: { value: ComputeType; label: string }[] = [
  { value: "cpu_free_tier", label: "Free Tier CPU" },
  { value: "gpu", label: "GPU Compute" },
];

const CATALOG_VIEW_PROVIDERS: { value: CatalogProviderFilter; label: string }[] = [
  { value: "all", label: "All Providers" },
  { value: "aws", label: "AWS" },
  { value: "digitalocean", label: "DigitalOcean" },
  { value: "google_cloud", label: "Google Cloud" },
  { value: "runpod", label: "RunPod" },
];

const SYNCABLE_CATALOG_PROVIDERS = new Set<CatalogProviderFilter>([
  "aws",
  "digitalocean",
  "google_cloud",
]);

const TRANSITIONAL = new Set(["CREATING", "PROVISIONING", "BOOTING"]);
const BOOTSTRAP_ACTIVE = new Set([
  "CREATED",
  "BOOTSTRAPPING",
  "INSTALLING_DRIVER",
  "INSTALLING_DOCKER",
  "VERIFYING_GPU",
]);
const RUNNING_STATES = new Set(["READY", "RUNNING", "TRAINING"]);

function statusVariant(status: string): "default" | "approved" | "rejected" | "secondary" {
  if (status === "READY") return "approved";
  if (status === "RUNNING" || status === "TRAINING") return "default";
  if (status === "FAILED") return "rejected";
  if (status === "DESTROYED" || status === "TERMINATED") return "secondary";
  return "secondary";
}

function healthVariant(health: string | null | undefined): "default" | "approved" | "rejected" | "secondary" {
  if (health === "HEALTHY") return "approved";
  if (health === "WARNING") return "default";
  if (health === "FAILED") return "rejected";
  return "secondary";
}

export default function AdminGpuPage() {
  const [loadingProviders, setLoadingProviders] = useState(true);
  const [loadingCatalog, setLoadingCatalog] = useState(true);
  const [loadingPricing, setLoadingPricing] = useState(true);
  const [loadingInstances, setLoadingInstances] = useState(true);
  const [providersError, setProvidersError] = useState<string | null>(null);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [pricingError, setPricingError] = useState<string | null>(null);
  const [instancesError, setInstancesError] = useState<string | null>(null);
  const [cloudProviders, setCloudProviders] = useState<CloudProvider[]>([]);
  const [gpuCatalog, setGpuCatalog] = useState<CloudGpuCatalogEntry[]>([]);
  const [gpuPricing, setGpuPricing] = useState<CloudGpuPricingEntry[]>([]);
  const [spawnCatalog, setSpawnCatalog] = useState<CloudGpuCatalogEntry[]>([]);
  const [loadingSpawnCatalog, setLoadingSpawnCatalog] = useState(false);
  const [catalogViewProvider, setCatalogViewProvider] = useState<CatalogProviderFilter>("all");
  const [instances, setInstances] = useState<GpuInstance[]>([]);

  const [provider, setProvider] = useState("");
  const [computeType, setComputeType] = useState<ComputeType>("gpu");
  const [catalogId, setCatalogId] = useState("");
  const [name, setName] = useState("");
  const [purpose, setPurpose] = useState<GpuPurpose>("TRAINING");
  const [creating, setCreating] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [validatingProvider, setValidatingProvider] = useState<string | null>(null);
  const [syncingCatalog, setSyncingCatalog] = useState(false);
  const [validatingSshKey, setValidatingSshKey] = useState(false);
  const [metrics, setMetrics] = useState<Record<string, GpuMetrics>>({});
  const [healthById, setHealthById] = useState<Record<string, GpuHealth>>({});
  const [logsGpuId, setLogsGpuId] = useState<string | null>(null);
  const [bootstrapLogs, setBootstrapLogs] = useState<BootstrapLogEntry[]>([]);
  const [loadingLogs, setLoadingLogs] = useState(false);

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const refreshInstances = useCallback(async () => {
    setLoadingInstances(true);
    setInstancesError(null);
    try {
      setInstances(await listGpus(false));
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to refresh GPUs.";
      setInstancesError(message);
      toast.error(message);
    } finally {
      setLoadingInstances(false);
    }
  }, []);

  const loadProviders = useCallback(async () => {
    setLoadingProviders(true);
    setProvidersError(null);
    try {
      const providers = await fetchCloudProviders();
      setCloudProviders(providers);
      const firstConfigured = providers.find(
        (p) => p.configured && p.providerName !== "local",
      );
      if (firstConfigured) setProvider(firstConfigured.providerName);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to load cloud providers.";
      setProvidersError(message);
      toast.error(message);
    } finally {
      setLoadingProviders(false);
    }
  }, []);

  const loadCatalogView = useCallback(async (viewProvider: CatalogProviderFilter) => {
    setLoadingCatalog(true);
    setCatalogError(null);
    try {
      setGpuCatalog(await fetchGpuCatalog(viewProvider));
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to load GPU catalog.";
      setCatalogError(message);
      toast.error(message);
    } finally {
      setLoadingCatalog(false);
    }
  }, []);

  const loadPricingView = useCallback(async (viewProvider: CatalogProviderFilter) => {
    setLoadingPricing(true);
    setPricingError(null);
    try {
      setGpuPricing(await fetchGpuPricing(viewProvider));
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to load GPU pricing.";
      setPricingError(message);
      toast.error(message);
    } finally {
      setLoadingPricing(false);
    }
  }, []);

  const loadSpawnCatalogForProvider = useCallback(
    async (spawnProvider: string, spawnComputeType: ComputeType) => {
      if (!spawnProvider) {
        setSpawnCatalog([]);
        return;
      }
      setLoadingSpawnCatalog(true);
      try {
        setSpawnCatalog(await fetchGpuCatalog(spawnProvider, spawnComputeType));
      } catch (error) {
        const message = error instanceof Error ? error.message : "Failed to load instances.";
        toast.error(message);
        setSpawnCatalog([]);
      } finally {
        setLoadingSpawnCatalog(false);
      }
    },
    [],
  );

  const load = useCallback(async () => {
    await Promise.all([loadProviders(), refreshInstances()]);
  }, [loadProviders, refreshInstances]);

  useEffect(() => {
    void load();
  }, [load]);

  // Poll while any instance is mid-transition so the table reflects provisioning.
  useEffect(() => {
    const hasTransitional = instances.some(
      (i) =>
        TRANSITIONAL.has(i.status) ||
        (i.bootstrapStatus != null && BOOTSTRAP_ACTIVE.has(i.bootstrapStatus)),
    );
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
    if (hasTransitional) {
      pollRef.current = setInterval(() => void refreshInstances(), 8000);
    }
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [instances, refreshInstances]);

  useEffect(() => {
    void loadCatalogView(catalogViewProvider);
    void loadPricingView(catalogViewProvider);
  }, [catalogViewProvider, loadCatalogView, loadPricingView]);

  useEffect(() => {
    void loadSpawnCatalogForProvider(provider, computeType);
  }, [provider, computeType, loadSpawnCatalogForProvider]);

  const catalogForProvider = useMemo(() => spawnCatalog, [spawnCatalog]);

  const selectedSpawnEntry = useMemo(
    () => catalogForProvider.find((g) => g.id === catalogId),
    [catalogForProvider, catalogId],
  );

  useEffect(() => {
    // Reset catalog selection when the provider changes.
    setCatalogId(catalogForProvider[0]?.id ?? "");
  }, [catalogForProvider]);

  const handleValidate = async (providerName: string) => {
    setValidatingProvider(providerName);
    try {
      const result = await validateProvider(providerName);
      if (result.ok) {
        toast.success(`${providerName.toUpperCase()}: ${result.message}`);
      } else {
        toast.error(`${providerName.toUpperCase()}: ${result.message}`);
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Validation failed.");
    } finally {
      setValidatingProvider(null);
    }
  };

  const handleSyncCatalog = async () => {
    if (!SYNCABLE_CATALOG_PROVIDERS.has(catalogViewProvider)) {
      toast.error("Select AWS or DigitalOcean to sync the GPU catalog.");
      return;
    }
    setSyncingCatalog(true);
    setCatalogError(null);
    try {
      const syncResult = await syncGpuCatalog(catalogViewProvider);
      await Promise.all([
        loadCatalogView(catalogViewProvider),
        loadPricingView(catalogViewProvider),
      ]);
      if (provider === catalogViewProvider) {
        await loadSpawnCatalogForProvider(provider, computeType);
      }
      if (syncResult.status === "warning") {
        toast.warning("No new GPU data received. Existing catalog preserved.");
      } else {
        toast.success("GPU catalog updated");
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : "GPU catalog sync failed";
      setCatalogError(message);
      toast.error("GPU catalog sync failed");
    } finally {
      setSyncingCatalog(false);
    }
  };

  const catalogSyncLabel =
    catalogViewProvider === "aws"
      ? "Sync from AWS"
      : catalogViewProvider === "digitalocean"
        ? "Sync from DigitalOcean"
        : "Sync catalog";

  const selectClassName =
    "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900";

  const handleValidateSshKey = async () => {
    setValidatingSshKey(true);
    try {
      const result = await validateDigitalOceanSshKey();
      if (result.ok) {
        toast.success(result.message);
      } else {
        toast.error(result.message);
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "SSH key validation failed.");
    } finally {
      setValidatingSshKey(false);
    }
  };

  const handleCreate = async () => {
    if (!provider) {
      toast.error("Select a cloud provider.");
      return;
    }
    if (!catalogId) {
      toast.error("Select a GPU type from the catalog.");
      return;
    }
    setCreating(true);
    try {
      await createGpu({
        provider,
        catalogId,
        name: name.trim() || undefined,
        purpose,
      });
      toast.success("GPU creation started — provisioning in the background.");
      setName("");
      await refreshInstances();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to create GPU.");
    } finally {
      setCreating(false);
    }
  };

  const runAction = async (
    id: string,
    action: (id: string) => Promise<GpuInstance>,
    successMsg: string,
  ) => {
    setBusyId(id);
    try {
      await action(id);
      toast.success(successMsg);
      await refreshInstances();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Action failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm("Delete this GPU? The cloud instance will be terminated permanently.")) {
      return;
    }
    await runAction(id, deleteGpu, "GPU terminated.");
  };

  const handleMetrics = async (id: string) => {
    setBusyId(id);
    try {
      const m = await gpuMetrics(id);
      setMetrics((prev) => ({ ...prev, [id]: m }));
      if (!m.available) toast.message(m.message ?? "Metrics not available yet.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to load metrics.");
    } finally {
      setBusyId(null);
    }
  };

  const handleHealth = async (id: string) => {
    setBusyId(id);
    try {
      const health = await gpuHealth(id);
      setHealthById((prev) => ({ ...prev, [id]: health }));
      if (health.status === "healthy") {
        toast.success(`Health OK — ${health.gpu ?? "GPU"} ready.`);
      } else {
        toast.message(health.message ?? `Health: ${health.status}`);
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Health check failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleViewLogs = async (id: string) => {
    setLogsGpuId(id);
    setLoadingLogs(true);
    try {
      setBootstrapLogs(await fetchBootstrapLogs(id));
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to load bootstrap logs.");
      setBootstrapLogs([]);
    } finally {
      setLoadingLogs(false);
    }
  };

  const handleRetryBootstrap = async (id: string) => {
    setBusyId(id);
    try {
      await retryBootstrap(id);
      toast.success("Bootstrap retry queued.");
      await refreshInstances();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Bootstrap retry failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleSync = async (id: string) => {
    setBusyId(id);
    try {
      await syncGpu(id);
      toast.success("GPU synced with cloud provider.");
      await refreshInstances();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "GPU sync failed.");
    } finally {
      setBusyId(null);
    }
  };

  const displayStatus = (gpu: GpuInstance) => {
    if (gpu.displayStatus) return gpu.displayStatus;
    if (gpu.bootstrapStatus && gpu.bootstrapStatus !== "READY" && gpu.status === "BOOTING") {
      return "BOOTSTRAPPING";
    }
    if (gpu.status === "TERMINATED") return "DESTROYED";
    return gpu.status;
  };

  const initialLoading = loadingProviders && loadingCatalog && loadingInstances;

  if (initialLoading) {
    return <LoadingSpinner fullScreen label="Loading GPU dashboard..." />;
  }

  return (
    <AdminShell
      title="GPU Management"
      description="Create and manage cloud GPUs entirely from the UI. Training attaches to a GPU you select from the pool."
    >
      <div className="space-y-8">
        {/* Providers */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Cloud className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              Cloud GPU Providers
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {providersError ? (
              <p className="rounded-md border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
                {providersError}
              </p>
            ) : null}
            {loadingProviders ? (
              <LoadingSpinner label="Loading providers..." />
            ) : cloudProviders.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No cloud providers configured yet. Add credentials below to get started.
              </p>
            ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {cloudProviders.map((item) => (
                <div
                  key={item.id}
                  className="rounded-lg border border-slate-200 p-4 dark:border-slate-700"
                >
                  <p className="font-medium uppercase">{item.providerName}</p>
                  <Badge variant={item.configured ? "approved" : "secondary"} className="mt-2">
                    {item.configured ? "Configured" : "Not configured"}
                  </Badge>
                  {item.providerName !== "local" ? (
                    <div className="mt-3 space-y-2">
                      <Button
                        size="sm"
                        variant="secondary"
                        className="w-full"
                        disabled={!item.configured}
                        loading={validatingProvider === item.providerName}
                        onClick={() => void handleValidate(item.providerName)}
                      >
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Validate
                      </Button>
                      {item.providerName === "digitalocean" ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          className="w-full"
                          disabled={!item.configured}
                          loading={validatingSshKey}
                          onClick={() => void handleValidateSshKey()}
                        >
                          <ShieldCheck className="h-3.5 w-3.5" />
                          Validate SSH Key
                        </Button>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
            )}
            <CloudProviderCredentialsForm
              cloudProviders={cloudProviders}
              onSaved={async () => {
                toast.success("Cloud provider credentials saved (encrypted).");
                await load();
              }}
            />
          </CardContent>
        </Card>

        {/* Create GPU */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Plus className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              Spawn GPU
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <label className="mb-1 block text-sm font-medium">Provider</label>
                <select
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
                  value={provider}
                  onChange={(e) => setProvider(e.target.value)}
                >
                  <option value="">Select provider</option>
                  {cloudProviders
                    .filter((p) => p.providerName !== "local")
                    .map((p) => (
                      <option key={p.id} value={p.providerName} disabled={!p.configured}>
                        {p.providerName.toUpperCase()}
                        {p.configured ? "" : " (not configured)"}
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-sm font-medium">Compute Type</label>
                <select
                  className={selectClassName}
                  value={computeType}
                  onChange={(e) => setComputeType(e.target.value as ComputeType)}
                >
                  {COMPUTE_TYPE_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-sm font-medium">
                  {computeType === "cpu_free_tier" ? "CPU Instance" : "GPU Type"}
                </label>
                <select
                  className={selectClassName}
                  value={catalogId}
                  onChange={(e) => setCatalogId(e.target.value)}
                  disabled={loadingSpawnCatalog || !catalogForProvider.length}
                >
                  {catalogForProvider.length === 0 ? (
                    <option value="">
                      {computeType === "cpu_free_tier"
                        ? "No CPU instances for provider"
                        : "No GPUs for provider"}
                    </option>
                  ) : (
                    catalogForProvider.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.category === "CPU_FREE_TIER"
                          ? `${g.gpuName} · ${g.instanceType} · ${g.region} · Free Tier Available`
                          : `${g.gpuName} - ${g.instanceType} · ${g.region} · $${g.hourlyCost.toFixed(2)}/hour`}
                      </option>
                    ))
                  )}
                </select>
                {selectedSpawnEntry ? (
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {selectedSpawnEntry.freeTierEligible ? (
                      <span className="font-medium text-emerald-600 dark:text-emerald-400">
                        Free Tier Available
                      </span>
                    ) : (
                      <span>
                        <span className="font-medium text-amber-600 dark:text-amber-400">
                          Paid GPU
                        </span>{" "}
                        — Estimated hourly cost: ${selectedSpawnEntry.hourlyCost.toFixed(2)}/hour
                      </span>
                    )}
                  </p>
                ) : null}
              </div>
              <div>
                <label className="mb-1 block text-sm font-medium">Purpose</label>
                <select
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
                  value={purpose}
                  onChange={(e) => setPurpose(e.target.value as GpuPurpose)}
                >
                  <option value="TRAINING">Training</option>
                  <option value="INFERENCE">Inference</option>
                </select>
              </div>
              <Input
                id="gpu-name"
                label="Name (optional)"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. trainer-a100-1"
              />
            </div>
            <Button loading={creating} onClick={() => void handleCreate()}>
              <Plus className="h-4 w-4" />
              Create GPU
            </Button>
          </CardContent>
        </Card>

        {/* Instances */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2">
                <Cpu className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
                GPU Pool ({instances.length})
              </span>
              <Button variant="secondary" size="sm" onClick={() => void refreshInstances()}>
                <RefreshCw className="h-4 w-4" />
                Refresh
              </Button>
            </CardTitle>
          </CardHeader>
          <CardContent>
            {instancesError ? (
              <p className="mb-4 rounded-md border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
                {instancesError}
              </p>
            ) : null}
            {loadingInstances ? (
              <LoadingSpinner label="Loading GPU pool..." />
            ) : instances.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No GPUs yet. Configure a provider and spawn a GPU above.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700">
                      <th className="px-3 py-2">Name</th>
                      <th className="px-3 py-2">Provider</th>
                      <th className="px-3 py-2">GPU</th>
                      <th className="px-3 py-2">Region</th>
                      <th className="px-3 py-2">IP</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2">Health</th>
                      <th className="px-3 py-2">Cost</th>
                      <th className="px-3 py-2">Created</th>
                      <th className="px-3 py-2">Last Sync</th>
                      <th className="px-3 py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {instances.map((gpu) => {
                      const busy = busyId === gpu.id;
                      const canStart = gpu.status === "STOPPED";
                      const canStop = RUNNING_STATES.has(gpu.status);
                      const canRestart = canStart || canStop;
                      const canMetrics = RUNNING_STATES.has(gpu.status);
                      const canHealth = gpu.status === "READY" || gpu.bootstrapStatus === "READY";
                      const canRetryBootstrap =
                        gpu.bootstrapStatus === "FAILED" || gpu.status === "FAILED";
                      const metric = metrics[gpu.id];
                      const health = healthById[gpu.id];
                      const progress = gpu.bootstrapProgress ?? 0;
                      return (
                        <tr
                          key={gpu.id}
                          className="border-b border-slate-100 align-top dark:border-slate-800"
                        >
                          <td className="px-3 py-3 font-medium">{gpu.name ?? "—"}</td>
                          <td className="px-3 py-3 uppercase">{gpu.provider}</td>
                          <td className="px-3 py-3">{gpu.gpuType}</td>
                          <td className="px-3 py-3">{gpu.region ?? "—"}</td>
                          <td className="px-3 py-3 font-mono text-xs">{gpu.ipAddress ?? "—"}</td>
                          <td className="px-3 py-3">
                            <Badge variant={statusVariant(displayStatus(gpu))}>{displayStatus(gpu)}</Badge>
                            {gpu.bootstrapStep &&
                            gpu.bootstrapStatus &&
                            BOOTSTRAP_ACTIVE.has(gpu.bootstrapStatus) ? (
                              <div className="mt-2 max-w-[240px]">
                                <p className="text-xs text-slate-600 dark:text-slate-400">
                                  {gpu.bootstrapStep}
                                </p>
                                <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                                  <div
                                    className="h-full rounded-full bg-indigo-500 transition-all"
                                    style={{ width: `${progress}%` }}
                                  />
                                </div>
                                <p className="mt-0.5 text-xs text-slate-500">{progress}%</p>
                              </div>
                            ) : null}
                            {gpu.failureReason ? (
                              <p className="mt-1 max-w-[220px] text-xs text-rose-500">
                                {gpu.failureReason}
                              </p>
                            ) : null}
                            {gpu.errorMessage && !gpu.failureReason ? (
                              <p className="mt-1 max-w-[220px] text-xs text-rose-500">
                                {gpu.errorMessage}
                              </p>
                            ) : null}
                            {health ? (
                              <p className="mt-1 text-xs text-slate-500">
                                check: {health.status}
                              </p>
                            ) : null}
                            {metric ? (
                              <p className="mt-1 text-xs text-slate-500">
                                {metric.available
                                  ? `util ${metric.gpuUtilizationPct ?? "—"}% · mem ${
                                      metric.memoryUsedMb ?? "—"
                                    }/${metric.memoryTotalMb ?? "—"}MB${
                                      metric.temperatureC != null
                                        ? ` · ${metric.temperatureC}°C`
                                        : ""
                                    }`
                                  : metric.message ?? "metrics unavailable"}
                              </p>
                            ) : null}
                          </td>
                          <td className="px-3 py-3">
                            {gpu.healthStatus ? (
                              <Badge variant={healthVariant(gpu.healthStatus)}>{gpu.healthStatus}</Badge>
                            ) : (
                              <span className="text-xs text-slate-400">—</span>
                            )}
                          </td>
                          <td className="px-3 py-3 text-xs">
                            {gpu.runningTimeDisplay ? (
                              <>
                                <div>{gpu.runningTimeDisplay}</div>
                                {gpu.estimatedCost != null && gpu.hourlyCost ? (
                                  <div className="text-slate-500">${gpu.estimatedCost.toFixed(2)}</div>
                                ) : null}
                              </>
                            ) : (
                              "—"
                            )}
                          </td>
                          <td className="px-3 py-3 text-xs text-slate-500">
                            {gpu.createdAt ? new Date(gpu.createdAt).toLocaleString() : "—"}
                          </td>
                          <td className="px-3 py-3 text-xs text-slate-500">
                            {gpu.lastSyncedAt ? new Date(gpu.lastSyncedAt).toLocaleString() : "—"}
                          </td>
                          <td className="px-3 py-3">
                            <div className="flex flex-wrap gap-1">
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={busy || !gpu.instanceId}
                                onClick={() => void handleSync(gpu.id)}
                                title="Sync with cloud"
                              >
                                <RefreshCw className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={busy || !canStart}
                                onClick={() => void runAction(gpu.id, startGpu, "GPU starting.")}
                                title="Start"
                              >
                                <Play className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={busy || !canStop}
                                onClick={() => void runAction(gpu.id, stopGpu, "GPU stopped.")}
                                title="Stop"
                              >
                                <Square className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={busy || !canRestart}
                                onClick={() => void runAction(gpu.id, restartGpu, "GPU restarting.")}
                                title="Restart"
                              >
                                <RefreshCw className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={busy}
                                onClick={() => void handleViewLogs(gpu.id)}
                                title="Bootstrap logs"
                              >
                                <FileText className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={busy || !canRetryBootstrap}
                                onClick={() => void handleRetryBootstrap(gpu.id)}
                                title="Retry bootstrap"
                              >
                                <RotateCcw className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={busy || !canHealth}
                                onClick={() => void handleHealth(gpu.id)}
                                title="Health check"
                              >
                                <ShieldCheck className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={busy || !canMetrics}
                                onClick={() => void handleMetrics(gpu.id)}
                                title="Metrics"
                              >
                                <Activity className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="danger"
                                disabled={busy}
                                onClick={() => void handleDelete(gpu.id)}
                                title="Delete"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </Button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        {logsGpuId ? (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
            <Card className="max-h-[80vh] w-full max-w-2xl overflow-hidden">
              <CardHeader className="flex flex-row items-center justify-between gap-2">
                <CardTitle>Bootstrap Logs</CardTitle>
                <Button variant="secondary" size="sm" onClick={() => setLogsGpuId(null)}>
                  Close
                </Button>
              </CardHeader>
              <CardContent className="max-h-[60vh] overflow-y-auto">
                {loadingLogs ? (
                  <LoadingSpinner label="Loading logs..." />
                ) : bootstrapLogs.length === 0 ? (
                  <p className="text-sm text-slate-500">No bootstrap logs yet.</p>
                ) : (
                  <pre className="whitespace-pre-wrap break-words font-mono text-xs text-slate-700 dark:text-slate-300">
                    {bootstrapLogs
                      .map(
                        (entry) =>
                          `[${entry.ts ?? "—"}] ${entry.level ?? "info"} ${entry.step ?? ""}: ${entry.message ?? ""}`,
                      )
                      .join("\n")}
                  </pre>
                )}
              </CardContent>
            </Card>
          </div>
        ) : null}

        {/* Catalog */}
        <Card>
          <CardHeader>
            <CardTitle className="flex flex-wrap items-center justify-between gap-3">
              <span>GPU Catalog</span>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-900"
                  value={catalogViewProvider}
                  onChange={(e) =>
                    setCatalogViewProvider(e.target.value as CatalogProviderFilter)
                  }
                  disabled={loadingCatalog}
                >
                  {CATALOG_VIEW_PROVIDERS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
                <Button
                  variant="secondary"
                  size="sm"
                  loading={syncingCatalog}
                  disabled={!SYNCABLE_CATALOG_PROVIDERS.has(catalogViewProvider)}
                  onClick={() => void handleSyncCatalog()}
                >
                  <RefreshCw className="h-4 w-4" />
                  {catalogSyncLabel}
                </Button>
              </div>
            </CardTitle>
          </CardHeader>
          <CardContent>
            {catalogError ? (
              <p className="mb-4 rounded-md border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
                {catalogError}
              </p>
            ) : null}
            {loadingCatalog ? (
              <LoadingSpinner label="Loading GPU catalog..." />
            ) : gpuCatalog.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No GPU catalog available for this provider
              </p>
            ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700">
                    <th className="px-3 py-2">Provider</th>
                    <th className="px-3 py-2">GPU</th>
                    <th className="px-3 py-2">Instance</th>
                    <th className="px-3 py-2">Category</th>
                    <th className="px-3 py-2">SKU</th>
                    <th className="px-3 py-2">VRAM</th>
                    <th className="px-3 py-2">Region</th>
                    <th className="px-3 py-2">$/hour</th>
                    <th className="px-3 py-2">Synced</th>
                  </tr>
                </thead>
                <tbody>
                  {gpuCatalog.map((gpu) => (
                    <tr key={gpu.id} className="border-b border-slate-100 dark:border-slate-800">
                      <td className="px-3 py-3 uppercase">{gpu.providerName}</td>
                      <td className="px-3 py-3">{gpu.gpuName}</td>
                      <td className="px-3 py-3 font-mono text-xs">{gpu.instanceType}</td>
                      <td className="px-3 py-3">
                        <Badge variant={gpu.freeTierEligible ? "approved" : "secondary"}>
                          {gpu.freeTierEligible ? "Free Tier" : gpu.category.replace(/_/g, " ")}
                        </Badge>
                      </td>
                      <td className="px-3 py-3 font-mono text-xs">{gpu.externalSkuId ?? "—"}</td>
                      <td className="px-3 py-3">{gpu.vramGb} GB</td>
                      <td className="px-3 py-3">{gpu.region}</td>
                      <td className="px-3 py-3">${gpu.hourlyCost.toFixed(2)}</td>
                      <td className="px-3 py-3 text-xs text-slate-500">
                        {gpu.lastSyncedAt
                          ? new Date(gpu.lastSyncedAt).toLocaleString()
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            )}
          </CardContent>
        </Card>

        {/* Pricing */}
        <Card>
          <CardHeader>
            <CardTitle className="flex flex-wrap items-center justify-between gap-3">
              <span>GPU Pricing</span>
              <select
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-900"
                value={catalogViewProvider}
                onChange={(e) =>
                  setCatalogViewProvider(e.target.value as CatalogProviderFilter)
                }
                disabled={loadingPricing}
              >
                {CATALOG_VIEW_PROVIDERS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </CardTitle>
          </CardHeader>
          <CardContent>
            {pricingError ? (
              <p className="mb-4 rounded-md border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
                {pricingError}
              </p>
            ) : null}
            {loadingPricing ? (
              <LoadingSpinner label="Loading GPU pricing..." />
            ) : gpuPricing.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No GPU catalog available for this provider
              </p>
            ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700">
                    <th className="px-3 py-2">Provider</th>
                    <th className="px-3 py-2">GPU</th>
                    <th className="px-3 py-2">Instance</th>
                    <th className="px-3 py-2">Region</th>
                    <th className="px-3 py-2">$/hour</th>
                    <th className="px-3 py-2">Available</th>
                  </tr>
                </thead>
                <tbody>
                  {gpuPricing.map((row) => (
                    <tr key={row.id} className="border-b border-slate-100 dark:border-slate-800">
                      <td className="px-3 py-3 uppercase">{row.providerName}</td>
                      <td className="px-3 py-3">{row.gpuName}</td>
                      <td className="px-3 py-3 font-mono text-xs">{row.instanceType}</td>
                      <td className="px-3 py-3">{row.region}</td>
                      <td className="px-3 py-3">${row.hourlyCost.toFixed(2)}</td>
                      <td className="px-3 py-3">{row.availability ? "Yes" : "No"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AdminShell>
  );
}
