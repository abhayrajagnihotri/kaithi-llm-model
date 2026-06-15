import type { DatasetStatus } from "@/types/dataset";

import { Badge } from "@/components/ui/badge";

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
}

export function DatasetStatusBadge({ status }: DatasetStatusBadgeProps) {
  return (
    <Badge variant={statusVariant[status]}>
      {statusLabel[status]}
    </Badge>
  );
}
