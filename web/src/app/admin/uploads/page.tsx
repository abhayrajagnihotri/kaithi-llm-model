"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Eye, ImageIcon } from "lucide-react";
import { toast } from "sonner";

import { BulkActionsBar } from "@/components/dataset/BulkActionsBar";
import { DatasetFilters } from "@/components/dataset/DatasetFilters";
import { DatasetStatusBadge } from "@/components/dataset/DatasetStatusBadge";
import { EmptyState } from "@/components/dataset/EmptyState";
import { PaginationControls } from "@/components/dataset/PaginationControls";
import { DatasetDetailDialog } from "@/components/dialogs/DatasetDetailDialog";
import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { usePagination } from "@/hooks/usePagination";
import {
  approveDatasetApi,
  bulkDatasetActionApi,
  deleteDatasetApi,
  fetchAllDatasets,
  rejectDatasetApi,
  updateDatasetApi,
} from "@/lib/api/client";
import { DATASET_PAGE_SIZE } from "@/lib/dataset-constants";
import { formatDate } from "@/lib/utils";
import type { DatasetEntry, DatasetStatusFilter } from "@/types/dataset";

function filterDatasets(
  datasets: DatasetEntry[],
  search: string,
  statusFilter: DatasetStatusFilter,
): DatasetEntry[] {
  const query = search.trim().toLowerCase();

  return datasets.filter((dataset) => {
    const matchesStatus =
      statusFilter === "all" || dataset.status === statusFilter;

    const matchesSearch =
      !query ||
      dataset.hindiTranslation.toLowerCase().includes(query) ||
      dataset.status.toLowerCase().includes(query) ||
      dataset.userName.toLowerCase().includes(query);

    return matchesStatus && matchesSearch;
  });
}

export default function AdminUploadsPage() {
  const [datasets, setDatasets] = useState<DatasetEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<DatasetStatusFilter>("all");
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [viewDataset, setViewDataset] = useState<DatasetEntry | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);

  const refresh = useCallback(async () => {
    const data = await fetchAllDatasets();
    setDatasets(data);
  }, []);

  useEffect(() => {
    refresh()
      .catch((error) => {
        toast.error(error instanceof Error ? error.message : "Failed to load datasets.");
      })
      .finally(() => setLoading(false));
  }, [refresh]);

  const filtered = useMemo(
    () => filterDatasets(datasets, search, statusFilter),
    [datasets, search, statusFilter],
  );

  const { paginatedItems, page, totalPages, goToPage, resetPage, totalItems } =
    usePagination(filtered, DATASET_PAGE_SIZE);

  useEffect(() => {
    resetPage();
    setSelectedIds(new Set());
  }, [search, statusFilter, resetPage]);

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const toggleSelectAll = () => {
    if (selectedIds.size === paginatedItems.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(paginatedItems.map((d) => d.id)));
    }
  };

  const openDetail = (dataset: DatasetEntry) => {
    setViewDataset(dataset);
    setDialogOpen(true);
  };

  const handleSave = async (id: string, hindiTranslation: string) => {
    if (!hindiTranslation.trim()) {
      toast.error("Translation cannot be empty.");
      return;
    }

    try {
      const updated = await updateDatasetApi(id, {
        hindiTranslation: hindiTranslation.trim(),
      });
      toast.success("Translation updated.");
      await refresh();
      setViewDataset(updated);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Update failed.");
    }
  };

  const handleApprove = async (id: string) => {
    try {
      const updated = await approveDatasetApi(id);
      toast.success("Dataset approved.");
      await refresh();
      setViewDataset(updated);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Approve failed.");
    }
  };

  const handleReject = async (id: string) => {
    try {
      const updated = await rejectDatasetApi(id);
      toast.success("Dataset rejected.");
      await refresh();
      setViewDataset(updated);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Reject failed.");
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await deleteDatasetApi(id);
      toast.success("Dataset deleted.");
      setDialogOpen(false);
      setViewDataset(null);
      await refresh();
      setSelectedIds((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Delete failed.");
    }
  };

  const handleBulkApprove = async () => {
    try {
      const count = await bulkDatasetActionApi({
        ids: [...selectedIds],
        action: "approve",
      });
      toast.success(`${count} dataset(s) approved.`);
      await refresh();
      setSelectedIds(new Set());
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Bulk approve failed.");
    }
  };

  const handleBulkReject = async () => {
    try {
      const count = await bulkDatasetActionApi({
        ids: [...selectedIds],
        action: "reject",
      });
      toast.success(`${count} dataset(s) rejected.`);
      await refresh();
      setSelectedIds(new Set());
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Bulk reject failed.");
    }
  };

  const handleBulkDelete = async () => {
    try {
      const count = await bulkDatasetActionApi({
        ids: [...selectedIds],
        action: "delete",
      });
      toast.success(`${count} dataset(s) deleted.`);
      await refresh();
      setSelectedIds(new Set());
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Bulk delete failed.");
    }
  };

  if (loading) {
    return <LoadingSpinner fullScreen label="Loading datasets..." />;
  }

  return (
    <AdminShell
      title="Dataset Management"
      description="Review, approve, or reject user-submitted training data."
    >
      <div className="space-y-6">
        <DatasetFilters
          search={search}
          onSearchChange={setSearch}
          statusFilter={statusFilter}
          onStatusFilterChange={setStatusFilter}
        />

        <BulkActionsBar
          selectedCount={selectedIds.size}
          onApprove={handleBulkApprove}
          onReject={handleBulkReject}
          onDelete={handleBulkDelete}
          onClear={() => setSelectedIds(new Set())}
        />

        {filtered.length === 0 ? (
          <EmptyState description="No dataset submissions yet." />
        ) : (
          <>
            <Card className="overflow-hidden">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-10">
                      <Checkbox
                        checked={
                          paginatedItems.length > 0 &&
                          selectedIds.size === paginatedItems.length
                        }
                        onCheckedChange={toggleSelectAll}
                        aria-label="Select all"
                      />
                    </TableHead>
                    <TableHead>Image</TableHead>
                    <TableHead>User</TableHead>
                    <TableHead>Translation</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Date</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {paginatedItems.map((dataset) => (
                    <TableRow
                      key={dataset.id}
                      data-state={selectedIds.has(dataset.id) ? "selected" : undefined}
                    >
                      <TableCell>
                        <Checkbox
                          checked={selectedIds.has(dataset.id)}
                          onCheckedChange={() => toggleSelect(dataset.id)}
                          aria-label={`Select dataset ${dataset.id}`}
                        />
                      </TableCell>
                      <TableCell>
                        {dataset.kaithiImage ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={dataset.kaithiImage}
                            alt="Kaithi"
                            className="h-10 w-10 rounded object-cover"
                          />
                        ) : (
                          <div className="flex h-10 w-10 items-center justify-center rounded bg-slate-100 dark:bg-slate-800">
                            <ImageIcon className="h-4 w-4 text-slate-400" />
                          </div>
                        )}
                      </TableCell>
                      <TableCell className="whitespace-nowrap">
                        {dataset.userName}
                      </TableCell>
                      <TableCell className="max-w-[200px] truncate">
                        {dataset.hindiTranslation}
                      </TableCell>
                      <TableCell>
                        <DatasetStatusBadge status={dataset.status} />
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-sm text-slate-500 dark:text-slate-400">
                        {formatDate(dataset.createdAt)}
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => openDetail(dataset)}
                        >
                          <Eye className="h-4 w-4" />
                          View
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>

            <PaginationControls
              page={page}
              totalPages={totalPages}
              totalItems={totalItems}
              onPageChange={goToPage}
            />
          </>
        )}
      </div>

      <DatasetDetailDialog
        dataset={viewDataset}
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        onSave={handleSave}
        onApprove={handleApprove}
        onReject={handleReject}
        onDelete={handleDelete}
      />
    </AdminShell>
  );
}
