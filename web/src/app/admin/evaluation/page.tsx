"use client";

import { useCallback, useEffect, useState } from "react";
import { BarChart3, ClipboardCheck, Play } from "lucide-react";
import { toast } from "sonner";

import { EvaluationReportModal } from "@/components/admin/EvaluationReportModal";
import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { fetchDatasetVersions } from "@/lib/api/dataset-version-client";
import {
  fetchEvaluableModels,
  fetchEvaluationJobs,
  startEvaluation,
} from "@/lib/api/evaluation-client";
import type { DatasetVersion } from "@/types/dataset-version";
import type { EvaluableModel, EvaluationJob } from "@/types/evaluation";

const jobStatusVariant: Record<
  EvaluationJob["status"],
  "approved" | "pending" | "rejected" | "secondary" | "default"
> = {
  queued: "pending",
  running: "default",
  completed: "approved",
  failed: "rejected",
};

const modelStatusVariant = (status: string) => {
  if (status === "DEPLOYED" || status === "PRODUCTION" || status === "APPROVED") return "approved" as const;
  if (status === "NEEDS_REVIEW" || status === "ARCHIVED") return "rejected" as const;
  if (status === "EVALUATION_RUNNING" || status === "EVALUATION_PENDING") return "default" as const;
  return "secondary" as const;
};

export default function AdminEvaluationPage() {
  const [models, setModels] = useState<EvaluableModel[]>([]);
  const [jobs, setJobs] = useState<EvaluationJob[]>([]);
  const [readyVersions, setReadyVersions] = useState<DatasetVersion[]>([]);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [modelVersion, setModelVersion] = useState("");
  const [evaluationDataset, setEvaluationDataset] = useState("");
  const [selectedJob, setSelectedJob] = useState<EvaluationJob | null>(null);
  const [reportOpen, setReportOpen] = useState(false);

  const load = useCallback(() => {
    return Promise.all([fetchEvaluableModels(), fetchEvaluationJobs(), fetchDatasetVersions()])
      .then(([modelList, jobList, versionList]) => {
        setModels(modelList);
        setJobs(jobList);
        const ready = versionList.filter((version) => version.status === "READY");
        setReadyVersions(ready);
        setModelVersion((current) => current || modelList[0]?.modelName || "");
        setEvaluationDataset((current) => current || ready[0]?.version || "");
      })
      .catch((error) => {
        toast.error(error instanceof Error ? error.message : "Failed to load evaluation data.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleStartEvaluation = async () => {
    if (!modelVersion.trim() || !evaluationDataset) {
      toast.error("Model version and evaluation dataset are required.");
      return;
    }
    setStarting(true);
    try {
      const job = await startEvaluation({
        modelVersion: modelVersion.trim(),
        evaluationDataset,
      });
      toast.success(`Evaluation started — job ${job.evaluationId}.`);
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to start evaluation.");
    } finally {
      setStarting(false);
    }
  };

  const openReport = (job: EvaluationJob) => {
    setSelectedJob(job);
    setReportOpen(true);
  };

  if (loading) {
    return <LoadingSpinner fullScreen label="Loading evaluation dashboard..." />;
  }

  return (
    <AdminShell
      title="Model Evaluation"
      description="Manually evaluate trained models against test datasets. Evaluation never runs automatically."
    >
      <div className="space-y-8">
        <Card>
          <CardHeader>
            <CardTitle>Start Evaluation</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {models.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No trained models available. Complete a training job on the{" "}
                <a href="/admin/training" className="text-indigo-600 hover:underline dark:text-indigo-400">
                  Training
                </a>{" "}
                page first.
              </p>
            ) : readyVersions.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No ready dataset versions for evaluation. Mark a version ready on the Datasets page.
              </p>
            ) : (
              <>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="modelVersion"
                      className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                    >
                      Model version
                    </label>
                    <select
                      id="modelVersion"
                      value={modelVersion}
                      onChange={(event) => setModelVersion(event.target.value)}
                      className="block w-full rounded-lg border border-slate-300 bg-white/80 px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 dark:border-slate-600 dark:bg-slate-800/80 dark:text-slate-100"
                    >
                      {models.map((model) => (
                        <option key={model.id} value={model.modelName}>
                          {model.modelName} — {model.status} ({model.version})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1.5">
                    <label
                      htmlFor="evaluationDataset"
                      className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                    >
                      Evaluation dataset
                    </label>
                    <select
                      id="evaluationDataset"
                      value={evaluationDataset}
                      onChange={(event) => setEvaluationDataset(event.target.value)}
                      className="block w-full rounded-lg border border-slate-300 bg-white/80 px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 dark:border-slate-600 dark:bg-slate-800/80 dark:text-slate-100"
                    >
                      {readyVersions.map((version) => (
                        <option key={version.id} value={version.version}>
                          {version.version} — {version.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <p className="text-sm text-slate-500 dark:text-slate-400">
                  Evaluation runs only when you click the button below. No background or scheduled
                  evaluation occurs.
                </p>
                <Button onClick={handleStartEvaluation} loading={starting}>
                  <Play className="h-4 w-4" />
                  Start Evaluation
                </Button>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Available Models</CardTitle>
          </CardHeader>
          <CardContent>
            {models.length === 0 ? (
              <div className="py-8 text-center">
                <BarChart3 className="mx-auto h-8 w-8 text-slate-400" />
                <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
                  No models registered yet.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      <th className="px-3 py-2 font-medium">Model</th>
                      <th className="px-3 py-2 font-medium">Version</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 font-medium">Accuracy</th>
                      <th className="px-3 py-2 font-medium">Checkpoint</th>
                    </tr>
                  </thead>
                  <tbody>
                    {models.map((model) => (
                      <tr
                        key={model.id}
                        className="border-b border-slate-100 last:border-0 dark:border-slate-800"
                      >
                        <td className="px-3 py-3 font-medium">{model.modelName}</td>
                        <td className="px-3 py-3 font-mono text-xs">{model.version}</td>
                        <td className="px-3 py-3">
                          <Badge variant={modelStatusVariant(model.status)}>{model.status}</Badge>
                        </td>
                        <td className="px-3 py-3 tabular-nums">
                          {model.accuracy > 0 ? `${model.accuracy.toFixed(2)}%` : "—"}
                        </td>
                        <td className="px-3 py-3 font-mono text-xs text-slate-500 dark:text-slate-400">
                          {model.path}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Evaluation History</CardTitle>
          </CardHeader>
          <CardContent>
            {jobs.length === 0 ? (
              <div className="py-8 text-center">
                <ClipboardCheck className="mx-auto h-8 w-8 text-slate-400" />
                <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
                  No evaluation jobs yet.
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
                      <th className="px-3 py-2 font-medium">Accuracy</th>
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
                        <td className="px-3 py-3 font-mono text-xs">{job.evaluationId}</td>
                        <td className="px-3 py-3">{job.modelVersion}</td>
                        <td className="px-3 py-3 font-mono text-xs">{job.evaluationDataset}</td>
                        <td className="px-3 py-3">
                          <Badge variant={jobStatusVariant[job.status]}>{job.status}</Badge>
                        </td>
                        <td className="px-3 py-3 tabular-nums">
                          {job.metrics?.accuracy != null
                            ? `${job.metrics.accuracy.toFixed(2)}%`
                            : "—"}
                        </td>
                        <td className="px-3 py-3 text-xs text-slate-500 dark:text-slate-400">
                          {new Date(job.createdAt).toLocaleString()}
                        </td>
                        <td className="px-3 py-3">
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={job.status !== "completed"}
                            onClick={() => openReport(job)}
                          >
                            View Report
                          </Button>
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

      <EvaluationReportModal job={selectedJob} open={reportOpen} onOpenChange={setReportOpen} />
    </AdminShell>
  );
}
