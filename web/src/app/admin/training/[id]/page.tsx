"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Download } from "lucide-react";
import { toast } from "sonner";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { fetchTrainingJob, downloadTrainingModel } from "@/lib/api/training-client";
import type { TrainingJobDetail } from "@/types/training";

export default function TrainingJobDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [job, setJob] = useState<TrainingJobDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchTrainingJob(id)
      .then(setJob)
      .catch((error) => toast.error(error instanceof Error ? error.message : "Failed to load."))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) {
    return <LoadingSpinner fullScreen label="Loading job..." />;
  }

  if (!job) {
    return (
      <AdminShell title="Training job" description="Not found">
        <Link href="/admin/training">
          <Button variant="secondary">
            <ArrowLeft className="h-4 w-4" />
            Back to training
          </Button>
        </Link>
      </AdminShell>
    );
  }

  const timestamps = [
    { label: "Created", value: job.createdAt },
    { label: "Started", value: job.startedAt },
    { label: "Completed", value: job.completedAt },
  ];

  return (
    <AdminShell
      title={`Job ${job.jobId}`}
      description={`${job.modelName ?? "model"} · dataset ${job.datasetVersion}`}
    >
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <Link href="/admin/training">
            <Button variant="secondary" size="sm">
              <ArrowLeft className="h-4 w-4" />
              Back
            </Button>
          </Link>
          <Badge variant={job.status === "COMPLETED" ? "approved" : job.status === "FAILED" ? "rejected" : "pending"}>
            {job.displayStatus ?? job.status}
          </Badge>
          {job.status === "COMPLETED" ? (
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                downloadTrainingModel(job.jobId)
                  .then((url) => window.open(url, "_blank", "noopener,noreferrer"))
                  .catch((error) => toast.error(error instanceof Error ? error.message : "Download failed."))
              }
            >
              <Download className="h-4 w-4" />
              Download model
            </Button>
          ) : null}
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Status</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <dt className="text-sm text-slate-500 dark:text-slate-400">Progress</dt>
                <dd className="text-lg font-semibold">
                  {job.totalSteps
                    ? `${Math.round(job.progress)}% (step ${job.currentStep ?? 0}/${job.totalSteps})`
                    : `${Math.round(job.progress)}%`}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-slate-500 dark:text-slate-400">Checkpoint</dt>
                <dd className="font-mono text-xs text-slate-600 dark:text-slate-400">
                  {job.checkpointPath ?? "—"}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-slate-500 dark:text-slate-400">GPU utilization</dt>
                <dd className="text-lg font-semibold">
                  {job.gpuUtilizationPct != null ? `${job.gpuUtilizationPct.toFixed(0)}%` : "—"}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-slate-500 dark:text-slate-400">GPU memory</dt>
                <dd className="text-lg font-semibold">
                  {job.memoryUsedMb != null ? `${job.memoryUsedMb.toFixed(0)} MB` : "—"}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-slate-500 dark:text-slate-400">Records</dt>
                <dd className="text-lg font-semibold">{job.datasetCount}</dd>
              </div>
              {timestamps.map((item) => (
                <div key={item.label}>
                  <dt className="text-sm text-slate-500 dark:text-slate-400">{item.label}</dt>
                  <dd className="text-sm font-medium">
                    {item.value ? new Date(item.value).toLocaleString() : "—"}
                  </dd>
                </div>
              ))}
            </dl>
            {job.errorMessage ? (
              <p className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
                {job.errorMessage}
              </p>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Logs</CardTitle>
          </CardHeader>
          <CardContent>
            <pre className="max-h-96 overflow-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-700 dark:bg-slate-800/50 dark:text-slate-300">
              {job.trainingLogs ?? "No logs yet."}
            </pre>
          </CardContent>
        </Card>
      </div>
    </AdminShell>
  );
}
