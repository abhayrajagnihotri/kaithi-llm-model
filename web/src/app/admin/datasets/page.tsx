"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Boxes, CheckCircle2, FileStack, Gauge, Plus, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import {
  createDatasetVersion,
  deleteDatasetVersion,
  fetchDatasetVersions,
  fetchDatasetVersionStats,
  markDatasetVersionReady,
} from "@/lib/api/dataset-version-client";
import type {
  DatasetVersion,
  DatasetVersionStats,
  DatasetVersionStatus,
} from "@/types/dataset-version";
import type { ExportStatistics } from "@/types/export";

const statusVariant: Record<DatasetVersionStatus, "approved" | "pending" | "secondary"> = {
  READY: "approved",
  DRAFT: "pending",
  ARCHIVED: "secondary",
};

export default function AdminDatasetsPage() {
  const [versions, setVersions] = useState<DatasetVersion[]>([]);
  const [stats, setStats] = useState<DatasetVersionStats | null>(null);
  const [uploadStats, setUploadStats] = useState<ExportStatistics | null>(null);
  const [loadingVersions, setLoadingVersions] = useState(true);
  const [loadingStats, setLoadingStats] = useState(true);
  const [loadingUploads, setLoadingUploads] = useState(true);
  const [versionsError, setVersionsError] = useState<string | null>(null);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadVersions = useCallback(() => {
    setLoadingVersions(true);
    setVersionsError(null);
    return fetchDatasetVersions()
      .then(setVersions)
      .catch((error) => {
        const message = error instanceof Error ? error.message : "Failed to load dataset versions.";
        setVersionsError(message);
        toast.error(message);
      })
      .finally(() => setLoadingVersions(false));
  }, []);

  const loadStats = useCallback(() => {
    setLoadingStats(true);
    setStatsError(null);
    return fetchDatasetVersionStats()
      .then(setStats)
      .catch((error) => {
        const message = error instanceof Error ? error.message : "Failed to load statistics.";
        setStatsError(message);
        toast.error(message);
      })
      .finally(() => setLoadingStats(false));
  }, []);

  const loadUploadStats = useCallback(() => {
    setLoadingUploads(true);
    return fetch("/api/admin/export/stats", { credentials: "include" })
      .then(async (response) => {
        if (!response.ok) {
          throw new Error("Failed to load training-ready upload count.");
        }
        const data = (await response.json()) as { stats: ExportStatistics };
        setUploadStats(data.stats);
      })
      .catch((error) => {
        toast.error(error instanceof Error ? error.message : "Failed to load upload stats.");
      })
      .finally(() => setLoadingUploads(false));
  }, []);

  const load = useCallback(() => {
    return Promise.all([loadVersions(), loadStats(), loadUploadStats()]);
  }, [loadVersions, loadStats, loadUploadStats]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async () => {
    if (!name.trim()) {
      toast.error("Dataset name is required.");
      return;
    }
    setCreating(true);
    try {
      const version = await createDatasetVersion({
        name: name.trim(),
        description: description.trim() || undefined,
      });
      toast.success(`Created dataset version ${version.version}.`);
      setName("");
      setDescription("");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to create version.");
    } finally {
      setCreating(false);
    }
  };

  const handleMarkReady = async (id: string) => {
    setBusyId(id);
    try {
      await markDatasetVersionReady(id);
      toast.success("Dataset version marked ready.");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Action failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Delete this dataset version and its stored files?")) return;
    setBusyId(id);
    try {
      await deleteDatasetVersion(id);
      toast.success("Dataset version deleted.");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Delete failed.");
    } finally {
      setBusyId(null);
    }
  };

  if (loadingVersions && loadingStats && loadingUploads) {
    return <LoadingSpinner fullScreen label="Loading datasets..." />;
  }

  const statCards = [
    { label: "Total Versions", value: stats?.totalVersions ?? 0, icon: FileStack, color: "text-indigo-600 dark:text-indigo-400" },
    { label: "Ready", value: stats?.readyVersions ?? 0, icon: CheckCircle2, color: "text-emerald-600 dark:text-emerald-400" },
    { label: "Draft", value: stats?.draftVersions ?? 0, icon: Boxes, color: "text-amber-600 dark:text-amber-400" },
    { label: "Avg Quality", value: stats?.averageQualityScore ?? 0, icon: Gauge, color: "text-violet-600 dark:text-violet-400" },
  ];

  return (
    <AdminShell
      title="Dataset Management"
      description="Create versioned, training-ready datasets from approved uploads."
    >
      <div className="space-y-8">
        {statsError ? (
          <p className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
            Could not load version statistics: {statsError}
          </p>
        ) : null}

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-slate-500 dark:text-slate-400">
                Training-ready uploads
              </CardTitle>
              <Upload className="h-4 w-4 text-sky-600 dark:text-sky-400" />
            </CardHeader>
            <CardContent>
              <p className="text-3xl font-bold tabular-nums text-sky-600 dark:text-sky-400">
                {loadingUploads ? "…" : (uploadStats?.totalReady ?? 0)}
              </p>
              {!loadingUploads && uploadStats ? (
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  {uploadStats.totalTextFiles} text · {uploadStats.totalImages} image
                </p>
              ) : null}
            </CardContent>
          </Card>
          {statCards.map(({ label, value, icon: Icon, color }) => (
            <Card key={label}>
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardTitle className="text-sm font-medium text-slate-500 dark:text-slate-400">
                  {label}
                </CardTitle>
                <Icon className={`h-4 w-4 ${color}`} />
              </CardHeader>
              <CardContent>
                <p className={`text-3xl font-bold tabular-nums ${color}`}>{value}</p>
              </CardContent>
            </Card>
          ))}
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Create new version</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Dataset name"
                name="name"
                placeholder="Kaithi Hindi Dataset"
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
              <Input
                label="Description (optional)"
                name="description"
                placeholder="First production cut"
                value={description}
                onChange={(event) => setDescription(event.target.value)}
              />
            </div>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              A new version is built from all approved (training-ready) uploads and stored as
              train / validation / test splits in object storage. Existing versions are never
              overwritten.
              {!loadingUploads && uploadStats?.totalReady === 0 ? (
                <span className="mt-1 block text-amber-600 dark:text-amber-400">
                  No training-ready uploads available yet. Users must upload and pass validation first.
                </span>
              ) : null}
            </p>
            <Button
              onClick={handleCreate}
              loading={creating}
              disabled={!loadingUploads && (uploadStats?.totalReady ?? 0) === 0}
            >
              <Plus className="h-4 w-4" />
              Create version
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Dataset versions</CardTitle>
          </CardHeader>
          <CardContent>
            {loadingVersions ? (
              <div className="flex justify-center py-8">
                <LoadingSpinner label="Loading versions..." />
              </div>
            ) : versionsError ? (
              <p className="py-8 text-center text-sm text-red-600 dark:text-red-400">
                {versionsError}
              </p>
            ) : versions.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500 dark:text-slate-400">
                No dataset versions yet. Create one above once uploads are training-ready.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      <th className="px-3 py-2 font-medium">Name</th>
                      <th className="px-3 py-2 font-medium">Version</th>
                      <th className="px-3 py-2 font-medium">Created</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 font-medium">Records</th>
                      <th className="px-3 py-2 font-medium">Quality</th>
                      <th className="px-3 py-2 font-medium">Splits (t/v/t)</th>
                      <th className="px-3 py-2 font-medium">Storage path</th>
                      <th className="px-3 py-2 font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {versions.map((version) => (
                      <tr
                        key={version.id}
                        className="border-b border-slate-100 last:border-0 dark:border-slate-800"
                      >
                        <td className="px-3 py-3">
                          <Link
                            href={`/admin/datasets/${version.id}`}
                            className="font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                          >
                            {version.name}
                          </Link>
                        </td>
                        <td className="px-3 py-3 font-mono text-xs">{version.version}</td>
                        <td className="px-3 py-3 text-xs text-slate-500 dark:text-slate-400">
                          {new Date(version.createdAt).toLocaleDateString()}
                        </td>
                        <td className="px-3 py-3">
                          <Badge variant={statusVariant[version.status]}>{version.status}</Badge>
                        </td>
                        <td className="px-3 py-3 tabular-nums">{version.totalRecords}</td>
                        <td className="px-3 py-3 tabular-nums">
                          {version.qualityScore ?? "—"}
                        </td>
                        <td className="px-3 py-3 tabular-nums text-xs text-slate-500 dark:text-slate-400">
                          {version.trainCount}/{version.validationCount}/{version.testCount}
                        </td>
                        <td className="max-w-[12rem] truncate px-3 py-3 font-mono text-xs text-slate-500 dark:text-slate-400" title={version.storagePath}>
                          {version.storagePath || "—"}
                        </td>
                        <td className="px-3 py-3">
                          <div className="flex gap-2">
                            {version.status !== "READY" ? (
                              <Button
                                size="sm"
                                variant="secondary"
                                loading={busyId === version.id}
                                onClick={() => handleMarkReady(version.id)}
                              >
                                Mark ready
                              </Button>
                            ) : null}
                            <Button
                              size="sm"
                              variant="danger"
                              loading={busyId === version.id}
                              onClick={() => handleDelete(version.id)}
                            >
                              <Trash2 className="h-4 w-4" />
                            </Button>
                          </div>
                        </td>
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
