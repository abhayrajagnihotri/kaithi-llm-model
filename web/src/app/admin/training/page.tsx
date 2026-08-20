"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Cpu, Download, FileText, Pause, Play, Rocket, Server, XCircle } from "lucide-react";
import { toast } from "sonner";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { fetchDatasetVersions } from "@/lib/api/dataset-version-client";
import { listGpus } from "@/lib/api/gpu-lifecycle-client";
import { pauseTrainingJob, stopTrainingJob } from "@/lib/api/mlops-client";
import {
  downloadTrainingModel,
  fetchTrainingJobs,
  resumeTrainingJobApi,
  startModelTraining,
} from "@/lib/api/training-client";
import type { GpuInstance } from "@/types/cloud-gpu";
import type { DatasetVersion } from "@/types/dataset-version";
import type { TrainingConfig, TrainingJob, TrainingJobStatus } from "@/types/training";

const statusVariant: Record<
  TrainingJobStatus,
  "approved" | "pending" | "rejected" | "secondary" | "default"
> = {
  CREATED: "pending",
  PROVISIONING_GPU: "default",
  CONFIGURING_ENVIRONMENT: "default",
  DATASET_PREPARATION: "default",
  LOADING_MODEL: "default",
  STARTING_TRAINING: "default",
  TRAINING_RUNNING: "default",
  UPLOADING_MODEL: "default",
  PAUSED: "secondary",
  EVALUATION: "default",
  COMPLETED: "approved",
  FAILED: "rejected",
  CANCELLED: "secondary",
  CLEANING_RESOURCE: "default",
};

const TERMINAL: TrainingJobStatus[] = ["COMPLETED", "FAILED", "CANCELLED"];

// GPUs that can accept a training workload.
const ATTACHABLE = new Set(["READY", "STOPPED"]);

function formatDuration(seconds: number | null): string {
  if (seconds == null || seconds <= 0) return "—";
  const mins = Math.floor(seconds / 60);
  const hrs = Math.floor(mins / 60);
  if (hrs > 0) return `${hrs}h ${mins % 60}m`;
  return `${mins}m`;
}

export default function AdminTrainingPage() {
  const [jobs, setJobs] = useState<TrainingJob[]>([]);
  const [readyVersions, setReadyVersions] = useState<DatasetVersion[]>([]);
  const [poolGpus, setPoolGpus] = useState<GpuInstance[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [modelName, setModelName] = useState("kaithi-llm-v1");
  const [datasetVersion, setDatasetVersion] = useState("");
  const [epochs, setEpochs] = useState("3");
  const [batchSize, setBatchSize] = useState("4");
  const [learningRate, setLearningRate] = useState("0.0002");
  const [loraRank, setLoraRank] = useState("8");
  const [fineTuneMethod, setFineTuneMethod] = useState<"qlora" | "full">("qlora");
  const [selectedGpuInstanceId, setSelectedGpuInstanceId] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const attachableGpus = useMemo(
    () =>
      poolGpus.filter(
        (g) => ATTACHABLE.has(g.status) && (g.readyForTraining ?? g.bootstrapStatus === "READY"),
      ),
    [poolGpus],
  );

  const selectedGpu = useMemo(
    () => poolGpus.find((g) => g.id === selectedGpuInstanceId) ?? null,
    [poolGpus, selectedGpuInstanceId],
  );

  const load = useCallback(() => {
    return Promise.all([fetchTrainingJobs(), fetchDatasetVersions(), listGpus(false)])
      .then(([jobList, versionList, gpuList]) => {
        setJobs(jobList);
        const ready = versionList.filter((version) => version.status === "READY");
        setReadyVersions(ready);
        setDatasetVersion((current) => current || ready[0]?.version || "");
        setPoolGpus(gpuList);
        const firstAttachable = gpuList.find((g) => ATTACHABLE.has(g.status));
        setSelectedGpuInstanceId((current) => current || firstAttachable?.id || "");
      })
      .catch((error) => {
        toast.error(error instanceof Error ? error.message : "Failed to load training data.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleStartTraining = async () => {
    if (!modelName.trim() || !datasetVersion) {
      toast.error("Model name and a ready dataset version are required.");
      return;
    }
    if (!selectedGpuInstanceId) {
      toast.error("Select a GPU from the pool. Create one on the GPU Management page.");
      return;
    }

    setCreating(true);
    try {
      const config: TrainingConfig = {
        epochs: Number(epochs) || 3,
        batchSize: Number(batchSize) || 4,
        learningRate: Number(learningRate) || 0.0002,
        loraRank: Number(loraRank) || 8,
        useQlora: fineTuneMethod === "qlora",
      };
      const job = await startModelTraining({
        modelName: modelName.trim(),
        datasetVersion,
        trainingConfig: config,
        gpuInstanceId: selectedGpuInstanceId,
      });
      toast.success(`Training started — job ${job.jobId} attached to the selected GPU.`);
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to start training.");
    } finally {
      setCreating(false);
    }
  };

  const handleCancel = async (jobId: string) => {
    setBusyId(jobId);
    try {
      await stopTrainingJob(jobId);
      toast.success("Training job stopped.");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Stop failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handlePause = async (jobId: string) => {
    setBusyId(jobId);
    try {
      await pauseTrainingJob(jobId);
      toast.success("Training paused.");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Pause failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleResume = async (jobId: string) => {
    setBusyId(jobId);
    try {
      await resumeTrainingJobApi(jobId);
      toast.success("Training resumed.");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Resume failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleDownloadModel = async (jobId: string) => {
    setBusyId(jobId);
    try {
      const url = await downloadTrainingModel(jobId);
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Download failed.");
    } finally {
      setBusyId(null);
    }
  };

  if (loading) {
    return <LoadingSpinner fullScreen label="Loading training jobs..." />;
  }

  return (
    <AdminShell
      title="Model Training"
      description="Select a ready GPU from the pool and start real fine-tuning."
    >
      <div className="space-y-8">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Rocket className="h-5 w-5" />
              Start Model Training
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            {readyVersions.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No ready dataset versions yet. Mark a version ready on the{" "}
                <Link href="/admin/datasets" className="text-indigo-600 hover:underline dark:text-indigo-400">
                  Datasets
                </Link>{" "}
                page first.
              </p>
            ) : (
              <>
                <div>
                  <h3 className="mb-3 text-sm font-semibold text-slate-700 dark:text-slate-300">
                    Model Configuration
                  </h3>
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    <Input
                      label="Model name"
                      name="modelName"
                      placeholder="kaithi-llm-v1"
                      value={modelName}
                      onChange={(event) => setModelName(event.target.value)}
                    />
                    <div className="space-y-1.5">
                      <label
                        htmlFor="datasetVersion"
                        className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                      >
                        Dataset version
                      </label>
                      <select
                        id="datasetVersion"
                        value={datasetVersion}
                        onChange={(event) => setDatasetVersion(event.target.value)}
                        className="block w-full rounded-lg border border-slate-300 bg-white/80 px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 dark:border-slate-600 dark:bg-slate-800/80 dark:text-slate-100"
                      >
                        {readyVersions.map((version) => (
                          <option key={version.id} value={version.version}>
                            {version.version} — {version.name} ({version.totalRecords} records)
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <label
                        htmlFor="fineTuneMethod"
                        className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                      >
                        Fine-tuning method
                      </label>
                      <select
                        id="fineTuneMethod"
                        value={fineTuneMethod}
                        onChange={(event) =>
                          setFineTuneMethod(event.target.value as "qlora" | "full")
                        }
                        className="block w-full rounded-lg border border-slate-300 bg-white/80 px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 dark:border-slate-600 dark:bg-slate-800/80 dark:text-slate-100"
                      >
                        <option value="qlora">QLoRA</option>
                        <option value="full">Full fine-tuning</option>
                      </select>
                    </div>
                    <Input
                      label="Epochs"
                      name="epochs"
                      type="number"
                      min={1}
                      value={epochs}
                      onChange={(event) => setEpochs(event.target.value)}
                    />
                    <Input
                      label="Batch size"
                      name="batchSize"
                      type="number"
                      min={1}
                      value={batchSize}
                      onChange={(event) => setBatchSize(event.target.value)}
                    />
                    <Input
                      label="Learning rate"
                      name="learningRate"
                      type="number"
                      step="0.0001"
                      value={learningRate}
                      onChange={(event) => setLearningRate(event.target.value)}
                    />
                    {fineTuneMethod === "qlora" ? (
                      <Input
                        label="LoRA rank"
                        name="loraRank"
                        type="number"
                        min={1}
                        value={loraRank}
                        onChange={(event) => setLoraRank(event.target.value)}
                      />
                    ) : null}
                  </div>
                </div>

                <div>
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-700 dark:text-slate-300">
                    <Server className="h-4 w-4" />
                    GPU Selection
                  </h3>
                  {attachableGpus.length === 0 ? (
                    <p className="text-sm text-slate-500 dark:text-slate-400">
                      No ready GPUs in the pool. Create and provision a GPU on the{" "}
                      <Link
                        href="/admin/gpu"
                        className="text-indigo-600 hover:underline dark:text-indigo-400"
                      >
                        GPU Management
                      </Link>{" "}
                      page first.
                    </p>
                  ) : (
                    <div className="space-y-1.5">
                      <label
                        htmlFor="gpuInstance"
                        className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                      >
                        Select a GPU from the pool
                      </label>
                      <select
                        id="gpuInstance"
                        value={selectedGpuInstanceId}
                        onChange={(event) => setSelectedGpuInstanceId(event.target.value)}
                        className="block w-full rounded-lg border border-slate-300 bg-white/80 px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 dark:border-slate-600 dark:bg-slate-800/80 dark:text-slate-100"
                      >
                        {attachableGpus.map((gpu) => (
                          <option key={gpu.id} value={gpu.id}>
                            {gpu.name ?? gpu.gpuType} — {gpu.provider.toUpperCase()} — {gpu.status}
                            {gpu.ipAddress ? ` (${gpu.ipAddress})` : ""}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  {selectedGpu ? (
                    <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4 dark:border-slate-700 dark:bg-slate-800/50">
                      <div className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
                        <div>
                          <span className="text-slate-500">GPU</span>
                          <p className="font-medium">{selectedGpu.gpuType}</p>
                        </div>
                        <div>
                          <span className="text-slate-500">Provider</span>
                          <p className="font-medium uppercase">{selectedGpu.provider}</p>
                        </div>
                        <div>
                          <span className="text-slate-500">Status</span>
                          <p className="font-medium">{selectedGpu.status}</p>
                        </div>
                        <div>
                          <span className="text-slate-500">Cost</span>
                          <p className="font-medium text-indigo-600 dark:text-indigo-400">
                            {selectedGpu.hourlyCost != null
                              ? `$${selectedGpu.hourlyCost.toFixed(2)}/hr`
                              : "—"}
                          </p>
                        </div>
                      </div>
                    </div>
                  ) : null}
                </div>

                <p className="text-sm text-slate-500 dark:text-slate-400">
                  START TRAINING attaches the job to the selected GPU, runs real fine-tuning, uploads
                  the model, then releases the GPU back to the pool (it is not terminated).
                </p>
                <Button onClick={handleStartTraining} loading={creating}>
                  <Rocket className="h-4 w-4" />
                  Start Training
                </Button>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Jobs</CardTitle>
          </CardHeader>
          <CardContent>
            {jobs.length === 0 ? (
              <div className="py-10 text-center">
                <Cpu className="mx-auto h-8 w-8 text-slate-400" />
                <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
                  No training jobs yet.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      <th className="px-3 py-2 font-medium">Dataset</th>
                      <th className="px-3 py-2 font-medium">Model</th>
                      <th className="px-3 py-2 font-medium">GPU</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 font-medium">Progress</th>
                      <th className="px-3 py-2 font-medium">Started</th>
                      <th className="px-3 py-2 font-medium">Duration</th>
                      <th className="px-3 py-2 font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {jobs.map((job) => (
                      <tr
                        key={job.id}
                        className="border-b border-slate-100 last:border-0 dark:border-slate-800"
                      >
                        <td className="px-3 py-3 font-mono text-xs">{job.datasetVersion}</td>
                        <td className="px-3 py-3">{job.modelName ?? "—"}</td>
                        <td className="px-3 py-3 text-xs">
                          {job.gpuType ?? "—"}
                          {job.provider ? ` · ${job.provider}` : ""}
                        </td>
                        <td className="px-3 py-3">
                          <Badge variant={statusVariant[job.status]}>
                            {job.displayStatus ?? job.status}
                          </Badge>
                        </td>
                        <td className="px-3 py-3 tabular-nums">
                          {job.totalSteps
                            ? `${Math.round(job.progress)}% (${job.currentStep ?? 0}/${job.totalSteps})`
                            : `${Math.round(job.progress)}%`}
                          {job.currentLoss != null ? (
                            <span className="ml-1 block text-xs text-slate-400">
                              loss={job.currentLoss.toFixed(4)}
                              {job.gpuUtilizationPct != null
                                ? ` · GPU ${job.gpuUtilizationPct.toFixed(0)}%`
                                : ""}
                            </span>
                          ) : null}
                        </td>
                        <td className="px-3 py-3 text-xs text-slate-500 dark:text-slate-400">
                          {job.startedAt ? new Date(job.startedAt).toLocaleString() : "—"}
                        </td>
                        <td className="px-3 py-3 text-xs text-slate-500 dark:text-slate-400">
                          {formatDuration(job.durationSeconds)}
                        </td>
                        <td className="px-3 py-3">
                          <div className="flex gap-2">
                            <Link href={`/admin/training/${job.jobId}`}>
                              <Button size="sm" variant="secondary">
                                <FileText className="h-4 w-4" />
                                Logs
                              </Button>
                            </Link>
                            {job.status === "COMPLETED" ? (
                              <Button
                                size="sm"
                                variant="secondary"
                                loading={busyId === job.jobId}
                                onClick={() => handleDownloadModel(job.jobId)}
                              >
                                <Download className="h-4 w-4" />
                              </Button>
                            ) : null}
                            {TERMINAL.includes(job.status) ? null : (
                              <>
                                {job.status === "TRAINING_RUNNING" ? (
                                  <Button
                                    size="sm"
                                    variant="secondary"
                                    loading={busyId === job.jobId}
                                    onClick={() => handlePause(job.jobId)}
                                  >
                                    <Pause className="h-4 w-4" />
                                  </Button>
                                ) : null}
                                {job.status === "PAUSED" || (job.status === "FAILED" && job.checkpointPath) ? (
                                  <Button
                                    size="sm"
                                    loading={busyId === job.jobId}
                                    onClick={() => handleResume(job.jobId)}
                                  >
                                    <Play className="h-4 w-4" />
                                  </Button>
                                ) : null}
                                <Button
                                  size="sm"
                                  variant="danger"
                                  loading={busyId === job.jobId}
                                  onClick={() => handleCancel(job.jobId)}
                                >
                                  <XCircle className="h-4 w-4" />
                                </Button>
                              </>
                            )}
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
