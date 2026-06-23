"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  Cloud,
  Cpu,
  Play,
  Plus,
  RefreshCw,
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
import { fetchCloudProviders, fetchGpuCatalog } from "@/lib/api/cloud-gpu-client";
import {
  createGpu,
  deleteGpu,
  gpuMetrics,
  listGpus,
  restartGpu,
  startGpu,
  stopGpu,
  validateProvider,
} from "@/lib/api/gpu-lifecycle-client";
import type {
  CloudGpuCatalogEntry,
  CloudProvider,
  GpuInstance,
  GpuMetrics,
  GpuPurpose,
} from "@/types/cloud-gpu";

const TRANSITIONAL = new Set(["CREATING", "PROVISIONING", "BOOTING"]);
const RUNNING_STATES = new Set(["READY", "RUNNING", "TRAINING"]);

function statusVariant(status: string): "default" | "approved" | "rejected" | "secondary" {
  if (status === "READY") return "approved";
  if (status === "RUNNING" || status === "TRAINING") return "default";
  if (status === "FAILED") return "rejected";
  return "secondary";
}

export default function AdminGpuPage() {
  const [loadingProviders, setLoadingProviders] = useState(true);
  const [loadingCatalog, setLoadingCatalog] = useState(true);
  const [loadingInstances, setLoadingInstances] = useState(true);
  const [providersError, setProvidersError] = useState<string | null>(null);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [instancesError, setInstancesError] = useState<string | null>(null);
  const [cloudProviders, setCloudProviders] = useState<CloudProvider[]>([]);
  const [gpuCatalog, setGpuCatalog] = useState<CloudGpuCatalogEntry[]>([]);
  const [instances, setInstances] = useState<GpuInstance[]>([]);

  const [provider, setProvider] = useState("");
  const [catalogId, setCatalogId] = useState("");
  const [name, setName] = useState("");
  const [purpose, setPurpose] = useState<GpuPurpose>("TRAINING");
  const [creating, setCreating] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [validatingProvider, setValidatingProvider] = useState<string | null>(null);
  const [metrics, setMetrics] = useState<Record<string, GpuMetrics>>({});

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

  const loadCatalog = useCallback(async () => {
    setLoadingCatalog(true);
    setCatalogError(null);
    try {
      setGpuCatalog(await fetchGpuCatalog());
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to load GPU catalog.";
      setCatalogError(message);
      toast.error(message);
    } finally {
      setLoadingCatalog(false);
    }
  }, []);

  const load = useCallback(async () => {
    await Promise.all([loadProviders(), loadCatalog(), refreshInstances()]);
  }, [loadProviders, loadCatalog, refreshInstances]);

  useEffect(() => {
    void load();
  }, [load]);

  // Poll while any instance is mid-transition so the table reflects provisioning.
  useEffect(() => {
    const hasTransitional = instances.some((i) => TRANSITIONAL.has(i.status));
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

  const catalogForProvider = useMemo(
    () => gpuCatalog.filter((g) => g.providerName === provider),
    [gpuCatalog, provider],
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
                    <Button
                      size="sm"
                      variant="secondary"
                      className="mt-3 w-full"
                      disabled={!item.configured}
                      loading={validatingProvider === item.providerName}
                      onClick={() => void handleValidate(item.providerName)}
                    >
                      <ShieldCheck className="h-3.5 w-3.5" />
                      Validate
                    </Button>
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
                <label className="mb-1 block text-sm font-medium">GPU Type</label>
                <select
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-900"
                  value={catalogId}
                  onChange={(e) => setCatalogId(e.target.value)}
                  disabled={!catalogForProvider.length}
                >
                  {catalogForProvider.length === 0 ? (
                    <option value="">No GPUs for provider</option>
                  ) : (
                    catalogForProvider.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.gpuName} · {g.instanceType} · {g.region} · ${g.hourlyCost.toFixed(2)}/hr
                      </option>
                    ))
                  )}
                </select>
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
                      <th className="px-3 py-2">Purpose</th>
                      <th className="px-3 py-2">IP</th>
                      <th className="px-3 py-2">Status</th>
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
                      const metric = metrics[gpu.id];
                      return (
                        <tr
                          key={gpu.id}
                          className="border-b border-slate-100 align-top dark:border-slate-800"
                        >
                          <td className="px-3 py-3 font-medium">{gpu.name ?? "—"}</td>
                          <td className="px-3 py-3 uppercase">{gpu.provider}</td>
                          <td className="px-3 py-3">{gpu.gpuType}</td>
                          <td className="px-3 py-3">{gpu.purpose ?? "—"}</td>
                          <td className="px-3 py-3 font-mono text-xs">{gpu.ipAddress ?? "—"}</td>
                          <td className="px-3 py-3">
                            <Badge variant={statusVariant(gpu.status)}>{gpu.status}</Badge>
                            {gpu.errorMessage ? (
                              <p className="mt-1 max-w-[220px] text-xs text-rose-500">
                                {gpu.errorMessage}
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
                            <div className="flex flex-wrap gap-1">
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

        {/* Catalog */}
        <Card>
          <CardHeader>
            <CardTitle>GPU Catalog &amp; Pricing</CardTitle>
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
                No GPU types in the catalog yet. Configure a cloud provider to seed available GPUs.
              </p>
            ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700">
                    <th className="px-3 py-2">Provider</th>
                    <th className="px-3 py-2">GPU</th>
                    <th className="px-3 py-2">Instance</th>
                    <th className="px-3 py-2">VRAM</th>
                    <th className="px-3 py-2">Region</th>
                    <th className="px-3 py-2">$/hour</th>
                  </tr>
                </thead>
                <tbody>
                  {gpuCatalog.map((gpu) => (
                    <tr key={gpu.id} className="border-b border-slate-100 dark:border-slate-800">
                      <td className="px-3 py-3 uppercase">{gpu.providerName}</td>
                      <td className="px-3 py-3">{gpu.gpuName}</td>
                      <td className="px-3 py-3 font-mono text-xs">{gpu.instanceType}</td>
                      <td className="px-3 py-3">{gpu.vramGb} GB</td>
                      <td className="px-3 py-3">{gpu.region}</td>
                      <td className="px-3 py-3">${gpu.hourlyCost.toFixed(2)}</td>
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
