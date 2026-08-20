"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { FileText, ImageIcon } from "lucide-react";
import { toast } from "sonner";

import { DatasetFilters } from "@/components/dataset/DatasetFilters";
import { DatasetStatusBadge } from "@/components/dataset/DatasetStatusBadge";
import { EmptyState } from "@/components/dataset/EmptyState";
import { PaginationControls } from "@/components/dataset/PaginationControls";
import { DashboardShell } from "@/components/layout/DashboardShell";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useAuth } from "@/context/AuthContext";
import { usePagination } from "@/hooks/usePagination";
import { fetchUserDatasets } from "@/lib/api/dataset-client";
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
      dataset.fileName.toLowerCase().includes(query) ||
      dataset.status.toLowerCase().includes(query);

    return matchesStatus && matchesSearch;
  });
}

function isImageType(fileType: string): boolean {
  return fileType.startsWith("image/");
}

export default function MyUploadsPage() {
  const { user, loading: authLoading } = useAuth();
  const [datasets, setDatasets] = useState<DatasetEntry[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<DatasetStatusFilter>("all");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!user) {
      return;
    }

    fetchUserDatasets()
      .then(setDatasets)
      .catch((error) => {
        toast.error(error instanceof Error ? error.message : "Failed to load uploads.");
      })
      .finally(() => setLoading(false));
  }, [user]);

  const filtered = useMemo(
    () => filterDatasets(datasets, search, statusFilter),
    [datasets, search, statusFilter],
  );

  const { paginatedItems, page, totalPages, goToPage, resetPage, totalItems } =
    usePagination(filtered, DATASET_PAGE_SIZE);

  useEffect(() => {
    resetPage();
  }, [search, statusFilter, resetPage]);

  if (authLoading || loading) {
    return <LoadingSpinner fullScreen label="Loading uploads..." />;
  }

  return (
    <DashboardShell
      title="My Uploads"
      description="Track automatic validation and training-ready status for your datasets."
    >
      <div className="space-y-6">
        <DatasetFilters
          search={search}
          onSearchChange={setSearch}
          statusFilter={statusFilter}
          onStatusFilterChange={setStatusFilter}
        />

        {filtered.length === 0 ? (
          <EmptyState
            description={
              datasets.length === 0
                ? "You haven't uploaded any datasets yet."
                : "No uploads match your search or filters."
            }
          />
        ) : (
          <>
            <Card className="overflow-hidden">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Type</TableHead>
                    <TableHead>File</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Upload</TableHead>
                    <TableHead>Score</TableHead>
                    <TableHead>Uploaded</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {paginatedItems.map((dataset) => (
                    <TableRow key={dataset.id}>
                      <TableCell>
                        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-100 dark:bg-slate-800">
                          {isImageType(dataset.fileType) ? (
                            <ImageIcon className="h-5 w-5 text-indigo-500" />
                          ) : (
                            <FileText className="h-5 w-5 text-violet-500" />
                          )}
                        </div>
                      </TableCell>
                      <TableCell className="max-w-xs">
                        <p className="truncate font-medium">{dataset.fileName}</p>
                        {dataset.errorMessage ? (
                          <p className="truncate text-xs text-red-500">{dataset.errorMessage}</p>
                        ) : null}
                      </TableCell>
                      <TableCell>
                        <DatasetStatusBadge
                          status={dataset.status}
                          processingStage={dataset.processingStage}
                        />
                      </TableCell>
                      <TableCell className="text-sm text-slate-500 dark:text-slate-400">
                        {dataset.uploadStatus ?? "—"}
                      </TableCell>
                      <TableCell className="text-sm text-slate-500 dark:text-slate-400">
                        {dataset.uploadStatus === "SUCCESS" && dataset.score != null
                          ? dataset.score.toFixed(1)
                          : dataset.uploadStatus === "FAILED"
                            ? "0.0"
                            : "—"}
                      </TableCell>
                      <TableCell className="whitespace-nowrap text-sm text-slate-500 dark:text-slate-400">
                        {formatDate(dataset.createdAt)}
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

        {datasets.length === 0 ? (
          <div className="text-center">
            <Link href="/dashboard/upload">
              <Button>Upload your first dataset</Button>
            </Link>
          </div>
        ) : null}
      </div>
    </DashboardShell>
  );
}
