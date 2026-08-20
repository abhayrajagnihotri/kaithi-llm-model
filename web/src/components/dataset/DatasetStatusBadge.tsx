import type { DatasetStatus } from "@/types/dataset";

import { Badge } from "@/components/ui/badge";

const STAGE_LABELS: Record<string, string> = {
  ANALYZING: "Analyzing",
  OCR_PROCESSING: "OCR Processing",
  EXTRACTING_DATA: "Extracting Data",
  VALIDATING_DATASET: "Validating Dataset",
  TRAINING_READY: "Training Ready",
};

const statusVariant: Record<
  DatasetStatus,
  "default" | "pending" | "approved" | "rejected" | "secondary"
> = {
  UPLOADED: "secondary",
  PROCESSING: "pending",
  READY_FOR_TRAINING: "approved",
  FAILED: "rejected",
  USED_FOR_TRAINING: "default",
};

const statusLabel: Record<DatasetStatus, string> = {
  UPLOADED: "Uploaded",
  PROCESSING: "Processing",
  READY_FOR_TRAINING: "Training Ready",
  FAILED: "Failed",
  USED_FOR_TRAINING: "Used for Training",
};

interface DatasetStatusBadgeProps {
  status: DatasetStatus;
  processingStage?: string | null;
}

export function DatasetStatusBadge({ status, processingStage }: DatasetStatusBadgeProps) {
  const label =
    status === "PROCESSING" && processingStage
      ? STAGE_LABELS[processingStage] ?? statusLabel[status]
      : statusLabel[status];

  return <Badge variant={statusVariant[status]}>{label}</Badge>;
}
