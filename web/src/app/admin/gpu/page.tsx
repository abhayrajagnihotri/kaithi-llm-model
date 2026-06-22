"use client";

import { useCallback, useEffect, useState } from "react";
import { Cpu, RefreshCw, Server, ShieldCheck } from "lucide-react";
import { toast } from "sonner";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/Input";
import { Label } from "@/components/ui/label";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import {
  fetchGpuStatus,
  restartModelServer,
  saveGpuConfig,
  validateGpuConnection,
} from "@/lib/api/mlops-client";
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

  const [name, setName] = useState("Primary GPU");
  const [provider, setProvider] = useState("local");
  const [host, setHost] = useState("localhost");
  const [port, setPort] = useState("22");
  const [sshUsername, setSshUsername] = useState("");
  const [sshPassword, setSshPassword] = useState("");
  const [gpuType, setGpuType] = useState("");

  const load = useCallback(async () => {
    try {
      const data = await fetchGpuStatus();
      setLiveStatus(data.status);
      setConfigs(data.configs);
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
            <div>
              <Label htmlFor="gpu-name">Name</Label>
              <Input id="gpu-name" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="gpu-provider">Provider</Label>
              <Input
                id="gpu-provider"
                value={provider}
                onChange={(e) => setProvider(e.target.value)}
                placeholder="local | digitalocean | aws"
              />
            </div>
            <div>
              <Label htmlFor="gpu-host">Host / IP</Label>
              <Input id="gpu-host" value={host} onChange={(e) => setHost(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="gpu-port">SSH Port</Label>
              <Input id="gpu-port" value={port} onChange={(e) => setPort(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="gpu-user">SSH Username</Label>
              <Input
                id="gpu-user"
                value={sshUsername}
                onChange={(e) => setSshUsername(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="gpu-pass">SSH Password (encrypted at rest)</Label>
              <Input
                id="gpu-pass"
                type="password"
                value={sshPassword}
                onChange={(e) => setSshPassword(e.target.value)}
                placeholder="Leave blank to keep existing"
              />
            </div>
            <div className="sm:col-span-2">
              <Label htmlFor="gpu-type">GPU Type</Label>
              <Input
                id="gpu-type"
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
