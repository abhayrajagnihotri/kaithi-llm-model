"use client";

import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { EvaluationJob } from "@/types/evaluation";

interface EvaluationReportModalProps {
  job: EvaluationJob | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString();
}

export function EvaluationReportModal({ job, open, onOpenChange }: EvaluationReportModalProps) {
  const metrics = job?.metrics;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Evaluation Report</DialogTitle>
          <DialogDescription>
            Metrics and status for evaluation job {job?.evaluationId ?? "—"}.
          </DialogDescription>
        </DialogHeader>

        {!job ? null : !metrics ? (
          <div className="rounded-lg border border-dashed border-slate-200 py-8 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
            {job.status === "failed"
              ? job.errorMessage ?? "Evaluation failed before metrics were generated."
              : "Report not available yet."}
          </div>
        ) : (
          <div className="space-y-6">
            <section className="grid gap-3 sm:grid-cols-2">
              <div>
                <p className="text-xs text-slate-500 dark:text-slate-400">Model</p>
                <p className="font-medium text-slate-900 dark:text-white">{metrics.model}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500 dark:text-slate-400">Dataset</p>
                <p className="font-medium text-slate-900 dark:text-white">{metrics.dataset}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500 dark:text-slate-400">Overall accuracy</p>
                <p className="text-2xl font-bold text-indigo-600 dark:text-indigo-400">
                  {metrics.accuracy.toFixed(2)}%
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500 dark:text-slate-400">Result</p>
                <Badge variant={metrics.status === "passed" ? "approved" : "rejected"}>
                  {metrics.status}
                </Badge>
              </div>
            </section>

            <section>
              <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Metrics
              </h3>
              <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Character accuracy</dt>
                  <dd className="text-lg font-semibold text-slate-900 dark:text-white">
                    {metrics.characterAccuracy?.toFixed(2) ?? metrics.accuracy.toFixed(2)}%
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Exact match accuracy</dt>
                  <dd className="text-lg font-semibold text-slate-900 dark:text-white">
                    {metrics.exactMatchAccuracy?.toFixed(2) ?? "—"}%
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">BLEU score</dt>
                  <dd className="text-lg font-semibold text-slate-900 dark:text-white">
                    {metrics.bleuScore?.toFixed(4) ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Total samples</dt>
                  <dd className="text-lg font-semibold text-slate-900 dark:text-white">
                    {metrics.samples}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Failed samples</dt>
                  <dd className="text-lg font-semibold text-red-600 dark:text-red-400">
                    {metrics.failedSamples ?? 0}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Completed</dt>
                  <dd className="text-sm text-slate-900 dark:text-white">
                    {formatDate(job.completedAt)}
                  </dd>
                </div>
              </dl>
            </section>

            {job.reportPath ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Report stored at: <span className="font-mono">{job.reportPath}</span>
              </p>
            ) : null}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
