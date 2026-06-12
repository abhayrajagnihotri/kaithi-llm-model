import type { DatasetStatus } from "@/types/dataset";

import { Badge } from "@/components/ui/badge";

const statusVariant: Record<
  DatasetStatus,
  "pending" | "approved" | "rejected"
> = {
  pending: "pending",
  approved: "approved",
  rejected: "rejected",
};

interface DatasetStatusBadgeProps {
  status: DatasetStatus;
}

export function DatasetStatusBadge({ status }: DatasetStatusBadgeProps) {
  return (
    <Badge variant={statusVariant[status]} className="capitalize">
      {status}
    </Badge>
  );
}
