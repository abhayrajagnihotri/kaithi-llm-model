"use client";

import { Search } from "lucide-react";
import type { DatasetStatusFilter } from "@/types/dataset";
import { cn } from "@/lib/utils";

interface DatasetFiltersProps {
  search: string;
  onSearchChange: (value: string) => void;
  statusFilter: DatasetStatusFilter;
  onStatusFilterChange: (value: DatasetStatusFilter) => void;
}

const filters: { value: DatasetStatusFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "UPLOADED", label: "Uploaded" },
  { value: "PROCESSING", label: "Processing" },
  { value: "READY_FOR_TRAINING", label: "Training Ready" },
  { value: "FAILED", label: "Failed" },
  { value: "USED_FOR_TRAINING", label: "Used" },
];

export function DatasetFilters({
  search,
  onSearchChange,
  statusFilter,
  onStatusFilterChange,
}: DatasetFiltersProps) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="relative max-w-md flex-1">
        <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input
          type="search"
          placeholder="Search by filename or status..."
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-10 pr-3 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:focus:border-indigo-400"
          aria-label="Search datasets"
        />
      </div>

      <div className="flex flex-wrap gap-2">
        {filters.map((filter) => (
          <button
            key={filter.value}
            type="button"
            onClick={() => onStatusFilterChange(filter.value)}
            className={cn(
              "rounded-lg px-3 py-1.5 text-sm font-medium transition",
              statusFilter === filter.value
                ? "bg-indigo-600 text-white"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:hover:bg-slate-700",
            )}
          >
            {filter.label}
          </button>
        ))}
      </div>
    </div>
  );
}
