"use client";

import { useCallback, useEffect, useState } from "react";
import { Cloud, Cpu, RefreshCw, Server, ShieldCheck } from "lucide-react";
import { toast } from "sonner";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import {
  fetchCloudProviders,
  fetchGpuCatalog,
  fetchGpuInstances,
  saveCloudProviderCredentials,
} from "@/lib/api/cloud-gpu-client";
import {
  fetchGpuStatus,
  restartModelServer,
  saveGpuConfig,
  validateGpuConnection,
} from "@/lib/api/mlops-client";
import type { CloudGpuCatalogEntry, CloudProvider, GpuInstance } from "@/types/cloud-gpu";
import type { GpuConfiguration, GpuLiveStatus } from "@/types/mlops";

function statusBadge(connected: boolean, simulation: boolean) {
  if (simulation) return <Badge variant="secondary">Simulation</Badge>;
  if (connected) return <Badge variant="approved">Connected</Badge>;
  return <Badge variant="rejected">Disconnected</Badge>;
}

export default function AdminGpuPage() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [validating, setValidating] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [liveStatus, setLiveStatus] = useState<GpuLiveStatus | null>(null);
  const [configs, setConfigs] = useState<GpuConfiguration[]>([]);
  const [cloudProviders, setCloudProviders] = useState<CloudProvider[]>([]);
  const [gpuCatalog, setGpuCatalog] = useState<CloudGpuCatalogEntry[]>([]);
  const [activeInstances, setActiveInstances] = useState<GpuInstance[]>([]);
  const [credentialProvider, setCredentialProvider] = useState("aws");
  const [apiKey, setApiKey] = useState("");
  const [savingCreds, setSavingCreds] = useState(false);

  const [name, setName] = useState("Primary GPU");
  const [provider, setProvider] = useState("local");
  const [host, setHost] = useState("localhost");
  const [port, setPort] = useState("22");
  const [sshUsername, setSshUsername] = useState("");
  const [sshPassword, setSshPassword] = useState("");
  const [gpuType, setGpuType] = useState("");

  const load = useCallback(async () => {
    try {
      const [data, providers, catalog, instances] = await Promise.all([
        fetchGpuStatus(),
        fetchCloudProviders(),
        fetchGpuCatalog(),
        fetchGpuInstances(),
      ]);
      setLiveStatus(data.status);
      setConfigs(data.configs);
      setCloudProviders(providers);
      setGpuCatalog(catalog);
      setActiveInstances(instances);
      const active = data.configs[0];
      if (active) {
        setName(active.name);
        setProvider(active.provider);
        setHost(active.host);
        setPort(String(active.port));
        setSshUsername(active.sshUsername ?? "");
        setGpuType(active.gpuType ?? "");
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to load GPU status.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSave = async () => {
    setSaving(true);
    try {
      await saveGpuConfig({
        id: configs[0]?.id,
        name: name.trim(),
        provider: provider.trim(),
        host: host.trim(),
        port: Number(port) || 22,
        sshUsername: sshUsername.trim() || undefined,
        sshPassword: sshPassword || undefined,
        gpuType: gpuType.trim() || undefined,
        isDefault: true,
      });
      toast.success("GPU configuration saved.");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Save failed.");
    } finally {
      setSaving(false);
    }
  };

  const handleValidate = async () => {
    setValidating(true);
    try {
      const data = await validateGpuConnection(configs[0]?.id);
      setLiveStatus(data.status);
      setConfigs(data.configs);
      if (data.status.connected) {
        toast.success("GPU connection validated.");
      } else {
        toast.error(data.status.message || "GPU validation failed.");
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Validation failed.");
    } finally {
      setValidating(false);
    }
  };

  const handleSaveCredentials = async () => {
    if (!apiKey.trim()) {
      toast.error("API key / token is required.");
      return;
    }
    setSavingCreds(true);
    try {
      let credentials: Record<string, string>;
      if (credentialProvider === "aws") {
        const [accessKey, secretKey = ""] = apiKey.split(":");
        credentials = { access_key: accessKey, secret_key: secretKey };
      } else if (credentialProvider === "runpod") {
        credentials = { api_key: apiKey };
      } else {
        credentials = { api_token: apiKey };
      }
      await saveCloudProviderCredentials({
        providerName: credentialProvider,
        credentials,
      });
      toast.success(`${credentialProvider} credentials saved (encrypted).`);
      setApiKey("");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Save failed.");
    } finally {
      setSavingCreds(false);
    }
  };

  const handleRestart = async () => {
    setRestarting(true);
    try {
      const message = await restartModelServer();
      toast.success(message);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Restart failed.");
    } finally {
      setRestarting(false);
    }
  };

  if (loading) {
    return <LoadingSpinner fullScreen label="Loading GPU configuration..." />;
  }

  return (
    <AdminShell
      title="GPU Management"
      description="Configure GPU servers, validate connections, and control the model server — no SSH required."
    >
      <div className="space-y-8">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Cloud className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              Cloud GPU Providers
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-3">
              {cloudProviders.map((provider) => (
                <div
                  key={provider.id}
                  className="rounded-lg border border-slate-200 p-4 dark:border-slate-700"
                >
                  <p className="font-medium uppercase">{provider.providerName}</p>
                  <Badge variant={provider.configured ? "approved" : "secondary"} className="mt-2">
                    {provider.configured ? "Configured" : "Not configured"}
                  </Badge>
                </div>
              ))}
            </div>
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <label className="block text-sm font-medium">Provider</label>
                <select
                  value={credentialProvider}
                  onChange={(e) => setCredentialProvider(e.target.value)}
                  className="block w-full rounded-lg border border-slate-300 bg-white/80 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800/80"
                >
                  <option value="aws">AWS</option>
                  <option value="runpod">RunPod</option>
                  <option value="digitalocean">DigitalOcean</option>
                </select>
              </div>
              <Input
                label="API Key / Token (encrypted at rest)"
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="AWS: access_key:secret_key"
              />
              <div className="flex items-end">
                <Button loading={savingCreds} onClick={() => void handleSaveCredentials()}>
                  Save Credentials
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>GPU Catalog & Pricing</CardTitle>
          </CardHeader>
          <CardContent>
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
          </CardContent>
        </Card>

        {activeInstances.length > 0 ? (
          <Card>
            <CardHeader>
              <CardTitle>Active GPU Instances</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700">
                      <th className="px-3 py-2">Provider</th>
                      <th className="px-3 py-2">GPU</th>
                      <th className="px-3 py-2">Instance ID</th>
                      <th className="px-3 py-2">IP</th>
                      <th className="px-3 py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeInstances.map((instance) => (
                      <tr key={instance.id} className="border-b border-slate-100 dark:border-slate-800">
                        <td className="px-3 py-3 uppercase">{instance.provider}</td>
                        <td className="px-3 py-3">{instance.gpuType}</td>
                        <td className="px-3 py-3 font-mono text-xs">{instance.instanceId}</td>
                        <td className="px-3 py-3 font-mono text-xs">{instance.ipAddress ?? "—"}</td>
                        <td className="px-3 py-3">
                          <Badge variant="default">{instance.status}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        ) : null}

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Cpu className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              Live GPU Status
            </CardTitle>
          </CardHeader>
          <CardContent>
            {liveStatus ? (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <p className="text-xs text-slate-500 dark:text-slate-400">Connection</p>
                  <div className="mt-1">{statusBadge(liveStatus.connected, liveStatus.simulationMode)}</div>
                </div>
                <div>
                  <p className="text-xs text-slate-500 dark:text-slate-400">GPU</p>
                  <p className="font-medium">{liveStatus.gpuType ?? "—"}</p>
                </div>
                <div>
                  <p className="text-xs text-slate-500 dark:text-slate-400">CUDA / Driver</p>
                  <p className="font-medium">
                    {liveStatus.cudaVersion ?? "—"} / {liveStatus.driverVersion ?? "—"}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-slate-500 dark:text-slate-400">VRAM</p>
                  <p className="font-medium">
                    {liveStatus.availableVramGb != null && liveStatus.memoryCapacityGb != null
                      ? `${liveStatus.availableVramGb} / ${liveStatus.memoryCapacityGb} GB free`
                      : "—"}
                  </p>
                </div>
              </div>
            ) : (
              <p className="text-sm text-slate-500">No GPU status available.</p>
            )}
            <div className="mt-4 flex flex-wrap gap-2">
              <Button loading={validating} onClick={() => void handleValidate()}>
                <ShieldCheck className="h-4 w-4" />
                Validate Connection
              </Button>
              <Button variant="secondary" loading={restarting} onClick={() => void handleRestart()}>
                <RefreshCw className="h-4 w-4" />
                Restart Model Server
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Server className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              GPU Server Configuration
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <Input
              id="gpu-name"
              label="Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Input
              id="gpu-provider"
              label="Provider"
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              placeholder="local | digitalocean | aws"
            />
            <Input
              id="gpu-host"
              label="Host / IP"
              value={host}
              onChange={(e) => setHost(e.target.value)}
            />
            <Input
              id="gpu-port"
              label="SSH Port"
              value={port}
              onChange={(e) => setPort(e.target.value)}
            />
            <Input
              id="gpu-user"
              label="SSH Username"
              value={sshUsername}
              onChange={(e) => setSshUsername(e.target.value)}
            />
            <Input
              id="gpu-pass"
              label="SSH Password (encrypted at rest)"
              type="password"
              value={sshPassword}
              onChange={(e) => setSshPassword(e.target.value)}
              placeholder="Leave blank to keep existing"
            />
            <div className="sm:col-span-2">
              <Input
                id="gpu-type"
                label="GPU Type"
                value={gpuType}
                onChange={(e) => setGpuType(e.target.value)}
                placeholder="e.g. NVIDIA A100 80GB"
              />
            </div>
            <div className="sm:col-span-2">
              <Button loading={saving} onClick={() => void handleSave()}>
                Save Configuration
              </Button>
            </div>
          </CardContent>
        </Card>

        {configs.length > 0 ? (
          <Card>
            <CardHeader>
              <CardTitle>Saved Configurations ({configs.length})</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700">
                      <th className="px-3 py-2">Name</th>
                      <th className="px-3 py-2">Provider</th>
                      <th className="px-3 py-2">Host</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2">Last Validated</th>
                    </tr>
                  </thead>
                  <tbody>
                    {configs.map((config) => (
                      <tr key={config.id} className="border-b border-slate-100 dark:border-slate-800">
                        <td className="px-3 py-3 font-medium">{config.name}</td>
                        <td className="px-3 py-3">{config.provider}</td>
                        <td className="px-3 py-3 font-mono text-xs">{config.host}</td>
                        <td className="px-3 py-3">{config.connectionStatus}</td>
                        <td className="px-3 py-3 text-xs text-slate-500">
                          {config.lastValidatedAt
                            ? new Date(config.lastValidatedAt).toLocaleString()
                            : "Never"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        ) : null}
      </div>
    </AdminShell>
  );
}
