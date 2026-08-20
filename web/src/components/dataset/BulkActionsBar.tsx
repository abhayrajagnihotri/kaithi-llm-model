"use client";

import { CheckCircle2, Trash2, XCircle } from "lucide-react";

import { Button } from "@/components/ui/Button";

interface BulkActionsBarProps {
  selectedCount: number;
  onApprove: () => void;
  onReject: () => void;
  onDelete: () => void;
  onClear: () => void;
}

export function BulkActionsBar({
  selectedCount,
  onApprove,
  onReject,
  onDelete,
  onClear,
}: BulkActionsBarProps) {
  if (selectedCount === 0) {
    return null;
  }

  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 dark:border-indigo-800 dark:bg-indigo-950/30">
      <span className="text-sm font-medium text-indigo-900 dark:text-indigo-200">
        {selectedCount} selected
      </span>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={onApprove}>
          <CheckCircle2 className="h-4 w-4" />
          Approve
        </Button>
        <Button variant="secondary" size="sm" onClick={onReject}>
          <XCircle className="h-4 w-4" />
          Reject
        </Button>
        <Button variant="danger" size="sm" onClick={onDelete}>
          <Trash2 className="h-4 w-4" />
          Delete
        </Button>
        <Button variant="ghost" size="sm" onClick={onClear}>
          Clear
        </Button>
      </div>
    </div>
  );
}
