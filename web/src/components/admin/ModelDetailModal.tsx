"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { RegistryModel } from "@/types/model-registry";

function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString();
}

function statusVariant(
  status: string,
): "approved" | "pending" | "rejected" | "secondary" | "default" {
  if (status === "DEPLOYED" || status === "PRODUCTION" || status === "APPROVED") {
    return "approved";
  }
  if (status === "NEEDS_REVIEW" || status === "ARCHIVED") return "rejected";
  if (
    status === "EVALUATION_PENDING" ||
    status === "EVALUATION_RUNNING" ||
    status === "TRAINED"
  ) {
    return "pending";
  }
  return "secondary";
}

interface ModelDetailModalProps {
  model: RegistryModel | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onApprove: (id: string) => void;
  onDeploy: (id: string) => void;
  onArchive: (id: string) => void;
  busyId: string | null;
}

export function ModelDetailModal({
  model,
  open,
  onOpenChange,
  onApprove,
  onDeploy,
  onArchive,
  busyId,
}: ModelDetailModalProps) {
  if (!model) return null;

  const canApprove =
    model.status === "EVALUATION_COMPLETED" || model.status === "NEEDS_REVIEW";
  const canDeploy = model.status === "APPROVED";
  const canArchive = model.status !== "ARCHIVED";

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{model.modelName}</DialogTitle>
          <DialogDescription>
            Version {model.version} — lifecycle management
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-6">
          <dl className="grid gap-3 sm:grid-cols-2">
            <div>
              <dt className="text-xs text-slate-500 dark:text-slate-400">Status</dt>
              <dd className="mt-0.5">
                <Badge variant={statusVariant(model.status)}>{model.status}</Badge>
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500 dark:text-slate-400">Evaluation score</dt>
              <dd className="text-lg font-semibold text-indigo-600 dark:text-indigo-400">
                {model.accuracy > 0 ? `${model.accuracy.toFixed(2)}%` : "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500 dark:text-slate-400">Dataset version</dt>
              <dd className="text-sm text-slate-900 dark:text-white">
                {model.datasetVersion ?? "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500 dark:text-slate-400">Training job</dt>
              <dd className="font-mono text-xs text-slate-600 dark:text-slate-300">
                {model.trainingJobId ?? "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500 dark:text-slate-400">Created</dt>
              <dd className="text-sm text-slate-900 dark:text-white">
                {formatDate(model.createdAt)}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500 dark:text-slate-400">Deployed</dt>
              <dd className="text-sm text-slate-900 dark:text-white">
                {formatDate(model.deployedAt)}
              </dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs text-slate-500 dark:text-slate-400">Checkpoint path</dt>
              <dd className="mt-0.5 break-all font-mono text-xs text-slate-600 dark:text-slate-300">
                {model.path}
              </dd>
            </div>
            {model.evaluationReportPath ? (
              <div className="sm:col-span-2">
                <dt className="text-xs text-slate-500 dark:text-slate-400">Evaluation report</dt>
                <dd className="mt-0.5 break-all font-mono text-xs text-slate-600 dark:text-slate-300">
                  {model.evaluationReportPath}
                </dd>
              </div>
            ) : null}
          </dl>

          <div className="flex flex-wrap gap-2 border-t border-slate-200 pt-4 dark:border-slate-700">
            <Button
              size="sm"
              disabled={!canApprove}
              loading={busyId === `${model.id}-approve`}
              onClick={() => onApprove(model.id)}
            >
              Approve
            </Button>
            <Button
              size="sm"
              variant="primary"
              disabled={!canDeploy}
              loading={busyId === `${model.id}-deploy`}
              onClick={() => onDeploy(model.id)}
            >
              Deploy
            </Button>
            <Button
              size="sm"
              variant="danger"
              disabled={!canArchive}
              loading={busyId === `${model.id}-archive`}
              onClick={() => onArchive(model.id)}
            >
              Archive
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
