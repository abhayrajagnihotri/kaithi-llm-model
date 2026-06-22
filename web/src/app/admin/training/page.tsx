"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Cpu, Pause, Play, Rocket, XCircle } from "lucide-react";
import { toast } from "sonner";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { fetchDatasetVersions } from "@/lib/api/dataset-version-client";
import { pauseTrainingJob, resumeTrainingJob, stopTrainingJob } from "@/lib/api/mlops-client";
import {
  fetchTrainingJobs,
  startModelTraining,
} from "@/lib/api/training-client";
import type { DatasetVersion } from "@/types/dataset-version";
import type { TrainingConfig, TrainingJob, TrainingJobStatus } from "@/types/training";

const statusVariant: Record<TrainingJobStatus, "approved" | "pending" | "rejected" | "secondary" | "default"> = {
  CREATED: "pending",
  DATASET_PREPARATION: "default",
  LOADING_MODEL: "default",
  TRAINING_RUNNING: "default",
  PAUSED: "secondary",
  EVALUATION: "default",
  COMPLETED: "approved",
  FAILED: "rejected",
  CANCELLED: "secondary",
};

const TERMINAL: TrainingJobStatus[] = ["COMPLETED", "FAILED", "CANCELLED"];

export default function AdminTrainingPage() {
  const [jobs, setJobs] = useState<TrainingJob[]>([]);
  const [readyVersions, setReadyVersions] = useState<DatasetVersion[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [modelName, setModelName] = useState("kaithi-llm-v1");
  const [datasetVersion, setDatasetVersion] = useState("");
  const [epochs, setEpochs] = useState("3");
  const [batchSize, setBatchSize] = useState("4");
  const [learningRate, setLearningRate] = useState("0.0002");
  const [loraRank, setLoraRank] = useState("8");
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(() => {
    return Promise.all([fetchTrainingJobs(), fetchDatasetVersions()])
      .then(([jobList, versionList]) => {
        setJobs(jobList);
        const ready = versionList.filter((version) => version.status === "READY");
        setReadyVersions(ready);
        setDatasetVersion((current) => current || ready[0]?.version || "");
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
    setCreating(true);
    try {
      const config: TrainingConfig = {
        epochs: Number(epochs) || 3,
        batchSize: Number(batchSize) || 4,
        learningRate: Number(learningRate) || 0.0002,
        loraRank: Number(loraRank) || 8,
        useQlora: true,
      };
      const job = await startModelTraining({
        modelName: modelName.trim(),
        datasetVersion,
        trainingConfig: config,
      });
      toast.success(`Training started — job ${job.jobId}.`);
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
      await resumeTrainingJob(jobId);
      toast.success("Training resumed.");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Resume failed.");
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
      description="Start GPU fine-tuning manually. Training never runs automatically."
    >
      <div className="space-y-8">
        <Card>
          <CardHeader>
            <CardTitle>Start Model Training</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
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
                  <Input
                    label="LoRA rank"
                    name="loraRank"
                    type="number"
                    min={1}
                    value={loraRank}
                    onChange={(event) => setLoraRank(event.target.value)}
                  />
                </div>
                <p className="text-sm text-slate-500 dark:text-slate-400">
                  Clicking the button below creates a training job and dispatches it to the GPU
                  worker. No training runs until you click.
                </p>
                <Button onClick={handleStartTraining} loading={creating}>
                  <Rocket className="h-4 w-4" />
                  Start Model Training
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
                      <th className="px-3 py-2 font-medium">Job</th>
                      <th className="px-3 py-2 font-medium">Model</th>
                      <th className="px-3 py-2 font-medium">Dataset</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 font-medium">Progress</th>
                      <th className="px-3 py-2 font-medium">Created</th>
                      <th className="px-3 py-2 font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {jobs.map((job) => (
                      <tr
                        key={job.id}
                        className="border-b border-slate-100 last:border-0 dark:border-slate-800"
                      >
                        <td className="px-3 py-3 font-mono text-xs">{job.jobId}</td>
                        <td className="px-3 py-3">{job.modelName ?? "—"}</td>
                        <td className="px-3 py-3 font-mono text-xs">{job.datasetVersion}</td>
                        <td className="px-3 py-3">
                          <Badge variant={statusVariant[job.status]}>{job.status}</Badge>
                        </td>
                        <td className="px-3 py-3 tabular-nums">
                          {job.totalSteps
                            ? `${Math.round(job.progress)}% (${job.currentStep ?? 0}/${job.totalSteps})`
                            : `${Math.round(job.progress)}%`}
                        </td>
                        <td className="px-3 py-3 text-xs text-slate-500 dark:text-slate-400">
                          {job.createdAt ? new Date(job.createdAt).toLocaleString() : "—"}
                        </td>
                        <td className="px-3 py-3">
                          <div className="flex gap-2">
                            <Link href={`/admin/training/${job.jobId}`}>
                              <Button size="sm" variant="secondary">
                                <Play className="h-4 w-4" />
                                Details
                              </Button>
                            </Link>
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
                                {job.status === "PAUSED" ? (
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
