"use client";

import { useEffect, useState } from "react";

import { DatasetPreview } from "@/components/dataset/DatasetPreview";
import { DatasetStatusBadge } from "@/components/dataset/DatasetStatusBadge";
import { Button } from "@/components/ui/Button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatDate } from "@/lib/utils";
import type { DatasetEntry } from "@/types/dataset";

interface DatasetDetailDialogProps {
  dataset: DatasetEntry | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSave: (id: string, hindiTranslation: string) => void | Promise<void>;
  onApprove: (id: string) => void | Promise<void>;
  onReject: (id: string) => void | Promise<void>;
  onDelete: (id: string) => void | Promise<void>;
}

export function DatasetDetailDialog({
  dataset,
  open,
  onOpenChange,
  onSave,
  onApprove,
  onReject,
  onDelete,
}: DatasetDetailDialogProps) {
  const [translation, setTranslation] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (dataset) {
      setTranslation(dataset.hindiTranslation);
    }
  }, [dataset]);

  if (!dataset) {
    return null;
  }

  const handleSave = async () => {
    setSaving(true);
    await onSave(dataset.id, translation.trim());
    setSaving(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-3">
            Dataset Details
            <DatasetStatusBadge status={dataset.status} />
          </DialogTitle>
          <DialogDescription>
            Submitted by {dataset.userName} ({dataset.userEmail}) on{" "}
            {formatDate(dataset.createdAt)}
          </DialogDescription>
        </DialogHeader>

        <div className="grid gap-6 lg:grid-cols-2">
          <DatasetPreview
            kaithiImage={dataset.kaithiImage ?? undefined}
            kaithiText={dataset.kaithiText ?? undefined}
            hindiTranslation={translation}
          />

          <div className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="edit-translation">Edit Hindi Translation</Label>
              <Textarea
                id="edit-translation"
                value={translation}
                onChange={(e) => setTranslation(e.target.value)}
                rows={8}
              />
            </div>

            <dl className="grid grid-cols-2 gap-3 rounded-lg bg-slate-50 p-4 text-sm dark:bg-slate-800/50">
              <div>
                <dt className="text-slate-500 dark:text-slate-400">Role</dt>
                <dd className="capitalize">{dataset.role}</dd>
              </div>
              <div>
                <dt className="text-slate-500 dark:text-slate-400">Updated</dt>
                <dd>{formatDate(dataset.updatedAt)}</dd>
              </div>
            </dl>
          </div>
        </div>

        <DialogFooter className="gap-2 sm:gap-0">
          <Button variant="danger" size="sm" onClick={() => onDelete(dataset.id)}>
            Delete
          </Button>
          <div className="flex flex-1 flex-wrap justify-end gap-2">
            <Button variant="secondary" size="sm" onClick={handleSave} loading={saving}>
              Save Translation
            </Button>
            {dataset.status !== "approved" ? (
              <Button size="sm" onClick={() => onApprove(dataset.id)}>
                Approve
              </Button>
            ) : null}
            {dataset.status !== "rejected" ? (
              <Button variant="secondary" size="sm" onClick={() => onReject(dataset.id)}>
                Reject
              </Button>
            ) : null}
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
